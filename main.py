import uvicorn
from pydantic import ValidationError

from app.api.application import configure_cors, create_gateway_app
from app.api.routers import providers
from app.config import ListenerSettings

app = create_gateway_app()
app.include_router(providers.router)
configure_cors(app)

if __name__ == "__main__":
    try:
        listener = ListenerSettings()
    except ValidationError as exc:
        raise SystemExit(str(exc)) from None
    uvicorn.run(app, host=listener.host, port=listener.port)
