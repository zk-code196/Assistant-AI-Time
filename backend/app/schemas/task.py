from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


ScheduleKind = Literal["once", "minutely", "hourly", "daily", "weekly", "monthly", "yearly"]
TaskType = Literal["one_time", "recurring"]
TaskStatus = Literal["draft", "active", "paused", "done", "error"]


class ScheduleIn(BaseModel):
    timezone: str = "Europe/Warsaw"
    kind: ScheduleKind = "once"
    interval_n: int = Field(default=1, ge=1, le=365)
    days_of_week: list[int] = Field(default_factory=list)   # 0=Mon .. 6=Sun
    days_of_month: list[int] = Field(default_factory=list)  # 1..31
    months: list[int] = Field(default_factory=list)         # 1..12
    run_at_time: str | None = None      # HH:MM
    run_at_datetime: datetime | None = None
    enabled: bool = True


class ScheduleOut(ScheduleIn):
    id: UUID
    task_id: UUID
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None

    class Config:
        from_attributes = True


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    task_type: TaskType = "one_time"
    status: TaskStatus = "draft"
    action_type: str = "report"
    action_params: dict[str, Any] = Field(default_factory=dict)
    notify_channels: dict[str, Any] = Field(default_factory=dict)
    connection_refs: dict[str, Any] = Field(default_factory=dict)
    # Encrypted at rest; values are never returned by the API.
    secrets: dict[str, str] | None = None
    schedule: ScheduleIn | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    task_type: TaskType | None = None
    status: TaskStatus | None = None
    action_type: str | None = None
    action_params: dict[str, Any] | None = None
    notify_channels: dict[str, Any] | None = None
    connection_refs: dict[str, Any] | None = None
    secrets: dict[str, str] | None = None
    schedule: ScheduleIn | None = None


class TaskOut(BaseModel):
    id: UUID
    user_id: UUID
    title: str
    description: str
    task_type: str
    status: str
    action_type: str
    action_params_json: dict[str, Any]
    notify_channels_json: dict[str, Any]
    connection_refs_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    secret_keys: list[str] = Field(default_factory=list)
    schedule: ScheduleOut | None = None

    class Config:
        from_attributes = True


class TaskRunOut(BaseModel):
    id: UUID
    task_id: UUID
    user_id: UUID
    status: str
    trigger: str
    attempts: int
    max_attempts: int
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result_summary: str | None = None
    result_full: str | None = None
    error_text: str | None = None
    notify_status_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    class Config:
        from_attributes = True
