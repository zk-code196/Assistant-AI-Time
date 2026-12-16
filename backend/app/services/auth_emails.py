import logging

from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.user import User
from app.services.email_service import send_email, smtp_configured

logger = logging.getLogger("asystent.auth_emails")


def _send_or_log(*, to_email: str, subject: str, body: str) -> bool:
    if not smtp_configured():
        logger.warning("SMTP nie jest skonfigurowany; pominięto e-mail do %s (%s).", to_email, subject)
        return False
    try:
        send_email(to_email=to_email, subject=subject, body=body)
        return True
    except Exception as exc:  # noqa: BLE001 - e-mail must never break the request
        logger.warning("Nie udało się wysłać e-maila do %s: %s", to_email, exc)
        return False


def send_verification_code(*, email: str, code: str, purpose: str = "register") -> bool:
    if purpose == "email_change":
        title = "Potwierdzenie zmiany adresu e-mail"
        lead = "Otrzymaliśmy prośbę o zmianę adresu e-mail w portalu Asystent."
    else:
        title = "Kod rejestracyjny"
        lead = "Dziękujemy za rejestrację w portalu Asystent."

    body = (
        f"{lead}\n\n"
        f"Twój kod weryfikacyjny: {code}\n\n"
        f"Kod jest ważny przez 60 minut i można go użyć tylko raz.\n"
        f"Jeśli to nie Ty, zignoruj tę wiadomość.\n\n"
        f"{settings.base_url.rstrip('/')}\n"
    )
    ok = _send_or_log(to_email=email, subject=f"Asystent: {title}", body=body)
    if not ok and settings.app_env == "dev":
        # Local/dev fallback so registration can be completed without SMTP.
        logger.warning("KOD DEWELOPERSKI (%s) dla %s: %s", purpose, email, code)
    return ok


def send_email_change_notice(*, old_email: str, new_email: str) -> bool:
    body = (
        "W portalu Asystent zlecono zmianę adresu e-mail na Twoim koncie.\n\n"
        f"Nowy adres: {new_email}\n\n"
        "Zmiana będzie aktywna po potwierdzeniu kodu wysłanego na nowy adres "
        "i zatwierdzeniu przez administratora.\n"
        "Jeśli to nie Ty, natychmiast skontaktuj się z administratorem.\n\n"
        f"{settings.base_url.rstrip('/')}\n"
    )
    return _send_or_log(
        to_email=old_email,
        subject="Asystent: zlecono zmianę adresu e-mail",
        body=body,
    )


def notify_admins_about_new_user(*, user_id: str) -> None:
    db = SessionLocal()
    try:
        admins = db.scalars(select(User).where(User.role == "admin", User.status == "active")).all()
        user = db.get(User, user_id)
        if not user:
            return
        body = (
            "Nowy użytkownik oczekuje na zatwierdzenie w portalu Asystent.\n\n"
            f"Login: {user.username}\n"
            f"E-mail: {user.email}\n"
            f"Nazwa: {user.display_name}\n\n"
            f"Panel administratora: {settings.base_url.rstrip('/')}/admin/users\n"
        )
        for admin in admins:
            _send_or_log(
                to_email=admin.email,
                subject="Asystent: nowy użytkownik oczekuje na zatwierdzenie",
                body=body,
            )
    finally:
        db.close()


def notify_admins_about_email_change(*, user_id: str, old_email: str, new_email: str) -> None:
    db = SessionLocal()
    try:
        admins = db.scalars(select(User).where(User.role == "admin", User.status == "active")).all()
        user = db.get(User, user_id)
        if not user:
            return
        body = (
            "Użytkownik zmienił adres e-mail w portalu Asystent i oczekuje na zatwierdzenie.\n\n"
            f"Login: {user.username}\n"
            f"Stary e-mail: {old_email}\n"
            f"Nowy e-mail: {new_email}\n\n"
            f"Panel administratora: {settings.base_url.rstrip('/')}/admin/users\n"
        )
        for admin in admins:
            _send_or_log(
                to_email=admin.email,
                subject="Asystent: zmiana e-maila użytkownika - wymaga zatwierdzenia",
                body=body,
            )
    finally:
        db.close()
