"""Gateway token authentication for bearer and SDK API-key headers."""

from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.config import gateway_auth_token

_bearer = HTTPBearer(auto_error=False)
_anthropic_key = APIKeyHeader(name="x-api-key", auto_error=False)
_gemini_key = APIKeyHeader(name="x-goog-api-key", auto_error=False)


def _valid_gateway_token(token: str | None) -> bool:
    """Compare credentials against the configured gateway secret without timing leaks."""
    expected = gateway_auth_token()
    return bool(
        expected.strip()
        and token is not None
        and compare_digest(token.encode(), expected.encode())
    )


async def require_gateway_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Require the configured secret before handling a protected request."""
    if not _valid_gateway_token(credentials.credentials if credentials else None):
        raise HTTPException(
            status_code=401,
            detail="A valid gateway bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_anthropic_key(
    key: Annotated[str | None, Depends(_anthropic_key)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Accept the API key in either header used by Anthropic clients."""
    bearer_token = credentials.credentials if credentials else None
    if not _valid_gateway_token(key if key is not None else bearer_token):
        raise HTTPException(
            status_code=401, detail="A valid gateway API key is required."
        )


async def require_gemini_key(key: Annotated[str | None, Depends(_gemini_key)]) -> None:
    """Authenticate Gemini SDK calls with their usual API-key header."""
    if not _valid_gateway_token(key):
        raise HTTPException(
            status_code=401, detail="A valid gateway API key is required."
        )
