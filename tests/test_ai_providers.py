import unittest

from app.ai.providers import AnthropicProvider, NoneProvider, OpenAIProvider, provider_from_settings


class AIProviderTests(unittest.TestCase):
    def test_none_provider_returns_deterministic_draft(self):
        provider = NoneProvider()

        answer = provider.generate(
            "Write a partner fit paragraph.",
            {"organisation_name": "Impact Lab", "project_title": "Ireland 2 Italy"},
        )

        self.assertIn("Impact Lab", answer)
        self.assertIn("Ireland 2 Italy", answer)

    def test_none_provider_summarises_nested_chat_context(self):
        provider = NoneProvider()

        answer = provider.generate(
            "Fallback",
            {
                "profile": {"organisation": {"name": "Impact Lab"}, "expertise": ["inclusion"]},
                "project": {"title": "EmpowerYOUth", "reference": "2024-2-IS01-KA220-YOU-000285290", "raw": {"large": "x" * 1000}},
            },
        )

        self.assertIn("Impact Lab", answer)
        self.assertIn("EmpowerYOUth", answer)
        self.assertNotIn("'raw'", answer)

    def test_provider_factory_defaults_to_none_provider(self):
        provider = provider_from_settings({"AI_PROVIDER": "none"})

        self.assertIsInstance(provider, NoneProvider)

    def test_provider_factory_requires_remote_api_keys(self):
        self.assertIsInstance(provider_from_settings({"AI_PROVIDER": "openai", "OPENAI_API_KEY": ""}), NoneProvider)
        self.assertIsInstance(provider_from_settings({"AI_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": ""}), NoneProvider)

    def test_provider_factory_supports_openai_and_anthropic(self):
        openai = provider_from_settings({"AI_PROVIDER": "openai", "OPENAI_API_KEY": "test-key", "OPENAI_MODEL": "gpt-test"})
        anthropic = provider_from_settings(
            {"AI_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "test-key", "ANTHROPIC_MODEL": "claude-test"}
        )

        self.assertIsInstance(openai, OpenAIProvider)
        self.assertEqual(openai.model, "gpt-test")
        self.assertIsInstance(anthropic, AnthropicProvider)
        self.assertEqual(anthropic.model, "claude-test")


if __name__ == "__main__":
    unittest.main()
