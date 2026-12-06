import llm_gateway

messages = [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "Explain what an API is in one sentence."},
]

print(
    llm_gateway.chat(
        model="fast", messages=messages, max_tokens=1024, fallbacks=["gemini"]
    )["text"]
)
print(llm_gateway.chat(model="anthropic", messages=messages, max_tokens=1024)["text"])
print(llm_gateway.chat(model="gemini", messages=messages, max_tokens=1024)["text"])
