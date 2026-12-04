from llm_gateway import generate

messages = [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "Explain what an API is in one sentence."},
]

print(
    generate(model="fast", messages=messages, max_tokens=1024, fallbacks=["gemini"])[
        "text"
    ]
)
print(generate(model="anthropic", messages=messages, max_tokens=1024)["text"])
print(generate(model="gemini", messages=messages, max_tokens=1024)["text"])
