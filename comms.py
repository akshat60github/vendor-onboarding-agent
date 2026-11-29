import hashlib, json, os
from extractor import call_gemini

TEMPLATES = {
    "Approved": (
        "Subject: Welcome aboard - vendor registration approved ({name})\n\n"
        "Dear {name} team,\n\n"
        "Your vendor registration has been verified and approved. You are now active in our vendor master "
        "and eligible to receive purchase orders and payments to your verified bank account.\n\n"
        "Next steps:\n1. Quote your registered GSTIN on every invoice.\n"
        "2. Send invoices to the accounts payable mailbox.\n"
        "3. Any change to bank details must be submitted through the onboarding portal and will be re-verified.\n\n"
        "Regards,\nVendor Onboarding Team"),
    "Pending": (
        "Subject: Action needed to complete your vendor registration\n\n"
        "Dear {name} team,\n\nThank you for registering. Before we can approve you, please address:\n"
        "{items}\n\nReply to this email with the corrected details or documents and we will re-verify them.\n\n"
        "Regards,\nVendor Onboarding Team"),
    "Rejected": (
        "Subject: [ESCALATION] Vendor onboarding blocked - {name}\n\n"
        "To: Compliance team\n\n"
        "The automated onboarding checks blocked this vendor and routed it for human review.\n\n"
        "Vendor: {name}\nGSTIN: {gstin}\n\nRed flags:\n{items}\n\n"
        "Recommended action: verify independently before any contact with the vendor. "
        "Do not disclose which check was triggered.\n\n"
        "- Automated Vendor Onboarding"),
}


def draft_email(form, decision, reasons, warnings):
    """Returns (recipient, email_text, source).
    Approved/Rejected use fixed templates: predictable, auditable, zero AI quota.
    Pending uses AI, because the vendor needs instructions tailored to their exact issues."""
    name = form.get("legal_name", "Vendor")
    items = "\n".join(f"- {r}" for r in reasons) or "- None"
    recipient = "Compliance team (internal)" if decision == "Rejected" else form.get("email", "")
    template = TEMPLATES[decision].format(name=name, items=items, gstin=form.get("gstin", ""))
    if decision != "Pending":
        return recipient, template, "template"

    prompt = ("Write a short, polite email to a vendor telling them exactly what to fix or send to complete "
              "their registration, as a numbered list in plain language a small business owner understands. "
              "Do not mention fraud, internal checks, match percentages or the email-domain warning. "
              f"Vendor: {name}\nIssues found:\n{items}\n"
              "Plain text only, no markdown. Start with a 'Subject:' line. Sign off as 'Vendor Onboarding Team'.")
    key = hashlib.sha256(prompt.encode()).hexdigest()[:16]
    cache_file = f".cache/email_{key}.json"
    if os.path.exists(cache_file):
        return recipient, json.load(open(cache_file))["text"], "cache"
    try:
        text, model = call_gemini(prompt, temperature=0.3, timeout_s=20)
        json.dump({"text": text.strip()}, open(cache_file, "w"))
        return recipient, text.strip(), model
    except Exception as e:
        print(f"[comms] AI draft failed, using template: {str(e)[:100]}")
        return recipient, template, "template"