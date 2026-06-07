import unittest

from app.ai.providers import NoneProvider
from app.chat.service import answer_chat
from app.profile import OrganisationProfile
from app.salto.models import TrainingOffer


class SaltoChatTests(unittest.TestCase):
    def test_chat_uses_training_offer_context_for_local_fallback(self):
        profile = OrganisationProfile(
            person={"name": "Alex", "country": "ES", "role": "technology consultant"},
            languages=["English", "Spanish"],
            expertise=["digital safety", "gamified learning"],
        )
        training = TrainingOffer(
            external_id="14515",
            title="How to Communicate Digital Related Threats",
            canonical_url="https://www.salto-youth.net/tools/european-training-calendar/training/how-to-communicate-digital-related-threats.14515/",
            activity_type="Training Course",
            application_deadline_date="2026-06-07",
            eligible_participant_groups=["Erasmus+ Youth Programme countries"],
            eligible_countries=["Spain", "Italy"],
            working_languages=["English"],
            for_whom="Participants have to be at least 18 years old and able to work in English.",
            participation_fee="No participation fee for selected participants.",
            accommodation_and_food="Accommodation and food are covered.",
            travel_reimbursement="Travel costs will be reimbursed by National Agencies.",
            application_url="https://www.salto-youth.net/tools/european-training-calendar/application-procedure/16128/",
        )

        response = answer_chat("Ayúdame a aplicar a este training", profile, None, NoneProvider(), training=training)

        self.assertIn("How to Communicate Digital Related Threats", response.answer)
        self.assertIn("2026-06-07", response.answer)
        self.assertIn("european-training-calendar/training/how-to-communicate-digital-related-threats.14515", response.answer)
        self.assertIn("application-procedure/16128", response.answer)
        self.assertIn("at least 18", response.answer)
        self.assertIn("No participation fee", response.answer)
        self.assertIn("Accommodation and food", response.answer)
        self.assertIn("Travel costs", response.answer)
        self.assertIn("14515", " ".join(response.sources))
        self.assertIn("application", " ".join(response.suggestions).lower())

    def test_chat_proposes_pathways_when_training_is_not_direct_fit_yet(self):
        profile = OrganisationProfile(
            person={"name": "Alex", "country": "ES", "role": "technology consultant"},
            languages=["English"],
            expertise=["privacy and data protection", "workshop facilitation"],
            preferred_topics=["First aid and preparedness"],
        )
        training = TrainingOffer(
            external_id="14515",
            title="TOP: Trainers' workshop on preparedness",
            canonical_url="https://www.salto-youth.net/tools/european-training-calendar/training/top-trainers-workshop-on-preparedness.14515/",
            activity_type="Training Course",
            for_whom=(
                "Trainers working with ESC volunteers, project coordinators, mentors. "
                "Participants have to be at least 18 years old and are able to work in English."
            ),
            eligible_participant_groups=["Erasmus+ Youth Programme countries", "Partner Countries Neighbouring the EU"],
            working_languages=["English"],
            recommended_for=["Trainers"],
            application_url="https://www.salto-youth.net/tools/european-training-calendar/application-procedure/16128/",
        )

        response = answer_chat("Este no es para mi? Dame alternativas reales", profile, None, NoneProvider(), training=training)

        self.assertIn("no parece un encaje directo", response.answer.lower())
        self.assertIn("Cuerpo Europeo de Solidaridad", response.answer)
        self.assertIn("https://youth.europa.eu/solidarity_es", response.answer)
        self.assertIn("18 a 30", response.answer)
        self.assertIn("European Solidarity Corps", response.answer)
        self.assertIn("organización", response.answer)
        self.assertIn("mentor", response.answer.lower())
        self.assertIn("National Agency", response.answer)
        self.assertIn("rutas alternativas", " ".join(response.suggestions).lower())

    def test_chat_lists_all_age_31_pathways(self):
        profile = OrganisationProfile(
            person={"name": "Alex", "country": "ES", "age": "31", "role": "technology consultant"},
            languages=["English"],
            expertise=["workshop facilitation"],
            preferred_topics=["First aid and preparedness"],
        )

        response = answer_chat(
            "Tengo 31 años y busco opciones de preparacionismo, primeros auxilios, ESC y youth exchanges",
            profile,
            None,
            NoneProvider(),
        )

        self.assertIn("SALTO Training Courses", response.answer)
        self.assertIn("European Solidarity Corps normal", response.answer)
        self.assertIn("European Solidarity Corps Humanitarian Aid", response.answer)
        self.assertIn("Youth Exchange como participante", response.answer)
        self.assertIn("Youth Exchange como group leader", response.answer)
        self.assertIn("18-30", response.answer)
        self.assertIn("hasta 35", response.answer)


if __name__ == "__main__":
    unittest.main()
