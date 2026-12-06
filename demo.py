import llm_gateway

messages = [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "Explain what an API is in one sentence."},
]

for chunk in llm_gateway.chat(
    model="fast", messages=messages, max_tokens=1024, stream=True
):
    print(chunk["text"], end="", flush=True)
print(llm_gateway.chat(model="anthropic", messages=messages, max_tokens=1024)["text"])
print(llm_gateway.chat(model="gemini", messages=messages, max_tokens=1024)["text"])
