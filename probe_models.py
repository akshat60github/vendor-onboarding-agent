import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
SKIP = ("image", "tts", "audio", "live", "embed", "preview", "nano", "antigravity",
        "research", "argon", "carbon", "pro")

for m in client.models.list():
    name = m.name.replace("models/", "")
    if "generateContent" not in (m.supported_actions or []) or any(s in name for s in SKIP):
        continue
    try:
        client.models.generate_content(model=name, contents="Reply with OK")
        print(f"OK    {name}")
    except Exception as e:
        print(f"FAIL  {name}  {str(e)[:70]}")