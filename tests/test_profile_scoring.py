import json
import tempfile
import unittest
from pathlib import Path

from app.erasmus.models import Organisation, Project
from app.profile import load_profile, save_profile
from app.scoring.service import score_project


class ProfileScoringTests(unittest.TestCase):
    def test_load_profile_supports_json_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "organisation": {"name": "Impact Lab", "country": "ES"},
                        "expertise": ["inclusion", "youth work"],
                        "target_groups": ["young people"],
                        "preferred_topics": ["Inclusion", "Well-being"],
                        "preferred_countries": ["IE", "IT"],
                        "preferred_action_types": ["Mobility of young people"],
                        "languages": ["English", "Spanish"],
                    }
                ),
                encoding="utf-8",
            )

            profile = load_profile(path)

        self.assertEqual(profile.organisation["name"], "Impact Lab")
        self.assertEqual(profile.preferred_topics, ["Inclusion", "Well-being"])

    def test_load_profile_supports_person_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "person": {"name": "Ada", "country": "ES", "role": "youth worker"},
                        "expertise": ["inclusion"],
                        "preferred_topics": ["Inclusion"],
                    }
                ),
                encoding="utf-8",
            )

            profile = load_profile(path)

        self.assertEqual(profile.person["name"], "Ada")
        self.assertEqual(profile.person["country"], "ES")

    def test_save_profile_normalises_country_and_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.yaml"

            profile = save_profile(
                path,
                {
                    "organisation": {"name": "Impact Lab", "country": "es", "website": "https://example.org"},
                    "languages": "Spanish, English",
                    "preferred_countries": "es, it",
                    "expertise": ["inclusion"],
                },
            )

        self.assertEqual(profile.organisation["country"], "ES")
        self.assertEqual(profile.person["country"], "ES")
        self.assertEqual(profile.languages, ["Spanish", "English"])
        self.assertEqual(profile.preferred_countries, ["ES", "IT"])

    def test_score_project_rewards_topic_country_and_action_matches(self):
        project = Project(
            reference="2024-2-IE01-KA152-YOU-000258443",
            title="Ireland 2 Italy",
            call_year="2024",
            action_type="Mobility of young people",
            key_action="Learning Mobility of Individuals",
            topics=["Inclusion", "Physical and mental health, well-being"],
            countries=["IE", "IT"],
            summary="Youth inclusion and well-being exchange.",
            coordinator=Organisation(name="Foroige", country="IE"),
            partners=[Organisation(name="Youth4youth", country="IT")],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "organisation": {"name": "Impact Lab", "country": "ES"},
                        "expertise": ["youth inclusion", "well-being"],
                        "target_groups": ["young people"],
                        "preferred_topics": ["Inclusion", "well-being"],
                        "preferred_countries": ["IE", "IT"],
                        "preferred_action_types": ["Mobility of young people"],
                        "languages": ["English"],
                    }
                ),
                encoding="utf-8",
            )
            profile = load_profile(path)

        score = score_project(project, profile)

        self.assertGreaterEqual(score.total, 70)
        self.assertTrue(any("topic" in reason.lower() for reason in score.reasons))
        self.assertTrue(any("country" in reason.lower() for reason in score.reasons))
        self.assertTrue(any("action" in reason.lower() for reason in score.reasons))

    def test_score_project_uses_person_country_when_preferred_countries_empty(self):
        project = Project(
            reference="REF-ES",
            title="Spanish inclusion mobility",
            action_type="Mobility of young people",
            topics=["Inclusion"],
            countries=["ES", "IT"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "person": {"name": "Ada", "country": "ES", "role": "youth worker"},
                        "preferred_topics": ["Inclusion"],
                    }
                ),
                encoding="utf-8",
            )
            profile = load_profile(path)

        score = score_project(project, profile)

        self.assertTrue(any("country" in reason.lower() for reason in score.reasons))


if __name__ == "__main__":
    unittest.main()
