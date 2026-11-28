import os, json, time, hashlib
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"),
                      http_options=types.HttpOptions(timeout=45000))

MODELS = ["gemini-3.5-flash", "gemini-3.7-flash"]  # primary, then fallback

PROMPTS = {
    "gst_certificate": (
        "This is an Indian GST registration certificate. Extract these fields and return ONLY JSON: "
        '{"gstin": "", "legal_name": "", "trade_name": "", "constitution": "", "address": "", "state": ""}. '
        "Use empty string if a field is not visible. Do not guess."
    ),
    "cancelled_cheque": (
        "This is a cancelled bank cheque. Extract these fields and return ONLY JSON: "
        '{"account_number": "", "ifsc": "", "account_holder": "", "is_cancelled": true}. '
        "Use empty string if a field is not visible. Do not guess."
    ),
}


CACHE_DIR = ".cache"
os.makedirs(CACHE_DIR, exist_ok=True)


def extract(pdf_path, doc_type):
    """Returns (data, source, seconds). Uses cache, then retries, then fallback model."""
    pdf = open(pdf_path, "rb").read()
    key = hashlib.sha256(pdf + doc_type.encode()).hexdigest()[:16]
    cache_file = f"{CACHE_DIR}/{key}.json"
    if os.path.exists(cache_file):
        return json.load(open(cache_file)), "cache", 0.0

    last_err = None
    for model in MODELS:
        for attempt in range(3):
            try:
                t = time.time()
                resp = client.models.generate_content(
                    model=model,
                    contents=[types.Part.from_bytes(data=pdf, mime_type="application/pdf"),
                              PROMPTS[doc_type]],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json", temperature=0),
                )
                data = json.loads(resp.text)
                json.dump(data, open(cache_file, "w"))
                return data, model, round(time.time() - t, 1)
            except Exception as e:
                last_err = e
                time.sleep(2 ** attempt)  # wait 1s, 2s, 4s
    raise RuntimeError(f"All models failed after retries: {last_err}")


def norm(s):
    return " ".join(str(s or "").upper().replace(".", "").split())


def cross_check(form, gst, chq):
    """Compare what the vendor typed vs what the documents say. Returns list of (ok, msg)."""
    checks = [
        ("GSTIN", form["gstin"], gst.get("gstin")),
        ("Legal name", form["legal_name"], gst.get("legal_name")),
        ("Bank account", form["bank_account"], chq.get("account_number")),
        ("IFSC", form["ifsc"], chq.get("ifsc")),
        ("Account holder", form["bank_holder_name"], chq.get("account_holder")),
    ]
    out = []
    for label, typed, doc in checks:
        if not doc:
            out.append((False, f"{label}: could not read from document, needs manual check"))
        elif norm(typed) == norm(doc):
            out.append((True, f"{label}: form matches document ({doc})"))
        else:
            out.append((False, f"{label}: form says '{typed}' but document says '{doc}'"))
    if not chq.get("is_cancelled", False):
        out.append((False, "Cheque is not marked cancelled"))
    return out