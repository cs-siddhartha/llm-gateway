"""FastAPI setup shared by the backend and Worker entry points."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import EXCEPTION_HANDLERS
from app.api.routers import chat, usage
from app.config import dashboard_origin


def create_gateway_app() -> FastAPI:
    """Create the gateway API with its shared routes and error handlers."""
    app = FastAPI(title="AI Gateway", exception_handlers=EXCEPTION_HANDLERS)
    app.include_router(chat.router)
    app.include_router(usage.router)
    return app


def configure_cors(app: FastAPI) -> None:
    """Allow the backend to receive requests from the configured frontend origin."""
    origin = dashboard_origin()
    if not origin:
        return
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin],
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
