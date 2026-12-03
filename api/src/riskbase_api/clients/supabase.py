"""Supabase over HTTP: the caller's identity and rights, and document downloads."""

from dataclasses import dataclass

import httpx

from ..core.config import Settings


@dataclass(frozen=True)
class User:
    id: str
    token: str


class SupabaseClient:
    @classmethod
    def from_settings(cls, http: httpx.AsyncClient, settings: Settings) -> "SupabaseClient":
        return cls(
            http,
            url=settings.supabase_url,
            anon_key=settings.supabase_anon_key,
            service_key=settings.supabase_service_key,
            bucket=settings.storage_bucket,
        )

    def __init__(self, http: httpx.AsyncClient, url: str, anon_key: str, service_key: str, bucket: str) -> None:
        self._http = http
        self._url = url.rstrip("/")
        self._anon_key = anon_key
        self._service_key = service_key
        self._bucket = bucket

    async def get_user(self, token: str) -> User | None:
        """Validates an access token with Supabase Auth (authoritative, so revoked sessions fail)."""
        response = await self._http.get(f"{self._url}/auth/v1/user", headers=self._as_user(token))
        if response.status_code != 200:
            return None
        return User(id=response.json()["id"], token=token)

    async def can_read_screening(self, user: User, screening_id: int) -> bool:
        """Reads the screening with the user's own rights, so row-level security decides."""
        response = await self._http.get(
            f"{self._url}/rest/v1/screenings",
            params={"id": f"eq.{screening_id}", "select": "id"},
            headers=self._as_user(user.token),
        )
        return response.status_code == 200 and bool(response.json())

    async def download(self, storage_path: str) -> bytes:
        """A project document from private storage."""
        path = storage_path.removeprefix(f"{self._bucket}/")
        response = await self._http.get(
            f"{self._url}/storage/v1/object/{self._bucket}/{path}",
            headers={"apikey": self._service_key, "Authorization": f"Bearer {self._service_key}"},
            timeout=120,
        )
        response.raise_for_status()
        return response.content

    def _as_user(self, token: str) -> dict[str, str]:
        return {"apikey": self._anon_key, "Authorization": f"Bearer {token}"}
