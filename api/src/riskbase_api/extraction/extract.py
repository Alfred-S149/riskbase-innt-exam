"""Step 1: extract evidence, status and key facts for one category from the PDFs."""

from __future__ import annotations

from typing import Any

from ..clients.openai import TokenUsage
from . import prompts
from .compiler import CompiledCategory
from .models import Category, Criterion, Document, RawCriterion
from .ports import AIClient


async def extract_category(
    ai: AIClient,
    compiled: CompiledCategory,
    documents: list[Document],
    file_ids: dict[int, str],
    project_name: str,
    language: str,
) -> tuple[dict[str, RawCriterion], TokenUsage]:
    """The model's raw answer per criterion key."""
    content: list[dict[str, Any]] = [{"type": "input_file", "file_id": file_ids[d.id]} for d in documents]
    content.append({"type": "input_text", "text": extraction_prompt(project_name, compiled.category, documents)})
    parsed = await ai.parse(prompts.render(prompts.EXTRACT, language), content, compiled.model)
    return parsed.output.model_dump(by_alias=True, mode="json"), parsed.usage


def extraction_prompt(project_name: str, category: Category, documents: list[Document]) -> str:
    return "\n\n".join(
        [
            f"Project: {project_name}",
            "## Documents (attached in this order)\n" + "\n".join(_describe_document(d) for d in documents),
            f"## Category: {category.name}\n{category.description}".strip(),
            "## Criteria\n" + "\n\n".join(_describe_criterion(c) for c in category.criteria),
            "Answer every criterion. Cite only the documents listed above.",
        ]
    )


def _describe_document(document: Document) -> str:
    line = f"- document_id {document.id}: {document.file_name}"
    if document.page_count:
        line += f" ({document.page_count} pages)"
    if document.description:
        line += f". Team note: {document.description}"
    return line


def _describe_criterion(criterion: Criterion) -> str:
    lines = [f"### {criterion.key}: {criterion.name}"]
    if criterion.dealbreaker:
        lines.append("Dealbreaker criterion.")
    if criterion.extraction:
        lines.append(f"What to find: {criterion.extraction}")
    if criterion.gap:
        lines.append(f"When information is missing: {criterion.gap}")
    if criterion.fact_keys:
        lines.append(f"Key facts to fill: {', '.join(criterion.fact_keys)}")
    return "\n".join(lines)
