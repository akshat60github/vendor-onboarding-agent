import time
from validators import *
from extractor import extract_all, cross_check
from config import RISK_POINTS

REQUIRED = ["legal_name", "entity_type", "gstin", "pan", "bank_account", "ifsc",
            "bank_holder_name", "email", "phone", "address", "state"]


def _c(ok, msg, sev):
    return {"ok": ok, "msg": msg, "severity": "pass" if ok else sev}


def run_pipeline(form, gst_pdf, chq_pdf, master):
    """Generator: yields one result dict per stage, then the final decision."""
    all_checks = []

    def stage(name, checks, t0, extra=None):
        all_checks.extend(checks)
        failed = [c for c in checks if not c["ok"]]
        status = ("fail" if any(c["severity"] == "hard" for c in failed)
                  else "warn" if failed else "pass")
        return {"stage": name, "status": status, "checks": checks,
                "seconds": round(time.time() - t0, 1), **(extra or {})}

    # 1. Intake
    t = time.time()
    missing = [f for f in REQUIRED if not str(form.get(f, "")).strip()]
    yield stage("1. Intake & completeness", [
        _c(not missing, "All required fields present" if not missing
           else f"Missing fields: {', '.join(missing)}", "fixable"),
        _c(bool(gst_pdf), "GST certificate uploaded" if gst_pdf else "GST certificate missing", "fixable"),
        _c(bool(chq_pdf), "Cancelled cheque uploaded" if chq_pdf else "Cancelled cheque missing", "fixable"),
    ], t)

    if not missing:
        # 2. Format checks + live registry lookup
        t = time.time()
        fmt = [_c(*check_pan_format(form["pan"]), "hard"),
               _c(*check_gstin_format(form["gstin"]), "hard"),
               _c(*check_ifsc(form["ifsc"]), "hard")]
        ifsc_info = {}
        if fmt[2]["ok"]:
            ok, msg, sev, ifsc_info = check_ifsc_live(form["ifsc"])
            fmt.append({"ok": ok, "msg": msg, "severity": sev})
        yield stage("2. Format & registry validation", fmt, t)
        
        # 3. Identity cross-checks
        t = time.time()
        yield stage("3. Identity cross-checks", [
            _c(*check_pan_in_gstin(form["gstin"], form["pan"]), "hard"),
            _c(*check_state(form["gstin"], form["state"]), "hard"),
            _c(*check_entity_type(form["pan"], form["entity_type"]), "fixable"),
        ], t)

        # 4. AI document reading (both docs in one call)
        if gst_pdf and chq_pdf:
            t = time.time()
            try:
                gst, chq, src = extract_all(gst_pdf, chq_pdf)
                checks = [_c(ok, msg, "fixable")
                          for ok, msg in cross_check(form, gst, chq, ifsc_info.get("bank"))]
                extra = {"extracted": {"GST certificate": gst, "Cancelled cheque": chq},
                         "source": src}
            except Exception as e:
                print(f"[pipeline] extraction failed: {e}")
                checks = [_c(False, "Could not read documents automatically "
                             "(AI service unavailable), routed to manual check", "fixable")]
                extra = {}
            yield stage("4. Document reading (AI)", checks, t, extra)
            
        # 5. Risk checks
        t = time.time()
        risk = [_c(ok, msg, "hard") for ok, msg, _ in check_duplicates(form, master)]
        ok, msg = check_bank_name(form)
        risk.append(_c(ok, msg, "fixable" if form["entity_type"] == "Sole Proprietorship" else "hard"))
        risk.append(_c(*check_email(form["email"]), "warning"))
        yield stage("5. Risk & fraud checks", risk, t)

    # 6. Decision
    hard = [c["msg"] for c in all_checks if c["severity"] == "hard"]
    fix = [c["msg"] for c in all_checks if c["severity"] == "fixable"]
    warn = [c["msg"] for c in all_checks if c["severity"] == "warning"]
    decision = "Rejected" if hard else "Pending" if fix else "Approved"
    failed = [c for c in all_checks if not c["ok"]]
    risk = min(100, sum(RISK_POINTS.get(c["severity"], 0) for c in failed))
    yield {"stage": "6. Decision", "decision": decision,
           "reasons": hard or fix, "warnings": warn, "risk": risk}