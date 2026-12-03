"""Postgres connection pool for the backend.

The backend connects directly (not through RLS), so every endpoint checks the caller's
access with their own token first (see core/security.py).
"""

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def create_pool(database_url: str) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        open=False,
    )
