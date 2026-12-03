from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Run(BaseModel):
    """An AI screening run as the app sees it."""

    id: int
    screening_id: int
    status: RunStatus
    model: str
    prompt_version: str
    language: str
    progress: dict[str, Any]
    stats: dict[str, Any]
    error: str | None
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
