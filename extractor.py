import os, json, time, hashlib
from dotenv import load_dotenv
from google import genai
from google.genai import types
from rapidfuzz import fuzz
from validators import name_similarity, normalize_name
from config import NAME_MATCH_THRESHOLD

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# Each model has its own free daily quota, so a chain multiplies capacity.
# Order = preference.  finalise this list from probe_models.py.
MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
          "gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.7-flash"]

MIME = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
CACHE_DIR = ".cache"
os.makedirs(CACHE_DIR, exist_ok=True)


def call_gemini(contents, json_mode=False, temperature=0, timeout_s=30):
    """Try each model in order. A used-up quota (429) skips straight to the next model;
    temporary errors (503/504) get one retry. Returns (text, model_used)."""
    last = None
    for model in MODELS:
        for attempt in range(2):
            try:
                cfg = types.GenerateContentConfig(
                    temperature=temperature,
                    response_mime_type="application/json" if json_mode else None,
                    http_options=types.HttpOptions(timeout=timeout_s * 1000))
                r = client.models.generate_content(model=model, contents=contents, config=cfg)
                return r.text, model
            except Exception as e:
                last = e
                if "429" in str(e) or "404" in str(e):
                    break          # quota used up / model missing: next model
                time.sleep(1 + attempt)
    raise RuntimeError(f"All models failed: {str(last)[:200]}")


PROMPT = (
    "You are given two Indian vendor onboarding documents, in this order: "
    "(1) a GST registration certificate, (2) a cancelled bank cheque. Either may be a scan or a tilted phone photo. "
    "Return ONLY this JSON:\n"
    '{"gst_certificate": {"gstin": "", "legal_name": "", "trade_name": "", "constitution": "", "address": "", "state": ""}, '
    '"cancelled_cheque": {"bank_name": "", "account_number": "", "ifsc": "", "account_holder": "", "is_cancelled": true}}\n'
    "Use an empty string for anything not clearly visible. Never guess digits."
)


def extract_all(gst_path, chq_path):
    """Reads BOTH documents in ONE call. Returns (gst_dict, cheque_dict, source)."""
    parts, blob = [], b""
    for p in (gst_path, chq_path):
        data = open(p, "rb").read()
        blob += data
        parts.append(types.Part.from_bytes(
            data=data, mime_type=MIME.get(os.path.splitext(p)[1].lower(), "application/pdf")))
    key = hashlib.sha256(blob + PROMPT.encode()).hexdigest()[:16]
    cache_file = f"{CACHE_DIR}/docs_{key}.json"
    if os.path.exists(cache_file):
        d = json.load(open(cache_file))
        return d["gst_certificate"], d["cancelled_cheque"], "cache"

    text, model = call_gemini(parts + [PROMPT], json_mode=True)
    d = json.loads(text)
    d = {"gst_certificate": d.get("gst_certificate", {}), "cancelled_cheque": d.get("cancelled_cheque", {})}
    json.dump(d, open(cache_file, "w"))
    return d["gst_certificate"], d["cancelled_cheque"], model


def norm(s):
    return "".join(str(s or "").upper().split())


def cross_check(form, gst, chq, ifsc_bank=None):
    """Form vs documents. Numbers must match exactly; names are fuzzy-matched."""
    out = []

    def exact(label, typed, doc):
        if not doc:
            out.append((False, f"{label}: could not read from document, needs manual check"))
        elif norm(typed) == norm(doc):
            out.append((True, f"{label}: form matches document ({doc})"))
        else:
            out.append((False, f"{label}: form says '{typed}' but document says '{doc}'"))

    def fuzzy(label, typed, doc):
        if not doc:
            out.append((False, f"{label}: could not read from document, needs manual check"))
            return
        score = name_similarity(typed, doc)
        if score >= 92:
            out.append((True, f"{label}: form matches document ({doc}) · {score:.0f}% name match"))
        else:
            out.append((False, f"{label}: form says '{typed}' but document says '{doc}' ({score:.0f}% match)"))

    exact("GSTIN", form["gstin"], gst.get("gstin"))
    fuzzy("Legal name", form["legal_name"], gst.get("legal_name"))
    exact("Bank account", form["bank_account"], chq.get("account_number"))
    exact("IFSC", form["ifsc"], chq.get("ifsc"))
    fuzzy("Account holder", form["bank_holder_name"], chq.get("account_holder"))
    if ifsc_bank and chq.get("bank_name"):
        score = fuzz.partial_ratio(normalize_name(ifsc_bank), normalize_name(chq["bank_name"]))
        out.append((score >= 80, f"Cheque bank: printed '{chq['bank_name']}' "
                    + ("matches" if score >= 80 else "does NOT match") + f" IFSC owner '{ifsc_bank}'"))
    if not chq.get("is_cancelled", False):
        out.append((False, "Cheque is not marked cancelled"))
    return out