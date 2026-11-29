from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import audit
from app.db import SessionDep
from app.models import User
from app.security import read_token

bearer = HTTPBearer(auto_error=False)

# FHIR ids go into a URL on another server, so only plain id characters are let through.
FhirId = Annotated[str, Path(pattern=r"^[A-Za-z0-9.\-]{1,64}$")]


async def current_user(
    session: SessionDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    user_id = read_token(creds.credentials) if creds else None
    user = await session.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(401, "Sign in first", headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require(*roles: str) -> Callable[..., Awaitable[User]]:
    """Dependency that lets only the given roles through, and logs the ones it turns away."""

    async def check(request: Request, session: SessionDep, user: CurrentUser) -> User:
        if user.role not in roles:
            await audit.record(
                session, request, user, request.method, request.url.path, outcome="denied"
            )
            raise HTTPException(403, "Your role cannot do this")
        return user

    return check
