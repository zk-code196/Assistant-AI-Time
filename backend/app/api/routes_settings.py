from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import UserOut
from app.services.llm_adapter import SUPPORTED_PROVIDERS, default_model_for, list_models, normalize_provider
from app.services.signal_service import get_link_status, is_profile_linked, signal_profile_dir, start_link

router = APIRouter(prefix="/settings", tags=["settings"])


class PreferencesUpdate(BaseModel):
    theme: str | None = None
    background_pref: str | None = None
    timezone: str | None = None
    locale: str | None = None
    llm_provider: str | None = Field(default=None, max_length=20)
    llm_model: str | None = Field(default=None, max_length=200)


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=str(user.id), email=user.email, username=user.username,
        display_name=user.display_name, role=user.role, status=user.status,
        theme=user.theme, background_pref=user.background_pref,
        timezone=user.timezone, locale=user.locale,
        signal_account=user.signal_account,
        llm_provider=user.llm_provider or normalize_provider(settings.llm_provider),
        llm_model=user.llm_model,
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _user_out(current_user)


@router.put("/me", response_model=UserOut)
def update_me(payload: PreferencesUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    data = payload.model_dump(exclude_unset=True)
    allowed_themes = {"light", "dark", "system"}
    allowed_locales = {"en", "pl"}
    for k, v in data.items():
        if k == "theme" and v not in allowed_themes:
            continue
        if k == "locale" and v not in allowed_locales:
            continue
        if k == "llm_provider":
            setattr(current_user, k, normalize_provider(v))
            continue
        if k == "llm_model":
            cleaned = (v or "").strip()
            setattr(current_user, k, cleaned or None)
            continue
        setattr(current_user, k, v)
    db.commit()
    db.refresh(current_user)
    return _user_out(current_user)


@router.get("/llm")
def llm_settings(provider: str | None = Query(default=None), current_user: User = Depends(get_current_user)):
    p = normalize_provider(provider or current_user.llm_provider)
    listing = list_models(p)
    effective_model = (current_user.llm_model or "").strip() or default_model_for(p)
    return {
        "provider": p,
        "providers": list(SUPPORTED_PROVIDERS),
        "model": effective_model,
        "default_model": default_model_for(p),
        "models": listing.get("models") or [],
        "models_ok": bool(listing.get("ok")),
        "models_error": listing.get("error") or "",
    }


@router.get("/signal/status")
def signal_status(current_user: User = Depends(get_current_user)):
    return get_link_status(user_id=str(current_user.id), account=current_user.signal_account)


class SignalLinkStart(BaseModel):
    force: bool = False


@router.post("/signal/link/start")
def signal_link_start(payload: SignalLinkStart, current_user: User = Depends(get_current_user)):
    if not (current_user.signal_account or "").strip():
        return {"ok": False, "status": "error", "message": "Save your Signal account number first."}
    return start_link(
        user_id=str(current_user.id),
        username=current_user.username,
        account=current_user.signal_account,
        force=bool(payload.force),
    )
