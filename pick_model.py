import os, time
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

candidates = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash", "gemini-2.5-flash"]
prompt = ('Return only JSON: {"legal_name": ..., "pan": ...} from this text: '
          '"Certificate issued to SHARMA TRADERS PRIVATE LIMITED, PAN AAKCS1234F"')

for name in candidates:
    for attempt in range(3):
        try:
            t = time.time()
            r = client.models.generate_content(model=name, contents=prompt)
            print(f"{name:20} OK   {time.time()-t:5.1f}s  {r.text.strip()[:70]}")
        except Exception as e:
            print(f"{name:20} FAIL {str(e)[:80]}")
    print()