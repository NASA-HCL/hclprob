import csv
import json
from statistics import median
from time import perf_counter

from ticket_assistant.desk import DATA, ROOT, analyze, create_ticket, database, duplicates, history, initialize, label, resolve, review
from ticket_assistant.engine import CUTOFF, encoder, rank, triage


def measure(db):
    examples = []
    library = history(db)
    with (DATA / "evaluation.csv").open(encoding="utf-8", newline="") as file:
        for case in csv.DictReader(file):
            start = perf_counter()
            message = f"{case['title']}. {case['description']}"
            result = triage("",message)
            matches = rank("",message,result,library)
            examples.append((case,result,matches,(perf_counter()-start)*1000))
    return examples


def lifecycle_check(db):
    def new(title, detail, mode="Assisted"):
        return create_ticket(db,"",f"{title}. {detail}","Multiple people","Blocked","Demo branch",mode)
    a = new("VPN outage","Everyone at this site lost remote access.")
    b = new("VPN outage at branch","Entire branch lost VPN access.")
    current = db.execute("SELECT * FROM tickets WHERE id=?", (b,)).fetchone()
    assert a in [r["id"] for r in duplicates(db,current)]
    analyze(db,b)
    before = db.execute("SELECT matches,recommended FROM tickets WHERE id=?", (b,)).fetchone()
    analyze(db,b)
    assert tuple(before) == tuple(db.execute("SELECT matches,recommended FROM tickets WHERE id=?", (b,)).fetchone())
    match = json.loads(before["matches"])[0]
    review(db,b,match["source"],"Partly worked","Gateway also needed checking.")
    review(db,b,match["source"],"Worked","Verified reconnect.")
    assert db.execute("SELECT COUNT(*) FROM feedback WHERE ticket=?", (b,)).fetchone()[0] == 1
    resolve(db,b,"Restored the gateway and verified with two callers.","VPN")
    assert b in [r["id"] for r in history(db)]
    manual = new("VPN incident","Staff cannot connect.","Manual")
    analyze(db,manual)
    assert db.execute("SELECT recommended FROM tickets WHERE id=?", (manual,)).fetchone()[0] is None
    resolve(db,manual,"Verified access after network service restoration.","VPN")


def incident_checks(db):
    library = history(db)
    results = []
    with (DATA / "incident_queries.csv").open(encoding="utf-8", newline="") as file:
        for case in csv.DictReader(file):
            message = " ".join([case["title"], case["description"], case["symptoms"]])
            matches = rank("", message, triage("", message), library)
            sources = [f"{m['external_id'] or label(m['source'])} ({m['score']})" for m in matches]
            results.append(f"| {case['ticket_id']} | {case['title']} | {', '.join(sources) or 'No reliable past fix'} |")
    return results


def report(rows, library_size, incidents):
    supported = [r for r in rows if int(r[0]["source"])]
    unsupported = [r for r in rows if not int(r[0]["source"])]
    def ids(matches):
        return [m["source"] for m in matches]
    lines = ["# Prototype evaluation", "", f"Model mode: {'lexical + semantic' if encoder() else 'lexical + structured evidence'}.",
             f"Data: {library_size} solved tickets and {len(rows)} separate, hand-labelled starter test reports. Threshold: {CUTOFF}/100. The test labels have not been independently validated.",
             "", "| Measure | Observed |", "|---|---|",
             f"| Service classification | {sum(a['service']==c['service'] for c,a,_,_ in rows)}/{len(rows)} |",
             f"| Priority matches expected label | {sum(a['priority']==c['priority'] for c,a,_,_ in rows)}/{len(rows)} |",
             f"| Expected case in top 3 | {sum(int(c['source']) in ids(m) for c,_,m,_ in supported)}/{len(supported)} supported queries |",
             f"| Withheld fixes for unsupported issues | {sum(not m for _,_,m,_ in unsupported)}/{len(unsupported)} |",
             f"| Median analysis time on this run | {median(r[3] for r in rows):.1f} ms |",
             "", "## Worked examples and observed outputs", "",
             "| Input | Predicted service / priority | Retrieved evidence (score and resolution) | Expected source |",
             "|---|---|---|---|"]
    for c,a,m,_ in rows:
        evidence = "<br>".join(f"{s.get('external_id') or label(s['source'])} ({s['score']}) {s['excerpt']}" for s in m) or "No reliable past fix"
        lines.append(f"| {c['title']}. {c['description']} | {a['service']} / {a['priority']} | {evidence} | {label(int(c['source'])) if int(c['source']) else 'None'} |")
    lines += ["", "## Five unresolved incident reports", "",
              "Only the title, description and symptoms are provided to the matcher. These reports are kept outside the library; the results below are candidate fixes without confirmed outcomes.",
              "", "| Input ID | Issue | Ranked sources (scores) |", "|---|---|---|", *incidents]
    errors = [c["title"] for c,a,m,_ in rows if a["service"]!=c["service"] or a["priority"]!=c["priority"]
              or (int(c["source"]) not in ids(m) if int(c["source"]) else bool(m))]
    lines += ["","## Limits and timing study","", "Observed mismatches on these measures: " + (", ".join(errors) or "none on this small set") + ".",
              "Top-three coverage can hide irrelevant extra results. Similarity is not a calibrated probability. Ambiguous phrasing, mixed-service reports and missing impact need human review.",
              "A human usefulness review and manual-versus-assisted resolution-time study are still needed. Runtime above measures search and classification only. See the README for the timed protocol."]
    (ROOT / "docs" / "EVALUATION.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines[:13]))


if __name__ == "__main__":
    with database(":memory:") as db:
        initialize(db)
        report(measure(db), len(history(db)), incident_checks(db))
        lifecycle_check(db)
    print("Ticket lifecycle checks passed.")
