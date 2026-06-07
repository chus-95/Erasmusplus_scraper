import unittest

from app.profile import OrganisationProfile
from app.salto.models import TrainingOffer
from app.salto.scoring import score_training_offer


class SaltoScoringTests(unittest.TestCase):
    def test_score_rewards_profile_country_language_topics_and_expertise(self):
        profile = OrganisationProfile(
            person={"country": "ES", "role": "technology consultant"},
            languages=["English", "Spanish"],
            expertise=["digital safety", "gamified learning", "workshop facilitation"],
            target_groups=["young people", "youth workers"],
            preferred_topics=["Digital skills", "Non-formal and experiential learning"],
            support_needs=["application form support"],
        )
        offer = TrainingOffer(
            external_id="14515",
            title="How to Communicate Digital Related Threats",
            activity_type="Training Course",
            summary="A training course about digital safety, gamification and escape rooms for young people.",
            description="Participants create workshops for youth workers.",
            eligible_participant_groups=["Erasmus+ Youth Programme countries"],
            eligible_countries=["Spain", "Italy", "Portugal"],
            working_languages=["English"],
            recommended_for=["Youth workers", "Trainers"],
            application_deadline_date="2026-06-07",
        )

        score = score_training_offer(offer, profile)

        self.assertGreaterEqual(score.total, 80)
        self.assertIn("Eligible for ES", " ".join(score.reasons))
        self.assertIn("Language match", " ".join(score.reasons))
        self.assertIn("digital safety", " ".join(score.reasons).lower())
        self.assertEqual(score.warnings, [])

    def test_score_warns_when_country_or_language_do_not_match(self):
        profile = OrganisationProfile(person={"country": "ES"}, languages=["Spanish"], expertise=["well-being"])
        offer = TrainingOffer(
            external_id="14816",
            title="Mentoring in French language",
            activity_type="Training Course",
            eligible_countries=["France"],
            working_languages=["French"],
            recommended_for=["Mentors"],
        )

        score = score_training_offer(offer, profile)

        self.assertLess(score.total, 50)
        self.assertIn("Profile country ES is not clearly eligible", " ".join(score.warnings))
        self.assertIn("No language match", " ".join(score.warnings))

    def test_score_matches_first_aid_and_personal_development_language(self):
        profile = OrganisationProfile(
            person={"country": "ES", "role": "youth worker"},
            languages=["English"],
            expertise=["first aid and emergency preparedness", "personal and conscious development"],
            target_groups=["young people"],
            preferred_topics=["First aid and preparedness", "Personal development and wellbeing"],
            preferred_action_types=["Mobility of youth workers"],
        )
        offer = TrainingOffer(
            external_id="14901",
            title="Outdoor safety, emergency preparedness and self-awareness",
            activity_type="Training Course",
            summary="A practical training about first aid, crisis response, values and wellbeing for young people.",
            description="Participants learn preparedness methods and personal development tools.",
            eligible_participant_groups=["Erasmus+ Youth Programme countries"],
            working_languages=["English"],
            recommended_for=["Youth workers", "Trainers"],
            application_deadline_date="2026-09-30",
        )

        score = score_training_offer(offer, profile)

        self.assertGreaterEqual(score.total, 80)
        self.assertIn("First aid and preparedness", " ".join(score.reasons))
        self.assertIn("first aid and emergency preparedness", " ".join(score.reasons))

    def test_score_warns_about_age_and_specialised_for_whom(self):
        profile = OrganisationProfile(
            person={"country": "ES", "role": "technology consultant"},
            languages=["English"],
            expertise=["privacy and data protection"],
            preferred_topics=["First aid and preparedness"],
        )
        offer = TrainingOffer(
            external_id="14515",
            title="TOP: Trainers' workshop on preparedness",
            activity_type="Training Course",
            for_whom=(
                "Trainers working with ESC volunteers, project coordinators, mentors. "
                "Participants have to be at least 18 years old and are able to work in English."
            ),
            eligible_participant_groups=["Erasmus+ Youth Programme countries", "Partner Countries Neighbouring the EU"],
            working_languages=["English"],
            recommended_for=["Trainers", "Mentors", "Project coordinators"],
        )

        score = score_training_offer(offer, profile)

        self.assertIn("Requires participants to be at least 18; profile age is missing", " ".join(score.warnings))
        self.assertIn("For whom targets trainers, mentors or project coordinators", " ".join(score.warnings))
        self.assertIn("Eligible for ES", " ".join(score.reasons))
        self.assertIn("Language match", " ".join(score.reasons))


if __name__ == "__main__":
    unittest.main()
