import json

import pytest
from openai.lib._pydantic import to_strict_json_schema
from pydantic import ValidationError

from riskbase_api.extraction.compiler import compile_category, criterion_key, template_hash
from riskbase_api.extraction.models import Category, Criterion, Document

FACTS = {
    "type": "object",
    "properties": {
        "price": {"type": "number", "x-unit": "kr.", "description": "Asking price"},
        "handover": {"type": "string", "format": "date"},
        "zone": {"type": "string", "enum": ["byzone", "landzone"], "x-enum-descriptions": {"landzone": "Rural zone"}},
        "plots": {"type": "array", "items": {"type": "object", "properties": {"area": {"type": "integer"}}}},
        "copy": {"type": "boolean"},  # would clash with BaseModel internals without the p_ prefix
    },
    "x-property-order": ["price", "handover", "zone", "plots", "copy"],
}
CATEGORY = Category(
    id=7,
    name="Økonomi",
    criteria=[
        Criterion(id=1, name="Grundkøbesum", key="grundkoebesum", facts_schema=FACTS),
        Criterion(id=2, name="Zonestatus", key="zonestatus"),
    ],
)
DOCUMENTS = [Document(11, "a.pdf"), Document(12, "b.pdf")]
NO_FACTS = {"price": None, "handover": None, "zone": None, "plots": None, "copy": None}


def answer(**price_overrides):
    price = {
        "evidence": [{"document_id": 11, "page": 3, "quote": "Prisen er 12.500.000 kr.", "supports": "price"}],
        "status": "found",
        "finding": "Price stated.",
        "key_facts": NO_FACTS | {"price": 12500000},
        "gap_reason": None,
    }
    zone = {"evidence": [], "status": "not_stated", "finding": None, "gap_reason": "Not mentioned"}
    return {"grundkoebesum": price | price_overrides, "zonestatus": zone}


def test_schema_is_accepted_as_strict_by_openai():
    schema = json.dumps(to_strict_json_schema(compile_category(CATEGORY, DOCUMENTS).model))
    assert '"grundkoebesum"' in schema and '"zonestatus"' in schema
    assert '"additionalProperties": false' in schema


def test_evidence_comes_before_the_conclusion():
    criterion_model = compile_category(CATEGORY, DOCUMENTS).model.model_fields["f_1"].annotation
    assert list(criterion_model.model_fields)[:3] == ["evidence", "status", "finding"]


def test_parses_template_keys_and_null_facts():
    parsed = compile_category(CATEGORY, DOCUMENTS).model.model_validate(answer())
    facts = parsed.model_dump(by_alias=True)["grundkoebesum"]["key_facts"]
    assert facts["price"] == 12500000 and facts["copy"] is None


def test_rejects_unknown_documents():
    unknown = [{"document_id": 99, "page": 1, "quote": "x", "supports": "finding"}]
    with pytest.raises(ValidationError):
        compile_category(CATEGORY, DOCUMENTS).model.model_validate(answer(evidence=unknown))


def test_rejects_values_outside_a_choice():
    with pytest.raises(ValidationError):
        compile_category(CATEGORY, DOCUMENTS).model.model_validate(answer(key_facts=NO_FACTS | {"zone": "bymidte"}))


def test_criterion_keys_are_unique_ascii_identifiers():
    taken: set[str] = set()
    assert criterion_key(None, "Støj fra vej", taken) == "stoej_fra_vej"
    assert criterion_key(None, "Støj fra vej", taken) == "stoej_fra_vej_2"
    assert criterion_key("2024 plan", "x", taken) == "c_2024_plan"


def test_template_hash_changes_with_instructions():
    changed = Category(id=7, name="Økonomi", criteria=[Criterion(id=1, name="Grundkøbesum", key="k", extraction="new")])
    assert template_hash([CATEGORY], "v1") != template_hash([changed], "v1")
