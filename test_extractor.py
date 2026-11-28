import json, glob, os
from extractor import extract, cross_check

for folder in sorted(glob.glob("test_data/*/")):
    name = os.path.basename(os.path.normpath(folder))
    form = json.load(open(f"{folder}/form_data.json"))
    gst, m1, t1 = extract(f"{folder}/gst_certificate.pdf", "gst_certificate")
    chq, m2, t2 = extract(f"{folder}/cancelled_cheque.pdf", "cancelled_cheque")
    print(f"\n=== {name} === ({m1} {t1}s, {m2} {t2}s)")
    for ok, msg in cross_check(form, gst, chq):
        print(f"  {'PASS' if ok else 'FAIL'}  {msg}")