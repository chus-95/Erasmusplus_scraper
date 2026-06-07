import json
import tempfile
import unittest
from pathlib import Path

from app.ai.providers import NoneProvider
from app.chat.service import answer_chat
from app.erasmus.models import Organisation, Project
from app.profile import load_profile


class CaptureProvider:
    name = "capture"

    def __init__(self) -> None:
        self.context = None

    def generate(self, prompt, context):
        self.context = context
        return "captured"


class ChatServiceTests(unittest.TestCase):
    def test_chat_fallback_uses_profile_and_project_context(self):
        project = Project(
            reference="2024-2-IE01-KA152-YOU-000258443",
            title="Ireland 2 Italy",
            topics=["Inclusion of marginalised young people", "Physical and mental health, well-being"],
            countries=["IE", "IT"],
            coordinator=Organisation(name="Foroige", country="IE"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "organisation": {"name": "Impact Lab", "country": "ES", "website": "https://example.org"},
                        "expertise": ["inclusion", "non-formal education"],
                        "target_groups": ["young people"],
                    }
                ),
                encoding="utf-8",
            )
            profile = load_profile(path)

        response = answer_chat("Ayudame a rellenar el formulario", profile, project, NoneProvider())

        self.assertEqual(response.provider, "none")
        self.assertIn("Impact Lab", response.answer)
        self.assertIn("Ireland 2 Italy", response.answer)
        self.assertIn("profile.person", response.sources)
        self.assertIn("project.2024-2-IE01-KA152-YOU-000258443", response.sources)

    def test_chat_response_reports_missing_profile_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(json.dumps({"organisation": {"name": "Impact Lab"}}), encoding="utf-8")
            profile = load_profile(path)

        response = answer_chat("What data is missing?", profile, None, NoneProvider())

        self.assertIn("person.country", response.missing_fields)
        self.assertIn("person.email", response.missing_fields)
        self.assertIn("person.role", response.missing_fields)

    def test_chat_provider_context_is_compact(self):
        project = Project(
            reference="2024-2-IS01-KA220-YOU-000258443",
            title="Ireland 2 Italy",
            topics=["Inclusion"],
            countries=["IE", "IT"],
            summary="A" * 5000,
            coordinator=Organisation(name="Foroige", country="IE", raw={"large": "x" * 5000}),
            raw={"large": "x" * 5000},
        )
        form = {
            "id": 7,
            "reference": project.reference,
            "source_name": "sample.txt",
            "text": "B" * 5000,
            "questions_json": json.dumps([{"id": "q1", "label": "Organisation name", "required": True}]),
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps({"organisation": {"name": "Impact Lab", "country": "ES"}, "expertise": ["inclusion"]}),
                encoding="utf-8",
            )
            profile = load_profile(path)
        provider = CaptureProvider()

        response = answer_chat("Ayudame", profile, project, provider, form=form)

        self.assertEqual(response.answer, "captured")
        self.assertNotIn("raw", provider.context["project"])
        self.assertLessEqual(len(provider.context["project"]["summary"]), 1803)
        self.assertLessEqual(len(provider.context["form"]["text_excerpt"]), 1203)
        self.assertEqual(provider.context["form"]["questions"][0]["label"], "Organisation name")

    def test_chat_provider_context_compacts_long_profile_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "person": {
                            "name": "Alex",
                            "country": "ES",
                            "role": "technology consultant",
                            "bio": "A" * 12000,
                            "goals": "B" * 12000,
                        },
                        "expertise": ["digital safety", "well-being"],
                        "target_groups": ["young people"],
                    }
                ),
                encoding="utf-8",
            )
            profile = load_profile(path)
        provider = CaptureProvider()

        answer_chat("Ayudame con mi perfil", profile, None, provider)

        person = provider.context["profile"]["person"]
        self.assertLessEqual(len(person["bio"]), 903)
        self.assertLessEqual(len(person["goals"]), 903)
        self.assertLessEqual(len(json.dumps(provider.context, ensure_ascii=False)), 5000)


if __name__ == "__main__":
    unittest.main()
