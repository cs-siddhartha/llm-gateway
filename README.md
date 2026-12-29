# AI Gateway

<!-- Keep this README to essential setup commands and one API example. -->

Text chat through OpenAI, Anthropic, and Gemini.

See the [documentation site](docs/README.md) for setup, SDK examples, and gateway behavior.

## Backend

Copy [.env.example](.env.example) to `.env`. Set `GATEWAY_HOST`, `GATEWAY_PORT`, `GATEWAY_AUTH_TOKEN`, and one provider key.

```sh
uv sync
uv run main.py
```

## API

Set `GATEWAY_API_URL` and `GATEWAY_AUTH_TOKEN` in your shell. Use the alias for your configured provider (`fast`, `anthropic`, or `gemini`).

```sh
curl "$GATEWAY_API_URL/v1/chat/completions" \
  -H "Authorization: Bearer $GATEWAY_AUTH_TOKEN" \
  --json '{"model":"gemini","messages":[{"role":"user","content":"Hello"}]}'
```

OpenAI SDK base URL is `$GATEWAY_API_URL/v1`. See `/docs` for the API and `GET /usage` for totals.

For Anthropic and Google Gen AI SDKs, use `$GATEWAY_API_URL` as the base URL and `$GATEWAY_AUTH_TOKEN` as the API key.

## Dashboard

Set `GATEWAY_DASHBOARD_ORIGIN` in `.env` and `NEXT_PUBLIC_GATEWAY_API_URL` in `dashboard/.env.local`. Set `DASHBOARD_HOST` and `DASHBOARD_PORT` in your shell.

```sh
npm --prefix dashboard ci
npm --prefix dashboard run dev -- --hostname "$DASHBOARD_HOST" --port "$DASHBOARD_PORT"
```

Build with `npm --prefix dashboard run build` and publish `dashboard/out/`.

## Cloudflare Worker

Set `GATEWAY_AUTH_TOKEN` and your provider key as Worker secrets.

```sh
npx wrangler d1 migrations apply USAGE_DB --local
npx wrangler dev
```

Apply the remote migration with `npx wrangler d1 migrations apply USAGE_DB --remote`.
