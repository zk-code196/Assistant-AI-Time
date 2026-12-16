from typing import Any

from app.core.config import settings
from app.services.email_service import send_task_result_email, smtp_configured
from app.services.signal_service import send_note_to_self
from app.services.task_executor import FRIENDLY_ERROR


def _status_label(status: str) -> str:
    return "Wykonane" if status == "success" else "Niepowodzenie"


def _result_text(summary: str) -> str:
    return (summary or "").strip() or FRIENDLY_ERROR


def build_task_email_body(*, task_title: str, status: str, run_id: str, task_id: str, summary: str) -> str:
    link = f"{settings.base_url.rstrip('/')}/tasks/{task_id}"
    return (
        f"Zadanie: {task_title}\n"
        f"Status: {_status_label(status)}\n\n"
        f"Odpowiedź:\n{_result_text(summary)}\n\n"
        f"Pełny wynik w portalu: {link}\n"
    )


def build_task_signal_body(*, task_title: str, status: str, task_id: str, summary: str) -> str:
    link = f"{settings.base_url.rstrip('/')}/tasks/{task_id}"
    return (
        f"Asystent — {task_title}\n"
        f"Status: {_status_label(status)}\n\n"
        f"{_result_text(summary)}\n\n"
        f"{link}"
    )


def deliver_task_result(
    *,
    email_to: str | None,
    signal_account: str | None,
    signal_profile: str | None,
    task_title: str,
    status: str,
    run_id: str,
    task_id: str,
    summary: str,
) -> dict[str, Any]:
    """Deliver a run outcome to the owner only. Never raises."""
    outcome: dict[str, Any] = {}

    if not email_to:
        outcome["email"] = {"sent": False, "reason": "nie wybrano kanału e-mail"}
    elif not smtp_configured():
        outcome["email"] = {"sent": False, "reason": "SMTP nie jest skonfigurowany"}
    else:
        subject = f"Asystent: {task_title} ({'OK' if status == 'success' else 'błąd'})"
        body = build_task_email_body(
            task_title=task_title, status=status, run_id=run_id, task_id=task_id, summary=summary
        )
        try:
            send_task_result_email(to_email=email_to, subject=subject, body=body)
            outcome["email"] = {"sent": True}
        except Exception as exc:  # noqa: BLE001
            outcome["email"] = {"sent": False, "reason": str(exc)[:200]}

    if not signal_account:
        outcome["signal"] = {"sent": False, "reason": "brak konta Signal w profilu"}
    else:
        body = build_task_signal_body(task_title=task_title, status=status, task_id=task_id, summary=summary)
        ok, reason = send_note_to_self(account=signal_account, text=body, profile_dir=signal_profile)
        outcome["signal"] = {"sent": ok} if ok else {"sent": False, "reason": reason}

    return outcome
