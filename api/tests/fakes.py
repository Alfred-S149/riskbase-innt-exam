"""Stand-ins for the external services, passed into the code under test."""

from collections.abc import Callable
from typing import Any

import pymupdf
from pydantic import BaseModel

from riskbase_api.clients.openai import Parsed, TokenUsage
from riskbase_api.clients.supabase import User

PRICE_QUOTE = "Mindsteprisen er fastsat til kr. 12.500.000 ekskl. moms."


def sample_pdf() -> bytes:
    """Two pages: a short cover, and a page with a zoning and a price sentence."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Udbudsmateriale. Forside.")
    page = doc.new_page()
    page.insert_text((72, 72), "Ejendommen er beliggende i landzone ifolge kommuneplanen.")
    page.insert_text((72, 100), PRICE_QUOTE)
    return doc.tobytes()


def criterion_keys(schema: type[BaseModel]) -> list[str]:
    return [field.alias or name for name, field in schema.model_fields.items()]


class FakeAI:
    """Answers extraction calls with `extract(key) -> dict` and scores every found criterion 1."""

    model = "fake-model"

    def __init__(self, extract: Callable[[str], dict[str, Any]]) -> None:
        self._extract = extract
        self.extracted_keys: list[str] = []
        self.uploads = 0

    async def file_exists(self, file_id: str) -> bool:
        return True

    async def upload_pdf(self, file_name: str, data: bytes) -> str:
        self.uploads += 1
        return f"file-{self.uploads}"

    async def parse(self, instructions: str, content: list[dict[str, Any]], schema: type[BaseModel]) -> Parsed:
        keys = criterion_keys(schema)
        if schema.__name__.endswith("Assessment"):
            answer = {key: {"finding": "Mindsteprisen er 12,5 mio. kr.", "score": 1} for key in keys}
        else:
            self.extracted_keys += keys
            answer = {key: _with_empty_facts(schema, key, self._extract(key)) for key in keys}
        return Parsed(output=schema.model_validate(answer), usage=TokenUsage(100, 10))


def _with_empty_facts(category_schema: type[BaseModel], key: str, answer: dict[str, Any]) -> dict[str, Any]:
    """Criteria with key facts must always return the facts object; like the model, leave them all null."""
    field = next(f for name, f in category_schema.model_fields.items() if (f.alias or name) == key)
    facts_field = field.annotation.model_fields.get("key_facts")  # type: ignore[union-attr]
    if facts_field is None or "key_facts" in answer:
        return answer
    return answer | {"key_facts": dict.fromkeys(criterion_keys(facts_field.annotation))}


class FakeSource:
    async def download(self, storage_path: str) -> bytes:
        return sample_pdf()


class FakeSupabase:
    def __init__(self, can_read: bool = True) -> None:
        self.can_read = can_read

    async def get_user(self, token: str) -> User | None:
        return User(id="00000000-0000-0000-0000-000000000001", token=token) if token == "valid" else None

    async def can_read_screening(self, user: User, screening_id: int) -> bool:
        return self.can_read


def not_stated(_: str) -> dict[str, Any]:
    return {"evidence": [], "status": "not_stated", "finding": None, "gap_reason": "Ikke nævnt."}
