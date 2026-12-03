"""Business rules for starting runs."""

from ..core.config import Settings
from ..extraction import prompts
from .exceptions import AINotConfiguredError
from .repository import RunRepository
from .schemas import Run


async def start_run(repository: RunRepository, settings: Settings, screening_id: int, user_id: str) -> Run:
    """Creates a queued run. The caller schedules the pipeline for it."""
    if not settings.ai_configured:
        raise AINotConfiguredError()
    return await repository.create_run(
        screening_id=screening_id,
        triggered_by=user_id,
        model=settings.openai_model,
        prompt_version=prompts.VERSION,
    )
