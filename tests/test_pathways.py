import unittest

from app.pathways import evaluate_participation_pathways
from app.profile import OrganisationProfile
from app.salto.models import TrainingOffer


class PathwayTests(unittest.TestCase):
    def test_age_31_keeps_adult_routes_and_warns_about_youth_limits(self):
        profile = OrganisationProfile(
            person={"name": "Alex", "country": "ES", "age": "31", "role": "technology consultant"},
            languages=["English"],
            expertise=["workshop facilitation", "privacy and data protection"],
            preferred_topics=["First aid and preparedness"],
        )

        pathways = evaluate_participation_pathways(profile)
        by_id = {pathway.id: pathway for pathway in pathways}

        self.assertEqual(by_id["salto_training_courses"].status, "possible")
        self.assertIn("sin límite superior general", by_id["salto_training_courses"].reason)
        self.assertEqual(by_id["esc_volunteering"].status, "not_primary")
        self.assertIn("18-30", by_id["esc_volunteering"].age_rule)
        self.assertEqual(by_id["esc_humanitarian_aid"].status, "possible")
        self.assertIn("hasta 35", by_id["esc_humanitarian_aid"].age_rule)
        self.assertEqual(by_id["youth_exchange_participant"].status, "not_primary")
        self.assertEqual(by_id["youth_exchange_group_leader"].status, "possible")

    def test_specialised_training_adds_bridge_route(self):
        profile = OrganisationProfile(
            person={"country": "ES", "age": "31", "role": "technology consultant"},
            languages=["English"],
            expertise=["privacy and data protection"],
            preferred_topics=["First aid and preparedness"],
        )
        training = TrainingOffer(
            external_id="14515",
            title="TOP: Trainers' workshop on preparedness",
            for_whom="Trainers working with ESC volunteers, project coordinators, mentors.",
            recommended_for=["Trainers"],
        )

        pathways = evaluate_participation_pathways(profile, training=training)
        bridge = next(pathway for pathway in pathways if pathway.id == "trainer_mentor_bridge")

        self.assertEqual(bridge.status, "build_profile")
        self.assertIn("Cuerpo Europeo de Solidaridad", bridge.actions[0])
        self.assertIn("mentor", " ".join(bridge.actions).lower())

    def test_age_limited_routes_do_not_include_irrelevant_conditional_actions(self):
        profile = OrganisationProfile(
            person={"country": "ES", "age": "32", "role": "technology consultant"},
            expertise=["workshop facilitation"],
        )

        pathways = evaluate_participation_pathways(profile)
        by_id = {pathway.id: pathway for pathway in pathways}
        youth_participant = by_id["youth_exchange_participant"]
        youth_leader = by_id["youth_exchange_group_leader"]

        self.assertIn("Con 32", youth_participant.reason)
        self.assertNotIn("Con 31", youth_participant.reason)
        self.assertNotIn("Si estás dentro de edad", " ".join(youth_participant.actions))
        self.assertNotIn("Si superas 30", " ".join(youth_participant.actions))
        self.assertIn("group leader", " ".join(youth_participant.actions))
        self.assertIn("Con 32", youth_leader.reason)


if __name__ == "__main__":
    unittest.main()
