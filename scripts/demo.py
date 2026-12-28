from app.services.chat.gateway import chat

messages = [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "Explain what an API is in one sentence."},
]

for chunk in chat(model="fast", messages=messages, max_tokens=1024, stream=True):
    print(chunk["text"], end="", flush=True)
print(chat(model="anthropic", messages=messages, max_tokens=1024)["text"])
print(chat(model="gemini", messages=messages, max_tokens=1024)["text"])
