import json, glob, os
from pipeline import run_pipeline
from validators import load_vendor_master

master = load_vendor_master()
for folder in sorted(glob.glob("test_data/*/")):
    name = os.path.basename(os.path.normpath(folder))
    form = json.load(open(f"{folder}/form_data.json"))
    print(f"\n######## {name} ########")
    for r in run_pipeline(form, f"{folder}/gst_certificate.pdf",
                          f"{folder}/cancelled_cheque.pdf", master):
        if "decision" in r:
            print(f"  >>> DECISION: {r['decision']}")
            for reason in r["reasons"]:
                print(f"      - {reason}")
            for w in r["warnings"]:
                print(f"      (warning) {w}")
        else:
            print(f"  [{r['status'].upper():4}] {r['stage']}")