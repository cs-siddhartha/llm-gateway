# AI Gateway

A small Python gateway for sending chat requests to OpenAI, Anthropic, and Gemini through `generate()`.

## Setup

Install the dependencies.

```sh
python3 -m pip install requests python-dotenv
```

Set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY` in `.env` for the providers you use. If `.env` is missing, copy `.env.example` to `.env` first. Git ignores `.env`.

## Usage

```python
from llm_gateway import generate

messages = [{"role": "user", "content": "Explain what an API is in one sentence."}]

print(generate("openai", "gpt-4o-mini", messages)["text"])
print(generate("anthropic", "claude-haiku-4-5", messages)["text"])
print(generate("gemini", "gemini-3.6-flash", messages, max_tokens=1024)["text"])
```

Each call returns a dictionary with `provider`, `model`, and `text`.

## Reference

[Build a Multi-Provider LLM Gateway](https://www.dataquest.io/blog/build-a-multi-provider-llm-gateway/)
