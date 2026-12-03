"""Compiles a screening template into Pydantic models for OpenAI Structured Outputs.

One model per category. Within each criterion the field order is deliberate: first the
verbatim evidence, then whether the criterion is answered, then a summary. Scores are not
part of extraction; they are given later from verified evidence only (see assess.py).

Key facts come from the template's JSON Schema (written by apps/web/src/features/templates/
key-facts.ts): string / number / integer / boolean, enum, format "date", nested objects and
arrays, plus the annotations x-unit and x-enum-descriptions. Every fact is nullable, so
"not stated in the documents" is always a possible answer and nothing has to be invented.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from .models import FINDING, Category, Criterion, CriterionStatus, Document

STRICT = ConfigDict(extra="forbid", populate_by_name=True)

QUOTE_DESCRIPTION = (
    "Exact, verbatim passage copied from that page, in the document's language. One to three sentences. "
    "Never paraphrase, translate, shorten with '...' or combine passages."
)
STATUS_DESCRIPTION = (
    "found = the documents answer the criterion, backed by evidence; not_stated = the documents don't address it; "
    "unclear = they address it ambiguously or contradict each other."
)


@dataclass(frozen=True)
class CompiledCategory:
    category: Category
    model: type[BaseModel]
    criteria_by_key: dict[str, Criterion]


def compile_category(category: Category, documents: list[Document]) -> CompiledCategory:
    """The structured-output model for extracting one category from the given documents."""
    if not documents:
        raise ValueError("At least one document is needed to compile an extraction model")
    document_ids = Literal[tuple(d.id for d in documents)]  # type: ignore[valid-type]

    fields = {
        f"f_{c.id}": (_criterion_model(category, c, document_ids), Field(alias=c.key, description=c.name))
        for c in category.criteria
    }
    return CompiledCategory(
        category=category,
        model=create_model(_model_name("Category", category.id, "Extraction"), __config__=STRICT, **fields),
        criteria_by_key={c.key: c for c in category.criteria},
    )


def _criterion_model(category: Category, criterion: Criterion, document_ids: Any) -> type[BaseModel]:
    prefix = _model_name("C", category.id, "F", criterion.id)
    citation = _citation_model(prefix, criterion, document_ids)
    fields: dict[str, Any] = {
        "evidence": (
            list[citation],  # type: ignore[valid-type]
            Field(
                description="Every passage the answer relies on. Empty when the documents don't address the criterion."
            ),
        ),
        "status": (Literal[tuple(CriterionStatus)], Field(description=STATUS_DESCRIPTION)),  # type: ignore[valid-type]
        "finding": (
            str | None,
            Field(description="Short summary of what the evidence states. null unless status is found."),
        ),
    }
    if criterion.facts_schema and criterion.fact_keys:
        fields["key_facts"] = (
            facts_model(criterion.facts_schema, f"{prefix}Facts"),
            Field(description="Values stated in the documents. null for anything not explicitly stated."),
        )
    fields["gap_reason"] = (
        str | None,
        Field(description="When status is not_stated or unclear: what is missing or ambiguous. Otherwise null."),
    )
    return create_model(f"{prefix}Extraction", __config__=STRICT, **fields)


def _citation_model(prefix: str, criterion: Criterion, document_ids: Any) -> type[BaseModel]:
    supports = Literal[(FINDING, *criterion.fact_keys)]  # type: ignore[valid-type]
    return create_model(
        f"{prefix}Citation",
        __config__=STRICT,
        document_id=(document_ids, Field(description="Id of the document the quote is from.")),
        page=(int, Field(description="1-based page index in that PDF, not a page number printed on the page.")),
        quote=(str, Field(description=QUOTE_DESCRIPTION)),
        supports=(supports, Field(description="What the quote is evidence for: the finding or a key fact.")),
    )


# ─── Key facts ───────────────────────────────────────────────────────────────


def facts_model(schema: dict[str, Any], name: str) -> type[BaseModel]:
    """An object of key facts. Every property is nullable ("not stated")."""
    properties: dict[str, dict[str, Any]] = schema.get("properties") or {}
    order = [k for k in schema.get("x-property-order", []) if k in properties]
    keys = order + [k for k in properties if k not in order]
    fields = {
        # Attribute names are prefixed so a fact key can never clash with BaseModel internals.
        f"p_{key}": (
            fact_type(properties[key], _model_name(name, key)) | None,
            Field(alias=key, description=_describe(properties[key]) or None),
        )
        for key in keys
    }
    return create_model(name, __config__=STRICT, **fields)


def fact_type(schema: dict[str, Any], name: str) -> Any:
    """The Python type for one key fact (or list element)."""
    if enum := schema.get("enum"):
        return Literal[tuple(enum)]  # type: ignore[valid-type]
    match schema.get("type"):
        case "number":
            return float
        case "integer":
            return int
        case "boolean":
            return bool
        case "array":
            return list[fact_type(schema.get("items") or {}, f"{name}Item")]  # type: ignore[misc]
        case "object":
            return facts_model(schema, name)
        case _:
            return str


def _describe(schema: dict[str, Any]) -> str:
    """The description plus what JSON Schema can't express to the model (unit, date format, option meanings)."""
    parts = [schema.get("description", "")]
    if unit := schema.get("x-unit"):
        parts.append(
            f"Unit: {unit}. Give the number in this unit, converting only when the document uses another unit."
        )
    if schema.get("format") == "date":
        parts.append("Date as YYYY-MM-DD.")
    if options := schema.get("x-enum-descriptions"):
        parts.append("Options: " + "; ".join(f"{value} = {meaning}" for value, meaning in options.items()))
    return " ".join(p for p in parts if p)


# ─── Keys and fingerprints ───────────────────────────────────────────────────


def criterion_key(semantic_id: str | None, name: str, taken: set[str]) -> str:
    """A readable, unique JSON key for a criterion, e.g. "Støj fra vej" → "stoej_fra_vej"."""
    text = (semantic_id or name or "criterion").lower()
    for danish, ascii_ in (("æ", "ae"), ("ø", "oe"), ("å", "aa")):
        text = text.replace(danish, ascii_)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    key = re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:50] or "criterion"
    if key[0].isdigit():
        key = f"c_{key}"

    unique, n = key, 2
    while unique in taken:
        unique, n = f"{key}_{n}", n + 1
    taken.add(unique)
    return unique


def template_hash(categories: list[Category], prompt_version: str) -> str:
    """Fingerprint of the template definition and prompts, stored on each run."""
    payload = {
        "prompt": prompt_version,
        "categories": [
            {
                "id": c.id,
                "criteria": [
                    [f.id, f.name, f.extraction, f.gap, f.dealbreaker, f.weight, f.facts_schema] for f in c.criteria
                ],
            }
            for c in categories
        ],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _model_name(*parts: object) -> str:
    return "_".join(re.sub(r"[^A-Za-z0-9]", "", str(p)) or "x" for p in parts)
