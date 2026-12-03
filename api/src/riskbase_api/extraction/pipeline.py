"""Runs one screening end to end: documents → extract → verify → assess → save."""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections import defaultdict
from dataclasses import dataclass, field

from ..clients.openai import TokenUsage
from ..core.config import Settings
from ..core.errors import UserFacingError
from . import prompts
from .assess import assess_category
from .compiler import compile_category, template_hash
from .extract import extract_category
from .matching import DocumentText, read_pdf_text
from .models import Category, CriterionOutcome, CriterionResult, Document, Screening, VerificationStats
from .ports import AIClient, DocumentSource, RunStore
from .verify import merge_results, verify_criterion

log = logging.getLogger(__name__)

UNEXPECTED_FAILURE = "The screening failed unexpectedly. Try again; if it keeps failing, contact support."


class NoDocumentsError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("The project has no PDF documents to screen. Upload documents to the data room first.")


class EverythingLockedError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("Every criterion is locked or reviewed. Unlock or reopen some to re-run the AI.")


@dataclass
class DocumentLibrary:
    """The project's PDFs, ready for a run: text for verification, file ids for the model."""

    documents: list[Document] = field(default_factory=list)
    texts: dict[int, DocumentText] = field(default_factory=dict)
    file_ids: dict[int, str] = field(default_factory=dict)
    sizes: dict[int, int] = field(default_factory=dict)

    @property
    def names(self) -> dict[int, str]:
        return {d.id: d.file_name for d in self.documents}

    def texts_for(self, documents: list[Document]) -> dict[int, DocumentText]:
        return {d.id: self.texts[d.id] for d in documents}

    def batches(self, max_pages: int, max_mb: float) -> list[list[Document]]:
        """Groups documents so each extraction call stays within the page and size limits."""
        batches: list[list[Document]] = [[]]
        pages, mb = 0, 0.0
        for document in self.documents:
            doc_pages, doc_mb = document.page_count or 0, self.sizes[document.id] / 1_048_576
            if batches[-1] and (pages + doc_pages > max_pages or mb + doc_mb > max_mb):
                batches.append([])
                pages, mb = 0, 0.0
            batches[-1].append(document)
            pages, mb = pages + doc_pages, mb + doc_mb
        return batches


class Progress:
    def __init__(self, store: RunStore, run_id: int, total: int) -> None:
        self._store, self._run_id, self.total, self.done = store, run_id, total, 0

    async def advance(self) -> None:
        self.done += 1
        await self._store.update_progress(self._run_id, self.done, self.total)


class ScreeningPipeline:
    def __init__(self, store: RunStore, ai: AIClient, source: DocumentSource, settings: Settings) -> None:
        self._store = store
        self._ai = ai
        self._source = source
        self._settings = settings

    async def run(self, run_id: int, screening_id: int) -> None:
        """Never raises: the run row records success or failure for the app."""
        usage = TokenUsage()
        try:
            await self._run(run_id, screening_id, usage)
        except Exception as error:
            log.exception("run %s failed", run_id)
            message = str(error) if isinstance(error, UserFacingError) else UNEXPECTED_FAILURE
            await self._store.mark_failed(run_id, message, usage)

    async def _run(self, run_id: int, screening_id: int, usage: TokenUsage) -> None:
        screening = await self._store.load_screening(screening_id)
        if not screening.documents:
            raise NoDocumentsError()
        categories = screening.categories_to_extract()
        if not categories:
            raise EverythingLockedError()

        await self._store.mark_running(run_id, template_hash(screening.categories, prompts.VERSION), len(categories))
        library = await self._prepare_documents(screening)
        progress = Progress(self._store, run_id, len(categories))
        semaphore = asyncio.Semaphore(self._settings.category_concurrency)

        per_category = await asyncio.gather(
            *(self._screen_with_limit(semaphore, c, library, screening, progress, usage) for c in categories)
        )
        outcomes = [outcome for outcomes in per_category for outcome in outcomes]

        await self._store.save_results(run_id, screening.id, outcomes, library.names, screening.locked_criterion_ids)
        await self._store.mark_succeeded(run_id, run_stats(outcomes, screening), usage)
        log.info("run %s succeeded", run_id)

    # ── Documents ──

    async def _prepare_documents(self, screening: Screening) -> DocumentLibrary:
        library = DocumentLibrary()
        for stored in screening.documents:
            data = await self._source.download(stored.storage_path)
            text = await asyncio.to_thread(read_pdf_text, data)
            document = Document(
                stored.document.id, stored.document.file_name, stored.document.description, text.page_count
            )
            library.documents.append(document)
            library.texts[document.id] = text
            library.sizes[document.id] = len(data)
            library.file_ids[document.id] = await self._upload(document, data)
        return library

    async def _upload(self, document: Document, data: bytes) -> str:
        """Reuses the earlier upload of the same file when it still exists at the provider."""
        sha256 = hashlib.sha256(data).hexdigest()
        cached = await self._store.cached_file(document.id, sha256)
        if cached and await self._ai.file_exists(cached):
            return cached
        file_id = await self._ai.upload_pdf(document.file_name, data)
        await self._store.save_cached_file(document.id, file_id, sha256)
        return file_id

    # ── Categories ──

    async def _screen_with_limit(
        self,
        semaphore: asyncio.Semaphore,
        category: Category,
        library: DocumentLibrary,
        screening: Screening,
        progress: Progress,
        usage: TokenUsage,
    ) -> list[CriterionOutcome]:
        async with semaphore:
            outcomes = await self._screen_category(category, library, screening, usage)
        await progress.advance()
        return outcomes

    async def _screen_category(
        self, category: Category, library: DocumentLibrary, screening: Screening, usage: TokenUsage
    ) -> list[CriterionOutcome]:
        parts: dict[str, list[CriterionResult]] = defaultdict(list)
        for batch in library.batches(self._settings.max_pages_per_call, self._settings.max_mb_per_call):
            compiled = compile_category(category, batch)
            raw, used = await extract_category(
                self._ai, compiled, batch, library.file_ids, screening.project_name, screening.language
            )
            usage.add(used)
            texts = library.texts_for(batch)
            for key, criterion in compiled.criteria_by_key.items():
                parts[key].append(
                    verify_criterion(
                        raw.get(key) or {}, criterion.facts_schema, texts, self._settings.quote_match_threshold
                    )
                )

        criteria = {c.key: c for c in category.criteria}
        results = {key: merge_results(p) for key, p in parts.items()}
        found = {key: (criteria[key], result) for key, result in results.items() if result.found}
        assessments, used = await assess_category(self._ai, category, found, library.names, screening.language)
        usage.add(used)

        return [
            CriterionOutcome(criteria[key], result, assessments.get(key) if result.found else None)
            for key, result in results.items()
        ]


def run_stats(outcomes: list[CriterionOutcome], screening: Screening) -> dict[str, int]:
    verification = VerificationStats()
    for outcome in outcomes:
        verification += outcome.result.stats
    gaps = sum(o.is_gap for o in outcomes)
    return vars(verification) | {
        "criteria": len(outcomes),
        "found": len(outcomes) - gaps,
        "gaps": gaps,
        "locked": len(screening.locked_criterion_ids),
        "skipped_documents": len(screening.skipped_documents),
    }
