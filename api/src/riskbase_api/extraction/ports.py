"""What the pipeline needs from the outside world. Real implementations live in clients/ and
screenings/repository.py; tests pass in fakes."""

from __future__ import annotations

from typing import Any, Protocol

from pydantic import BaseModel

from ..clients.openai import Parsed, TokenUsage
from .models import CriterionOutcome, Screening


class AIClient(Protocol):
    @property
    def model(self) -> str: ...

    async def file_exists(self, file_id: str) -> bool: ...

    async def upload_pdf(self, file_name: str, data: bytes) -> str: ...

    async def parse[T: BaseModel](
        self, instructions: str, content: list[dict[str, Any]], schema: type[T]
    ) -> Parsed[T]: ...


class DocumentSource(Protocol):
    async def download(self, storage_path: str) -> bytes: ...


class RunStore(Protocol):
    async def load_screening(self, screening_id: int) -> Screening: ...

    async def cached_file(self, document_id: int, sha256: str) -> str | None: ...

    async def save_cached_file(self, document_id: int, file_id: str, sha256: str) -> None: ...

    async def mark_running(self, run_id: int, template_hash: str, total: int) -> None: ...

    async def update_progress(self, run_id: int, done: int, total: int) -> None: ...

    async def save_results(
        self,
        run_id: int,
        screening_id: int,
        outcomes: list[CriterionOutcome],
        document_names: dict[int, str],
        locked_criterion_ids: set[int],
    ) -> None: ...

    async def mark_succeeded(self, run_id: int, stats: dict[str, int], usage: TokenUsage) -> None: ...

    async def mark_failed(self, run_id: int, message: str, usage: TokenUsage) -> None: ...
