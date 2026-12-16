from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    display_name: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class RegisterVerifyRequest(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class RegisterResendRequest(BaseModel):
    email: EmailStr


class RegisterRequestResponse(BaseModel):
    ok: bool = True
    message: str
    expires_in_minutes: int = 60
    dev_code: str | None = None


class LoginRequest(BaseModel):
    login: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AdminStatusUpdate(BaseModel):
    status: Literal["pending", "active", "blocked"]


class AdminRoleUpdate(BaseModel):
    role: Literal["admin", "user"]


class ProfileUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")
    display_name: str | None = Field(default=None, min_length=1, max_length=150)
    signal_account: str | None = Field(
        default=None,
        max_length=40,
        pattern=r"^$|^\+?[0-9]{7,15}$|^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
    )


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class EmailChangeRequest(BaseModel):
    new_email: EmailStr
    current_password: str


class EmailChangeVerifyRequest(BaseModel):
    new_email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")


class EmailChangeResendRequest(BaseModel):
    new_email: EmailStr


class DeleteAccountRequest(BaseModel):
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    username: str
    display_name: str
    role: str
    status: str
    theme: str
    background_pref: str
    timezone: str
    locale: str
    signal_account: str | None = None
    llm_provider: str = "opencode"
    llm_model: str | None = None

    class Config:
        from_attributes = True
