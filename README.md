# VendorFlow — AI Vendor Onboarding Agent

Automates vendor onboarding from submission to approval: it reads the uploaded documents, runs compliance and fraud checks, decides, and drafts the right communication — while keeping a human in the loop for anything risky.

**Live demo:** https://vendor-onboard-akshat.streamlit.app
**Built for:** Zamp AI Solutions Analyst case study (PS-2)

---

## The problem

Finance teams onboard vendors manually: collecting a GST certificate and a cancelled cheque, cross-checking the GSTIN, PAN, and bank details, checking for duplicates and fraud, then creating the vendor in the master. It is slow, repetitive, and error-prone — and a single mistake (a duplicate bank account, a typo'd GSTIN) can mean a mispayment or a fraud loss.

VendorFlow does the checking in seconds and escalates only what genuinely needs a person.

## What it does

- **Reads documents with AI.** Gemini extracts structured data from the GST certificate and cancelled cheque (PDF or phone photo).
- **Validates deterministically.** Plain-Python rules check GSTIN format and check digit, PAN format, live IFSC lookup against the RBI register, PAN-in-GSTIN, state code, and entity type.
- **Catches fraud.** Duplicate bank account or GSTIN against the vendor master; approved vendors join the master so the system learns.
- **Cross-checks form vs documents.** Fuzzy name matching ("Pvt Ltd" = "Private Limited"); exact matching on numbers. Catches a cheque whose account number differs from the form.
- **Decides and explains.** Approved / Pending / Rejected, each with reasons.
- **Communicates.** Drafts a welcome email (approved), a fix-it email to the vendor (pending), or an internal escalation to compliance (rejected — the vendor is never told which check caught them).
- **Keeps humans in control.** Every rejection goes to a review inbox; a reviewer must approve/reject/request-info with a written note. Everything is audited.

## Decision flow

```mermaid
flowchart TD
    A[Vendor submission + documents] --> B[1. Intake & completeness]
    B --> C[2. Format & live registry validation]
    C --> D[3. Identity cross-checks]
    D --> E[4. AI document reading]
    E --> F[5. Risk & fraud checks]
    F --> G{Decision}
    G -->|Hard fail| H[Rejected → Compliance review]
    G -->|Fixable issue| I[Pending → Email vendor]
    G -->|All clear| J[Approved → Vendor master]
    H --> K[Human reviewer: approve / reject / request info]
    I --> L[Vendor resubmits] --> B
    K -->|approve| J
```

## Design decisions

- **AI extracts, rules decide.** The LLM only reads documents into structured data. Every pass/fail decision is made by deterministic Python, so decisions are explainable and reproducible — critical for compliance. The AI and the rules also cover each other's blind spots: the rules caught a duplicate bank account the AI couldn't see, and the AI caught a cheque that contradicted the form when the rules alone couldn't.
- **Fail safe, not open.** If the AI service is unavailable, the vendor is routed to manual review, never silently approved.
- **Human in the loop.** Nothing is rejected or approved on a risk flag without a reviewer's recorded decision.
- **Quota-resilient.** The AI layer tries a chain of models; if one hits its free-tier limit, it moves to the next. Sample documents are cached, so a reviewer trying the demo uses zero quota.

## Tech stack

- **Python** + **Streamlit** (UI, dashboard, review inbox)
- **Google Gemini** (document understanding, email drafting)
- **SQLite** (cases, runs, audit events)
- **rapidfuzz** (fuzzy name matching)
- **Razorpay IFSC API** (free live RBI branch lookup)
- **reportlab** (sample document generation)

## Run locally

```bash
python -m venv venv && venv\Scripts\activate   # Windows
pip install -r requirements.txt
# create a .env file with: GEMINI_API_KEY=your_key
python make_docs.py        # generate sample documents
streamlit run app.py
```

## Assumptions

- Buyer is a mid-size Indian company; most vendors are Indian (GSTIN/PAN/IFSC).
- Approved = safe to pay. Pending = fixable, tell the vendor. Rejected = hard fail or fraud, escalate to a human.
- Compliance and fraud decisions are never fully automatic.

## Limitations & next steps

- Free-tier AI quota limits daily volume; a paid key or a self-hosted OCR model removes this.
- IFSC lookup depends on a third-party API being reachable.
- A real deployment would send email through an actual provider and write to the real vendor master / ERP.

---

Built by Akshat Kumar.