import os

from workers import asgi

from api import app

os.environ.setdefault("GATEWAY_USAGE_DB", "/tmp/gateway-usage.sqlite3")
Default = asgi.entrypoint(app)
