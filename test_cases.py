import json, time, copy
from pipeline import run_pipeline
from validators import load_vendor_master
from comms import draft_email
from db import record_run, review_action, get_case, list_cases, approved_vendors, clear_all

clear_all()


def process(folder, override=None):
    form = json.load(open(f"test_data/{folder}/form_data.json"))
    if override:
        form.update(override)
    master = load_vendor_master() + approved_vendors()
    t = time.time()
    res = list(run_pipeline(form, f"test_data/{folder}/gst_certificate.pdf",
                            f"test_data/{folder}/cancelled_cheque.pdf", master))
    to, email, _ = draft_email(form, res[-1]["decision"], res[-1]["reasons"], res[-1]["warnings"])
    case_id, attempt = record_run(form, res[:-1], res[-1], to, email, round(time.time() - t, 1))
    print(f"{case_id} attempt {attempt}: {form['legal_name']} -> {res[-1]['decision']}")
    return case_id


process("happy_path")
c2 = process("doc_mismatch")                                         # Pending: cheque != form
process("doc_mismatch", {"bank_account": "445566771234"})            # vendor fixes, resubmits
c3 = process("fraud_duplicate_bank")                                 # Rejected -> Under review
review_action(c3, "Akshat", "reject", "Confirmed bank account belongs to Mehta Electronics")

print("\n--- Cases ---")
for c in list_cases():
    print(f"{c['case_id']}  {c['status']:22} {c['vendor']}")

print(f"\n--- Audit trail for {c2} ---")
for e in get_case(c2)["events"]:
    print(f"{e['ts']}  {e['actor']:10} {e['action']:28} {e['note'][:70]}")

print(f"\nVendor master now includes approved: {[v['legal_name'] for v in approved_vendors()]}")