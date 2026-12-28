"""Bearer authentication shared by the gateway routes."""

from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import gateway_auth_token

_bearer = HTTPBearer(auto_error=False)


async def require_gateway_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Require the configured secret before handling a protected request."""
    expected = gateway_auth_token()
    if (
        not expected.strip()
        or credentials is None
        or not compare_digest(credentials.credentials.encode(), expected.encode())
    ):
        raise HTTPException(
            status_code=401,
            detail="A valid gateway bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
