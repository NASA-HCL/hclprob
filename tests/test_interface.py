"""Exercise the actual forms and reviewer controls in an isolated database."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from ticket_assistant.desk import ROOT, database, initialize


class AnalystWorkflowTest(unittest.TestCase):
    def test_password_loop_without_service(self):
        with tempfile.TemporaryDirectory() as tmp, patch("ticket_assistant.engine.encoder", return_value=None):
            path = str(Path(tmp) / "password.sqlite3")
            with patch.dict(os.environ, {"TICKET_DB": path}):
                app = AppTest.from_file(str(ROOT / "app.py")).run()
                app.text_area[0].input("I changed my password and now it's showing sign-in repeatedly")
                app.button[0].click().run()
                app.sidebar.radio[0].set_value("Analyst desk").run()
                next(b for b in app.button if b.label == "Find relevant cases").click().run()
                for source in ("IT-0001", "IT-0006"):
                    self.assertTrue(any(source in m.value for m in app.markdown))
                next(s for s in app.selectbox if s.label == "Narrow suggested fixes by service").select("Email").run()
                self.assertTrue(any("IT-0006" in m.value for m in app.markdown))
                self.assertFalse(any("IT-0001" in m.value for m in app.markdown))
                self.assertFalse(app.exception)

    def test_incident_library_and_recommendation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "incidents.sqlite3")
            with patch.dict(os.environ, {"TICKET_DB": path}):
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
                app.sidebar.radio[0].set_value("Solved cases").run()
                app.text_input[0].input("INC-1007").run()
                self.assertEqual(len(app.expander), 1)
                self.assertIn("INC-1007", app.expander[0].label)
                app.sidebar.radio[0].set_value("Report an issue").run()
                app.text_area[0].input("I’m working from home and Cisco AnyConnect gets stuck on "
                                       "“Establishing VPN session.” After about 30 seconds it shows error 412. "
                                       "My internet works, but I can’t access our internal tools. "
                                       "It’s just me, and I have no workaround.")
                app.button[0].click().run()
                app.sidebar.radio[0].set_value("Analyst desk").run()
                next(b for b in app.button if b.label == "Find relevant cases").click().run()
                self.assertFalse(app.exception)
                self.assertTrue(any("INC-1007" in m.value for m in app.markdown))
                with database(path) as db:
                    db.execute("""UPDATE tickets SET matches='[]',
                                  assessment=json_set(assessment,'$.symptoms',json('[]'))
                                  WHERE mode='Assisted'""")
                app.run()
                next(b for b in app.button if b.label == "Search updated history").click().run()
                self.assertFalse(app.exception)
                self.assertTrue(any("INC-1007" in m.value for m in app.markdown))
                with database(path) as db:
                    initialize(db)
                    self.assertEqual(db.execute("SELECT count(external_id) FROM tickets").fetchone()[0], 52)
                    self.assertEqual(db.execute("SELECT count(*) FROM tickets WHERE mode='Assisted'").fetchone()[0], 1)

    def test_submit_review_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "test.sqlite3")
            with patch.dict(os.environ, {"TICKET_DB": path}):
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
                self.assertFalse(app.exception)
                self.assertEqual([field.label for field in app.text_input], ["Office or location (optional)"])
                app.button[0].click().run()
                self.assertTrue(app.error)
                app.text_area[0].input("After a password reset the VPN keeps asking for credentials.")
                app.button[0].click().run()
                self.assertTrue(app.success)
                app.sidebar.radio[0].set_value("Analyst desk").run()
                self.assertFalse(app.exception)
                self.assertTrue(any("Urgency information missing" in box.value for box in app.info))
                next(b for b in app.button if b.label == "Find relevant cases").click().run()
                self.assertFalse(app.exception)
                self.assertTrue(any("IT-0001" in item.value for item in app.markdown))
                next(s for s in app.selectbox if s.label == "Outcome").select("Worked")
                next(b for b in app.button if b.label == "Save feedback").click().run()
                next(t for t in app.text_area if t.label.startswith("What worked")).input("Verified credentials and reconnected.")
                next(b for b in app.button if b.label == "Resolve and save to history").click().run()
                self.assertFalse(app.exception)
                self.assertTrue(any("Confirmed resolution" in item.value for item in app.success))
                app.sidebar.radio[0].set_value("Evaluation").run()
                self.assertFalse(app.exception)
                with database(path) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM feedback").fetchone()[0], 1)
                    self.assertEqual(db.execute("SELECT status FROM tickets WHERE mode='Assisted'").fetchone()[0], "Resolved")
                    row = db.execute("SELECT title,description FROM tickets WHERE mode='Assisted'").fetchone()
                    self.assertEqual(row["title"], "")
                    self.assertEqual(row["description"], "After a password reset the VPN keeps asking for credentials.")


if __name__ == "__main__":
    unittest.main()
