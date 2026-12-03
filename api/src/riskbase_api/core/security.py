"""The caller's identity, from their Supabase access token."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..clients.supabase import SupabaseClient, User

_bearer = HTTPBearer(auto_error=False)


def get_supabase(request: Request) -> SupabaseClient:
    return request.app.state.supabase


Supabase = Annotated[SupabaseClient, Depends(get_supabase)]


async def get_current_user(
    supabase: Supabase,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    user = await supabase.get_user(credentials.credentials)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired session")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
