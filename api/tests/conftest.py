import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest

from riskbase_api.core.config import get_settings
from riskbase_api.core.db import create_pool
from riskbase_api.screenings.repository import RunRepository


@pytest.fixture
async def repository() -> AsyncIterator[RunRepository]:
    """A repository on the local Supabase database; the test is skipped when it isn't running."""
    pool = create_pool(get_settings().database_url)
    try:
        await pool.open(wait=True, timeout=3)
    except Exception:
        pytest.skip("local Supabase database is not running")
    async with pool:
        yield RunRepository(pool)


@dataclass
class ScreeningFixture:
    id: int
    first_criterion_id: int
    repository: RunRepository

    async def new_run(self) -> int:
        run = await self.repository.create_run(self.id, None, "fake-model", "test")
        return run.id


@pytest.fixture
async def screening(repository: RunRepository) -> AsyncIterator[ScreeningFixture]:
    """A throwaway project with one PDF and a screening on an existing template. Deleted afterwards."""
    pool = repository._pool  # noqa: SLF001 (test setup needs raw SQL)
    project_id = str(uuid.uuid4())
    async with pool.connection() as conn:
        template = await (
            await conn.execute(
                """
                select t.id, t.org_id, f.id as criterion_id
                from public.schema_templates t
                join public.schema_categories c on c.template_id = t.id
                join public.schema_field f on f.category_id = c.id
                where t.org_id is not null
                order by t.id, c.display_order nulls last, f.display_order nulls last
                limit 1
                """
            )
        ).fetchone()
        await conn.execute(
            "insert into public.projects (id, org_id, name, status) values (%s, %s, 'Pytest project', 'active')",
            (project_id, template["org_id"]),
        )
        screening_id = (
            await (
                await conn.execute(
                    """
                    insert into public.screenings (project_id, schema_template_id, status)
                    values (%s, %s, 'draft') returning id
                    """,
                    (project_id, template["id"]),
                )
            ).fetchone()
        )["id"]
        await conn.execute(
            """
            insert into public.documents (project_id, org_id, file_name, storage_path, mime_type)
            values (%s, %s, 'udbud.pdf', 'pytest/udbud.pdf', 'application/pdf')
            """,
            (project_id, template["org_id"]),
        )
    try:
        yield ScreeningFixture(screening_id, template["criterion_id"], repository)
    finally:
        async with pool.connection() as conn:
            await conn.execute("delete from public.projects where id = %s", (project_id,))
