"""All database access for screening runs. SQL lives here and nowhere else."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from ..clients.openai import TokenUsage
from ..extraction.compiler import criterion_key
from ..extraction.models import Category, Citation, Criterion, CriterionOutcome, Document, Screening, StoredDocument
from .exceptions import RunAlreadyActiveError, ScreeningNotFoundError
from .schemas import Run

RUN_COLUMNS = """
    id, screening_id, status, model, prompt_version, language, progress, stats, error,
    input_tokens, output_tokens, created_at, started_at, finished_at
"""

# ─── Runs ────────────────────────────────────────────────────────────────────

CREATE_RUN = f"""
    insert into public.screening_runs (screening_id, model, prompt_version, language, triggered_by)
    select s.id, %(model)s, %(prompt_version)s, t.output_language, %(triggered_by)s
    from public.screenings s
    join public.schema_templates t on t.id = s.schema_template_id
    where s.id = %(screening_id)s
    returning {RUN_COLUMNS}
"""
GET_RUN = f"select {RUN_COLUMNS} from public.screening_runs where id = %(run_id)s"
FAIL_INTERRUPTED_RUNS = """
    update public.screening_runs
    set status = 'failed', finished_at = now(), error = 'Interrupted: the service restarted during the run'
    where status in ('queued', 'running')
"""
MARK_RUNNING = """
    update public.screening_runs
    set status = 'running', started_at = now(), template_hash = %(template_hash)s, progress = %(progress)s
    where id = %(run_id)s
"""
UPDATE_PROGRESS = "update public.screening_runs set progress = %(progress)s where id = %(run_id)s"
MARK_SUCCEEDED = """
    update public.screening_runs
    set status = 'succeeded', finished_at = now(), stats = %(stats)s, progress = %(progress)s,
        input_tokens = %(input_tokens)s, output_tokens = %(output_tokens)s
    where id = %(run_id)s
"""
MARK_FAILED = """
    update public.screening_runs
    set status = 'failed', finished_at = now(), error = %(error)s,
        input_tokens = %(input_tokens)s, output_tokens = %(output_tokens)s
    where id = %(run_id)s
"""

# ─── Screening input ─────────────────────────────────────────────────────────

GET_SCREENING = """
    select s.id, p.name as project_name, t.id as template_id, t.output_language as language
    from public.screenings s
    join public.projects p on p.id = s.project_id
    join public.schema_templates t on t.id = s.schema_template_id
    where s.id = %(screening_id)s
"""
GET_CRITERIA = """
    select c.id as category_id, c.name as category_name, coalesce(c.description, '') as category_description,
           f.id, f.name, f.semantic_id, f.extraction_description, f.gap_description, f.is_dealbreaker,
           f.weight, f.output_schema
    from public.schema_categories c
    join public.schema_field f on f.category_id = c.id
    where c.template_id = %(template_id)s
    order by c.display_order nulls last, c.id, f.display_order nulls last, f.id
"""
GET_DOCUMENTS = """
    select d.id, d.file_name, coalesce(d.description, '') as description, d.page_count, d.storage_path, d.mime_type
    from public.documents d
    join public.screenings s on s.project_id = d.project_id
    where s.id = %(screening_id)s
    order by d.created_at, d.id
"""
# Reviewed (except follow-up) or explicitly locked: AI re-runs skip these.
GET_LOCKED_CRITERIA = """
    select schema_field_id from public.field_locks where screening_id = %(screening_id)s
    union
    select schema_field_id from public.field_reviews where screening_id = %(screening_id)s and status <> 'follow_up'
"""

# ─── File cache ──────────────────────────────────────────────────────────────

GET_CACHED_FILE = """
    select file_id from public.document_ai_files
    where document_id = %(document_id)s and provider = 'openai' and sha256 = %(sha256)s
"""
SAVE_CACHED_FILE = """
    insert into public.document_ai_files (document_id, provider, file_id, sha256)
    values (%(document_id)s, 'openai', %(file_id)s, %(sha256)s)
    on conflict (document_id, provider)
    do update set file_id = excluded.file_id, sha256 = excluded.sha256, uploaded_at = now()
"""

# ─── Results ─────────────────────────────────────────────────────────────────

CURRENT_RUN = "(select run_id from public.screening_current_runs where screening_id = %(screening_id)s)"
COPY_LOCKED_OBSERVATIONS = f"""
    insert into public.observations
      (screening_id, schema_field_id, run_id, name, observation_type, observation_description, is_gap,
       gap_description, score_impact, confidence, document_id, source_reference, carried_over)
    select screening_id, schema_field_id, %(run_id)s, name, observation_type, observation_description, is_gap,
           gap_description, score_impact, confidence, document_id, source_reference, true
    from public.observations
    where screening_id = %(screening_id)s and schema_field_id = any(%(criterion_ids)s)
      and run_id is not distinct from {CURRENT_RUN}
"""
COPY_LOCKED_EVIDENCE = f"""
    insert into public.evidence
      (screening_id, schema_field_id, observation_id, run_id, document_id, page, quote, reference,
       property_key, verified, match_score, added_by)
    select e.screening_id, e.schema_field_id,
           (select min(o.id) from public.observations o
            where o.run_id = %(run_id)s and o.schema_field_id = e.schema_field_id),
           %(run_id)s, e.document_id, e.page, e.quote, e.reference, e.property_key, e.verified, e.match_score, null
    from public.evidence e
    where e.screening_id = %(screening_id)s and e.schema_field_id = any(%(criterion_ids)s) and e.added_by is null
      and e.run_id is not distinct from {CURRENT_RUN}
"""
# AI facts have one current value per property; locked criteria keep theirs, reviewer values are never touched.
CLEAR_AI_FACTS = """
    delete from public.fact_values
    where screening_id = %(screening_id)s and source = 'ai' and not (schema_field_id = any(%(criterion_ids)s))
"""
INSERT_OBSERVATION = """
    insert into public.observations
      (screening_id, schema_field_id, run_id, name, observation_type, observation_description,
       is_gap, gap_description, score_impact, confidence, document_id, source_reference)
    values
      (%(screening_id)s, %(criterion_id)s, %(run_id)s, %(name)s, 'ai_extraction', %(finding)s,
       %(is_gap)s, %(gap_reason)s, %(score)s, %(confidence)s, %(document_id)s, %(source_reference)s)
    returning id
"""
INSERT_EVIDENCE = """
    insert into public.evidence
      (screening_id, schema_field_id, observation_id, run_id, document_id, page, quote,
       property_key, verified, match_score, added_by)
    values
      (%(screening_id)s, %(criterion_id)s, %(observation_id)s, %(run_id)s, %(document_id)s, %(page)s, %(quote)s,
       %(property_key)s, %(verified)s, %(match_score)s, null)
"""
INSERT_AI_FACT = """
    insert into public.fact_values (screening_id, schema_field_id, property_key, source, value, set_by)
    values (%(screening_id)s, %(criterion_id)s, %(key)s, 'ai', %(value)s, null)
"""
MARK_SCREENING_IN_REVIEW = """
    update public.screenings set status = 'review', started_at = coalesce(started_at, now())
    where id = %(screening_id)s and status in ('draft', 'in_progress')
"""

DEFAULT_GAP_REASON = "Not stated in the documents."


class RunRepository:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    # ── Runs ──

    async def create_run(self, screening_id: int, triggered_by: str | None, model: str, prompt_version: str) -> Run:
        params = {
            "screening_id": screening_id,
            "triggered_by": triggered_by,
            "model": model,
            "prompt_version": prompt_version,
        }
        try:
            row = await self._fetch_one(CREATE_RUN, params)
        except psycopg.errors.UniqueViolation as error:
            raise RunAlreadyActiveError() from error
        if row is None:
            raise ScreeningNotFoundError()
        return Run.model_validate(row)

    async def get_run(self, run_id: int) -> Run | None:
        row = await self._fetch_one(GET_RUN, {"run_id": run_id})
        return Run.model_validate(row) if row else None

    async def fail_interrupted_runs(self) -> None:
        await self._execute(FAIL_INTERRUPTED_RUNS)

    async def mark_running(self, run_id: int, template_hash: str, total: int) -> None:
        progress = {"step": "extract", "done": 0, "total": total}
        await self._execute(
            MARK_RUNNING, {"run_id": run_id, "template_hash": template_hash, "progress": Jsonb(progress)}
        )

    async def update_progress(self, run_id: int, done: int, total: int) -> None:
        progress = {"step": "extract", "done": done, "total": total}
        await self._execute(UPDATE_PROGRESS, {"run_id": run_id, "progress": Jsonb(progress)})

    async def mark_succeeded(self, run_id: int, stats: dict[str, int], usage: TokenUsage) -> None:
        params = {"run_id": run_id, "stats": Jsonb(stats), "progress": Jsonb({"step": "done"}), **_usage(usage)}
        await self._execute(MARK_SUCCEEDED, params)

    async def mark_failed(self, run_id: int, message: str, usage: TokenUsage) -> None:
        await self._execute(MARK_FAILED, {"run_id": run_id, "error": message[:2000], **_usage(usage)})

    # ── Screening input ──

    async def load_screening(self, screening_id: int) -> Screening:
        params = {"screening_id": screening_id}
        async with self._pool.connection() as conn:
            screening = await (await conn.execute(GET_SCREENING, params)).fetchone()
            if screening is None:
                raise ScreeningNotFoundError()
            criteria = await (await conn.execute(GET_CRITERIA, {"template_id": screening["template_id"]})).fetchall()
            documents = await (await conn.execute(GET_DOCUMENTS, params)).fetchall()
            locked = await (await conn.execute(GET_LOCKED_CRITERIA, params)).fetchall()

        pdfs = [d for d in documents if _is_pdf(d)]
        return Screening(
            id=screening["id"],
            project_name=screening["project_name"] or "",
            language=screening["language"] or "da",
            categories=_categories(criteria),
            documents=[
                StoredDocument(Document(d["id"], d["file_name"], d["description"], d["page_count"]), d["storage_path"])
                for d in pdfs
            ],
            skipped_documents=[d["file_name"] for d in documents if not _is_pdf(d)],
            locked_criterion_ids={row["schema_field_id"] for row in locked},
        )

    # ── File cache ──

    async def cached_file(self, document_id: int, sha256: str) -> str | None:
        row = await self._fetch_one(GET_CACHED_FILE, {"document_id": document_id, "sha256": sha256})
        return row["file_id"] if row else None

    async def save_cached_file(self, document_id: int, file_id: str, sha256: str) -> None:
        await self._execute(SAVE_CACHED_FILE, {"document_id": document_id, "file_id": file_id, "sha256": sha256})

    # ── Results ──

    async def save_results(
        self,
        run_id: int,
        screening_id: int,
        outcomes: list[CriterionOutcome],
        document_names: dict[int, str],
        locked_criterion_ids: set[int],
    ) -> None:
        """Saves a run's output in one transaction. Locked criteria keep their current AI output."""
        scope = {"run_id": run_id, "screening_id": screening_id, "criterion_ids": sorted(locked_criterion_ids)}
        async with self._pool.connection() as conn, conn.transaction():
            await conn.execute(COPY_LOCKED_OBSERVATIONS, scope)
            await conn.execute(COPY_LOCKED_EVIDENCE, scope)
            await conn.execute(CLEAR_AI_FACTS, scope)

            evidence, facts = [], []
            for outcome in outcomes:
                row = {"run_id": run_id, "screening_id": screening_id, "criterion_id": outcome.criterion.id}
                observation = await (
                    await conn.execute(INSERT_OBSERVATION, row | _observation(outcome, document_names))
                ).fetchone()
                assert observation is not None
                evidence += [
                    row | {"observation_id": observation["id"]} | _evidence(c) for c in outcome.result.citations
                ]
                facts += [row | {"key": key, "value": Jsonb(value)} for key, value in outcome.result.facts.items()]

            async with conn.cursor() as cursor:
                await cursor.executemany(INSERT_EVIDENCE, evidence)
                await cursor.executemany(INSERT_AI_FACT, facts)
            await conn.execute(MARK_SCREENING_IN_REVIEW, scope)

    # ── Helpers ──

    async def _fetch_one(self, query: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        async with self._pool.connection() as conn:
            return await (await conn.execute(query, params)).fetchone()

    async def _execute(self, query: str, params: dict[str, Any] | None = None) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(query, params)


def _categories(rows: list[dict[str, Any]]) -> list[Category]:
    categories: dict[int, Category] = {}
    taken_keys: set[str] = set()
    for row in rows:
        category = categories.setdefault(
            row["category_id"],
            Category(id=row["category_id"], name=row["category_name"], description=row["category_description"]),
        )
        category.criteria.append(
            Criterion(
                id=row["id"],
                name=row["name"],
                key=criterion_key(row["semantic_id"], row["name"], taken_keys),
                extraction=row["extraction_description"] or "",
                gap=row["gap_description"] or "",
                dealbreaker=bool(row["is_dealbreaker"]),
                weight=float(row["weight"]) if row["weight"] is not None else 0.5,
                facts_schema=row["output_schema"] if isinstance(row["output_schema"], dict) else None,
            )
        )
    return [c for c in categories.values() if c.criteria]


def _is_pdf(row: dict[str, Any]) -> bool:
    return (row["mime_type"] or "").endswith("pdf") or row["file_name"].lower().endswith(".pdf")


def _observation(outcome: CriterionOutcome, document_names: dict[int, str]) -> dict[str, Any]:
    result, source = outcome.result, outcome.result.primary_citation
    return {
        "name": outcome.criterion.name,
        "finding": outcome.finding,
        "is_gap": outcome.is_gap,
        "gap_reason": (result.gap_reason or DEFAULT_GAP_REASON) if outcome.is_gap else None,
        "score": outcome.score,
        "confidence": None if outcome.is_gap else result.confidence,
        "document_id": source.document_id if source else None,
        "source_reference": f"{document_names.get(source.document_id, '')} p. {source.page}"
        if source and source.page
        else None,
    }


def _evidence(citation: Citation) -> dict[str, Any]:
    return {
        "document_id": citation.document_id,
        "page": citation.page,
        "quote": citation.quote,
        "property_key": citation.fact_key,
        "verified": citation.verified,
        "match_score": round(citation.match_score, 1),
    }


def _usage(usage: TokenUsage) -> dict[str, int]:
    return {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}
