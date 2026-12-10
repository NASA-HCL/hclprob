import csv
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ticket_assistant.engine import canonical_service, rank, signals, triage

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def label(ticket_id):
    return f"IT-{ticket_id:04d}"


@contextmanager
def database(path=None):
    conn = sqlite3.connect(path or ROOT / "desk.sqlite3", timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT NOT NULL,
            service TEXT NOT NULL, site TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
            mode TEXT NOT NULL, created TEXT, recommended TEXT, closed TEXT,
            assessment TEXT NOT NULL DEFAULT '{}', matches TEXT NOT NULL DEFAULT '[]',
            resolution TEXT NOT NULL DEFAULT '', duplicate_of INTEGER REFERENCES tickets(id)
        );
        CREATE TABLE IF NOT EXISTS feedback (
            ticket INTEGER REFERENCES tickets(id), source INTEGER REFERENCES tickets(id),
            outcome TEXT NOT NULL, notes TEXT NOT NULL, recorded TEXT NOT NULL,
            PRIMARY KEY(ticket, source)
        );
    """)
    db.execute("BEGIN IMMEDIATE")
    columns = {r["name"] for r in db.execute("PRAGMA table_info(tickets)")}
    if "external_id" not in columns:
        db.execute("ALTER TABLE tickets ADD COLUMN external_id TEXT")
    if "source_details" not in columns:
        db.execute("ALTER TABLE tickets ADD COLUMN source_details TEXT NOT NULL DEFAULT '{}'")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS tickets_external_id ON tickets(external_id)")
    if not db.execute("SELECT 1 FROM tickets WHERE mode='Seed' LIMIT 1").fetchone():
        with (DATA / "history.csv").open(encoding="utf-8", newline="") as file:
            db.executemany("""INSERT INTO tickets(title,description,service,resolution,status,mode)
                              VALUES(:title,:description,:service,:resolution,'Resolved','Seed')""",csv.DictReader(file))
    with (DATA / "incident_history.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if (row["access_level"] != "standard" or row["status"] != "Resolved"
                    or not row["resolution_notes"].strip()):
                continue
            details = {k: row[k] for k in ("affected_service", "symptoms", "application", "category",
                       "subcategory", "priority", "environment", "intent", "assignment_group", "handling_mode")}
            db.execute("""INSERT INTO tickets
                (external_id,title,description,service,created,closed,resolution,status,mode,source_details)
                SELECT ?,?,?,?,?,?,?,'Resolved','Seed',? WHERE NOT EXISTS
                (SELECT 1 FROM tickets WHERE external_id=?)""",
                (row["ticket_id"], row["title"], row["description"], canonical_service(row),
                 row["created_at"], row["resolved_at"], row["resolution_notes"], json.dumps(details), row["ticket_id"]))


def history(db):
    rows = [dict(r) for r in db.execute("SELECT * FROM tickets WHERE status='Resolved' AND resolution<>'' ORDER BY id")]
    for row in rows:
        row["details"] = json.loads(row.pop("source_details"))
    return rows


def create_ticket(db, title, description, scope, work, site, mode):
    title, description = title.strip(), description.strip()
    if not description:
        raise ValueError("Describe what happened before submitting the ticket.")
    a = triage(title, description, scope, work) if mode == "Assisted" else {}
    return db.execute("""INSERT INTO tickets(title,description,site,service,mode,status,created,assessment)
                         VALUES(?,?,?,?,?,'Open',?,?)""",
                      (title, description, site.strip(), a.get("service","Unknown"), mode, now(), json.dumps(a))).lastrowid


def analyze(db, ticket_id, *, retry_empty=False):
    row = db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if row["mode"] != "Assisted" or row["status"] == "Resolved":
        return
    if row["recommended"] and (not retry_empty or json.loads(row["matches"])):
        return
    votes = dict(db.execute("""SELECT source, SUM(CASE outcome WHEN 'Worked' THEN 2
                              WHEN 'Did not work' THEN -2 ELSE 0 END) FROM feedback GROUP BY source"""))
    assessment = json.loads(row["assessment"])
    assessment["symptoms"] = sorted(signals(row["title"] + " " + row["description"]))
    matches = rank(row["title"],row["description"],assessment,history(db),votes)
    db.execute("""UPDATE tickets SET matches=?, assessment=?, recommended=COALESCE(recommended, ?)
                  WHERE id=? AND (recommended IS NULL OR (? AND matches='[]')) AND status<>'Resolved'""",
               (json.dumps(matches),json.dumps(assessment),now(),ticket_id,retry_empty))


def duplicates(db, row):
    if not row["site"] or row["service"] == "Unknown":
        return []
    return db.execute("""SELECT id,title,description FROM tickets WHERE id<>? AND status<>'Resolved'
        AND service=? AND lower(site)=lower(?) AND abs(julianday(created)-julianday(?))<=1
        ORDER BY created DESC""",(row["id"],row["service"],row["site"],row["created"])).fetchall()


def review(db, ticket_id, source, outcome, notes):
    row = db.execute("SELECT status,matches FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if row["status"] == "Resolved" or source not in {m["source"] for m in json.loads(row["matches"])}:
        raise ValueError("Feedback requires an open ticket and a displayed source.")
    db.execute("""INSERT INTO feedback VALUES(?,?,?,?,?) ON CONFLICT(ticket,source) DO UPDATE SET
                  outcome=excluded.outcome,notes=excluded.notes,recorded=excluded.recorded""",
               (ticket_id,source,outcome,notes.strip(),now()))


def resolve(db, ticket_id, resolution, service):
    if not resolution.strip():
        raise ValueError("Enter the verified steps that resolved the issue.")
    db.execute("""UPDATE tickets SET status='Resolved',resolution=?,service=?,closed=?
                  WHERE id=? AND status<>'Resolved'""",(resolution.strip(),service,now(),ticket_id))
