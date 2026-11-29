import json, glob
from validators import lookup_ifsc

for p in sorted(glob.glob("test_data/*/form_data.json")):
    d = json.load(open(p))
    status, info = lookup_ifsc(d["ifsc"])
    if status == "found":
        print(f"OK    {d['ifsc']}  {info['bank']}, {info['branch']}")
        continue
    for n in range(1, 40):
        cand = f"{d['ifsc'][:4]}0{n:06d}"
        s, i = lookup_ifsc(cand)
        if s == "found":
            print(f"FIXED {d['ifsc']} -> {cand}  {i['bank']}, {i['branch']}")
            d["ifsc"] = cand
            json.dump(d, open(p, "w"), indent=2)
            break
    else:
        print(f"???   {d['ifsc']}  no real branch found ({status})")