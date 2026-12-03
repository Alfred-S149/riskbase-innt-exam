"""The whole pipeline against the local database, with the AI and storage replaced by fakes."""

from typing import Any

from conftest import ScreeningFixture
from fakes import PRICE_QUOTE, FakeAI, FakeSource, not_stated
from riskbase_api.core.config import get_settings
from riskbase_api.extraction.pipeline import ScreeningPipeline

INVENTED_QUOTE = "Kommunen har givet tilsagn om byzone i 2027."


def price_found(document_id: int, page: int) -> dict[str, Any]:
    return {
        "evidence": [
            {"document_id": document_id, "page": page, "quote": PRICE_QUOTE, "supports": "finding"},
            {"document_id": document_id, "page": 2, "quote": INVENTED_QUOTE, "supports": "finding"},
        ],
        "status": "found",
        "finding": "Mindsteprisen er 12,5 mio. kr.",
        "gap_reason": None,
    }


async def document_id(screening: ScreeningFixture) -> int:
    loaded = await screening.repository.load_screening(screening.id)
    return loaded.documents[0].document.id


def answering_first_criterion(screening: ScreeningFixture, doc_id: int, first_key: list[str]):
    def extract(key: str) -> dict[str, Any]:
        if not first_key:
            first_key.append(key)
        # The price quote is cited on page 1 but is on page 2: the page must be corrected.
        return price_found(doc_id, page=1) if key == first_key[0] else not_stated(key)

    return extract


async def fetch(screening: ScreeningFixture, query: str, *params: Any) -> list[dict[str, Any]]:
    async with screening.repository._pool.connection() as conn:  # noqa: SLF001
        return await (await conn.execute(query, params)).fetchall()


async def test_saves_only_verified_output(screening: ScreeningFixture):
    first_key: list[str] = []
    ai = FakeAI(answering_first_criterion(screening, await document_id(screening), first_key))
    run_id = await screening.new_run()

    await ScreeningPipeline(screening.repository, ai, FakeSource(), get_settings()).run(run_id, screening.id)

    run = await screening.repository.get_run(run_id)
    assert run and run.status == "succeeded", run and run.error
    assert (run.stats["verified"], run.stats["dropped"], run.stats["pages_corrected"]) == (1, 1, 1)

    [result] = await fetch(
        screening,
        "select ai_score, is_gap from public.screening_field_results where screening_id = %s and schema_field_id = %s",
        screening.id,
        screening.first_criterion_id,
    )
    assert result == {"ai_score": 1, "is_gap": False}
    evidence = await fetch(screening, "select page, verified from public.evidence where run_id = %s", run_id)
    assert evidence == [{"page": 2, "verified": True}]
    [status] = await fetch(screening, "select status from public.screenings where id = %s", screening.id)
    assert status["status"] == "review"


async def test_rerun_skips_locked_criteria_and_keeps_their_result(screening: ScreeningFixture):
    first_key: list[str] = []
    ai = FakeAI(answering_first_criterion(screening, await document_id(screening), first_key))
    pipeline = ScreeningPipeline(screening.repository, ai, FakeSource(), get_settings())
    await pipeline.run(await screening.new_run(), screening.id)

    async with screening.repository._pool.connection() as conn:  # noqa: SLF001
        await conn.execute(
            "insert into public.field_locks (screening_id, schema_field_id) values (%s, %s)",
            (screening.id, screening.first_criterion_id),
        )
    ai.extracted_keys.clear()
    second_run = await screening.new_run()
    await pipeline.run(second_run, screening.id)

    assert first_key[0] not in ai.extracted_keys, "a locked criterion was sent to the model"
    assert ai.extracted_keys, "unlocked criteria should still be extracted"

    run = await screening.repository.get_run(second_run)
    assert run and run.status == "succeeded" and run.stats["locked"] == 1
    carried = await fetch(
        screening,
        "select carried_over from public.observations where run_id = %s and schema_field_id = %s",
        second_run,
        screening.first_criterion_id,
    )
    assert carried == [{"carried_over": True}]
    evidence = await fetch(
        screening,
        "select page, verified from public.evidence where run_id = %s and schema_field_id = %s",
        second_run,
        screening.first_criterion_id,
    )
    assert evidence == [{"page": 2, "verified": True}]


async def test_a_failed_run_records_a_safe_message(screening: ScreeningFixture):
    def explode(_: str) -> dict[str, Any]:
        raise RuntimeError("internal detail that must not reach users")

    run_id = await screening.new_run()
    await ScreeningPipeline(screening.repository, FakeAI(explode), FakeSource(), get_settings()).run(
        run_id, screening.id
    )

    run = await screening.repository.get_run(run_id)
    assert run and run.status == "failed"
    assert run.error and "internal detail" not in run.error
