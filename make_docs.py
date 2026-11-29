import json, os, glob
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from validators import gstin_check_digit, STATE_CODES, lookup_ifsc

# Edge case vendor: cheque shows a DIFFERENT account number than the form.
# Only created once, so later fixes (like real IFSC codes) are never overwritten.
if not os.path.exists("test_data/doc_mismatch/form_data.json"):
    os.makedirs("test_data/doc_mismatch", exist_ok=True)
    g14 = "06AABCB4567K1Z"
    json.dump({
        "legal_name": "BLUESTONE PACKAGING PVT LTD",
        "trade_name": "Bluestone Packaging",
        "entity_type": "Private Limited",
        "gstin": g14 + gstin_check_digit(g14),
        "pan": "AABCB4567K",
        "bank_account": "445566778899",
        "ifsc": "UTIB0004444",
        "bank_holder_name": "BLUESTONE PACKAGING PVT LTD",
        "email": "accounts@bluestonepack.in",
        "phone": "9811122233",
        "address": "Plot 7, Sector 37, Gurugram 122001",
        "state": "Haryana"
    }, open("test_data/doc_mismatch/form_data.json", "w"), indent=2)

CHEQUE_OVERRIDE = {"doc_mismatch": "445566771234"}  # cheque differs from form


def stamp(c):
    c.saveState()
    c.setFont("Helvetica-Bold", 40)
    c.setFillGray(0.85)
    c.translate(300, 420)
    c.rotate(35)
    c.drawCentredString(0, 0, "SAMPLE - TEST DATA")
    c.restoreState()


def gst_cert(folder, d):
    c = canvas.Canvas(f"{folder}/gst_certificate.pdf", pagesize=A4)
    stamp(c)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(300, 790, "Form GST REG-06")
    c.setFont("Helvetica", 12)
    c.drawCentredString(300, 770, "Registration Certificate")
    rows = [
        ("Registration Number", d["gstin"]),
        ("1. Legal Name", d.get("doc_legal_name", d["legal_name"])),
        ("2. Trade Name", d["trade_name"]),
        ("3. Constitution of Business", d["entity_type"]),
        ("4. Address of Principal Place of Business", d["address"]),
        ("5. State", STATE_CODES.get(d["gstin"][:2], "")),
        ("6. Date of Liability", "01/04/2021"),
        ("7. Type of Registration", "Regular"),
    ]
    y = 720
    for label, val in rows:
        c.drawString(60, y, label)
        c.drawString(330, y, str(val))
        y -= 30
    c.save()


def cheque(folder, d, name):
    acct = CHEQUE_OVERRIDE.get(name, d["bank_account"])
    bank = lookup_ifsc(d["ifsc"])[1].get("bank", "SAMPLE BANK")   # real bank name for this IFSC
    c = canvas.Canvas(f"{folder}/cancelled_cheque.pdf", pagesize=(600, 280))
    c.setFont("Helvetica-Bold", 30)
    c.setFillGray(0.85)
    c.drawCentredString(300, 130, "SAMPLE - TEST DATA")
    c.setFillGray(0)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(30, 245, f"{bank.upper()}  |  IFSC: {d['ifsc']}")
    c.setFont("Helvetica", 11)
    c.drawString(30, 200, "Pay ______________________________   Date __/__/____")
    c.drawString(30, 90, f"A/c No: {acct}")
    c.drawString(30, 70, f"A/c Holder: {d['bank_holder_name']}")
    c.setStrokeColorRGB(0.8, 0, 0)
    c.setLineWidth(3)
    c.line(150, 260, 450, 20)
    c.line(180, 260, 480, 20)
    c.setFillColorRGB(0.8, 0, 0)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(360, 160, "CANCELLED")
    c.save()


for path in sorted(glob.glob("test_data/*/form_data.json")):
    folder = os.path.dirname(path)
    name = os.path.basename(folder)
    d = json.load(open(path))
    gst_cert(folder, d)
    cheque(folder, d, name)
    print(f"Made docs for {name}  ({lookup_ifsc(d['ifsc'])[1].get('bank', 'bank unknown')})")