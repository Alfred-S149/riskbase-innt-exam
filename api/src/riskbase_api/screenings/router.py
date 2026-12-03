from fastapi import APIRouter, BackgroundTasks, status

from ..core.security import CurrentUser
from . import service
from .dependencies import AccessibleRun, AccessibleScreening, AppSettings, Pipeline, Repository
from .schemas import Run

router = APIRouter(tags=["screening runs"])


@router.post("/screenings/{screening_id}/runs", status_code=status.HTTP_202_ACCEPTED)
async def start_run(
    screening_id: AccessibleScreening,
    user: CurrentUser,
    repository: Repository,
    settings: AppSettings,
    pipeline: Pipeline,
    background: BackgroundTasks,
) -> Run:
    """Starts an AI screening in the background. Follow it with GET /runs/{id}."""
    run = await service.start_run(repository, settings, screening_id, user.id)
    background.add_task(pipeline.run, run.id, screening_id)
    return run


@router.get("/runs/{run_id}")
async def get_run(run: AccessibleRun) -> Run:
    return run
