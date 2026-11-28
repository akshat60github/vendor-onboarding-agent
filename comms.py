import time, hashlib, json, os
from google.genai import types
from extractor import client, MODELS

TEMPLATES = {
    "Approved": "Subject: Vendor registration approved - {name}\n\nDear {name} team,\n\nYour vendor registration has been approved. "
                "You are now set up in our vendor master and eligible for payments.\n\nRegards,\nVendor Onboarding Team",
    "Pending": "Subject: Action needed to complete your vendor registration\n\nDear {name} team,\n\n"
               "Thank you for registering. We need the following before we can approve you:\n"
               "{items}\n\nPlease reply with the corrected details or documents.\n\nRegards,\nVendor Onboarding Team",
    "Rejected": "Subject: Vendor escalation - {name}\n\nAutomated onboarding flagged this vendor:\n"
                "{items}\n\nPlease review before any further contact with the vendor.",
}

def draft_email(form, decision, reasons, warnings):
    """Returns (recipient, email_text, source)."""
    name = form.get("legal_name", "Vendor")
    items = "\n".join(f"- {r}" for r in reasons) or "- None"
    recipient = "Compliance team (internal)" if decision == "Rejected" else form.get("email", "")

    if decision == "Rejected":
        brief = ("Write a short internal escalation email to the compliance team about this vendor. "
                 "State the vendor, the red flags, and recommend manual review. Be factual.")
    elif decision == "Pending":
        brief = ("Write a short, polite email to the vendor listing exactly what they must fix or send, "
                 "as a numbered list in plain language. Do not mention fraud or internal checks. "
                 "Do not mention the email-domain warning.")
    else:
        brief = "Write a short, warm email welcoming the vendor and confirming approval."

    prompt = (f"{brief}\nVendor: {name}\nDecision: {decision}\nIssues:\n{items}\n"
              "Plain text only, no markdown. Include a subject line. Sign off as 'Vendor Onboarding Team'.")
    
    key = hashlib.sha256(prompt.encode()).hexdigest()[:16]
    cache_file = f".cache/email_{key}.json"
    if os.path.exists(cache_file):
        return recipient, json.load(open(cache_file))["text"], "cache"
    
    for model in MODELS:
        for attempt in range(2):
            try:
                r = client.models.generate_content(
                    model=model, contents=prompt,
                    config=types.GenerateContentConfig(temperature=0.3))
                text = r.text.strip()
                json.dump({"text": text}, open(cache_file, "w"))
                return recipient, text, model
            
            except Exception as e:
                print(f"[comms] {model} attempt {attempt+1} failed: {str(e)[:100]}")
                
    return recipient, TEMPLATES[decision].format(name=name, items=items), "template"