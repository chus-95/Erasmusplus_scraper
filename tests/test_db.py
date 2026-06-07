import os
import tempfile
import unittest
from pathlib import Path

from app.db import Database
from app.erasmus.models import Organisation, Project
from app.scoring.service import ScoreResult


class DatabaseTests(unittest.TestCase):
    def test_database_persists_project_status_score_and_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "radar.sqlite3")
            db.init()
            project = Project(
                reference="2024-2-IE01-KA152-YOU-000258443",
                title="Ireland 2 Italy",
                call_year="2024",
                action_type="Mobility of young people",
                topics=["Inclusion"],
                countries=["IE", "IT"],
                summary="Youth inclusion project.",
                coordinator=Organisation(name="Foroige", country="IE"),
            )

            db.upsert_project(project)
            db.save_score(project.reference, ScoreResult(total=82, reasons=["Topic match"], warnings=[]))
            db.set_lead_status(project.reference, "interesting")
            db.save_pdf(project.reference, "/downloads/project-card.pdf", 39154)
            row = db.get_opportunity(project.reference)

        self.assertEqual(row["reference"], "2024-2-IE01-KA152-YOU-000258443")
        self.assertEqual(row["lead_status"], "interesting")
        self.assertEqual(row["score"], 82)
        self.assertEqual(row["pdf_path"], "/downloads/project-card.pdf")

    def test_database_displays_pdf_paths_relative_to_app_root(self):
        previous_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chdir(root)
            try:
                db = Database(root / "radar.sqlite3")
                db.init()
                project = Project(reference="REF-1", title="Demo")
                pdf_path = root / "downloads" / "REF-1" / "project-card.pdf"

                db.upsert_project(project)
                db.save_pdf(project.reference, str(pdf_path), 100)
                row = db.get_opportunity(project.reference)

                self.assertEqual(row["pdf_path"], "downloads/REF-1/project-card.pdf")
            finally:
                os.chdir(previous_cwd)

    def test_database_summary_counts_projects_pdfs_forms_and_topics(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "radar.sqlite3")
            db.init()
            db.upsert_project(Project(reference="REF-1", title="One", topics=["Inclusion"], countries=["ES"]))
            db.upsert_project(Project(reference="REF-2", title="Two", topics=["Inclusion", "Digital"], countries=["IT"]))
            db.save_score("REF-1", ScoreResult(total=80, reasons=[], warnings=[]))
            db.save_score("REF-2", ScoreResult(total=40, reasons=[], warnings=[]))
            db.save_pdf("REF-1", "downloads/REF-1/project-card.pdf", 100)
            db.save_form("REF-1", "form.txt", "Organisation name *", [{"id": "q1", "label": "Organisation name"}])

            summary = db.dashboard_summary()

        self.assertEqual(summary["projects"], 2)
        self.assertEqual(summary["strong_matches"], 1)
        self.assertEqual(summary["pdfs"], 1)
        self.assertEqual(summary["forms"], 1)
        self.assertEqual(summary["top_topics"][0]["name"], "Inclusion")

    def test_list_opportunities_hides_closed_projects_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "radar.sqlite3")
            db.init()
            db.upsert_project(Project(reference="OPEN", title="Open", status="ongoing"))
            db.upsert_project(Project(reference="CLOSED", title="Closed", status="FINALIZED"))
            db.save_score("OPEN", ScoreResult(total=70, reasons=[], warnings=[]))
            db.save_score("CLOSED", ScoreResult(total=90, reasons=[], warnings=[]))

            visible = db.list_opportunities()
            all_projects = db.list_opportunities(include_closed=True)

        self.assertEqual([item["reference"] for item in visible], ["OPEN"])
        self.assertEqual({item["reference"] for item in all_projects}, {"OPEN", "CLOSED"})


if __name__ == "__main__":
    unittest.main()
