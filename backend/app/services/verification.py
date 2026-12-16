import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.verification import VerificationCode

CODE_TTL_MINUTES = 60
MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_CODES_PER_HOUR = 5


class VerificationError(Exception):
    """Raised when a verification code cannot be issued or confirmed."""

    def __init__(self, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.message = message
        self.retry_after = retry_after


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(code: str, email: str, purpose: str) -> str:
    message = f"{purpose}:{_normalize_email(email)}:{code}".encode("utf-8")
    return hmac.new(settings.secret_key.encode("utf-8"), message, "sha256").hexdigest()


def issue_code(
    db: Session,
    *,
    email: str,
    purpose: str,
    payload: dict,
    username: str | None = None,
    user_id=None,
    ttl_minutes: int = CODE_TTL_MINUTES,
) -> tuple[VerificationCode, str]:
    """Create a new one-time code, invalidating older active codes for the same purpose."""
    now = _now()
    email = _normalize_email(email)

    last_created = db.scalar(
        select(func.max(VerificationCode.created_at)).where(
            VerificationCode.email == email,
            VerificationCode.purpose == purpose,
        )
    )
    if last_created:
        if last_created.tzinfo is None:
            last_created = last_created.replace(tzinfo=timezone.utc)
        elapsed = (now - last_created).total_seconds()
        if elapsed < RESEND_COOLDOWN_SECONDS:
            wait = int(RESEND_COOLDOWN_SECONDS - elapsed) + 1
            raise VerificationError(
                f"Kod został wysłany niedawno. Odczekaj {wait} s przed ponowną wysyłką.",
                retry_after=wait,
            )

    count_last_hour = db.scalar(
        select(func.count(VerificationCode.id)).where(
            VerificationCode.email == email,
            VerificationCode.purpose == purpose,
            VerificationCode.created_at > now - timedelta(hours=1),
        )
    ) or 0
    if count_last_hour >= MAX_CODES_PER_HOUR:
        raise VerificationError(
            "Zbyt wiele prób wysłania kodu. Spróbuj ponownie później.",
            retry_after=3600,
        )

    # Only the newest code stays valid.
    db.execute(
        update(VerificationCode)
        .where(
            VerificationCode.email == email,
            VerificationCode.purpose == purpose,
            VerificationCode.used_at.is_(None),
        )
        .values(used_at=now)
    )

    code = generate_code()
    row = VerificationCode(
        email=email,
        purpose=purpose,
        username=username,
        code_hash=hash_code(code, email, purpose),
        payload_json=payload,
        user_id=user_id,
        attempts=0,
        max_attempts=MAX_ATTEMPTS,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, code


def verify_code(db: Session, *, email: str, purpose: str, code: str) -> VerificationCode:
    """Validate a code and mark it as used. Raises VerificationError on failure."""
    now = _now()
    email = _normalize_email(email)

    row = db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.email == email,
            VerificationCode.purpose == purpose,
            VerificationCode.used_at.is_(None),
        )
        .order_by(VerificationCode.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if not row:
        raise VerificationError("Nie znaleziono aktywnego kodu. Poproś o nowy kod.")

    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        row.used_at = now
        db.commit()
        raise VerificationError("Kod wygasł. Poproś o nowy kod.")

    if row.attempts >= row.max_attempts:
        row.used_at = now
        db.commit()
        raise VerificationError("Przekroczono liczbę prób. Poproś o nowy kod.")

    row.attempts += 1
    if not hmac.compare_digest(row.code_hash, hash_code(code, email, purpose)):
        remaining = row.max_attempts - row.attempts
        if remaining <= 0:
            row.used_at = now
            db.commit()
            raise VerificationError("Przekroczono liczbę prób. Poproś o nowy kod.")
        db.commit()
        raise VerificationError(f"Nieprawidłowy kod. Pozostało prób: {remaining}.")

    row.used_at = now
    db.commit()
    db.refresh(row)
    return row


def find_pending_registration(db: Session, email: str) -> VerificationCode | None:
    email = _normalize_email(email)
    return db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.email == email,
            VerificationCode.purpose == "register",
            VerificationCode.used_at.is_(None),
        )
        .order_by(VerificationCode.created_at.desc())
        .limit(1)
    )


def find_pending_email_change(db: Session, email: str, user_id) -> VerificationCode | None:
    email = _normalize_email(email)
    return db.scalar(
        select(VerificationCode)
        .where(
            VerificationCode.email == email,
            VerificationCode.purpose == "email_change",
            VerificationCode.user_id == user_id,
            VerificationCode.used_at.is_(None),
        )
        .order_by(VerificationCode.created_at.desc())
        .limit(1)
    )
