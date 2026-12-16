import os
import socket
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt_json
from app.db.session import SessionLocal
from app.models.task import Task, TaskRun, TaskSchedule
from app.models.user import User
from app.services.scheduler import compute_next_run
from app.services.task_executor import execute_task_snapshot, redact_secrets, redact_structure, FRIENDLY_ERROR
from app.services.notifications import deliver_task_result
from app.services.signal_service import signal_profile_dir

WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enqueue_due_runs(db: Session) -> int:
    """Create queued runs for schedules that are due. Returns number of created runs."""
    now = utcnow()
    due_schedules = db.scalars(
        select(TaskSchedule)
        .where(TaskSchedule.enabled == True)  # noqa: E712
        .where(TaskSchedule.next_run_at != None)  # noqa: E711
        .where(TaskSchedule.next_run_at <= now)
    ).all()

    created = 0
    for schedule in due_schedules:
        task = db.get(Task, schedule.task_id)
        if not task or task.status != "active":
            # Auto-run only active tasks; still advance next_run_at to avoid hot loop
            schedule.last_run_at = schedule.next_run_at
            schedule.next_run_at = compute_next_run(schedule, from_dt=now)
            continue

        # avoid duplicate queued/running run for same task at same due slot
        existing = db.scalar(
            select(func.count(TaskRun.id))
            .where(TaskRun.task_id == task.id)
            .where(TaskRun.status.in_(["queued", "running"]))
        )
        if existing and existing > 0:
            schedule.last_run_at = schedule.next_run_at
            schedule.next_run_at = compute_next_run(schedule, from_dt=now)
            continue

        run = TaskRun(
            task_id=task.id,
            user_id=task.user_id,
            status="queued",
            trigger="schedule",
            attempts=0,
            max_attempts=2,
            available_at=now,
            input_snapshot_json={
                "title": task.title,
                "description": task.description,
                "action_type": task.action_type,
                "action_params": task.action_params_json,
                "notify_channels": task.notify_channels_json,
                "connection_refs": task.connection_refs_json,
            },
        )
        db.add(run)
        schedule.last_run_at = schedule.next_run_at
        schedule.next_run_at = compute_next_run(schedule, from_dt=now)
        created += 1

    if created or due_schedules:
        db.commit()
    return created


def claim_next_run(db: Session) -> TaskRun | None:
    """Atomically claim one queued run respecting per-user parallel limit."""
    now = utcnow()
    max_parallel = settings.max_parallel_tasks_per_user

    # candidate queued runs ordered by age
    candidates = db.scalars(
        select(TaskRun)
        .where(TaskRun.status == "queued")
        .where((TaskRun.available_at == None) | (TaskRun.available_at <= now))  # noqa: E711
        .order_by(TaskRun.created_at.asc())
        .with_for_update(skip_locked=True)
    ).all()

    for run in candidates:
        running_count = db.scalar(
            select(func.count(TaskRun.id))
            .where(TaskRun.user_id == run.user_id)
            .where(TaskRun.status == "running")
        ) or 0
        if running_count >= max_parallel:
            continue

        # claim
        run.status = "running"
        run.locked_by = WORKER_ID
        run.locked_at = now
        run.started_at = now
        run.attempts = (run.attempts or 0) + 1
        db.commit()
        db.refresh(run)
        return run

    db.rollback()
    return None


def _notify_targets(run: TaskRun, user: User | None) -> tuple[str | None, str | None]:
    """Resolve owner-only delivery targets from task notification preferences."""
    notify = (run.input_snapshot_json or {}).get("notify_channels") or {}
    if not isinstance(notify, dict):
        notify = {}

    email_to = user.email if user else None
    pref = notify.get("email", True)
    if pref is False:
        email_to = None
    elif isinstance(pref, str):
        email_to = pref.strip() or (user.email if user else None)

    signal_account = None
    if user and notify.get("signal") and user.signal_account:
        signal_account = user.signal_account.strip() or None
    return email_to, signal_account


def _send_notifications(db: Session, run: TaskRun, task: Task | None, user: User | None, secrets: dict) -> None:
    if run.status not in {"success", "failed"}:
        return
    email_to, signal_account = _notify_targets(run, user)
    snapshot = run.input_snapshot_json or {}
    try:
        outcome = deliver_task_result(
            email_to=email_to,
            signal_account=signal_account,
            signal_profile=signal_profile_dir(user.id) if (user and signal_account) else None,
            task_title=redact_secrets(str(snapshot.get("title", "Zadanie")), secrets),
            status=run.status,
            run_id=str(run.id),
            task_id=str(run.task_id),
            summary=run.result_summary or (FRIENDLY_ERROR if run.status == "failed" else ""),
        )
    except Exception as exc:  # noqa: BLE001 - notification must never fail the run
        outcome = {"error": str(exc)[:200]}
    try:
        run.notify_status_json = outcome
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()


def execute_run(db: Session, run: TaskRun) -> None:
    """Execute task via OpenCode and deliver owner-only notifications."""
    task = db.get(Task, run.task_id)
    user = db.get(User, run.user_id)
    secrets = decrypt_json(task.secrets_encrypted or "") if task else {}
    try:
        snapshot = redact_structure(run.input_snapshot_json or {}, secrets)
        run.input_snapshot_json = snapshot
        result = execute_task_snapshot(
            snapshot,
            provider=(user.llm_provider if user else None),
            model=(user.llm_model if user else None),
        )

        run.result_summary = redact_secrets(result.summary, secrets)
        run.result_full = redact_secrets(result.full_text, secrets)
        run.error_text = redact_secrets(result.error_text or "", secrets) or None
        run.finished_at = utcnow()
        run.locked_by = None
        run.locked_at = None

        if result.ok:
            run.status = "success"
            if task:
                if task.task_type == "one_time":
                    task.status = "done"
                elif task.status in {"draft", "error"}:
                    task.status = "active"
        else:
            # schedule retry if attempts remain; on final failure mark failed
            if run.attempts < run.max_attempts:
                run.status = "retry"
                run.available_at = utcnow() + timedelta(seconds=60 * max(1, run.attempts))
            else:
                run.status = "failed"
                if task:
                    task.status = "error"

        db.commit()
        db.refresh(run)
        _send_notifications(db, run, task, user, secrets)

    except Exception as exc:  # noqa: BLE001
        db.rollback()
        run = db.get(TaskRun, run.id)
        task = db.get(Task, run.task_id) if run else None
        if not run:
            return
        secrets = decrypt_json(task.secrets_encrypted or "") if task else secrets
        run.error_text = redact_secrets(str(exc), secrets)[:2000]
        run.result_summary = FRIENDLY_ERROR
        run.result_full = redact_secrets(run.result_full or "", secrets)[: settings.task_result_max_bytes]
        run.finished_at = utcnow()
        run.locked_by = None
        run.locked_at = None
        if run.attempts < run.max_attempts:
            run.status = "retry"
            run.available_at = utcnow() + timedelta(seconds=60 * max(1, run.attempts))
        else:
            run.status = "failed"
            if task:
                task.status = "error"
        db.commit()
        user = db.get(User, run.user_id)
        _send_notifications(db, run, task, user, secrets)


def process_once() -> bool:
    db = SessionLocal()
    try:
        enqueue_due_runs(db)
        run = claim_next_run(db)
        if not run:
            return False
        # execute in separate session scope for clarity
        execute_run(db, run)
        return True
    finally:
        db.close()


def main() -> None:
    print(f"[worker] starting worker_id={WORKER_ID} poll={settings.worker_poll_seconds}s")
    while True:
        try:
            worked = process_once()
            if not worked:
                time.sleep(settings.worker_poll_seconds)
        except KeyboardInterrupt:
            print("[worker] stopped")
            return
        except Exception as exc:  # noqa: BLE001
            print(f"[worker] loop error: {exc}")
            time.sleep(settings.worker_poll_seconds)


if __name__ == "__main__":
    main()
