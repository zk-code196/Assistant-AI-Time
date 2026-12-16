import uuid
from datetime import datetime

from sqlalchemy import String, DateTime, ForeignKey, Text, func, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    task_type: Mapped[str] = mapped_column(String(20), nullable=False, default="one_time")  # one_time/recurring
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")  # draft/active/paused/done/error

    action_type: Mapped[str] = mapped_column(String(50), nullable=False, default="report")
    action_params_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    notify_channels_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    connection_refs_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    secrets_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)

    @property
    def secret_keys(self) -> list[str]:
        from app.core.crypto import decrypt_json

        return sorted(decrypt_json(self.secrets_encrypted or "").keys())

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    owner = relationship("User", back_populates="tasks")
    schedule = relationship("TaskSchedule", back_populates="task", uselist=False, cascade="all, delete-orphan")
    runs = relationship("TaskRun", back_populates="task", cascade="all, delete-orphan")


class TaskSchedule(Base):
    __tablename__ = "task_schedules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)

    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Europe/Warsaw")
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="once")  # once/minutely/hourly/daily/weekly/monthly/yearly
    interval_n: Mapped[int] = mapped_column(nullable=False, default=1)
    days_of_week: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    days_of_month: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    months: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    run_at_time: Mapped[str | None] = mapped_column(String(8), nullable=True)  # HH:MM
    run_at_datetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    task = relationship("Task", back_populates="schedule")


class TaskRun(Base):
    __tablename__ = "task_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", index=True)  # queued/running/success/failed/retry
    trigger: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")  # manual/schedule
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(nullable=False, default=2)

    locked_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    input_snapshot_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    notify_status_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_full: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_text: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    task = relationship("Task", back_populates="runs")
