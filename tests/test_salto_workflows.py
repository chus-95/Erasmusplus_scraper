import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.db import Database
from app.profile import OrganisationProfile
from app.salto.models import TrainingOffer, TrainingPage
from app.workflows import SaltoSyncWorkflow


class FakeSaltoClient:
    def __init__(self) -> None:
        self.detail_calls = 0
        self.filters = []

    def iter_training_pages(self, filters=None, max_pages=None, page_size=10):
        self.filters.append(filters)
        yield TrainingPage(
            total=1,
            next_offset=None,
            offers=[
                TrainingOffer(
                    external_id="14515",
                    title="How to Communicate Digital Related Threats",
                    canonical_url="https://www.salto-youth.net/tools/european-training-calendar/training/how-to-communicate-digital-related-threats.14515/",
                    activity_type="Training Course",
                    summary="Digital safety and gamification for young people.",
                    eligible_participant_groups=["Erasmus+ Youth Programme countries"],
                    eligible_countries=["Spain", "Italy"],
                    working_languages=["English"],
                )
            ],
        )

    def get_training_detail(self, offer):
        self.detail_calls += 1
        enriched = offer.merged_with(
            TrainingOffer(
                external_id=offer.external_id,
                description="Detailed objectives for youth workers and trainers.",
                participant_count=22,
                organiser="SALTO EECA",
                for_whom="Participants have to be at least 18 years old and able to work in English.",
                participation_fee="No participation fee.",
                accommodation_and_food="Accommodation and food are covered.",
                travel_reimbursement="Travel costs are reimbursed by National Agencies.",
                application_url="https://www.salto-youth.net/tools/european-training-calendar/application-procedure/16128/",
            )
        )
        return enriched


class SaltoWorkflowTests(unittest.TestCase):
    def test_salto_sync_persists_detail_scores_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "radar.sqlite3")
            db.init()
            client = FakeSaltoClient()
            profile = OrganisationProfile(
                person={"country": "ES"},
                languages=["English"],
                expertise=["digital safety"],
                target_groups=["young people"],
            )
            workflow = SaltoSyncWorkflow(db, client, profile)

            first = workflow.run(max_pages=1, page_size=10, fetch_details=True)
            second = workflow.run(max_pages=1, page_size=10, fetch_details=True)
            offer = db.get_training_offer("14515")
            offers = db.list_training_offers(limit=10)

        self.assertEqual(first["total_seen"], 1)
        self.assertEqual(second["total_seen"], 1)
        self.assertEqual(client.detail_calls, 2)
        self.assertEqual(len(offers), 1)
        self.assertEqual(offer["title"], "How to Communicate Digital Related Threats")
        self.assertEqual(offer["participant_count"], 22)
        self.assertIn("at least 18", offer["for_whom"])
        self.assertEqual(offer["participation_fee"], "No participation fee.")
        self.assertEqual(offer["accommodation_and_food"], "Accommodation and food are covered.")
        self.assertEqual(offer["travel_reimbursement"], "Travel costs are reimbursed by National Agencies.")
        self.assertEqual(offer["application_status"], "new")
        self.assertGreaterEqual(offer["score"], 50)
        self.assertIn("digital safety", " ".join(offer["reasons"]).lower())
        self.assertEqual(client.filters[0].deadline_after, date.today().isoformat())


if __name__ == "__main__":
    unittest.main()
