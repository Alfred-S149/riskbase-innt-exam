"""HTTP behaviour: authentication, access and error mapping. No database needed."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from fakes import FakeSupabase
from riskbase_api.core.config import Settings, get_settings
from riskbase_api.main import create_app
from riskbase_api.screenings.dependencies import get_pipeline, get_repository
from riskbase_api.screenings.exceptions import RunAlreadyActiveError
from riskbase_api.screenings.schemas import Run, RunStatus


def make_run(screening_id: int) -> Run:
    return Run(
        id=1, screening_id=screening_id, status=RunStatus.QUEUED, model="m", prompt_version="v", language="da",
        progress={}, stats={}, error=None, input_tokens=None, output_tokens=None,
        created_at=datetime.now(UTC), started_at=None, finished_at=None,
    )  # fmt: skip


class FakeRepository:
    def __init__(self, active: bool = False) -> None:
        self.active = active

    async def create_run(self, screening_id: int, triggered_by, model, prompt_version) -> Run:
        if self.active:
            raise RunAlreadyActiveError()
        return make_run(screening_id)


class FakePipeline:
    def __init__(self) -> None:
        self.started: list[tuple[int, int]] = []

    async def run(self, run_id: int, screening_id: int) -> None:
        self.started.append((run_id, screening_id))


def client_for(*, can_read=True, ai_configured=True, active=False) -> tuple[TestClient, FakePipeline]:
    app = create_app()
    pipeline = FakePipeline()
    settings = Settings(
        supabase_url="http://x", supabase_anon_key="a", supabase_service_key="s", database_url="postgresql://x",
        openai_api_key="sk" if ai_configured else "", openai_model="m" if ai_configured else "",
    )  # fmt: skip
    app.state.supabase = FakeSupabase(can_read)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_repository] = lambda: FakeRepository(active)
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    return TestClient(app), pipeline  # no `with`: the lifespan (database) isn't started


AUTH = {"Authorization": "Bearer valid"}


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer expired"}])
def test_requires_a_valid_session(headers):
    client, _ = client_for()
    assert client.post("/v1/screenings/5/runs", headers=headers).status_code == 401


def test_refuses_screenings_the_user_cannot_read():
    client, pipeline = client_for(can_read=False)
    assert client.post("/v1/screenings/5/runs", headers=AUTH).status_code == 403
    assert pipeline.started == []


def test_starts_a_run_in_the_background():
    client, pipeline = client_for()
    response = client.post("/v1/screenings/5/runs", headers=AUTH)
    assert response.status_code == 202 and response.json()["status"] == "queued"
    assert pipeline.started == [(1, 5)]


def test_reports_missing_ai_configuration():
    client, _ = client_for(ai_configured=False)
    assert client.post("/v1/screenings/5/runs", headers=AUTH).status_code == 503


def test_one_active_run_per_screening():
    client, _ = client_for(active=True)
    response = client.post("/v1/screenings/5/runs", headers=AUTH)
    assert response.status_code == 409 and "already in progress" in response.json()["detail"]
