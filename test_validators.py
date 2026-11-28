import json, glob, os
from validators import *

for path in sorted(glob.glob("test_data/*/form_data.json")):
    d = json.load(open(path))
    print(f"\n=== {os.path.basename(os.path.dirname(path))} ===")
    for name, (ok, msg) in {
        "PAN": check_pan_format(d["pan"]),
        "GSTIN": check_gstin_format(d["gstin"]),
        "IFSC": check_ifsc(d["ifsc"]),
        "PAN in GSTIN": check_pan_in_gstin(d["gstin"], d["pan"]),
        "State": check_state(d["gstin"], d["state"]),
        "Entity": check_entity_type(d["pan"], d["entity_type"]),
        "Email": check_email(d["email"]),
    }.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name:13} {msg}")

    ok, msg = check_bank_name(d)
    print(f"  {'PASS' if ok else 'FAIL'}  {'Bank name':13} {msg}")
    for ok, msg, sev in check_duplicates(d, load_vendor_master()):
        print(f"  {'PASS' if ok else 'FAIL'}  {'Duplicates':13} {msg}")