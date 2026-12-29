"""Translate gateway failures to the HTTP and streaming error contract."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.errors import (
    InvalidChatRequest,
    LLMGatewayError,
    ProviderSettingsError,
    SpendLimitExceeded,
    UsageStoreError,
)


def _error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {"error": {"code": code, "message": message}}


def validation_error_detail(exc: RequestValidationError) -> tuple[str, str]:
    """Describe the first validation error without returning the submitted content."""
    error = exc.errors()[0]
    field = ".".join(map(str, error["loc"]))
    return field, error["msg"]


async def _invalid_body(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return invalid requests in the native gateway error format."""
    field, message = validation_error_detail(exc)
    return JSONResponse(
        _error_body("invalid_request", f"{field}: {message}"), status_code=400
    )


_ERROR_RESPONSES = {
    InvalidChatRequest: (400, "invalid_request"),
    SpendLimitExceeded: (429, "spend_limit_exceeded"),
    UsageStoreError: (503, "usage_unavailable"),
    ProviderSettingsError: (503, "provider_settings_unavailable"),
}


def gateway_error(exc: LLMGatewayError) -> tuple[int, dict]:
    """Use the same transport codes before headers and inside SSE error events."""
    status, code = next(
        (
            response
            for kind, response in _ERROR_RESPONSES.items()
            if isinstance(exc, kind)
        ),
        (502, "upstream_error"),
    )
    return status, _error_body(code, str(exc))


async def _gateway_failure(_request: Request, exc: LLMGatewayError) -> JSONResponse:
    """Translate gateway failures at the HTTP boundary for every endpoint."""
    status, body = gateway_error(exc)
    return JSONResponse(body, status_code=status)


EXCEPTION_HANDLERS = {
    RequestValidationError: _invalid_body,
    LLMGatewayError: _gateway_failure,
}
