import unittest

from app.salto.discovery import salto_lookup_query_from_message, select_best_training_offer
from app.salto.models import TrainingOffer


class SaltoDiscoveryTests(unittest.TestCase):
    def test_extracts_course_name_from_natural_message(self):
        query = salto_lookup_query_from_message(
            "Búscame en internet TOP: Trainers' workshop on preparedness y dime si es para mí."
        )

        self.assertEqual(query, "TOP: Trainers' workshop on preparedness")

    def test_extracts_quoted_course_name(self):
        query = salto_lookup_query_from_message('Analiza el training "Digital Wellbeing for Youth Workers" y dame alternativas.')

        self.assertEqual(query, "Digital Wellbeing for Youth Workers")

    def test_selects_best_training_offer_by_title_overlap(self):
        offers = [
            TrainingOffer(external_id="1", title="Outdoor leadership for youth workers"),
            TrainingOffer(external_id="14515", title="TOP: Trainers' workshop on preparedness"),
        ]

        selected = select_best_training_offer("TOP Trainers workshop preparedness", offers)

        self.assertIsNotNone(selected)
        self.assertEqual(selected.external_id, "14515")


if __name__ == "__main__":
    unittest.main()
