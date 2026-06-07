import json
import tempfile
import unittest
from pathlib import Path

from app.profile import load_profile
from app.profile_intake import profile_guidance_questions, profile_update_from_intake


class ProfileIntakeTests(unittest.TestCase):
    def test_profile_intake_updates_person_and_search_preferences(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(json.dumps({"person": {"name": ""}}), encoding="utf-8")
            profile = load_profile(path)

        update = profile_update_from_intake(
            "Me llamo Ada, soy de España, soy youth worker y busco inclusion, bienestar mental y digital. "
            "Necesito encontrar una organizacion para contactar.",
            profile,
        )

        self.assertEqual(update["person"]["name"], "Ada")
        self.assertEqual(update["person"]["country"], "ES")
        self.assertEqual(update["person"]["role"], "youth worker")
        self.assertIn("Inclusion", update["preferred_topics"])
        self.assertIn("find an eligible organisation to apply through", update["support_needs"])

    def test_profile_intake_structures_long_application_text(self):
        profile = load_profile_from_data({"person": {}, "expertise": []})
        text = (
            "Soy Alex, vivo principalmente en españa, Consultant in technology and conscious development. "
            "I am a software developer and project manager with a background in the energy sector, deeply interested "
            "in Artificial Intelligence and its applications. I have been developing workshops, both online and in person, "
            "aimed at helping people build safer, more intentional relationships with digital tools. "
            "I am in the process of developing a well-being app and I have faced challenges related to privacy and managing "
            "sensitive data. I want to learn gamification and escape rooms to engage young people in understanding digital "
            "safety concepts. I also work with coaching and mentoring, mental health, well-being, spiritual development, "
            "nature, trekking and environmental responsibility."
        )

        update = profile_update_from_intake(text, profile)

        self.assertEqual(update["person"]["name"], "Alex")
        self.assertEqual(update["person"]["country"], "ES")
        self.assertEqual(update["person"]["role"], "technology consultant")
        self.assertLessEqual(len(update["person"]["bio"]), 900)
        self.assertLessEqual(len(update["person"]["goals"]), 900)
        self.assertEqual(update["person"].get("availability", ""), "")
        self.assertIn("software development", update["expertise"])
        self.assertIn("project management", update["expertise"])
        self.assertIn("artificial intelligence", update["expertise"])
        self.assertIn("privacy and data protection", update["expertise"])
        self.assertIn("workshop facilitation", update["expertise"])
        self.assertIn("young people", update["target_groups"])
        self.assertIn("Digital skills", update["preferred_topics"])
        self.assertIn("Physical and mental health, well-being", update["preferred_topics"])
        self.assertIn("Privacy and digital safety", update["preferred_topics"])

    def test_profile_intake_detects_personal_development_and_first_aid_interests(self):
        profile = load_profile_from_data({"person": {"country": "ES"}, "languages": ["English"]})

        update = profile_update_from_intake(
            "Me interesan cursos sobre primeros auxilios, preparedness, desarrollo personal, "
            "well-being and conscious technology for young people.",
            profile,
        )

        self.assertIn("First aid and preparedness", update["preferred_topics"])
        self.assertIn("Personal development and wellbeing", update["preferred_topics"])
        self.assertIn("Physical and mental health, well-being", update["preferred_topics"])
        self.assertIn("first aid and emergency preparedness", update["expertise"])

    def test_profile_guidance_questions_focus_on_missing_matching_fields(self):
        profile = load_profile_from_data(
            {
                "person": {"name": "Alex", "country": "ES"},
                "languages": ["English"],
                "expertise": ["digital safety"],
                "preferred_topics": ["Personal development and wellbeing"],
            }
        )

        questions = profile_guidance_questions(profile)

        joined = " ".join(questions)
        self.assertIn("rol", joined.lower())
        self.assertIn("fechas", joined.lower())
        self.assertIn("primeros auxilios", joined.lower())


def load_profile_from_data(data):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "profile.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return load_profile(path)


if __name__ == "__main__":
    unittest.main()
