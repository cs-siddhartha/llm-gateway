from functools import partial

from pyodide.ffi import JsException, jsnull, run_sync
from workers import asgi

from api import worker_app
from core.budget import worker_daily_budget
from core.errors import UsageStoreError
from core.ledger import d1_query
from core.providers.settings import KEY_NAMES, worker_provider_keys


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
        await worker_app(scope, receive, send)
        return
    env = scope["env"]
    keys_token = worker_provider_keys.set(
        {provider: getattr(env, name, None) for provider, name in KEY_NAMES.items()}
    )
    token = d1_query.set(partial(_query_d1, env))
    budget_token = worker_daily_budget.set(getattr(env, "GATEWAY_DAILY_BUDGET_USD", ""))
    try:
        await worker_app(scope, receive, send)
    finally:
        worker_daily_budget.reset(budget_token)
        d1_query.reset(token)
        worker_provider_keys.reset(keys_token)


Default = asgi.entrypoint(_with_worker_bindings)
