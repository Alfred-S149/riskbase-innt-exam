from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration from the environment (or api/.env)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str
    supabase_anon_key: str
    supabase_service_key: str
    database_url: str
    storage_bucket: str = "project_documents"
    cors_origins: str = "http://localhost:3000"

    openai_api_key: str = ""
    openai_model: str = ""
    openai_reasoning_effort: str | None = "medium"

    # Categories extracted in parallel per run.
    category_concurrency: int = 3
    # Limits per extraction call; larger data rooms are split into batches of documents.
    max_pages_per_call: int = 90
    max_mb_per_call: float = 30.0
    # Quote verification: fuzzy match score (0-100) needed to count a quote as found.
    quote_match_threshold: float = 90.0

    @property
    def ai_configured(self) -> bool:
        return bool(self.openai_api_key and self.openai_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
