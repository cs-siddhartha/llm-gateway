# AI Gateway

A small Python gateway for sending chat requests to OpenAI, Anthropic, and Gemini through `generate()`.

## Setup

```sh
uv sync
```

For Gemini, set `GEMINI_API_KEY` in `.env` using an [AI Studio API key](https://aistudio.google.com/apikey).

## Usage

`uv run demo.py`.

```python
from llm_gateway import generate

messages = [{"role": "user", "content": "Explain what an API is in one sentence."}]

print(generate("openai", "gpt-4o-mini", messages)["text"])
print(generate("anthropic", "claude-haiku-4-5", messages)["text"])
print(generate("gemini", "gemini-4-hydrogen", messages, max_tokens=1024)["text"])
```

## Provider code

`llm_gateway.py` routes requests to `core/providers/anthropic/`, `core/providers/openai/`, and `core/providers/gemini/`. Gemini uses the [Interactions API](https://aistudio.google.com/docs/get-started).

## Lint and format

Pre-commit runs Ruff through `uv`. To run Ruff manually, use:

```sh
uv run ruff check .
uv run ruff format .
```

## Reference

[Build a Multi-Provider LLM Gateway](https://www.dataquest.io/blog/build-a-multi-provider-llm-gateway/)
