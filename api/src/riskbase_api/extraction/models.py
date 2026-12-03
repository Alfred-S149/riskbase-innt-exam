"""Domain types for extraction: the template, the documents and the results."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any, TypedDict

# ─── Template ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Criterion:
    id: int
    name: str
    # Readable, unique JSON key used in the model's output, e.g. "stoej_fra_vej".
    key: str
    extraction: str = ""
    gap: str = ""
    dealbreaker: bool = False
    weight: float = 0.5
    facts_schema: dict[str, Any] | None = None

    @property
    def fact_keys(self) -> list[str]:
        return list((self.facts_schema or {}).get("properties", {}).keys())


@dataclass(frozen=True)
class Category:
    id: int
    name: str
    description: str = ""
    criteria: list[Criterion] = field(default_factory=list)

    def without(self, criterion_ids: set[int]) -> Category:
        return replace(self, criteria=[c for c in self.criteria if c.id not in criterion_ids])


# ─── Documents ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Document:
    id: int
    file_name: str
    description: str = ""
    page_count: int | None = None


@dataclass(frozen=True)
class StoredDocument:
    document: Document
    storage_path: str


@dataclass(frozen=True)
class Screening:
    """Everything a run needs to know about the screening it runs for."""

    id: int
    project_name: str
    language: str
    categories: list[Category]
    documents: list[StoredDocument]  # PDFs only
    skipped_documents: list[str]  # other file types, by name
    locked_criterion_ids: set[int]  # reviewed (except follow-up) or explicitly locked

    def categories_to_extract(self) -> list[Category]:
        """Categories with their unlocked criteria; categories with none left are dropped."""
        remaining = (c.without(self.locked_criterion_ids) for c in self.categories)
        return [c for c in remaining if c.criteria]


# ─── Model output (raw, before verification) ────────────────────────────────


class CriterionStatus(StrEnum):
    FOUND = "found"
    NOT_STATED = "not_stated"
    UNCLEAR = "unclear"


class RawCitation(TypedDict):
    document_id: int
    page: int
    quote: str
    supports: str  # "finding" or a key fact


class RawCriterion(TypedDict, total=False):
    evidence: list[RawCitation]
    status: str
    finding: str | None
    key_facts: dict[str, Any] | None
    gap_reason: str | None


# ─── Verified results ────────────────────────────────────────────────────────

FINDING = "finding"


@dataclass(frozen=True)
class Citation:
    document_id: int
    page: int | None
    quote: str
    supports: str
    # True = found on that page; None = couldn't be checked (scanned page).
    verified: bool | None
    match_score: float

    @property
    def fact_key(self) -> str | None:
        return None if self.supports == FINDING else self.supports


@dataclass
class VerificationStats:
    quotes: int = 0
    verified: int = 0
    unverifiable: int = 0
    dropped: int = 0
    pages_corrected: int = 0
    facts_cleared: int = 0

    def __add__(self, other: VerificationStats) -> VerificationStats:
        return VerificationStats(**{k: getattr(self, k) + getattr(other, k) for k in vars(self)})


@dataclass
class CriterionResult:
    status: CriterionStatus
    finding: str | None
    gap_reason: str | None
    facts: dict[str, Any]
    citations: list[Citation] = field(default_factory=list)
    stats: VerificationStats = field(default_factory=VerificationStats)

    @property
    def found(self) -> bool:
        return self.status is CriterionStatus.FOUND

    @property
    def verified_citations(self) -> list[Citation]:
        return [c for c in self.citations if c.verified]

    @property
    def primary_citation(self) -> Citation | None:
        """The citation to show first: a verified one if there is any."""
        return next(iter(self.verified_citations), self.citations[0] if self.citations else None)

    @property
    def confidence(self) -> float | None:
        """Our own confidence from verification, not the model's self-assessment."""
        if not self.found or not self.citations:
            return None
        verified = len(self.verified_citations)
        share = verified / len(self.citations)
        return round(min(0.95, 0.5 + 0.35 * share + 0.05 * min(verified, 2)), 2)


@dataclass(frozen=True)
class Assessment:
    finding: str
    score: int  # -2…+2


@dataclass(frozen=True)
class CriterionOutcome:
    """What gets saved for one criterion: the verified result plus its score, if it was found."""

    criterion: Criterion
    result: CriterionResult
    assessment: Assessment | None

    @property
    def is_gap(self) -> bool:
        return self.assessment is None

    @property
    def finding(self) -> str | None:
        return self.assessment.finding if self.assessment else None

    @property
    def score(self) -> int | None:
        return self.assessment.score if self.assessment else None
