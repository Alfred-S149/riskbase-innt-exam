"""FastAPI app: wiring only. Domain code lives in screenings/ and extraction/."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .clients.openai import OpenAIClient
from .clients.supabase import SupabaseClient
from .core.config import get_settings
from .core.db import create_pool
from .core.errors import UserFacingError
from .screenings.exceptions import AINotConfiguredError, RunAlreadyActiveError, RunNotFoundError, ScreeningNotFoundError
from .screenings.repository import RunRepository
from .screenings.router import router as screenings_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

ERROR_STATUS: dict[type[UserFacingError], int] = {
    RunAlreadyActiveError: status.HTTP_409_CONFLICT,
    ScreeningNotFoundError: status.HTTP_404_NOT_FOUND,
    RunNotFoundError: status.HTTP_404_NOT_FOUND,
    AINotConfiguredError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    async with create_pool(settings.database_url) as pool, httpx.AsyncClient(timeout=15) as http:
        app.state.pool = pool
        app.state.supabase = SupabaseClient.from_settings(http, settings)
        # Without an OpenAI key the API still starts; starting a run then answers 503.
        app.state.openai = OpenAIClient.from_settings(settings) if settings.ai_configured else None
        # Runs execute in this process, so any still active after a restart were interrupted.
        await RunRepository(pool).fail_interrupted_runs()
        try:
            yield
        finally:
            if app.state.openai:
                await app.state.openai.close()


def create_app() -> FastAPI:
    app = FastAPI(title="Riskbase API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(UserFacingError)
    async def user_facing_error(_: Request, error: UserFacingError) -> JSONResponse:
        return JSONResponse(
            {"detail": str(error)}, status_code=ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST)
        )

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(screenings_router, prefix="/v1")
    return app


app = create_app()
