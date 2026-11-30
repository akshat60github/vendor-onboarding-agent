import sqlite3, json
from datetime import datetime
from zoneinfo import ZoneInfo

DB = "runs.db"
IST = ZoneInfo("Asia/Kolkata")
STATUS_FROM_DECISION = {"Approved": "Approved", "Pending": "Awaiting vendor",
                        "Rejected": "Under review"}


def now():
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")


def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS cases (
        case_id TEXT PRIMARY KEY, vendor TEXT, gstin TEXT, pan TEXT,
        status TEXT, created TEXT, updated TEXT);
    CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, attempt INTEGER, ts TEXT,
        form TEXT, decision TEXT, reasons TEXT, warnings TEXT, stages TEXT,
        recipient TEXT, email TEXT, seconds REAL, risk INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, ts TEXT,
        actor TEXT, action TEXT, note TEXT);
    """)
    try:
        c.execute("ALTER TABLE runs ADD COLUMN risk INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    return c


def _event(c, case_id, actor, action, note=""):
    c.execute("INSERT INTO events (case_id, ts, actor, action, note) VALUES (?,?,?,?,?)",
              (case_id, now(), actor, action, note))


def _find_open_case(c, gstin, pan):
    """A resubmission = same GSTIN or PAN on a case that isn't finally closed."""
    return c.execute(
        "SELECT * FROM cases WHERE (gstin=? OR pan=?) AND status IN ('Awaiting vendor','Under review') "
        "ORDER BY created DESC LIMIT 1", (gstin, pan)).fetchone()


def record_run(form, stages, final, recipient, email, seconds):
    """Saves a pipeline run, creating or updating the vendor case. Returns (case_id, attempt)."""
    with _conn() as c:
        case = _find_open_case(c, form.get("gstin"), form.get("pan"))
        if case:
            case_id = case["case_id"]
            attempt = c.execute("SELECT COUNT(*) FROM runs WHERE case_id=?", (case_id,)).fetchone()[0] + 1
            _event(c, case_id, "vendor", "Resubmitted", f"Attempt {attempt}")
        else:
            n = c.execute("SELECT COUNT(*) FROM cases").fetchone()[0] + 1
            case_id, attempt = f"VND-{n:04d}", 1
            c.execute("INSERT INTO cases VALUES (?,?,?,?,?,?,?)",
                      (case_id, form.get("legal_name"), form.get("gstin"), form.get("pan"),
                       "", now(), now()))
            _event(c, case_id, "vendor", "Submitted", form.get("legal_name", ""))

        c.execute("INSERT INTO runs (case_id, attempt, ts, form, decision, reasons, warnings, stages, "
                "recipient, email, seconds, risk) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (case_id, attempt, now(), json.dumps(form), final["decision"],
                 json.dumps(final["reasons"]), json.dumps(final["warnings"]),
                 json.dumps(stages), recipient, email, seconds, final.get("risk", 0)))
      
        status = STATUS_FROM_DECISION[final["decision"]]
        c.execute("UPDATE cases SET status=?, updated=?, vendor=? WHERE case_id=?",
                  (status, now(), form.get("legal_name"), case_id))
        _event(c, case_id, "system", f"Auto-decision: {final['decision']}",
               "; ".join(final["reasons"]) or "All checks passed")
        _event(c, case_id, "system", "Communication drafted", f"To: {recipient}")
        return case_id, attempt


REVIEW_ACTIONS = {"approve": "Approved (reviewer)", "reject": "Rejected",
                  "request_info": "Awaiting vendor"}


def review_action(case_id, reviewer, action, note):
    with _conn() as c:
        c.execute("UPDATE cases SET status=?, updated=? WHERE case_id=?",
                  (REVIEW_ACTIONS[action], now(), case_id))
        _event(c, case_id, f"reviewer: {reviewer}", f"Review: {action.replace('_', ' ')}", note)


def _rows(c, sql, args=()):
    out = []
    for r in c.execute(sql, args).fetchall():
        d = dict(r)
        for k in ("form", "reasons", "warnings", "stages"):
            if k in d and d[k]:
                d[k] = json.loads(d[k])
        out.append(d)
    return out


def list_cases():
    with _conn() as c:
        return _rows(c, "SELECT * FROM cases ORDER BY updated DESC")


def get_case(case_id):
    with _conn() as c:
        case = dict(c.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone())
        case["runs"] = _rows(c, "SELECT * FROM runs WHERE case_id=? ORDER BY attempt", (case_id,))
        case["events"] = _rows(c, "SELECT * FROM events WHERE case_id=? ORDER BY id", (case_id,))
        return case


def list_runs():
    with _conn() as c:
        return _rows(c, "SELECT r.*, c.vendor, c.gstin, c.status FROM runs r "
                        "JOIN cases c ON r.case_id=c.case_id ORDER BY r.id DESC")


def approved_vendors():
    """Approved vendors join the vendor master, so future duplicates are caught against them too."""
    with _conn() as c:
        rows = _rows(c, "SELECT c.case_id, r.form FROM cases c JOIN runs r ON r.case_id=c.case_id "
                        "WHERE c.status LIKE 'Approved%' AND r.id=(SELECT MAX(id) FROM runs WHERE case_id=c.case_id)")
    return [{"vendor_id": r["case_id"], "legal_name": r["form"]["legal_name"],
             "gstin": r["form"]["gstin"], "bank_account": r["form"]["bank_account"]} for r in rows]


def clear_all():
    with _conn() as c:
        c.executescript("DELETE FROM cases; DELETE FROM runs; DELETE FROM events;")