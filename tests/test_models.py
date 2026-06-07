import unittest

from app.erasmus.models import normalize_project_card, normalize_project_document


class ErasmusModelTests(unittest.TestCase):
    def test_normalize_project_document_extracts_search_fields(self):
        raw = {
            "projectId": "3d59f135-4345-44d4-853e-14779ff5e9bf",
            "projectName": "2024-2-IE01-KA152-YOU-000258443",
            "projectTitle": "Ireland 2 Italy",
            "projectCallYear": "2024",
            "projectLevel2Label": "Learning Mobility of Individuals",
            "projectLevel3Label": "Mobility of young people",
            "projectTags": "Inclusion|Well-being",
            "projectCoverage": "IE|IT",
            "projectGrantedEuAmount": 37543.0,
            "projectStartDate": "2024-07-31T22:00:00.000+0000",
            "projectEndDate": "2026-07-30T22:00:00.000+0000",
            "projectDescription": "Short summary",
            "coordinator": {
                "organisationName": "Foroige",
                "organisationCountry": "IE",
                "organisationWebsite": "www.foroige.ie",
            },
            "partners": [
                {
                    "organisationName": "Youth4youth",
                    "organisationCountry": "IT",
                    "organisationWebsite": "www.youth4youth.it",
                }
            ],
        }

        project = normalize_project_document(raw)

        self.assertEqual(project.reference, "2024-2-IE01-KA152-YOU-000258443")
        self.assertEqual(project.title, "Ireland 2 Italy")
        self.assertEqual(project.topics, ["Inclusion", "Well-being"])
        self.assertEqual(project.countries, ["IE", "IT"])
        self.assertEqual(project.coordinator.name, "Foroige")
        self.assertEqual(project.partners[0].country, "IT")

    def test_normalize_project_card_extracts_node_ref_and_contact_details(self):
        raw = {
            "project": {
                "projectReference": "2024-2-IE01-KA152-YOU-000258443",
                "title": "Ireland 2 Italy",
                "nodeRef": "workspace://SpacesStore/3d59f135-4345-44d4-853e-14779ff5e9bf",
                "countries": "20000921|IT",
                "reportSummaryObjectives": "Objectives text",
                "reportSummaryImplementation": "Implementation text",
                "reportSummaryResults": "Results text",
            },
            "coordinating": {
                "name": "Foroige",
                "pic": "E10200379",
                "country": "IE",
                "region": "Dublin",
                "website": "www.foroige.ie",
                "phone": "+35316301560",
                "address": "Block 12D Joyce Way, D12 Y0A6 Parkwest",
            },
            "partners": [
                {
                    "name": "Youth4youth",
                    "pic": "E10165609",
                    "country": "IT",
                    "region": "Piemonte",
                    "phone": "+393921476800",
                    "address": "via Brusaporcello, 8, 12012 Boves",
                }
            ],
        }

        project = normalize_project_card(raw)

        self.assertEqual(project.node_ref, "workspace://SpacesStore/3d59f135-4345-44d4-853e-14779ff5e9bf")
        self.assertEqual(project.coordinator.pic, "E10200379")
        self.assertEqual(project.coordinator.phone, "+35316301560")
        self.assertEqual(project.partners[0].address, "via Brusaporcello, 8, 12012 Boves")
        self.assertEqual(project.countries, ["IT"])
        self.assertIn("Objectives text", project.summary)


if __name__ == "__main__":
    unittest.main()
