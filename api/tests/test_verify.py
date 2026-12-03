from riskbase_api.extraction.matching import DocumentText, normalize
from riskbase_api.extraction.models import CriterionStatus
from riskbase_api.extraction.verify import merge_results, verify_criterion

DOC = DocumentText(
    pages=[
        normalize("Forside med en kort beskrivelse af udbuddet."),
        normalize("Mindsteprisen er fastsat til kr. 12.500.000 ekskl. moms."),
    ]
)
FACTS = {"properties": {"price": {"type": "number"}, "handover": {"type": "string", "format": "date"}}}
PRICE = {
    "document_id": 1,
    "page": 2,
    "quote": "Mindsteprisen er fastsat til kr. 12.500.000 ekskl. moms.",
    "supports": "price",
}


def answer(**overrides):
    return {
        "evidence": [PRICE],
        "status": "found",
        "finding": "Price is 12.5m.",
        "key_facts": {"price": 12_500_000, "handover": "2026-09-01"},
        "gap_reason": None,
    } | overrides


def verify(raw):
    return verify_criterion(raw, FACTS, {1: DOC}, threshold=90)


def test_fact_missing_from_the_quotes_is_cleared():
    result = verify(answer())
    assert result.facts == {"price": 12_500_000}
    assert result.stats.facts_cleared == 1


def test_wrong_number_is_cleared():
    assert verify(answer(key_facts={"price": 15_000_000, "handover": None})).facts == {}


def test_found_without_a_verified_quote_becomes_unclear():
    invented = [
        {"document_id": 1, "page": 2, "quote": "Prisen er aftalt til 9 mio. kr. kontant.", "supports": "finding"}
    ]
    result = verify(answer(evidence=invented))
    assert result.status is CriterionStatus.UNCLEAR and result.finding is None and result.facts == {}
    assert result.stats.dropped == 1


def test_citation_to_an_unknown_document_is_dropped():
    other = [{"document_id": 999, "page": 1, "quote": "x", "supports": "finding"}]
    assert verify(answer(evidence=other)).status is CriterionStatus.UNCLEAR


def test_merge_keeps_the_best_status_and_all_citations():
    missing = verify({"evidence": [], "status": "not_stated", "finding": None, "gap_reason": "x"})
    merged = merge_results([missing, verify(answer())])
    assert merged.found and merged.facts == {"price": 12_500_000} and len(merged.citations) == 1
