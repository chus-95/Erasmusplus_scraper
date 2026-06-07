import json
import tempfile
import unittest
from pathlib import Path

from app.ai.providers import NoneProvider
from app.erasmus.models import Organisation, Project
from app.forms.service import draft_form_answers, extract_form_questions, strip_html_form_text
from app.profile import load_profile


class FormServiceTests(unittest.TestCase):
    def test_extract_form_questions_detects_required_fields(self):
        text = """
        Organisation name *
        Describe your organisation?
        What is your relevant Erasmus+ experience? (required)
        Website:
        """

        questions = extract_form_questions(text)

        labels = [question.label for question in questions]
        self.assertIn("Organisation name", labels)
        self.assertIn("Describe your organisation?", labels)
        self.assertIn("What is your relevant Erasmus+ experience?", labels)
        self.assertTrue(questions[0].required)
        self.assertTrue(questions[2].required)

    def test_strip_html_form_text_preserves_question_boundaries(self):
        text = strip_html_form_text(
            "<form><p>Organisation name *</p><div>Website:</div><label>Why are you a good partner?</label></form>"
        )

        questions = extract_form_questions(text)

        self.assertEqual(
            [question.label for question in questions],
            ["Organisation name", "Website", "Why are you a good partner?"],
        )

    def test_draft_form_answers_uses_profile_project_and_provider(self):
        questions = extract_form_questions("Organisation name *\nWhy are you a good partner?")
        project = Project(
            reference="2024-2-IE01-KA152-YOU-000258443",
            title="Ireland 2 Italy",
            action_type="Mobility of young people",
            topics=["Inclusion"],
            countries=["IE", "IT"],
            summary="Youth inclusion project.",
            coordinator=Organisation(name="Foroige", country="IE"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "organisation": {
                            "name": "Impact Lab",
                            "country": "ES",
                            "website": "https://impact.example",
                        },
                        "expertise": ["inclusion", "non-formal education"],
                        "target_groups": ["young people"],
                        "preferred_topics": ["Inclusion"],
                        "languages": ["English"],
                    }
                ),
                encoding="utf-8",
            )
            profile = load_profile(path)

        answers = draft_form_answers(questions, profile, project, NoneProvider())

        self.assertEqual(answers[0].answer, "Impact Lab")
        self.assertIn("Impact Lab", answers[1].answer)
        self.assertIn("Ireland 2 Italy", answers[1].answer)
        self.assertGreaterEqual(answers[1].confidence, 0.5)

    def test_draft_form_answers_warns_when_person_has_no_applicant_organisation(self):
        questions = extract_form_questions("Organisation name *\nWhy are you a good partner?")
        project = Project(reference="REF", title="Youth project", topics=["Inclusion"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(
                json.dumps(
                    {
                        "person": {"name": "Ada", "country": "ES", "email": "ada@example.org", "role": "young person"},
                        "expertise": ["inclusion"],
                        "preferred_topics": ["Inclusion"],
                    }
                ),
                encoding="utf-8",
            )
            profile = load_profile(path)

        answers = draft_form_answers(questions, profile, project, NoneProvider())

        self.assertEqual(answers[0].answer, "")
        self.assertTrue(answers[0].warnings)
        self.assertIn("Ada", answers[1].answer)


if __name__ == "__main__":
    unittest.main()
