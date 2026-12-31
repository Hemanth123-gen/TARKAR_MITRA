"""Shared dependencies: database session, current user (staff or citizen), role checks."""
from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.connection import get_sessionmaker
from app.security import tokens

_bearer = HTTPBearer(auto_error=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def _decode(creds: HTTPAuthorizationCredentials | None, typ: str) -> dict:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Sign in required", headers={"WWW-Authenticate": "Bearer"})
    try:
        return tokens.decode(creds.credentials, typ)
    except tokens.TokenError as exc:
        raise HTTPException(status_code=401, detail="Session expired or invalid",
                            headers={"WWW-Authenticate": "Bearer"}) from exc


async def current_staff(creds: Credentials) -> dict:
    return _decode(creds, "access")


async def current_citizen(creds: Credentials) -> dict:
    return _decode(creds, "citizen")


def require_roles(*roles: str) -> Callable:
    async def check(user: Annotated[dict, Depends(current_staff)]) -> dict:
        if user.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Your role cannot do this")
        return user
    return check


StaffUserClaims = Annotated[dict, Depends(current_staff)]
CitizenClaims = Annotated[dict, Depends(current_citizen)]
