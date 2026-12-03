"""Checks the model's output against the PDF text before anything is saved.

- Every quote must occur on a page of the cited document. A quote found on another page
  gets its page corrected; a quote found nowhere is dropped.
- Quotes that could only be on scanned pages can't be checked: they're kept, unverified,
  so a reviewer checks them.
- Numbers and dates in key facts must appear in a verified quote; any other fact needs at
  least one verified quote. Otherwise the fact is cleared.
- "found" without a single verified quote becomes "unclear", so it shows as a gap.
"""

from __future__ import annotations

from typing import Any

from .matching import DocumentText, contains_date, contains_number, find_quote, normalize
from .models import (
    Citation,
    CriterionResult,
    CriterionStatus,
    RawCitation,
    RawCriterion,
    VerificationStats,
)

UNVERIFIABLE_SOURCES = (
    "The AI's sources could not be checked against the document text (possibly a scanned page). Verify manually."
)
INVENTED_SOURCES = "The AI reported a finding but none of its quotes were found in the documents."


def verify_criterion(
    raw: RawCriterion,
    facts_schema: dict[str, Any] | None,
    documents: dict[int, DocumentText],
    threshold: float,
) -> CriterionResult:
    stats = VerificationStats()
    citations = [
        c for raw_citation in raw.get("evidence") or [] if (c := _check(raw_citation, documents, threshold, stats))
    ]
    verified = [c for c in citations if c.verified]
    facts = _supported_facts(raw.get("key_facts") or {}, facts_schema, verified, stats)

    status = CriterionStatus(raw.get("status") or CriterionStatus.NOT_STATED)
    gap_reason = raw.get("gap_reason")
    if status is CriterionStatus.FOUND and not verified:
        status = CriterionStatus.UNCLEAR
        gap_reason = UNVERIFIABLE_SOURCES if citations else INVENTED_SOURCES

    return CriterionResult(
        status=status,
        finding=raw.get("finding") if status is CriterionStatus.FOUND else None,
        gap_reason=gap_reason,
        facts=facts,
        citations=citations,
        stats=stats,
    )


def _check(
    raw: RawCitation, documents: dict[int, DocumentText], threshold: float, stats: VerificationStats
) -> Citation | None:
    stats.quotes += 1
    doc = documents.get(raw["document_id"])
    match = find_quote(raw["quote"], raw["page"], doc, threshold) if doc else None
    if match is None or match.verified is False:
        stats.dropped += 1
        return None

    if match.verified:
        stats.verified += 1
        stats.pages_corrected += match.page != raw["page"]
    else:
        stats.unverifiable += 1
    return Citation(
        document_id=raw["document_id"],
        page=match.page,
        quote=raw["quote"],
        supports=raw["supports"],
        verified=match.verified,
        match_score=match.score,
    )


def _supported_facts(
    facts: dict[str, Any], schema: dict[str, Any] | None, verified: list[Citation], stats: VerificationStats
) -> dict[str, Any]:
    properties = (schema or {}).get("properties") or {}
    evidence_text = normalize(" ".join(c.quote for c in verified))
    kept: dict[str, Any] = {}
    for key, value in facts.items():
        if value is None:
            continue
        if verified and is_supported(value, properties.get(key, {}), evidence_text):
            kept[key] = value
        else:
            stats.facts_cleared += 1
    return kept


def is_supported(value: Any, schema: dict[str, Any], evidence_text: str) -> bool:
    """True when every number and date inside the value appears in the evidence text."""
    kind = schema.get("type")
    if value is None or isinstance(value, bool):
        return True
    if kind in ("number", "integer") and isinstance(value, int | float):
        return contains_number(evidence_text, float(value))
    if kind == "string" and schema.get("format") == "date" and isinstance(value, str):
        return contains_date(evidence_text, value)
    if kind == "array" and isinstance(value, list):
        return all(is_supported(item, schema.get("items") or {}, evidence_text) for item in value)
    if kind == "object" and isinstance(value, dict):
        properties = schema.get("properties") or {}
        return all(is_supported(v, properties.get(k, {}), evidence_text) for k, v in value.items())
    return True


_STATUS_RANK = {CriterionStatus.FOUND: 2, CriterionStatus.UNCLEAR: 1, CriterionStatus.NOT_STATED: 0}


def merge_results(parts: list[CriterionResult]) -> CriterionResult:
    """Combines one criterion's results from several batches of documents."""
    if len(parts) == 1:
        return parts[0]
    ranked = sorted(parts, key=lambda p: _STATUS_RANK[p.status], reverse=True)
    best = ranked[0]

    facts: dict[str, Any] = {}
    for part in ranked:
        for key, value in part.facts.items():
            facts.setdefault(key, value)

    stats = VerificationStats()
    for part in parts:
        stats += part.stats

    return CriterionResult(
        status=best.status,
        finding=" ".join(p.finding for p in parts if p.finding) or None,
        gap_reason=None if best.found else best.gap_reason,
        facts=facts,
        citations=[c for p in parts for c in p.citations],
        stats=stats,
    )
