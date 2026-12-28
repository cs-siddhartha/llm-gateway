# AI Gateway

A small Python gateway for sending chat requests to OpenAI, Anthropic, and Gemini through `llm_gateway.chat()`.

## Setup

```sh
uv sync
```

For Gemini, set `GEMINI_API_KEY` in `.env` using an [AI Studio API key](https://aistudio.google.com/apikey).

## Usage

Run `uv run demo.py` with all three provider keys set. Pass a model alias to let the router choose the provider, or pass a provider and model ID directly.

```python
import llm_gateway

messages = [{"role": "user", "content": "Explain what an API is in one sentence."}]

print(
    llm_gateway.chat(
        model="fast", messages=messages, max_tokens=1024, fallbacks=["gemini"]
    )["text"]
)
print(llm_gateway.chat("openai", "gpt-6-luna", messages, max_tokens=1024)["text"])
```

The demo uses `fast`, `anthropic`, and `gemini`. Their targets are defined in `core/router.py`.

`fallbacks` accepts an ordered list of model aliases. When an attempt returns HTTP `429` or `503`, the gateway tries the next target. `fast` defaults to Gemini. Pass `fallbacks=[]` to disable that default for a call. The response identifies the provider and model that answered.

Successful text replies are cached in memory for five minutes, including replies from fallback targets. A cache entry belongs to the provider and model that answered. Each request follows its routing order and checks the cache for each target it reaches. An expired entry is removed when looked up.

The cache holds up to 100 replies and evicts the oldest entry when full. Pass `cache=False` to `llm_gateway.chat()` to skip cache reads and writes for the whole call, including fallbacks.

## Streaming

Pass `stream=True` to receive text as it arrives from OpenAI, Anthropic, or Gemini.

```python
import llm_gateway

messages = [{"role": "user", "content": "Explain what an API is in one sentence."}]

for chunk in llm_gateway.chat(model="fast", messages=messages, stream=True):
    print(chunk["text"], end="", flush=True)
```

Every event has `type`, `provider`, `model`, and `text`. A complete stream ends with a `done` event whose `text` is empty. Streaming bypasses the response cache. The gateway can fall back on HTTP `429` or `503` before the first text delta. Once text has been emitted, an upstream failure raises `LLMGatewayError` during iteration. Close the iterator when stopping early.

## HTTP API

Generate a token with `openssl rand -hex 32`. Set `GATEWAY_AUTH_TOKEN` in your local `.env` or as a Cloudflare Worker secret. Start the local server with `uv run main.py` and open the [API docs](http://127.0.0.1:8000/docs) for the request fields.

```sh
curl http://127.0.0.1:8000/chat \
  -H "Authorization: Bearer $GATEWAY_AUTH_TOKEN" \
  --json '{"model":"fast","messages":[{"role":"user","content":"What is an API?"}]}'
```

The reply contains `provider`, `model`, and `text`. Add `"stream":true` to the JSON and run `curl -N` to read server-sent events as they arrive. If a provider fails after streaming begins, the server sends an `error` event.

## Local dashboard

```sh
uv run main.py
```

```sh
npm --prefix dashboard ci
npm --prefix dashboard run dev -- --hostname 127.0.0.1
```

Open [localhost:3000](http://127.0.0.1:3000) with `GATEWAY_AUTH_TOKEN`. Saved provider keys override `.env` keys and are stored in the owner-readable `.gateway-providers.sqlite3` file.

For a separate frontend deployment, build from `dashboard/` with `NEXT_PUBLIC_GATEWAY_API_URL` set to the FastAPI backend URL. Publish `out/` and set `GATEWAY_DASHBOARD_ORIGIN` on FastAPI to the frontend origin.

```sh
cd dashboard
npm ci
NEXT_PUBLIC_GATEWAY_API_URL=https://api.example.com npm run build
```

## Usage and budgets

Complete replies and streaming `done` events include reported `usage`, calculated `cost_usd`, and `cache_hit`. Token categories are disjoint. For example, `input_tokens` excludes separately reported cache reads and writes. Missing usage or pricing is shown as `null`. A gateway cache hit costs $0 and adds no upstream usage.

Set `GATEWAY_DAILY_BUDGET_USD=1.00` in `.env` to enable a shared daily limit for Python and HTTP. The gateway blocks new upstream attempts with HTTP `429` and `spend_limit_exceeded` once recorded spend reaches the limit. In-flight calls can still finish. The budget resets at midnight UTC, and cached replies remain available.

Run `curl -H "Authorization: Bearer $GATEWAY_AUTH_TOKEN" http://127.0.0.1:8000/usage` to view today's tokens, recorded spend, remaining budget, and counts of unpriced or unsettled attempts. SQLite data goes in `.gateway-usage.sqlite3` by default. Set `GATEWAY_USAGE_DB` to use another path.

Prices are maintained in `core/pricing.py` for standard API rates. With a budget enabled, upstream calls require a model in the price table. Provider billing can vary by account or service tier. [OpenAI pricing](https://developers.openai.com/api/docs/models/gpt-6-luna#pricing) · [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) · [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing#gemini-4-hydrogen)

The **Model price audit** runs daily at 02:17 UTC and can also run from GitHub Actions on demand. The run summary reports rate changes and pricing it could not verify. The audit is report-only. Run it locally with `uv run --no-project python -B -m scripts.audit_model_prices`.

## Cloudflare Worker ledger

### Local

```sh
npx wrangler d1 migrations apply USAGE_DB --local
npx wrangler dev
```

### Remote

```sh
npx wrangler d1 migrations apply USAGE_DB --remote
```

## Provider code

`llm_gateway.py` routes requests to `core/providers/anthropic/`, `core/providers/openai/`, and `core/providers/gemini/`. Gemini uses the [Interactions API](https://aistudio.google.com/docs/get-started).

New adapters implement `generate_text()` and `stream_text()` and register in `core/providers/__init__.py`. Buffered adapters return text and usage. Stream adapters yield text deltas and update the attempt's usage as provider events arrive.

## Lint and format

Pre-commit runs Ruff through `uv`. To run Ruff manually, use:

```sh
uv run ruff check .
uv run ruff format .
```

## Reference

[Build a Multi-Provider LLM Gateway](https://www.dataquest.io/blog/build-a-multi-provider-llm-gateway/)
