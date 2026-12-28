from functools import partial

from pyodide.ffi import JsException, jsnull, run_sync
from workers import asgi

from app.api.application import create_gateway_app
from app.config import RuntimeSettings, worker_settings
from app.errors import UsageStoreError
from app.repositories.ledger import d1_query

app = create_gateway_app()


def _query_d1(env, statement, *params):
    """Use D1 from the synchronous ledger and preserve SQLite integers across JS."""
    try:
        query = env.USAGE_DB.prepare(statement).bind(
            *(jsnull if value is None else str(value) for value in params)
        )
        return run_sync(query.raw())
    except (AttributeError, JsException, RuntimeError) as exc:
        raise UsageStoreError("Usage storage is unavailable.") from exc


async def _with_worker_bindings(scope, receive, send):
    """Keep the Worker bindings scoped to the request and its response stream."""
    if scope["type"] != "http":
        await app(scope, receive, send)
        return
    env = scope["env"]
    settings_token = worker_settings.set(
        RuntimeSettings.model_validate(env, from_attributes=True)
    )
    token = d1_query.set(partial(_query_d1, env))
    try:
        await app(scope, receive, send)
    finally:
        d1_query.reset(token)
        worker_settings.reset(settings_token)


Default = asgi.entrypoint(_with_worker_bindings)
