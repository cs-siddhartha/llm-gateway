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

Start the local server with `uv run main.py`. Open the [API docs](http://127.0.0.1:8000/docs) for the request fields.

```sh
curl http://127.0.0.1:8000/chat \
  --json '{"model":"fast","messages":[{"role":"user","content":"What is an API?"}]}'
```

The reply contains `provider`, `model`, and `text`. Add `"stream":true` to the JSON and run `curl -N` to read server-sent events as they arrive. If a provider fails after streaming begins, the server sends an `error` event.

## Provider code

`llm_gateway.py` routes requests to `core/providers/anthropic/`, `core/providers/openai/`, and `core/providers/gemini/`. Gemini uses the [Interactions API](https://aistudio.google.com/docs/get-started).

New adapters implement `generate_text()` and `stream_text()` and register in `_PROVIDERS`. Stream adapters yield plain text deltas. The gateway adds the event fields.

## Lint and format

Pre-commit runs Ruff through `uv`. To run Ruff manually, use:

```sh
uv run ruff check .
uv run ruff format .
```

## Reference

[Build a Multi-Provider LLM Gateway](https://www.dataquest.io/blog/build-a-multi-provider-llm-gateway/)
