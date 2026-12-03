"""Step 3: score the criteria that have verified evidence. Text only, no PDFs."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field, create_model

from ..clients.openai import TokenUsage
from . import prompts
from .compiler import STRICT
from .models import Assessment, Category, Citation, Criterion, CriterionResult
from .ports import AIClient


class ScoredCriterion(BaseModel):
    model_config = STRICT
    finding: str
    score: Literal[-2, -1, 0, 1, 2]


async def assess_category(
    ai: AIClient,
    category: Category,
    found: dict[str, tuple[Criterion, CriterionResult]],
    document_names: dict[int, str],
    language: str,
) -> tuple[dict[str, Assessment], TokenUsage]:
    """A score and final finding per criterion key, based only on the verified evidence given."""
    if not found:
        return {}, TokenUsage()
    content = [{"type": "input_text", "text": assessment_prompt(category, found, document_names)}]
    parsed = await ai.parse(
        prompts.render(prompts.ASSESS, language), content, _assessment_model(category.id, list(found))
    )
    scored = parsed.output.model_dump(by_alias=True)
    return {key: Assessment(finding=s["finding"], score=s["score"]) for key, s in scored.items()}, parsed.usage


def _assessment_model(category_id: int, keys: list[str]) -> type[BaseModel]:
    fields = {f"f_{i}": (ScoredCriterion, Field(alias=key)) for i, key in enumerate(keys)}
    return create_model(f"Category{category_id}Assessment", __config__=STRICT, **fields)


def assessment_prompt(
    category: Category, found: dict[str, tuple[Criterion, CriterionResult]], document_names: dict[int, str]
) -> str:
    blocks = [_describe(key, criterion, result, document_names) for key, (criterion, result) in found.items()]
    return f"## Category: {category.name}\n{category.description}\n\n" + "\n\n".join(blocks)


def _describe(key: str, criterion: Criterion, result: CriterionResult, document_names: dict[int, str]) -> str:
    lines = [f"### {key}: {criterion.name}"]
    if criterion.dealbreaker:
        lines.append("Dealbreaker criterion.")
    if criterion.extraction:
        lines.append(f"Instructions: {criterion.extraction}")
    lines.append(f"Extracted summary: {result.finding or '-'}")
    if result.facts:
        lines.append(f"Key facts: {json.dumps(result.facts, ensure_ascii=False)}")
    lines.append("Evidence:")
    lines += [_cite(c, document_names) for c in result.citations]
    return "\n".join(lines)


def _cite(citation: Citation, document_names: dict[int, str]) -> str:
    source = f"{document_names.get(citation.document_id, citation.document_id)}, p. {citation.page or '?'}"
    if not citation.verified:
        source += " (unverified: scanned page)"
    return f'- {source}: "{citation.quote}"'
