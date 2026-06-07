from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping, Protocol


class AIProvider(Protocol):
    name: str

    def generate(self, prompt: str, context: Mapping[str, Any]) -> str:
        """Generate a text draft from a prompt and structured context."""


@dataclass
class NoneProvider:
    name: str = "none"

    def generate(self, prompt: str, context: Mapping[str, Any]) -> str:
        organisation = context.get("organisation_name") or _organisation_name(context)
        project = context.get("project_title") or _project_title(context)
        expertise = context.get("expertise") or _expertise(context)
        if isinstance(expertise, str):
            expertise_text = expertise
        else:
            expertise_text = ", ".join(str(item) for item in expertise if item)
        if expertise_text:
            return (
                f"{organisation} is a strong fit for {project} because its experience in "
                f"{expertise_text} directly supports the project priorities. "
                "This deterministic draft was generated without an AI provider and should be reviewed before use."
            )
        return (
            f"{organisation} is a strong fit for {project}. "
            "This deterministic draft was generated without an AI provider and should be reviewed before use."
        )


@dataclass
class OllamaProvider:
    base_url: str
    model: str
    name: str = "ollama"

    def generate(self, prompt: str, context: Mapping[str, Any]) -> str:
        payload = {
            "model": self.model,
            "prompt": f"{prompt}\n\nContext:\n{json.dumps(context, ensure_ascii=False, indent=2)}",
            "stream": False,
        }
        errors = []
        body = json.dumps(payload).encode("utf-8")
        for base_url in _ollama_candidate_urls(self.base_url):
            request = urllib.request.Request(
                f"{base_url.rstrip('/')}/api/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    data = json.loads(response.read().decode("utf-8"))
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                errors.append(f"{base_url}: {exc}")
                continue
            return str(data.get("response") or "").strip() or NoneProvider().generate(prompt, context)
        joined_errors = "; ".join(errors)
        return f"[Ollama unavailable: {joined_errors}] {NoneProvider().generate(prompt, context)}"


def _ollama_candidate_urls(base_url: str) -> list[str]:
    candidates = [base_url or "http://localhost:11434", "http://localhost:11434", "http://127.0.0.1:11434"]
    unique: list[str] = []
    for candidate in candidates:
        clean = candidate.rstrip("/")
        if clean and clean not in unique:
            unique.append(clean)
    return unique


@dataclass
class OpenAIProvider:
    api_key: str
    model: str
    base_url: str = "https://api.openai.com/v1/responses"
    name: str = "openai"

    def generate(self, prompt: str, context: Mapping[str, Any]) -> str:
        payload = {
            "model": self.model,
            "input": [
                {
                    "role": "system",
                    "content": "You draft concise Erasmus+ partnership and application-form text. Cite only provided context.",
                },
                {
                    "role": "user",
                    "content": f"{prompt}\n\nContext:\n{json.dumps(context, ensure_ascii=False, indent=2)}",
                },
            ],
        }
        request = urllib.request.Request(
            self.base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            return f"[OpenAI unavailable: {exc}] {NoneProvider().generate(prompt, context)}"
        return _extract_openai_text(data) or NoneProvider().generate(prompt, context)


@dataclass
class AnthropicProvider:
    api_key: str
    model: str
    base_url: str = "https://api.anthropic.com/v1/messages"
    name: str = "anthropic"

    def generate(self, prompt: str, context: Mapping[str, Any]) -> str:
        payload = {
            "model": self.model,
            "max_tokens": 1400,
            "system": "You draft concise Erasmus+ partnership and application-form text. Cite only provided context.",
            "messages": [
                {
                    "role": "user",
                    "content": f"{prompt}\n\nContext:\n{json.dumps(context, ensure_ascii=False, indent=2)}",
                }
            ],
        }
        request = urllib.request.Request(
            self.base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            return f"[Anthropic unavailable: {exc}] {NoneProvider().generate(prompt, context)}"
        return _extract_anthropic_text(data) or NoneProvider().generate(prompt, context)


def _extract_openai_text(data: Mapping[str, Any]) -> str:
    if isinstance(data.get("output_text"), str):
        return str(data["output_text"]).strip()
    chunks: list[str] = []
    for output in data.get("output", []) or []:
        for content in output.get("content", []) or []:
            text = content.get("text")
            if text:
                chunks.append(str(text))
    return "\n".join(chunks).strip()


def _extract_anthropic_text(data: Mapping[str, Any]) -> str:
    chunks: list[str] = []
    for content in data.get("content", []) or []:
        if isinstance(content, Mapping) and content.get("type") == "text" and content.get("text"):
            chunks.append(str(content["text"]))
    return "\n".join(chunks).strip()


def list_ollama_models(base_url: str) -> tuple[list[str], str, str]:
    errors = []
    for candidate in _ollama_candidate_urls(base_url):
        request = urllib.request.Request(f"{candidate.rstrip('/')}/api/tags", method="GET")
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            errors.append(f"{candidate}: {exc}")
            continue
        models = []
        for item in data.get("models", []) or []:
            if isinstance(item, Mapping) and item.get("name"):
                models.append(str(item["name"]))
        return sorted(models), "", candidate
    return [], "; ".join(errors), ""


def _organisation_name(context: Mapping[str, Any]) -> str:
    organisation = context.get("organisation")
    if isinstance(organisation, Mapping):
        name = str(organisation.get("name") or "").strip()
        if name:
            return name
    profile = context.get("profile")
    if isinstance(profile, Mapping):
        person = profile.get("person")
        if isinstance(person, Mapping) and person.get("name"):
            return str(person.get("name"))
        profile_organisation = profile.get("organisation")
        if isinstance(profile_organisation, Mapping):
            return str(profile_organisation.get("name") or "the person")
    if organisation:
        return str(organisation)
    return "the person"


def _project_title(context: Mapping[str, Any]) -> str:
    project = context.get("project")
    if isinstance(project, Mapping):
        title = str(project.get("title") or "").strip()
        reference = str(project.get("reference") or "").strip()
        if title and reference:
            return f"{title} ({reference})"
        return title or reference or "this Erasmus+ project"
    if project:
        return str(project)
    return "this Erasmus+ project"


def _expertise(context: Mapping[str, Any]) -> Any:
    profile = context.get("profile")
    if isinstance(profile, Mapping):
        return profile.get("expertise") or []
    return []


def provider_from_settings(settings: Mapping[str, str] | None = None) -> AIProvider:
    values = dict(os.environ)
    if settings:
        values.update({key: str(value) for key, value in settings.items() if value is not None})
    provider = values.get("AI_PROVIDER", "none").lower()
    if provider == "ollama":
        return OllamaProvider(
            base_url=values.get("OLLAMA_BASE_URL", "http://localhost:11434"),
            model=values.get("OLLAMA_MODEL", "gemma4:31b"),
        )
    if provider == "openai" and values.get("OPENAI_API_KEY"):
        return OpenAIProvider(
            api_key=values["OPENAI_API_KEY"],
            model=values.get("OPENAI_MODEL", "gpt-4.1-mini"),
        )
    if provider in {"anthropic", "claude"} and values.get("ANTHROPIC_API_KEY"):
        return AnthropicProvider(
            api_key=values["ANTHROPIC_API_KEY"],
            model=values.get("ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929"),
        )
    return NoneProvider()
