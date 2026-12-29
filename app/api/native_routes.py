"""Error handling shared by the provider-native HTTP routes."""

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.api.errors import gateway_error, validation_error_detail
from app.errors import LLMGatewayError


class NativeRoute(APIRoute):
    """Make validation, authentication, and gateway failures readable by an SDK."""

    error_payload: Callable[[int, str], dict]

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        """Format errors before HTTP headers are sent."""
        handle = super().get_route_handler()

        async def handle_with_native_errors(request: Request) -> Response:
            """Translate known failures while preserving their status and headers."""
            try:
                return await handle(request)
            except RequestValidationError as exc:
                field, message = validation_error_detail(exc)
                return JSONResponse(
                    self.error_payload(400, f"{field}: {message}"), status_code=400
                )
            except HTTPException as exc:
                return JSONResponse(
                    self.error_payload(exc.status_code, str(exc.detail)),
                    status_code=exc.status_code,
                    headers=exc.headers,
                )
            except LLMGatewayError as exc:
                status, body = gateway_error(exc)
                return JSONResponse(
                    self.error_payload(status, body["error"]["message"]),
                    status_code=status,
                )

        return handle_with_native_errors
