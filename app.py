import streamlit as st
import json, glob, os, time, tempfile
import pandas as pd
from pipeline import run_pipeline
from validators import load_vendor_master, STATE_CODES
from comms import draft_email
from db import save_run, list_runs, clear_runs

st.set_page_config(page_title="Vendor Onboarding Agent", page_icon="🏢", layout="wide")

SAMPLES = {os.path.basename(os.path.normpath(f)): f for f in sorted(glob.glob("test_data/*/"))}
STAGE_ICON = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
CHECK_ICON = {"pass": "✅", "fixable": "🟡", "warning": "🔵", "hard": "🔴"}
DECISION_STYLE = {"Approved": (st.success, "✅"), "Pending": (st.warning, "🟡"), "Rejected": (st.error, "⛔")}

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


def issue_label(msg):
    return next((v for k, v in ISSUE_LABELS if k in msg), msg[:50])


def process_vendor(form, gst_path, chq_path):
    t0 = time.time()
    res = list(run_pipeline(form, gst_path, chq_path, load_vendor_master()))
    stages, final = res[:-1], res[-1]
    to, email, _ = draft_email(form, final["decision"], final["reasons"], final["warnings"])
    save_run(form, stages, final, to, email, round(time.time() - t0, 1))

def save_upload(f):
    if f is None:
        return None
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.write(f.getvalue())
    tmp.close()
    return tmp.name


page = st.sidebar.radio("Navigate", ["New vendor", "Dashboard"])
st.sidebar.markdown("---")
st.sidebar.caption("**Legend**\n\n🔴 Hard fail → Rejected\n\n🟡 Fixable → Pending\n\n🔵 Warning only")

if page == "New vendor":
    st.title("🏢 Vendor Onboarding Agent")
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
            "State", STATES,
            index=STATES.index(d["state"]) if d.get("state") in STATES else 0,
            key=f"state_{sample}")

        st.subheader("2 · Documents")
        u1, u2 = st.columns(2)
        gst_up = u1.file_uploader("GST certificate (PDF)", type="pdf")
        chq_up = u2.file_uploader("Cancelled cheque (PDF)", type="pdf")
        if sample != "Blank":
            st.caption("Sample documents will be used if you don't upload your own.")

        submitted = st.form_submit_button("▶ Run onboarding", type="primary")

    if submitted:
        for k in ("gstin", "pan", "ifsc"):
            form[k] = form[k].strip().upper()
        gst_path = save_upload(gst_up) or (SAMPLES[sample] + "gst_certificate.pdf" if sample != "Blank" else None)
        chq_path = save_upload(chq_up) or (SAMPLES[sample] + "cancelled_cheque.pdf" if sample != "Blank" else None)

        st.subheader("3 · Live run")
        t0 = time.time()
        stages, final = [], None
        for r in run_pipeline(form, gst_path, chq_path, load_vendor_master()):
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
        run_id = save_run(form, stages, final, to, email, secs)

        st.subheader("4 · Decision")
        show, icon = DECISION_STYLE[final["decision"]]
        reasons = "\n".join(f"- {x}" for x in final["reasons"])
        show(f"{icon} **{final['decision']}**\n\n{reasons}")
        for w in final["warnings"]:
            st.info(f"🔵 {w}")

        st.subheader("5 · Communication")
        st.caption(f"To: **{to}** · drafted by {src}")
        st.text_area("Email draft (editable before sending)", email, height=260)
        st.caption(f"Run #{run_id} saved to history · {secs}s total")

else:
    st.title("📊 Dashboard")
    if st.button("▶ Run all sample vendors (batch)", type="primary"):
        prog = st.progress(0.0)
        for i, (name, folder) in enumerate(SAMPLES.items()):
            process_vendor(json.load(open(folder + "form_data.json")),
                           folder + "gst_certificate.pdf", folder + "cancelled_cheque.pdf")
            prog.progress((i + 1) / len(SAMPLES), text=f"Processed {name}")
        st.rerun()

    runs = list_runs()
    if not runs:
        st.info("No runs yet. Click the batch button above, or process a vendor on the New vendor page.")
        st.stop()
        
    df = pd.DataFrame(runs)
    n = len(df)
    counts = df["decision"].value_counts()

    m = st.columns(5)
    m[0].metric("Total runs", n)
    m[1].metric("✅ Approved", int(counts.get("Approved", 0)))
    m[2].metric("🟡 Pending", int(counts.get("Pending", 0)))
    m[3].metric("⛔ Rejected", int(counts.get("Rejected", 0)))
    m[4].metric("Avg time / vendor", f"{df['seconds'].mean():.1f}s")

    c1, c2 = st.columns([1, 2])
    with c1:
        st.subheader("Decisions")
        st.bar_chart(counts.reindex(["Approved", "Pending", "Rejected"]).fillna(0),
                     horizontal=True, color="#4C78A8")
    with c2:
        st.subheader("Most common issues")
        issues = pd.Series([issue_label(r) for rs in df["reasons"] for r in rs])
        if len(issues):
            st.dataframe(issues.value_counts().rename("count"), width="stretch")
        else:
            st.caption("No issues found yet.")

    st.subheader("Run history")
    f = st.multiselect("Filter by decision", ["Approved", "Pending", "Rejected"],
                       default=["Approved", "Pending", "Rejected"])
    view = df[df["decision"].isin(f)]
    st.dataframe(view[["id", "ts", "vendor", "gstin", "decision", "seconds"]]
                 .rename(columns={"id": "Run", "ts": "Time", "vendor": "Vendor",
                                  "gstin": "GSTIN", "decision": "Decision", "seconds": "Secs"}),
                 hide_index=True, width="stretch")

    st.subheader("Run details")
    pick = st.selectbox("Select a run", view["id"],
                        format_func=lambda i: f"#{i} · {df.loc[df.id == i, 'vendor'].item()} · "
                                              f"{df.loc[df.id == i, 'decision'].item()}")
    run = df[df.id == pick].iloc[0]
    show, icon = DECISION_STYLE[run["decision"]]
    show(f"{icon} **{run['decision']}**\n\n" + "\n".join(f"- {x}" for x in run["reasons"]))
    for s in run["stages"]:
        with st.expander(f"{STAGE_ICON[s['status']]} {s['stage']}"):
            for c in s["checks"]:
                st.write(f"{CHECK_ICON[c['severity']]} {c['msg']}")
    st.caption(f"Communication sent to: **{run['recipient']}**")
    st.text_area("Email", run["email"], height=220, key=f"email_{pick}")

    with st.expander("Admin"):
        if st.checkbox("I want to delete all run history"):
            if st.button("Clear history", type="secondary"):
                clear_runs()
                st.rerun()