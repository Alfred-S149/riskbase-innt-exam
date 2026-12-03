"""OpenAI: PDF uploads and structured responses."""

from dataclasses import dataclass
from typing import Any

from openai import AsyncOpenAI, NotFoundError
from pydantic import BaseModel

from ..core.config import Settings


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, other: "TokenUsage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens


@dataclass(frozen=True)
class Parsed[T: BaseModel]:
    output: T
    usage: TokenUsage


class OpenAIClient:
    @classmethod
    def from_settings(cls, settings: Settings) -> "OpenAIClient":
        return cls(settings.openai_api_key, settings.openai_model, settings.openai_reasoning_effort)

    def __init__(self, api_key: str, model: str, reasoning_effort: str | None) -> None:
        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model
        self._reasoning_effort = reasoning_effort

    @property
    def model(self) -> str:
        return self._model

    async def close(self) -> None:
        await self._client.close()

    async def file_exists(self, file_id: str) -> bool:
        try:
            await self._client.files.retrieve(file_id)
            return True
        except NotFoundError:
            return False

    async def upload_pdf(self, file_name: str, data: bytes) -> str:
        uploaded = await self._client.files.create(file=(file_name, data, "application/pdf"), purpose="user_data")
        return uploaded.id

    async def parse[T: BaseModel](self, instructions: str, content: list[dict[str, Any]], schema: type[T]) -> Parsed[T]:
        """One structured response. Raises when the model refuses or the output is cut off."""
        options: dict[str, Any] = {}
        if self._reasoning_effort:
            options["reasoning"] = {"effort": self._reasoning_effort}
        response = await self._client.responses.parse(
            model=self._model,
            instructions=instructions,
            input=[{"role": "user", "content": content}],
            text_format=schema,
            **options,
        )
        if response.output_parsed is None:
            raise RuntimeError("The model returned no structured output (refusal or truncated)")
        usage = response.usage
        return Parsed(
            output=response.output_parsed,
            usage=TokenUsage(usage.input_tokens if usage else 0, usage.output_tokens if usage else 0),
        )
