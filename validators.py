import re, json, os, urllib.request, urllib.error
from rapidfuzz import fuzz

GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

STATE_CODES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab",
    "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana", "07": "Delhi",
    "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "19": "West Bengal",
    "21": "Odisha", "23": "Madhya Pradesh", "24": "Gujarat", "27": "Maharashtra",
    "29": "Karnataka", "32": "Kerala", "33": "Tamil Nadu", "36": "Telangana",
    "37": "Andhra Pradesh",
}

# 4th character of a PAN tells you the holder type
PAN_ENTITY = {
    "C": ["Private Limited", "Public Limited"],
    "P": ["Sole Proprietorship", "Individual"],
    "F": ["Partnership", "LLP"],
}

FREE_EMAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com",
              "rediffmail.com", "yahoo.co.in"}


def gstin_check_digit(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        product = GST_CHARS.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return GST_CHARS[(36 - total % 36) % 36]


def check_pan_format(pan):
    ok = bool(re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pan or ""))
    return ok, "PAN format valid" if ok else f"PAN '{pan}' is not in valid format (AAAAA9999A)"


def check_gstin_format(gstin):
    if not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", gstin or ""):
        return False, f"GSTIN '{gstin}' is not in valid format"
    expected = gstin_check_digit(gstin[:14])
    if gstin[14] != expected:
        return False, f"GSTIN check digit wrong (got {gstin[14]}, expected {expected}), likely a typo or fake"
    return True, "GSTIN format and check digit valid"


def check_ifsc(ifsc):
    ok = bool(re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc or ""))
    return ok, "IFSC format valid" if ok else f"IFSC '{ifsc}' is not valid (4 letters, 0, 6 characters)"


def check_pan_in_gstin(gstin, pan):
    ok = gstin[2:12] == pan
    return ok, "PAN matches GSTIN" if ok else f"PAN {pan} does not match PAN inside GSTIN ({gstin[2:12]})"


def check_state(gstin, state):
    code = gstin[:2]
    gst_state = STATE_CODES.get(code, f"unknown code {code}")
    ok = gst_state.lower() == (state or "").lower()
    return ok, (f"GSTIN state ({gst_state}) matches declared state" if ok
                else f"GSTIN is registered in {gst_state} but vendor declared {state}")


def check_entity_type(pan, entity_type):
    allowed = PAN_ENTITY.get(pan[3], [])
    ok = entity_type in allowed
    return ok, (f"PAN type matches entity type ({entity_type})" if ok
                else f"PAN type '{pan[3]}' does not match declared entity '{entity_type}'")


def check_email(email):
    domain = (email or "").split("@")[-1].lower()
    ok = domain not in FREE_EMAIL
    return ok, "Business email domain" if ok else f"Free email domain ({domain}), lower trust"


import csv


def load_vendor_master(path="test_data/vendor_master.csv"):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def check_duplicates(form, master):
    """Returns a list of (ok, message, severity) tuples."""
    results = []
    for v in master:
        if v["bank_account"] == form["bank_account"]:
            results.append((False,
                f"Bank account already belongs to existing vendor {v['vendor_id']} ({v['legal_name']}), possible fraud",
                "critical"))
        if v["gstin"] == form["gstin"]:
            results.append((False,
                f"GSTIN already registered as vendor {v['vendor_id']}, likely a duplicate submission",
                "high"))
    if not results:
        results.append((True, "No duplicate bank account or GSTIN in vendor master", "info"))
    return results


def check_bank_name(form):
    score = name_similarity(form["bank_holder_name"], form["legal_name"])
    if score >= 92:
        return True, f"Bank account holder matches legal name ({score:.0f}% name match)"
    holder = form["bank_holder_name"].upper()
    if form["entity_type"] == "Sole Proprietorship":
        return False, (f"Bank account is in owner's name ({holder}), not business name. "
                       "Normal for sole proprietors, needs owner confirmation")
    return False, f"Bank holder '{holder}' does not match legal name '{form['legal_name'].upper()}' ({score:.0f}% match)"


# ---------- fuzzy name matching ----------
ABBREV = {"PVT": "PRIVATE", "PVTLTD": "PRIVATE LIMITED", "LTD": "LIMITED", "CO": "COMPANY",
          "CORP": "CORPORATION", "ENT": "ENTERPRISES", "&": "AND", "INTL": "INTERNATIONAL"}


def normalize_name(s):
    s = (s or "").upper().replace("M/S", " ")
    s = re.sub(r"[.,()\-']", " ", s)
    return " ".join(ABBREV.get(w, w) for w in s.split())


def name_similarity(a, b):
    return fuzz.token_sort_ratio(normalize_name(a), normalize_name(b))


# ---------- live IFSC lookup (Razorpay's free public RBI register mirror) ----------
IFSC_CACHE = ".cache/ifsc.json"


def lookup_ifsc(ifsc):
    """Returns (status, info). status: found / not_found / unavailable."""
    cache = json.load(open(IFSC_CACHE)) if os.path.exists(IFSC_CACHE) else {}
    if ifsc in cache:
        return tuple(cache[ifsc])
    try:
        with urllib.request.urlopen(f"https://ifsc.razorpay.com/{ifsc}", timeout=6) as r:
            d = json.load(r)
        res = ("found", {"bank": d.get("BANK", ""), "branch": d.get("BRANCH", ""),
                         "city": d.get("CITY", ""), "state": d.get("STATE", "")})
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return ("unavailable", {})
        res = ("not_found", {})
    except Exception:
        return ("unavailable", {})   # network issue: don't cache, try again next time
    cache[ifsc] = res
    os.makedirs(".cache", exist_ok=True)
    json.dump(cache, open(IFSC_CACHE, "w"), indent=1)
    return res


def check_ifsc_live(ifsc):
    """Returns (ok, msg, severity, info)."""
    status, info = lookup_ifsc(ifsc)
    if status == "found":
        return True, f"IFSC verified live: {info['bank']}, {info['branch']} branch ({info['city']})", "pass", info
    if status == "not_found":
        return False, f"IFSC {ifsc} does not exist in the RBI branch register, likely a typo", "fixable", {}
    return False, "IFSC registry unreachable right now, verify branch manually", "warning", {}