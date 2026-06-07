from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from app.ai.providers import AIProvider
from app.erasmus.models import Project
from app.profile import OrganisationProfile, profile_country, profile_email, profile_name, represented_organisation_name


@dataclass
class FormQuestion:
    id: str
    label: str
    required: bool = False
    field_type: str = "text"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DraftAnswer:
    question_id: str
    label: str
    answer: str
    confidence: float
    sources: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_form_questions(text: str) -> list[FormQuestion]:
    questions: list[FormQuestion] = []
    seen: set[str] = set()
    for raw_line in text.splitlines():
        label = _clean_label(raw_line)
        if not label:
            continue
        required = _is_required(raw_line)
        if _looks_like_field(raw_line, label, required) and label.lower() not in seen:
            seen.add(label.lower())
            questions.append(
                FormQuestion(
                    id=f"q{len(questions) + 1}",
                    label=label,
                    required=required,
                    field_type=_field_type(label),
                )
            )
    return questions


def strip_html_form_text(content: str) -> str:
    text = re.sub(r"<(br|p|div|li|label|tr|td|h[1-6])\b[^>]*>", "\n", content, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def draft_form_answers(
    questions: list[FormQuestion],
    profile: OrganisationProfile,
    project: Project,
    provider: AIProvider,
) -> list[DraftAnswer]:
    answers: list[DraftAnswer] = []
    for question in questions:
        answer, confidence, sources, warnings = _deterministic_answer(question, profile, project)
        if not answer and not warnings:
            context = _provider_context(profile, project, question)
            answer = provider.generate(
                f"Draft a concise answer for this Erasmus+ form question: {question.label}",
                context,
            )
            confidence = 0.65
            sources = ["profile", "project"]
        answers.append(
            DraftAnswer(
                question_id=question.id,
                label=question.label,
                answer=answer,
                confidence=confidence,
                sources=sources,
                warnings=warnings,
            )
        )
    return answers


def _deterministic_answer(
    question: FormQuestion,
    profile: OrganisationProfile,
    project: Project,
) -> tuple[str, float, list[str], list[str]]:
    label = question.label.lower()
    organisation = profile.organisation
    person = profile_name(profile) or "the person"
    represented = represented_organisation_name(profile)
    if "organisation name" in label or "organization name" in label:
        if represented:
            return represented, 0.95, ["profile.organisation.name"], []
        return (
            "",
            0.2,
            ["profile.person", "erasmus.eligibility"],
            ["This field asks for an applicant/partner organisation. The profile is personal, so first select an eligible organisation or informal youth group route."],
        )
    if "website" in label:
        return str(organisation.get("website") or ""), 0.9, ["profile.organisation.website"], []
    if "country" in label:
        return profile_country(profile), 0.9, ["profile.person.country"], []
    if "contact" in label or "email" in label:
        value = profile_email(profile)
        warnings = [] if value else ["Missing contact email in profile."]
        return str(value), 0.8 if value else 0.2, ["profile.person.email"], warnings
    if "experience" in label or "expertise" in label:
        expertise = ", ".join(profile.expertise)
        return (
            f"{person} brings experience in {expertise}.",
            0.8 if expertise else 0.35,
            ["profile.expertise"],
            [] if expertise else ["Missing expertise in profile."],
        )
    if "why" in label or "partner" in label or "fit" in label:
        applicant = represented or "a future eligible partner organisation"
        return (
            f"{person} should approach {applicant} for {project.title} because the personal profile aligns with "
            f"{', '.join(project.topics) or project.action_type}. The organisation details must be confirmed before submission.",
            0.7,
            ["profile", "project"],
            [] if represented else ["Confirm the organisation that will apply or host before finalising this answer."],
        )
    return "", 0.0, [], []


def _provider_context(profile: OrganisationProfile, project: Project, question: FormQuestion) -> dict[str, Any]:
    return {
        "question": question.to_dict(),
        "person": profile.person,
        "person_name": profile_name(profile),
        "person_country": profile_country(profile),
        "organisation_name": profile.organisation.get("name"),
        "organisation": profile.organisation,
        "participation": profile.participation,
        "partner_preferences": profile.partner_preferences,
        "support_needs": profile.support_needs,
        "expertise": profile.expertise,
        "target_groups": profile.target_groups,
        "project_title": project.title,
        "project_reference": project.reference,
        "project_topics": project.topics,
        "project_summary": project.summary[:2000],
    }


def _clean_label(raw_line: str) -> str:
    label = re.sub(r"^\s*[-*•\d.)]+\s*", "", raw_line.strip())
    label = re.sub(r"\s*\(required\)\s*", "", label, flags=re.IGNORECASE)
    label = re.sub(r"\s+required\s*$", "", label, flags=re.IGNORECASE)
    label = label.strip().rstrip(":").strip()
    if label.endswith("*"):
        label = label[:-1].strip()
    return label


def _is_required(raw_line: str) -> bool:
    return bool(re.search(r"(\*|\brequired\b)", raw_line, re.IGNORECASE))


def _looks_like_field(raw_line: str, label: str, required: bool) -> bool:
    stripped = raw_line.strip()
    return required or "?" in stripped or stripped.endswith(":") or len(label.split()) <= 5


def _field_type(label: str) -> str:
    lower = label.lower()
    if "email" in lower:
        return "email"
    if "website" in lower or "url" in lower:
        return "url"
    if "describe" in lower or "why" in lower or "experience" in lower:
        return "textarea"
    return "text"
