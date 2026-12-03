from llm_gateway import generate

messages = [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "Explain what an API is in one sentence."},
]

print(
    generate(
        provider="openai",
        model="gpt-4o-mini",
        messages=messages,
    )["text"]
)

print(
    generate(
        provider="anthropic",
        model="claude-haiku-4-5",
        messages=messages,
    )["text"]
)

print(
    generate(
        provider="gemini",
        model="gemini-4-hydrogen",
        messages=messages,
        max_tokens=1024,
    )["text"]
)
