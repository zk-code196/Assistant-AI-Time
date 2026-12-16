from datetime import datetime, timezone

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user
from app.core.crypto import encrypt_json
from app.db.session import get_db
from app.models.user import User
from app.models.task import Task, TaskSchedule, TaskRun
from app.schemas.task import TaskCreate, TaskUpdate, TaskOut, TaskRunOut
from app.services.scheduler import compute_next_run

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut])
def list_tasks(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    tasks = db.scalars(
        select(Task)
        .options(joinedload(Task.schedule))
        .outerjoin(TaskSchedule, TaskSchedule.task_id == Task.id)
        .where(Task.user_id == current_user.id)
        .order_by(TaskSchedule.next_run_at.asc().nulls_last(), desc(Task.created_at))
    ).unique().all()
    return tasks


@router.post("", response_model=TaskOut)
def create_task(payload: TaskCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = Task(
        user_id=current_user.id,
        title=payload.title,
        description=payload.description,
        task_type=payload.task_type,
        status=payload.status,
        action_type=payload.action_type,
        action_params_json=payload.action_params,
        notify_channels_json=payload.notify_channels,
        connection_refs_json=payload.connection_refs,
        secrets_encrypted=_encrypt_secrets(payload.secrets),
    )
    db.add(task)
    db.flush()

    if payload.schedule:
        schedule = TaskSchedule(
            task_id=task.id,
            timezone=payload.schedule.timezone,
            kind=payload.schedule.kind,
            interval_n=payload.schedule.interval_n,
            days_of_week=payload.schedule.days_of_week,
            days_of_month=payload.schedule.days_of_month,
            months=payload.schedule.months,
            run_at_time=payload.schedule.run_at_time,
            run_at_datetime=payload.schedule.run_at_datetime,
            enabled=payload.schedule.enabled,
        )
        schedule.next_run_at = compute_next_run(schedule)
        db.add(schedule)

    db.commit()
    db.refresh(task)
    return task


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = _get_owned_task(db, current_user, task_id)
    return task


@router.put("/{task_id}", response_model=TaskOut)
def update_task(task_id: UUID, payload: TaskUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = _get_owned_task(db, current_user, task_id)

    data = payload.model_dump(exclude_unset=True)
    schedule_data = data.pop("schedule", None)
    if "secrets" in data:
        task.secrets_encrypted = _encrypt_secrets(data.pop("secrets"))

    for field, value in data.items():
        if field == "action_params":
            task.action_params_json = value
        elif field == "notify_channels":
            task.notify_channels_json = value
        elif field == "connection_refs":
            task.connection_refs_json = value
        else:
            setattr(task, field, value)

    if schedule_data is not None:
        if task.schedule is None:
            task.schedule = TaskSchedule(task_id=task.id)
            db.add(task.schedule)
        for field, value in schedule_data.items():
            setattr(task.schedule, field, value)
        task.schedule.next_run_at = compute_next_run(task.schedule)

    db.commit()
    db.refresh(task)
    return task


@router.delete("/{task_id}")
def delete_task(task_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = _get_owned_task(db, current_user, task_id)
    db.delete(task)
    db.commit()
    return {"ok": True}


@router.post("/{task_id}/run", response_model=TaskRunOut)
def run_task_now(task_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = _get_owned_task(db, current_user, task_id)
    run = TaskRun(
        task_id=task.id,
        user_id=current_user.id,
        status="queued",
        trigger="manual",
        attempts=0,
        max_attempts=2,
        available_at=datetime.now(timezone.utc),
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
    db.commit()
    db.refresh(run)
    return run


@router.get("/{task_id}/runs", response_model=list[TaskRunOut])
def list_task_runs(task_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    task = _get_owned_task(db, current_user, task_id)
    runs = db.scalars(
        select(TaskRun).where(TaskRun.task_id == task.id, TaskRun.user_id == current_user.id).order_by(desc(TaskRun.created_at))
    ).all()
    return runs


@router.get("/runs/{run_id}", response_model=TaskRunOut)
def get_run(run_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    run = db.get(TaskRun, run_id)
    if not run or run.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


def _get_owned_task(db: Session, current_user: User, task_id: UUID) -> Task:
    task = db.get(Task, task_id)
    if not task or task.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


def _encrypt_secrets(secrets: dict[str, str] | None) -> str | None:
    if secrets is None:
        return None
    cleaned = {str(k).strip(): str(v) for k, v in secrets.items() if str(k).strip()}
    if not cleaned:
        return None
    total = sum(len(k) + len(v) for k, v in cleaned.items())
    if len(cleaned) > 20 or total > 20000:
        raise HTTPException(status_code=400, detail="Zbyt duży zestaw sekretów (maks. 20 pozycji / 20 kB).")
    return encrypt_json(cleaned)
