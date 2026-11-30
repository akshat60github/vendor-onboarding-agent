import ui
from config import MANUAL_MIN, risk_band
import streamlit as st
import json, glob, os, time, tempfile
import pandas as pd
from pipeline import run_pipeline
from validators import load_vendor_master, STATE_CODES
from comms import draft_email
from db import (record_run, review_action, list_cases, get_case, list_runs,
                approved_vendors, clear_all)

st.set_page_config(page_title="Vendor Onboarding Agent", page_icon="🏢", layout="wide")
ui.inject()

# ---------- constants ----------
SAMPLES = {os.path.basename(os.path.normpath(f)): f for f in sorted(glob.glob("test_data/*/"))}
STAGE_ICON = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
CHECK_ICON = {"pass": "✅", "fixable": "🟡", "warning": "🔵", "hard": "🔴"}
DECISION_STYLE = {"Approved": (st.success, "✅"), "Pending": (st.warning, "🟡"), "Rejected": (st.error, "⛔")}
STATUS_COLOR = {"Approved": "green", "Approved (reviewer)": "green", "Awaiting vendor": "orange",
                "Under review": "red", "Rejected": "gray"}
ACTOR_ICON = {"vendor": "🏢", "system": "🤖"}
FIELDS = [("legal_name", "Legal name"), ("trade_name", "Trade name"),
          ("gstin", "GSTIN"), ("pan", "PAN"),
          ("bank_account", "Bank account number"), ("ifsc", "IFSC code"),
          ("bank_holder_name", "Bank account holder name"), ("email", "Contact email"),
          ("phone", "Phone"), ("address", "Registered address")]
ENTITIES = ["Private Limited", "Public Limited", "LLP", "Partnership", "Sole Proprietorship"]
STATES = sorted(set(STATE_CODES.values()))
ISSUE_LABELS = [
    ("already belongs", "Duplicate bank account"), ("GSTIN already registered", "Duplicate GSTIN"),
    ("registered in", "GSTIN state mismatch"), ("owner's name", "Sole-prop bank name"),
    ("Bank account:", "Cheque vs form: account no."), ("Account holder:", "Cheque vs form: holder"),
    ("IFSC:", "Cheque vs form: IFSC"), ("Legal name:", "GST cert vs form: name"),
    ("GSTIN:", "GST cert vs form: GSTIN"), ("check digit", "Invalid GSTIN"),
    ("not in valid format", "Invalid format"), ("not valid", "Invalid format"),
    ("Missing", "Missing fields"), ("missing", "Missing documents"),
    ("Could not read", "Unreadable documents"), ("PAN type", "Entity type mismatch"),
    ("does not match PAN", "PAN-GSTIN mismatch"), ("does not match legal", "Third-party bank account"),
]


# ---------- helpers ----------
def issue_label(msg):
    return next((v for k, v in ISSUE_LABELS if k in msg), msg[:50])


def master():
    return load_vendor_master() + approved_vendors()


def badge(status):
    st.badge(status, color=STATUS_COLOR.get(status, "gray"))


def save_upload(f):
    if f is None:
        return None
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(f.name)[1].lower())
    tmp.write(f.getvalue())
    tmp.close()
    return tmp.name

def show_stage(s, expanded=False):
    with st.expander(f"{STAGE_ICON[s['status']]} {s['stage']}", expanded=expanded):
        for c in s["checks"]:
            st.write(f"{CHECK_ICON[c['severity']]} {c['msg']}")
        if s.get("extracted"):
            st.caption(f"Extracted by: {s['source']}")
            st.json(s["extracted"], expanded=False)


def show_decision(decision, reasons):
    show, icon = DECISION_STYLE[decision]
    show(f"{icon} **{decision}**\n\n" + "\n".join(f"- {x}" for x in reasons))


def process_vendor(form, gst_path, chq_path):
    t0 = time.time()
    res = list(run_pipeline(form, gst_path, chq_path, master()))
    to, email, _ = draft_email(form, res[-1]["decision"], res[-1]["reasons"], res[-1]["warnings"])
    return record_run(form, res[:-1], res[-1], to, email, round(time.time() - t0, 1))


# ---------- sidebar ----------
cases_all = list_cases()
n_review = sum(c["status"] == "Under review" for c in cases_all)
PAGES = {"new": "📥 New submission", "inbox": f"🧑‍⚖️ Review inbox ({n_review})",
         "cases": "🗂️ Cases", "dash": "Dashboard"}
with st.sidebar:
    ui.header("VendorFlow", "AI onboarding agent", "◆")
page = st.sidebar.radio("Navigate", list(PAGES), format_func=PAGES.get, key="page")
st.sidebar.markdown("---")
st.sidebar.text_input("Reviewer name", key="reviewer", placeholder="e.g. Akshat")
st.sidebar.caption("**Legend**\n\n🔴 Hard fail → human review\n\n🟡 Fixable → ask vendor\n\n🔵 Warning only")

# ---------- page: new submission ----------
if page == "new":
    ui.header("New vendor submission", "Submission to decision in one pass")
    st.caption("Submission → AI document reading → validation → risk checks → decision → communication")

    sample = st.selectbox("Load a sample vendor, or choose Blank to enter your own",
                          ["Blank"] + list(SAMPLES))
    d = json.load(open(SAMPLES[sample] + "form_data.json")) if sample != "Blank" else {}

    with st.form("vendor_form"):
        st.subheader("1 · Vendor details")
        cols = st.columns(2)
        form = {}
        for i, (key, label) in enumerate(FIELDS):
            form[key] = cols[i % 2].text_input(label, d.get(key, ""), key=f"{key}_{sample}")
        form["entity_type"] = cols[0].selectbox(
            "Entity type", ENTITIES,
            index=ENTITIES.index(d["entity_type"]) if d.get("entity_type") in ENTITIES else 0,
            key=f"ent_{sample}")
        form["state"] = cols[1].selectbox(
            "State", STATES, index=STATES.index(d["state"]) if d.get("state") in STATES else 0,
            key=f"state_{sample}")

        st.subheader("2 · Documents")
        u1, u2 = st.columns(2)
        gst_up = u1.file_uploader("GST certificate (PDF or photo)", type=["pdf", "png", "jpg", "jpeg"])
        chq_up = u2.file_uploader("Cancelled cheque (PDF or photo)", type=["pdf", "png", "jpg", "jpeg"])
        if sample != "Blank":
            st.caption("Sample documents are used if you don't upload your own.")
        submitted = st.form_submit_button("▶ Run onboarding", type="primary")

    if submitted:
        for k in ("gstin", "pan", "ifsc"):
            form[k] = form[k].strip().upper()
        gst_path = save_upload(gst_up) or (SAMPLES[sample] + "gst_certificate.pdf" if sample != "Blank" else None)
        chq_path = save_upload(chq_up) or (SAMPLES[sample] + "cancelled_cheque.pdf" if sample != "Blank" else None)

        st.subheader("3 · Live run")
        t0 = time.time()
        stages, final = [], None
        for r in run_pipeline(form, gst_path, chq_path, master()):
            if "decision" in r:
                final = r
                break
            stages.append(r)
            with st.status(f"{STAGE_ICON[r['status']]} {r['stage']}  ·  {r['seconds']}s",
                           state="error" if r["status"] == "fail" else "complete",
                           expanded=r["status"] != "pass"):
                for c in r["checks"]:
                    st.write(f"{CHECK_ICON[c['severity']]} {c['msg']}")
                if r.get("extracted"):
                    st.caption(f"Extracted by: {r['source']}")
                    st.json(r["extracted"], expanded=False)
            time.sleep(0.4)

        with st.spinner("Drafting communication..."):
            to, email, src = draft_email(form, final["decision"], final["reasons"], final["warnings"])
        secs = round(time.time() - t0, 1)
        case_id, attempt = record_run(form, stages, final, to, email, secs)
        status = get_case(case_id)["status"]

        st.subheader("4 · Decision")
        show_decision(final["decision"], final["reasons"])
        for w in final["warnings"]:
            st.info(f"🔵 {w}")
            
        score = final.get("risk", 0)
        band, color = risk_band(score)
        rc1, rc2 = st.columns([1, 4])
        rc1.metric("Risk score", f"{score}/100")
        with rc2:
            st.write("")
            st.badge(f"{band} risk", color=color)

        st.subheader("5 · Communication")
        st.caption(f"To: **{to}** · drafted by {src}")
        st.text_area("Email draft (editable before sending)", email, height=240)

        c1, c2 = st.columns([3, 1])
        c1.markdown(f"**Case {case_id}** · attempt {attempt} · {secs}s")
        with c2:
            badge(status)
        if attempt > 1:
            st.caption("Same GSTIN/PAN as an open case, so this was recorded as a resubmission.")
        st.session_state["open_case"] = case_id

# ---------- page: review inbox ----------
elif page == "inbox":
    ui.header("Review inbox", "Human sign-off on every escalation")
    st.caption("Escalated cases. Nothing is rejected without a human decision, and every decision is audited.")
    reviewer = st.session_state.get("reviewer", "").strip()
    queue = [c for c in cases_all if c["status"] == "Under review"]

    if not queue:
        st.success("Inbox zero. No cases need review right now.")
    for c in queue:
        case = get_case(c["case_id"])
        run = case["runs"][-1]
        cid = case["case_id"]
        with st.container(border=True):
            h1, h2 = st.columns([5, 1])
            h1.subheader(f"{cid} · {case['vendor']}")
            with h2:
                badge(case["status"])
            st.caption(f"GSTIN {case['gstin']} · attempt {run['attempt']} · {run['ts']}")
            st.markdown("**Red flags**\n" + "\n".join(f"- 🔴 {r}" for r in run["reasons"]))
            with st.expander("All check results"):
                for s in run["stages"]:
                    st.markdown(f"**{STAGE_ICON[s['status']]} {s['stage']}**")
                    for ch in s["checks"]:
                        st.write(f"{CHECK_ICON[ch['severity']]} {ch['msg']}")
            with st.expander("Escalation note sent to compliance"):
                st.text(run["email"])

            note = st.text_input("Decision note (required)", key=f"note_{cid}",
                                 placeholder="e.g. Called vendor, bank letter confirms account ownership")
            b = st.columns(3)
            for col, (act, label) in zip(b, [("approve", "✅ Approve"), ("reject", "⛔ Reject"),
                                             ("request_info", "📨 Request info from vendor")]):
                if col.button(label, key=f"{act}_{cid}", width="stretch"):
                    if not reviewer or not note.strip():
                        st.warning("Enter your name in the sidebar and a decision note. Every decision is audited.")
                    else:
                        review_action(cid, reviewer, act, note.strip())
                        st.toast(f"{cid}: {label} recorded")
                        st.rerun()

    waiting = [c for c in cases_all if c["status"] == "Awaiting vendor"]
    if waiting:
        st.subheader("⏳ Awaiting vendor response")
        st.dataframe(pd.DataFrame(waiting)[["case_id", "vendor", "gstin", "updated"]],
                     hide_index=True, width="stretch")

# ---------- page: cases ----------
elif page == "cases":
    ui.header("Vendor cases", "Full history and audit trail per vendor")
    if not cases_all:
        st.info("No cases yet.")
        st.stop()
    df = pd.DataFrame(cases_all)
    st.dataframe(df[["case_id", "vendor", "gstin", "status", "created", "updated"]]
                 .rename(columns=str.title), hide_index=True, width="stretch")

    ids = list(df["case_id"])
    default = ids.index(st.session_state["open_case"]) if st.session_state.get("open_case") in ids else 0
    cid = st.selectbox("Open case", ids, index=default,
                       format_func=lambda i: f"{i} · {df.loc[df.case_id == i, 'vendor'].item()}")
    case = get_case(cid)

    h1, h2 = st.columns([5, 1])
    h1.header(f"{cid} · {case['vendor']}")
    with h2:
        badge(case["status"])

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Attempts")
        tabs = st.tabs([f"Attempt {r['attempt']} · {r['decision']}" for r in case["runs"]])
        for tab, r in zip(tabs, case["runs"]):
            with tab:
                st.caption(f"{r['ts']} · {r['seconds']}s")
                show_decision(r["decision"], r["reasons"])
                for s in r["stages"]:
                    show_stage(s, expanded=s["status"] != "pass")
                st.caption(f"Communication to: **{r['recipient']}**")
                st.text_area("Email", r["email"], height=200, key=f"em_{r['id']}")
    with right:
        st.subheader("Audit trail")
        for e in case["events"]:
            icon = ACTOR_ICON.get(e["actor"], "🧑‍⚖️")
            st.markdown(f"{icon} **{e['action']}**  \n"
                        f"<span style='color:#6B7280;font-size:0.85em'>{e['ts']} · {e['actor']}</span>"
                        + (f"  \n{e['note']}" if e["note"] else ""), unsafe_allow_html=True)
            st.divider()

# ---------- page: dashboard ----------
else:
    ui.header("Dashboard", "Portfolio health and throughput")
    if st.button("▶ Run all sample vendors (batch)", type="primary"):
        prog = st.progress(0.0)
        for i, (name, folder) in enumerate(SAMPLES.items()):
            process_vendor(json.load(open(folder + "form_data.json")),
                           folder + "gst_certificate.pdf", folder + "cancelled_cheque.pdf")
            prog.progress((i + 1) / len(SAMPLES), text=f"Processed {name}")
        st.rerun()

    runs = list_runs()
    if not runs:
        st.info("No runs yet. Click the batch button above, or submit a vendor.")
        st.stop()
    cdf, rdf = pd.DataFrame(cases_all), pd.DataFrame(runs)
    sc = cdf["status"].value_counts()

    m = st.columns(5)
    m[0].metric("Vendor cases", len(cdf))
    m[1].metric("✅ Approved", int(sc.get("Approved", 0) + sc.get("Approved (reviewer)", 0)))
    m[2].metric("⏳ Awaiting vendor", int(sc.get("Awaiting vendor", 0)))
    m[3].metric("🧑‍⚖️ Under review", int(sc.get("Under review", 0)))
    m[4].metric("⛔ Rejected", int(sc.get("Rejected", 0)))
    
        # ----- business impact -----
    total = len(cdf)
    auto_approved = int((cdf["status"] == "Approved").sum())
    stp = round(100 * auto_approved / total) if total else 0
    risk_caught = sum(1 for rs in rdf["reasons"] for r in rs
                      if "already belongs" in r or "fraud" in r.lower())
    avg_s = rdf["seconds"].mean() if len(rdf) else 0
    hours_saved = round(total * (MANUAL_MIN - avg_s / 60) / 60, 1)

    st.write("")
    with st.container(border=True):
        st.subheader("Business impact")
        b = st.columns(4)
        b[0].metric("Straight-through rate", f"{stp}%",
                    help="Vendors auto-approved with no human review")
        b[1].metric("Avg decision time", f"{avg_s:.1f}s",
                    help=f"vs ~{MANUAL_MIN} min manual")
        b[2].metric("Reviewer hours saved", f"{hours_saved}h",
                    help=f"Assumes {MANUAL_MIN} min manual touch-time per vendor")
        b[3].metric("Risk cases caught", risk_caught,
                    help="Duplicate bank account / fraud signals blocked")
        st.caption(f"Based on {total} vendors processed. At {MANUAL_MIN} min manual touch-time per vendor, "
                   f"the same work would take ~{round(total * MANUAL_MIN / 60, 1)} reviewer-hours; "
                   "automated checks reduce that to seconds, leaving humans only the flagged cases.")
    st.write("")

    c1, c2 = st.columns([1, 2])
    with c1:
        st.subheader("Case status")
        st.bar_chart(sc, horizontal=True, color="#3B5BDB")
    with c2:
        st.subheader("Most common issues")
        issues = pd.Series([issue_label(r) for rs in rdf["reasons"] for r in rs])
        if len(issues):
            st.dataframe(issues.value_counts().rename("count"), width="stretch")
        else:
            st.caption("No issues found yet.")

    st.subheader("All pipeline runs")
    st.dataframe(rdf[["id", "case_id", "attempt", "ts", "vendor", "decision", "risk", "seconds"]]
                .rename(columns={"id": "Run", "case_id": "Case", "attempt": "Attempt", "ts": "Time",
                                    "vendor": "Vendor", "decision": "Auto-decision",
                                    "risk": "Risk", "seconds": "Secs"}),
                hide_index=True, width="stretch")    
  
    with st.expander("Admin"):
        if st.checkbox("I want to delete all cases and history"):
            if st.button("Clear everything"):
                clear_all()
                st.rerun()