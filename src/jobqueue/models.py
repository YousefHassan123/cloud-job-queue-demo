from __future__ import annotations

from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class FailureMode(StrEnum):
    NONE = "none"
    TRANSIENT = "transient"
    PERMANENT = "permanent"


class ReportRequest(BaseModel):
    report_type: str = Field(pattern=r"^[a-z][a-z0-9_]{2,40}$")
    start_date: date
    end_date: date
    failure_mode: FailureMode = FailureMode.NONE

    @model_validator(mode="after")
    def dates_are_ordered(self) -> "ReportRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("report range cannot exceed 366 days")
        return self


class JobRecord(BaseModel):
    id: str
    idempotency_key: str
    request_fingerprint: str
    status: JobStatus = JobStatus.QUEUED
    payload: ReportRequest
    attempts: int = 0
    max_attempts: int = 3
    progress: int = Field(default=0, ge=0, le=100)
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class JobList(BaseModel):
    items: list[JobRecord]
    total: int


class QueueMetrics(BaseModel):
    total: int
    queued: int
    running: int
    completed: int
    failed: int
    dead_letter: int
