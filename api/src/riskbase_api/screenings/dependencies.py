from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from ..core.config import Settings, get_settings
from ..core.security import CurrentUser, Supabase
from ..extraction.pipeline import ScreeningPipeline
from .exceptions import AINotConfiguredError, RunNotFoundError
from .repository import RunRepository
from .schemas import Run

AppSettings = Annotated[Settings, Depends(get_settings)]


def get_repository(request: Request) -> RunRepository:
    return RunRepository(request.app.state.pool)


Repository = Annotated[RunRepository, Depends(get_repository)]


def get_pipeline(request: Request, repository: Repository, settings: AppSettings) -> ScreeningPipeline:
    if request.app.state.openai is None:
        raise AINotConfiguredError()
    return ScreeningPipeline(repository, request.app.state.openai, request.app.state.supabase, settings)


Pipeline = Annotated[ScreeningPipeline, Depends(get_pipeline)]


async def require_screening_access(screening_id: int, user: CurrentUser, supabase: Supabase) -> int:
    """The screening id, once the caller's own rights (RLS) show they can read it."""
    if not await supabase.can_read_screening(user, screening_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this screening")
    return screening_id


AccessibleScreening = Annotated[int, Depends(require_screening_access)]


async def get_accessible_run(run_id: int, repository: Repository, user: CurrentUser, supabase: Supabase) -> Run:
    run = await repository.get_run(run_id)
    if run is None:
        raise RunNotFoundError()
    await require_screening_access(run.screening_id, user, supabase)
    return run


AccessibleRun = Annotated[Run, Depends(get_accessible_run)]
