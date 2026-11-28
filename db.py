import sqlite3, json
from datetime import datetime
from zoneinfo import ZoneInfo

DB = "runs.db"


def _conn():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, vendor TEXT, gstin TEXT,
        decision TEXT, reasons TEXT, warnings TEXT, stages TEXT,
        recipient TEXT, email TEXT, seconds REAL)""")
    return c


def save_run(form, stages, final, recipient, email, seconds):
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO runs (ts, vendor, gstin, decision, reasons, warnings, stages, recipient, email, seconds) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (datetime.now(ZoneInfo("Asia/Kolkata")), form.get("legal_name"), form.get("gstin"),
             final["decision"], json.dumps(final["reasons"]), json.dumps(final["warnings"]),
             json.dumps(stages), recipient, email, seconds))
        return cur.lastrowid


def list_runs():
    with _conn() as c:
        c.row_factory = sqlite3.Row
        rows = c.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for k in ("reasons", "warnings", "stages"):
            d[k] = json.loads(d[k])
        out.append(d)
    return out

def clear_runs():
    with _conn() as c:
        c.execute("DELETE FROM runs")