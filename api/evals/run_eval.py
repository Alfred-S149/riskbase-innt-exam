"""Measures AI accuracy against the team's reviews.

- score agreement with reviewers (exact and within ±1) and mean absolute difference
- criteria the AI left open that reviewers did score
- citation verification across the current runs (share of quotes found in the PDFs)

    uv run python -m evals.run_eval                  # report on current results
    uv run python -m evals.run_eval --run 12 15      # re-run screenings 12 and 15 first (uses OpenAI)
    uv run python -m evals.run_eval --json evals/reports/baseline.json

Compare prompt versions or models by recording a report, changing one thing, and running again.
"""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

from riskbase_api.clients.openai import OpenAIClient
from riskbase_api.clients.supabase import SupabaseClient
from riskbase_api.core.config import get_settings
from riskbase_api.core.db import create_pool
from riskbase_api.extraction import prompts
from riskbase_api.extraction.pipeline import ScreeningPipeline
from riskbase_api.screenings.repository import RunRepository

REVIEWS_VS_AI = """
    select r.status, r.score as review_score, f.ai_score, coalesce(f.is_gap, true) as ai_gap
    from public.field_reviews r
    left join public.screening_field_results f
      on f.screening_id = r.screening_id and f.schema_field_id = r.schema_field_id
    where r.status <> 'follow_up' and (%(ids)s::bigint[] is null or r.screening_id = any(%(ids)s))
"""
CURRENT_RUN_STATS = """
    select r.screening_id, r.model, r.prompt_version, r.stats
    from public.screening_current_runs c
    join public.screening_runs r on r.id = c.run_id
    where %(ids)s::bigint[] is null or r.screening_id = any(%(ids)s)
"""


async def rerun(repository: RunRepository, screening_ids: list[int]) -> None:
    settings = get_settings()
    ai = OpenAIClient.from_settings(settings)
    async with httpx.AsyncClient(timeout=15) as http:
        source = SupabaseClient.from_settings(http, settings)
        pipeline = ScreeningPipeline(repository, ai, source, settings)
        for screening_id in screening_ids:
            run = await repository.create_run(screening_id, None, settings.openai_model, prompts.VERSION)
            print(f"Running screening {screening_id} (run {run.id})…")
            await pipeline.run(run.id, screening_id)
    await ai.close()


async def report(repository: RunRepository, screening_ids: list[int] | None) -> dict[str, Any]:
    params = {"ids": screening_ids}
    async with repository._pool.connection() as conn:  # noqa: SLF001 (read-only reporting queries)
        reviews = await (await conn.execute(REVIEWS_VS_AI, params)).fetchall()
        runs = await (await conn.execute(CURRENT_RUN_STATS, params)).fetchall()

    differences = [abs(r["ai_score"] - r["review_score"]) for r in reviews if not r["ai_gap"]]
    citations: Counter[str] = Counter()
    for run in runs:
        citations.update({k: v for k, v in (run["stats"] or {}).items() if isinstance(v, int)})

    def share(count: int, total: int) -> float | None:
        return round(count / total, 3) if total else None

    return {
        "reviews_compared": len(reviews),
        "ai_scored": len(differences),
        "score_exact_agreement": share(sum(d == 0 for d in differences), len(differences)),
        "score_within_one": share(sum(d <= 1 for d in differences), len(differences)),
        "score_mean_abs_diff": share(sum(differences), len(differences)),
        "ai_gap_but_reviewer_scored": sum(r["ai_gap"] for r in reviews),
        "citation_verified_share": share(citations["verified"], citations["quotes"]),
        "citations": {k: citations[k] for k in ("quotes", "verified", "unverifiable", "dropped", "facts_cleared")},
        "runs": [{"screening_id": r["screening_id"], "model": r["model"], "prompt": r["prompt_version"]} for r in runs],
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", nargs="*", type=int, help="re-run these screening ids first (calls OpenAI)")
    parser.add_argument("--json", type=Path, help="also write the report to this file")
    args = parser.parse_args()

    async with create_pool(get_settings().database_url) as pool:
        repository = RunRepository(pool)
        if args.run:
            await rerun(repository, args.run)
        result = await report(repository, args.run or None)

    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
