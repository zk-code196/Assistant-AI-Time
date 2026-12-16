import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    role: Mapped[str] = mapped_column(String(20), nullable=False, default="user")  # admin/user
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")  # pending/active/rejected/blocked
    token_version: Mapped[int] = mapped_column(nullable=False, default=0, server_default="0")

    theme: Mapped[str] = mapped_column(String(20), nullable=False, default="system")
    background_pref: Mapped[str] = mapped_column(String(100), nullable=False, default="default")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/Warsaw")
    locale: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    # Own Signal number (account linked on the host); notifications use "Note to Self".
    signal_account: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # LLM preferences (provider + model). Empty model means "provider default".
    llm_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="opencode", server_default="opencode")
    llm_model: Mapped[str | None] = mapped_column(String(200), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    tasks = relationship("Task", back_populates="owner", cascade="all, delete-orphan")
