from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_current_user
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User
from app.models.verification import VerificationCode
from app.schemas.auth import (
    AdminRoleUpdate,
    AdminStatusUpdate,
    DeleteAccountRequest,
    EmailChangeRequest,
    EmailChangeResendRequest,
    EmailChangeVerifyRequest,
    LoginRequest,
    PasswordChangeRequest,
    ProfileUpdate,
    RegisterRequest,
    RegisterRequestResponse,
    RegisterResendRequest,
    RegisterVerifyRequest,
    TokenResponse,
    UserOut,
)
from app.services.auth_emails import (
    notify_admins_about_email_change,
    notify_admins_about_new_user,
    send_email_change_notice,
    send_verification_code,
)
from app.services.verification import (
    CODE_TTL_MINUTES,
    VerificationError,
    find_pending_email_change,
    find_pending_registration,
    issue_code,
    verify_code,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _parse_user_id(user_id: str) -> UUID:
    try:
        return UUID(str(user_id))
    except ValueError:
        raise HTTPException(status_code=404, detail="User not found")


def _dev_code(code: str) -> str | None:
    if settings.auth_dev_show_codes and settings.app_env == "dev":
        return code
    return None


def _unique_violation(db: Session, *, email: str, username: str) -> str | None:
    existing = db.scalar(
        select(User).where(or_(func.lower(User.email) == email, User.username == username))
    )
    if existing:
        if existing.username == username:
            return "Nazwa użytkownika jest już zajęta."
        return "Ten adres e-mail jest już zarejestrowany."

    pending = db.scalar(
        select(VerificationCode).where(
            VerificationCode.purpose == "register",
            VerificationCode.used_at.is_(None),
            VerificationCode.expires_at > datetime.now(timezone.utc),
            VerificationCode.username == username,
            func.lower(VerificationCode.email) != email,
        )
    )
    if pending:
        return "Nazwa użytkownika jest już zajęta."
    return None


@router.post("/register/request", response_model=RegisterRequestResponse)
def register_request(
    payload: RegisterRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    email = _normalize_email(payload.email)
    username = payload.username.strip()

    conflict = _unique_violation(db, email=email, username=username)
    if conflict:
        raise HTTPException(status_code=400, detail=conflict)

    pending = {
        "username": username,
        "display_name": payload.display_name.strip(),
        "password_hash": hash_password(payload.password),
    }
    try:
        _, code = issue_code(
            db,
            email=email,
            purpose="register",
            payload=pending,
            username=username,
        )
    except VerificationError as exc:
        raise HTTPException(status_code=429 if exc.retry_after else 400, detail=exc.message)

    background_tasks.add_task(send_verification_code, email=email, code=code, purpose="register")
    return RegisterRequestResponse(
        message="Kod weryfikacyjny został wysłany na podany adres e-mail.",
        expires_in_minutes=CODE_TTL_MINUTES,
        dev_code=_dev_code(code),
    )


@router.post("/register/verify", response_model=UserOut)
def register_verify(
    payload: RegisterVerifyRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    email = _normalize_email(payload.email)
    try:
        row = verify_code(db, email=email, purpose="register", code=payload.code)
    except VerificationError as exc:
        raise HTTPException(status_code=400, detail=exc.message)

    data = row.payload_json or {}
    username = str(data.get("username") or "").strip()
    display_name = str(data.get("display_name") or "").strip()
    password_hash = str(data.get("password_hash") or "")
    if not username or not display_name or not password_hash:
        raise HTTPException(status_code=400, detail="Niepełne dane rejestracji. Rozpocznij rejestrację ponownie.")

    conflict = _unique_violation(db, email=email, username=username)
    if conflict:
        raise HTTPException(status_code=400, detail=conflict)

    user = User(
        email=email,
        username=username,
        display_name=display_name,
        password_hash=password_hash,
        role="user",
        status="pending",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    background_tasks.add_task(notify_admins_about_new_user, user_id=str(user.id))
    return _to_user_out(user)


@router.post("/register/resend", response_model=RegisterRequestResponse)
def register_resend(
    payload: RegisterResendRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    email = _normalize_email(payload.email)
    pending = find_pending_registration(db, email)
    if not pending:
        raise HTTPException(
            status_code=400,
            detail="Brak oczekującej rejestracji dla tego adresu. Wypełnij formularz ponownie.",
        )

    data = pending.payload_json or {}
    username = str(data.get("username") or "").strip() or None
    try:
        _, code = issue_code(
            db,
            email=email,
            purpose="register",
            payload=data,
            username=username,
        )
    except VerificationError as exc:
        raise HTTPException(status_code=429 if exc.retry_after else 400, detail=exc.message)

    background_tasks.add_task(send_verification_code, email=email, code=code, purpose="register")
    return RegisterRequestResponse(
        message="Wysłano nowy kod weryfikacyjny.",
        expires_in_minutes=CODE_TTL_MINUTES,
        dev_code=_dev_code(code),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    login_value = payload.login.strip()
    if "@" in login_value:
        user = db.scalar(select(User).where(func.lower(User.email) == login_value.lower()))
    else:
        user = db.scalar(select(User).where(User.username == login_value))

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Nieprawidłowy login lub hasło.")
    if user.status != "active":
        if user.status == "pending":
            detail = "Konto oczekuje na zatwierdzenie przez administratora."
        elif user.status == "blocked":
            detail = "Konto zostało zablokowane. Skontaktuj się z administratorem."
        else:
            detail = f"Konto nie jest aktywne (status: {user.status})."
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)

    token = create_access_token(str(user.id), {"role": user.role, "ver": user.token_version or 0})
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)


@router.patch("/me", response_model=UserOut)
def update_profile(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    data = payload.model_dump(exclude_unset=True)
    if data.get("username"):
        username = str(data["username"]).strip()
        existing = db.scalar(select(User).where(User.username == username, User.id != current_user.id))
        if existing:
            raise HTTPException(status_code=400, detail="Nazwa użytkownika jest już zajęta.")
        current_user.username = username
    if data.get("display_name"):
        current_user.display_name = str(data["display_name"]).strip()
    if "signal_account" in data:
        value = (data.get("signal_account") or "").strip()
        current_user.signal_account = value or None
    db.commit()
    db.refresh(current_user)
    return _to_user_out(current_user)


@router.post("/me/password")
def change_password(
    payload: PasswordChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Obecne hasło jest nieprawidłowe.")
    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Nowe hasło musi różnić się od obecnego.")
    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version = (current_user.token_version or 0) + 1
    db.commit()
    return {"ok": True, "message": "Hasło zmienione. Zaloguj się ponownie."}


@router.post("/me/email/request", response_model=RegisterRequestResponse)
def request_email_change(
    payload: EmailChangeRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Obecne hasło jest nieprawidłowe.")

    new_email = _normalize_email(payload.new_email)
    if new_email == _normalize_email(current_user.email):
        raise HTTPException(status_code=400, detail="Podany adres jest już przypisany do konta.")
    if _email_taken(db, new_email, exclude_id=current_user.id):
        raise HTTPException(status_code=400, detail="Ten adres e-mail jest już używany.")

    try:
        _, code = issue_code(
            db,
            email=new_email,
            purpose="email_change",
            payload={"new_email": new_email},
            user_id=current_user.id,
        )
    except VerificationError as exc:
        raise HTTPException(status_code=429 if exc.retry_after else 400, detail=exc.message)

    background_tasks.add_task(send_verification_code, email=new_email, code=code, purpose="email_change")
    background_tasks.add_task(
        send_email_change_notice, old_email=current_user.email, new_email=new_email
    )
    return RegisterRequestResponse(
        message="Kod weryfikacyjny został wysłany na nowy adres e-mail.",
        expires_in_minutes=CODE_TTL_MINUTES,
        dev_code=_dev_code(code),
    )


@router.post("/me/email/resend", response_model=RegisterRequestResponse)
def resend_email_change(
    payload: EmailChangeResendRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    new_email = _normalize_email(payload.new_email)
    if _email_taken(db, new_email, exclude_id=current_user.id):
        raise HTTPException(status_code=400, detail="Ten adres e-mail jest już używany.")
    pending = find_pending_email_change(db, new_email, current_user.id)
    if not pending:
        raise HTTPException(status_code=400, detail="Brak oczekującej zmiany e-maila. Rozpocznij ponownie.")

    try:
        _, code = issue_code(
            db,
            email=new_email,
            purpose="email_change",
            payload=pending.payload_json or {"new_email": new_email},
            user_id=current_user.id,
        )
    except VerificationError as exc:
        raise HTTPException(status_code=429 if exc.retry_after else 400, detail=exc.message)

    background_tasks.add_task(send_verification_code, email=new_email, code=code, purpose="email_change")
    return RegisterRequestResponse(
        message="Wysłano nowy kod na nowy adres e-mail.",
        expires_in_minutes=CODE_TTL_MINUTES,
        dev_code=_dev_code(code),
    )


@router.post("/me/email/verify")
def verify_email_change(
    payload: EmailChangeVerifyRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    new_email = _normalize_email(payload.new_email)
    try:
        row = verify_code(db, email=new_email, purpose="email_change", code=payload.code)
    except VerificationError as exc:
        raise HTTPException(status_code=400, detail=exc.message)

    if row.user_id != current_user.id:
        raise HTTPException(status_code=400, detail="Kod nie należy do tego konta.")
    if _email_taken(db, new_email, exclude_id=current_user.id):
        raise HTTPException(status_code=400, detail="Ten adres e-mail jest już używany.")

    old_email = current_user.email
    current_user.email = new_email
    current_user.status = "pending"
    current_user.approved_at = None
    current_user.approved_by = None
    current_user.token_version = (current_user.token_version or 0) + 1
    db.commit()

    background_tasks.add_task(
        notify_admins_about_email_change,
        user_id=str(current_user.id),
        old_email=old_email,
        new_email=new_email,
    )
    return {
        "ok": True,
        "message": "Adres e-mail zmieniony. Konto oczekuje na zatwierdzenie przez administratora.",
    }


@router.post("/me/delete")
def delete_own_account(
    payload: DeleteAccountRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Hasło jest nieprawidłowe.")
    if current_user.role == "admin":
        active_admins = db.scalar(
            select(func.count(User.id)).where(User.role == "admin", User.status == "active")
        ) or 0
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="Nie można usunąć ostatniego administratora.")

    db.delete(current_user)
    db.commit()
    return {"ok": True}


def _email_taken(db: Session, email: str, exclude_id=None) -> bool:
    query = select(User).where(func.lower(User.email) == email)
    if exclude_id is not None:
        query = query.where(User.id != exclude_id)
    return db.scalar(query) is not None


# --- Admin: user management -------------------------------------------------

MIN_ACTIVE_ADMINS = 2


def _require_two_active_admins(db: Session) -> None:
    """Reject an operation that would leave fewer than two active admins."""
    active_admins = db.scalar(
        select(func.count(User.id)).where(User.role == "admin", User.status == "active")
    ) or 0
    if active_admins <= MIN_ACTIVE_ADMINS:
        raise HTTPException(
            status_code=400,
            detail="W systemie musi pozostać co najmniej 2 aktywnych administratorów.",
        )


@router.get("/admin/users", response_model=list[UserOut])
def list_users(
    status_filter: str | None = None,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = select(User).order_by(User.created_at.desc())
    if status_filter:
        query = query.where(User.status == status_filter)
    users = db.scalars(query).all()
    return [_to_user_out(u) for u in users]


@router.patch("/admin/users/{user_id}/status", response_model=UserOut)
def set_user_status(
    user_id: str,
    payload: AdminStatusUpdate,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, _parse_user_id(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Nie możesz zmienić statusu własnego konta.")
    if user.role == "admin" and user.status == "active" and payload.status != "active":
        _require_two_active_admins(db)

    user.status = payload.status
    if payload.status == "active":
        user.approved_at = datetime.now(timezone.utc)
        user.approved_by = admin.id
    elif payload.status == "pending":
        user.approved_at = None
        user.approved_by = None
    db.commit()
    db.refresh(user)
    return _to_user_out(user)


@router.patch("/admin/users/{user_id}/role", response_model=UserOut)
def set_user_role(
    user_id: str,
    payload: AdminRoleUpdate,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, _parse_user_id(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Nie możesz zmienić roli własnego konta.")
    if user.role == payload.role:
        return _to_user_out(user)
    if payload.role == "user" and user.role == "admin" and user.status == "active":
        _require_two_active_admins(db)

    user.role = payload.role
    db.commit()
    db.refresh(user)
    return _to_user_out(user)


@router.delete("/admin/users/{user_id}")
def delete_user(
    user_id: str,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, _parse_user_id(user_id))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Nie możesz usunąć własnego konta.")
    if user.role == "admin" and user.status == "active":
        _require_two_active_admins(db)

    db.delete(user)
    db.commit()
    return {"ok": True}


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=str(user.id),
        email=user.email,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        status=user.status,
        theme=user.theme,
        background_pref=user.background_pref,
        timezone=user.timezone,
        locale=user.locale,
        signal_account=user.signal_account,
        llm_provider=user.llm_provider or "opencode",
        llm_model=user.llm_model,
    )
