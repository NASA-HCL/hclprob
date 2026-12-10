import json
import os

import streamlit as st

from ticket_assistant.desk import analyze, create_ticket, database, duplicates, history, initialize, label, resolve, review
from ticket_assistant.engine import CUTOFF, SERVICES, display_title

st.set_page_config(page_title="IT Service Desk", layout="wide")


@st.cache_resource
def setup(path):
    with database(path) as db:
        initialize(db)
    return True


def intake(db):
    st.title("Report an IT issue")
    with st.form("report", clear_on_submit=False):
        detail = st.text_area("What happened?", placeholder="Describe the issue in your own words. Include any error message or recent change.", max_chars=6000)
        left, right = st.columns(2)
        scope = left.selectbox("Who is affected?", ["Unknown", "One person", "Multiple people"])
        impact = right.selectbox("Work impact", ["Unknown", "Blocked", "Workaround available"])
        site = st.text_input("Office or location (optional)", max_chars=120)
        mode = st.radio("Handling mode", ["Assisted", "Manual"], horizontal=True,
                        help="Manual mode lets the analyst look up history independently for the timing comparison.")
        if st.form_submit_button("Submit ticket", type="primary"):
            try:
                ticket = create_ticket(db,"",detail,scope,impact,site,mode)
                st.success(f"{label(ticket)} submitted. Open the analyst desk to review it.")
            except ValueError as error:
                st.error(str(error))


def show_matches(db, row):
    a = json.loads(row["assessment"])
    c1,c2 = st.columns(2)
    c1.metric("Priority", a["priority"])
    c1.caption(a["reason"])
    c2.metric("Service", a["service"])
    c2.caption(f'{a["category"]} · Classification confidence: {a["classification_confidence"]}')
    if a["priority"] == "Urgency unknown":
        st.info("Urgency information missing. Check who is affected and whether they can still work.")
    if not row["recommended"]:
        if row["status"] == "Resolved":
            st.caption("This ticket was resolved before requesting recommendations.")
            return
        if st.button("Find relevant cases",type="primary"):
            with st.spinner("Comparing ticket history…"):
                analyze(db,row["id"])
                db.commit()
            st.rerun()
        return
    st.subheader("Suggested fixes")
    matches = json.loads(row["matches"])
    if matches and a["service"] == "Unknown":
        services = sorted({match["service"] for match in matches})
        st.info("Which service is affected? Confirm it before trying a fix.")
        if len(services) > 1:
            selected_service = st.selectbox("Narrow suggested fixes by service", services,
                                            index=None, placeholder="Show all candidate services",
                                            key=f'match-service-{row["id"]}')
            if selected_service:
                matches = [match for match in matches if match["service"] == selected_service]
    if not matches:
        st.info("No reliable past fix found. Investigate or escalate, then record what resolved this ticket.")
        if row["status"] != "Resolved" and st.button("Search updated history"):
            with st.spinner("Checking the latest solved cases…"):
                analyze(db, row["id"], retry_empty=True)
                db.commit()
            st.rerun()
    for result in matches:
        with st.container(border=True):
            source = result["source"]
            st.markdown(f'**{result.get("external_id") or label(source)} · {result["title"]}**')
            st.caption(f'{result["service"]} · Match confidence {result["score"]}/100 · Evidence: {result["why"]}')
            st.write(result["excerpt"])
            with st.expander("Source and analyst feedback"):
                st.write(result["description"])
                if result.get("symptoms"):
                    st.write("Recorded symptoms: " + result["symptoms"])
                saved = db.execute("SELECT outcome,notes FROM feedback WHERE ticket=? AND source=?",
                                   (row["id"],source)).fetchone()
                if saved:
                    st.write(f'Last review: {saved["outcome"]}. {saved["notes"]}')
                if row["status"] != "Resolved":
                    outcomes = ["Worked","Partly worked","Did not work"]
                    with st.form(f'feedback-{row["id"]}-{source}'):
                        outcome = st.selectbox("Outcome",outcomes,index=outcomes.index(saved["outcome"]) if saved else None)
                        notes = st.text_area("Additional steps or conditions",value=saved["notes"] if saved else "")
                        if st.form_submit_button("Save feedback") and outcome:
                            review(db,row["id"],source,outcome,notes)
                            db.commit()
                            st.rerun()
    if matches:
        st.caption(f"Minimum match score {CUTOFF}/100. Scores indicate evidence strength.")


def library(db, prefix="history"):
    items = history(db)
    st.caption(f"{len(items)} resolved cases available")
    left,right = st.columns(2)
    service = left.selectbox("Filter by service",["All"] + sorted({i["service"] for i in items}),key=prefix+"service")
    query = right.text_input("Search historical tickets",key=prefix+"search").strip().lower()
    for item in items:
        details = item["details"]
        source = item["external_id"] or label(item["id"])
        text = " ".join([source,item["title"],item["description"],item["resolution"],*details.values()])
        if (service == "All" or service == item["service"]) and query in text.lower():
            with st.expander(f'{source} · {display_title(item)}'):
                st.write(item["description"])
                if details:
                    st.caption(f'{details["application"]} · {details["environment"]} · {details["priority"]}')
                    st.write("Recorded symptoms: " + details["symptoms"])
                st.write(item["resolution"])


def desk(db):
    st.title("Analyst desk")
    rows = db.execute("""SELECT * FROM tickets WHERE mode<>'Seed'
                         ORDER BY (status='Resolved'),created DESC""").fetchall()
    if not rows:
        st.info("The queue is empty. Submit a ticket from Report an issue.")
        return
    by_id = {r["id"]:r for r in rows}
    ticket = st.selectbox("Ticket",list(by_id),format_func=lambda i:f'{label(i)} · {display_title(by_id[i])} · {by_id[i]["status"]}')
    row = by_id[ticket]
    st.write(row["description"])
    st.caption(f'{row["mode"]} handling · Opened {row["created"]} UTC')
    if row["mode"] == "Assisted":
        show_matches(db,row)
        possible = duplicates(db,row)
        if row["duplicate_of"]:
            st.write("Linked incident: " + label(row["duplicate_of"]))
        elif possible and row["status"] != "Resolved":
            st.info("Possible same incident: same service and location, reported within 24 hours. Confirm the symptoms first.")
            for other in possible:
                if st.button(f'Link to {label(other["id"])} · {display_title(other)}'):
                    db.execute("UPDATE tickets SET duplicate_of=? WHERE id=?",(other["id"],ticket))
                    db.commit()
                    st.rerun()
    else:
        st.subheader("Manual history lookup")
        library(db,"manual")
    if row["status"] == "Resolved":
        st.success("Confirmed resolution: " + row["resolution"])
        return
    if row["status"] == "Open" and st.button("Escalate for human review"):
        db.execute("UPDATE tickets SET status='Escalated' WHERE id=? AND status='Open'",(ticket,))
        db.commit()
        st.rerun()
    st.subheader("Record the confirmed resolution")
    with st.form(f"close-{ticket}"):
        choices = list(SERVICES) + ["Unknown"]
        service = st.selectbox("Verified service",choices,index=choices.index(row["service"]))
        steps = st.text_area("What worked, and how did you verify it?")
        if st.form_submit_button("Resolve and save to history"):
            try:
                resolve(db,ticket,steps,service)
            except ValueError as error:
                st.error(str(error))
            else:
                db.commit()
                st.rerun()


def metrics(db):
    st.title("Resolution time")
    st.caption("Measured from submission to confirmed resolution. Times include analyst waiting and review. Seed cases are excluded.")
    grouped = db.execute("""SELECT mode,count(*) AS cases,
          round(avg((julianday(closed)-julianday(created))*86400),1) AS seconds
          FROM tickets WHERE closed IS NOT NULL AND mode<>'Seed' GROUP BY mode""").fetchall()
    by_mode = {r["mode"]:r for r in grouped}
    for col, mode in zip(st.columns(2),["Manual","Assisted"]):
        group = by_mode.get(mode)
        col.metric(mode+" mean time to resolve",f'{group["seconds"]} s' if group else "Awaiting cases")
        col.caption(f'{group["cases"] if group else 0} resolved tickets')
    st.subheader("Audit log")
    audit = [dict(r) for r in db.execute("SELECT * FROM tickets WHERE mode<>'Seed' ORDER BY id DESC")]
    if audit:
        st.download_button("Download ticket and feedback audit", json.dumps({"tickets":audit,"feedback":[dict(r) for r in db.execute("SELECT * FROM feedback")]},indent=2),"ticket-audit.json")


path = os.getenv("TICKET_DB")
setup(path)
view = st.sidebar.radio("IT Service Desk",["Report an issue","Analyst desk","Solved cases","Evaluation"])
st.sidebar.caption("Local hackathon prototype · IT incident library")
with database(path) as db:
    if view == "Report an issue":
        intake(db)
    elif view == "Analyst desk":
        desk(db)
    elif view == "Solved cases":
        st.title("Solved cases")
        library(db)
    else:
        metrics(db)
