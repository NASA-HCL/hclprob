# IT Ticket Assistant

An employee describes an IT issue in their own words. A support analyst sees its suggested priority, the most relevant solved tickets, and the resolution recorded in each source. The analyst can review a suggestion, escalate the issue, or save a verified fix for the next person. Built for the HCLTech AI Engineer hackathon.

## Run the app

Tested with Python 3.13. From the repository root on Windows, run:

```powershell
.\start.ps1
```

The launcher creates a Python environment under LocalAppData, installs the core dependencies and starts Streamlit. Open the local URL printed in the terminal. Alternatively, from an activated Python environment on Windows, macOS or Linux:

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

**Optional semantic search.** To run MiniLM on your CPU, use the same environment as the app:

```sh
python -m pip install -r semantic-requirements.txt
python -m tools.prepare_model
```

Restart the app after the first model download. The core search works offline with word matching and symptom rules. With MiniLM enabled, the app also compares the meaning of the reports. [Model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)

## Try a ticket

1. In **Report an issue**, enter “Cisco AnyConnect hangs when connecting from home. After 30 seconds it shows error 412.” Choose **One person**, **Blocked** and **Assisted**, then submit.
2. In **Analyst desk**, select the new ticket and click **Find relevant cases**. Inspect the match reasons and the source note for **INC-1007**. You can also find that incident by ID under **Solved cases**.
3. Expand **Source and analyst feedback** to record **Worked**, **Partly worked**, or **Did not work**. When you verify the outcome, enter the complete fix and choose **Resolve and save to history**. The resolved ticket becomes searchable.
4. Try “The office printer menu is in the wrong language.” On a fresh database this exercises the fallback. The analyst can investigate, escalate, or search again after the library changes.

## How it works

| Stage | Implementation |
| --- | --- |
| Intake and priority | Extract service and symptom clues from the message. Use affected users and work impact to suggest urgency. Missing inputs produce an **Urgency unknown** tag and the search proceeds. |
| Search | Compare the report with the title, description and symptoms of resolved tickets. Use service and diagnostic clues, TF-IDF word and phrase matching, and optionally MiniLM embeddings. |
| Evidence | Display up to three cases scoring at least 55/100. Each carries a source ID, the matching clues and the recorded fix. Possible duplicates of an open incident are flagged separately for analyst confirmation. |
| Feedback | Record the outcome per ticket and source. Worked and failed reviews adjust future scores by +2 or −2, with a combined limit of ±6. Analysts supply the confirmed resolution for new library entries. |
| Evaluation | Compare manual and assisted handling from submission to confirmed resolution. Export the local audit from the Evaluation view. |

The score gives up to 27 points for service, 40 for a shared diagnostic clue, and 33 for text similarity before feedback. For a known incoming service, candidates must match that service. These prototype weights describe the strength of the evidence. Estimating the probability of a successful fix requires independently verified outcomes.

If the service is unknown, two shared symptom clues can contribute 18 context points in place of the 27 service points. For example, a password change followed by repeated sign-in prompts can match both VPN and Email cases. The analyst can narrow the results by service before trying a fix.

## Project layout

```text
app.py                 Streamlit intake, analyst desk, solved cases and evaluation
ticket_assistant/      Triage, ranking, SQLite storage and ticket lifecycle
data/                  Starter history, standard-access incidents and held-out queries
tools/                 Reproducible evaluation and optional model download
tests/                 End-to-end Streamlit workflow tests
docs/EVALUATION.md     Measured results, worked examples, misses and limitations
start.ps1              Windows launcher
```

## Data and storage

A fresh run starts with **68 solved cases**: 16 fictional starter cases and 52 standard-access historical incidents. The five unresolved incident reports are held out for search checks. Three restricted records were excluded from the distributed data. Original `INC-...` identifiers link recommendations back to their source. Reopening the app preserves locally submitted tickets and analyst decisions.

SQLite creates `desk.sqlite3` in the project root on first use. Set `TICKET_DB` to another database path for a separate demo session. Each checkout has its own local database. The demo assumes a trusted local user and contains no role-based access controls.

## Tests and evaluation

Run these from the repository root in the app environment:

```sh
python -m unittest discover -s tests -v
python -m tools.evaluate
```

The UI tests use temporary databases. The evaluation uses an in-memory database and writes [the evaluation report](docs/EVALUATION.md). It checks 22 labelled reports and records ranked sources for five unresolved incidents. The report distinguishes retrieval runtime from human time to resolve. To measure the latter, rotate analysts between **Manual** and **Assisted** modes on comparable fresh cases, verify each resolution, and report the average time and completed case count for each mode.
