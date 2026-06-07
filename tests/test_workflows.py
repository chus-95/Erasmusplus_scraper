import json
import os
import tempfile
import unittest
from pathlib import Path

from app.db import Database
from app.profile import load_profile
from app.workflows import LeadWorkflow, SyncWorkflow


class FakeErasmusClient:
    def __init__(self) -> None:
        self.downloaded_to: Path | None = None

    def build_search_payload(self, **kwargs):
        return {"from": kwargs.get("from_offset", 0), "project": {"projectStatus": kwargs.get("status")}}

    def iter_search_pages(self, payload, max_pages=None):
        yield {
            "total": 1,
            "projectDocuments": [
                {
                    "projectId": "3d59f135-4345-44d4-853e-14779ff5e9bf",
                    "projectName": "2024-2-IE01-KA152-YOU-000258443",
                    "projectTitle": "Ireland 2 Italy",
                    "projectCallYear": "2024",
                    "projectLevel2Label": "Learning Mobility of Individuals",
                    "projectLevel3Label": "Mobility of young people",
                    "projectTags": "Inclusion|Well-being",
                    "projectCoverage": "IE|IT",
                    "projectDescription": "Youth inclusion project.",
                    "coordinator": {"organisationName": "Foroige", "organisationCountry": "IE"},
                    "partners": [],
                }
            ],
        }

    def get_project_by_reference(self, reference):
        return {
            "projectDocuments": [
                {
                    "projectId": "3d59f135-4345-44d4-853e-14779ff5e9bf",
                    "projectName": reference,
                    "projectTitle": "Ireland 2 Italy",
                    "projectCoverage": "IE|IT",
                }
            ]
        }

    def get_project_card(self, project_id):
        return {
            "project": {
                "projectReference": "2024-2-IE01-KA152-YOU-000258443",
                "title": "Ireland 2 Italy",
                "nodeRef": "workspace://SpacesStore/3d59f135-4345-44d4-853e-14779ff5e9bf",
                "countries": "20000921|20000922",
                "reportSummaryObjectives": "Youth inclusion project.",
            },
            "coordinating": {"name": "Foroige", "country": "20000921"},
            "partners": [],
        }

    def download_project_pdf(self, node_ref, project_name, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"%PDF-1.4 fake")
        self.downloaded_to = destination
        return destination.stat().st_size


class WorkflowTests(unittest.TestCase):
    def test_sync_workflow_persists_scored_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            profile_path = root / "profile.json"
            profile_path.write_text(
                json.dumps(
                    {
                        "organisation": {"name": "Impact Lab", "country": "ES"},
                        "expertise": ["youth inclusion"],
                        "preferred_topics": ["Inclusion"],
                        "preferred_countries": ["IE"],
                        "preferred_action_types": ["Mobility of young people"],
                    }
                ),
                encoding="utf-8",
            )
            db = Database(root / "radar.sqlite3")
            db.init()
            workflow = SyncWorkflow(db, FakeErasmusClient(), load_profile(profile_path))

            result = workflow.run(call_year="2024", status="ongoing", max_pages=1)
            opportunity = db.get_opportunity("2024-2-IE01-KA152-YOU-000258443")

        self.assertEqual(result["total_seen"], 1)
        self.assertGreaterEqual(opportunity["score"], 50)
        self.assertEqual(opportunity["lead_status"], "new")

    def test_lead_workflow_marks_interesting_and_downloads_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = Database(root / "radar.sqlite3")
            db.init()
            client = FakeErasmusClient()
            workflow = LeadWorkflow(db, client, root / "downloads")

            result = workflow.mark_interesting("2024-2-IE01-KA152-YOU-000258443")
            opportunity = db.get_opportunity("2024-2-IE01-KA152-YOU-000258443")

            self.assertEqual(result["status"], "pdf_downloaded")
            self.assertTrue(Path(result["pdf_path"]).exists())
            self.assertEqual(opportunity["lead_status"], "pdf_downloaded")
            self.assertEqual(opportunity["pdf_path"], result["pdf_path"])
            self.assertEqual(opportunity["countries"], ["IE", "IT"])

    def test_lead_workflow_stores_paths_relative_to_current_app_root(self):
        previous_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            os.chdir(root)
            try:
                db = Database(root / "radar.sqlite3")
                db.init()
                workflow = LeadWorkflow(db, FakeErasmusClient(), root / "downloads")

                result = workflow.mark_interesting("2024-2-IE01-KA152-YOU-000258443")
                opportunity = db.get_opportunity("2024-2-IE01-KA152-YOU-000258443")

                self.assertEqual(result["pdf_path"], "downloads/2024-2-IE01-KA152-YOU-000258443/project-card.pdf")
                self.assertTrue((root / result["pdf_path"]).exists())
                self.assertEqual(opportunity["pdf_path"], result["pdf_path"])
            finally:
                os.chdir(previous_cwd)


if __name__ == "__main__":
    unittest.main()
