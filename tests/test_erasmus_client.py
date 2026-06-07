import unittest

from app.erasmus.client import ErasmusClient


class ErasmusClientTests(unittest.TestCase):
    def test_build_search_payload_uses_nested_project_filters(self):
        client = ErasmusClient()

        payload = client.build_search_payload(
            call_year="2024",
            status="ongoing",
            from_offset=100,
            size=50,
            sort="projectCallYear_DESC",
            keyword="inclusion",
        )

        self.assertEqual(payload["from"], 100)
        self.assertEqual(payload["index"], "eplus2021")
        self.assertEqual(payload["keyword"], "inclusion")
        self.assertEqual(payload["size"], 50)
        self.assertEqual(payload["sort"], "projectCallYear_DESC")
        self.assertTrue(payload["withAggregations"])
        self.assertEqual(
            payload["project"],
            {"projectStatus": "ongoing", "projectCallYear": "2024"},
        )

    def test_build_pdf_url_encodes_node_ref_and_project_name(self):
        client = ErasmusClient()

        url = client.build_pdf_url(
            "workspace://SpacesStore/3d59f135-4345-44d4-853e-14779ff5e9bf",
            "2024-2-IE01-KA152-YOU-000258443",
        )

        self.assertTrue(url.startswith(client.search_base_url))
        self.assertIn("/exportPDF?", url)
        self.assertIn("nodeRef=workspace%3A%2F%2FSpacesStore%2F3d59f135", url)
        self.assertIn("projectName=2024-2-IE01-KA152-YOU-000258443", url)

    def test_client_creates_explicit_ssl_context(self):
        client = ErasmusClient()

        self.assertIsNotNone(client.ssl_context)


if __name__ == "__main__":
    unittest.main()
