import json, glob, os, time
from pipeline import run_pipeline
from validators import load_vendor_master
from comms import draft_email
from db import save_run, list_runs

master = load_vendor_master()
for folder in sorted(glob.glob("test_data/*/")):
    form = json.load(open(f"{folder}/form_data.json"))
    t = time.time()
    results = list(run_pipeline(form, f"{folder}/gst_certificate.pdf",
                                f"{folder}/cancelled_cheque.pdf", master))
    stages, final = results[:-1], results[-1]
    to, email, src = draft_email(form, final["decision"], final["reasons"], final["warnings"])
    save_run(form, stages, final, to, email, round(time.time() - t, 1))
    print(f"\n#### {form['legal_name']}: {final['decision']}  (email via {src})")
    print(f"To: {to}")
    print(email[:300], "...")

print(f"\nRuns saved in database: {len(list_runs())}")