from __future__ import annotations

from dataclasses import dataclass, field

from app.erasmus.models import Project
from app.profile import OrganisationProfile, profile_country


@dataclass
class ScoreResult:
    total: int
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def score_project(project: Project, profile: OrganisationProfile) -> ScoreResult:
    score = 0
    reasons: list[str] = []
    warnings: list[str] = []
    project_text = " ".join(
        [
            project.title,
            project.action_type,
            project.key_action,
            project.summary,
            " ".join(project.topics),
            " ".join(project.countries),
        ]
    ).lower()

    topic_matches = _matches(project.topics, profile.preferred_topics)
    if topic_matches:
        score += min(35, 15 + 10 * len(topic_matches))
        reasons.append(f"Topic match: {', '.join(topic_matches)}")

    action_matches = _text_matches(project.action_type, profile.preferred_action_types)
    if action_matches:
        score += 20
        reasons.append(f"Action type match: {project.action_type}")

    country_preferences = set(profile.preferred_countries)
    country_preferences.update(str(item).upper() for item in profile.partner_preferences.get("countries", []) or [])
    person_country = profile_country(profile)
    if person_country:
        country_preferences.add(person_country)
    country_matches = sorted(set(project.countries).intersection(country_preferences))
    if country_matches:
        score += min(20, 10 + 5 * len(country_matches))
        reasons.append(f"Country match: {', '.join(country_matches)}")

    expertise_matches = [item for item in profile.expertise if item.lower() in project_text]
    if expertise_matches:
        score += min(25, 10 + 5 * len(expertise_matches))
        reasons.append(f"Expertise match: {', '.join(expertise_matches)}")

    target_matches = [item for item in profile.target_groups if item.lower() in project_text]
    if target_matches:
        score += 10
        reasons.append(f"Target group match: {', '.join(target_matches)}")

    exclusions = [item for item in profile.exclusions if item.lower() in project_text]
    if exclusions:
        score = max(0, score - 40)
        warnings.append(f"Profile exclusion matched: {', '.join(exclusions)}")

    if not reasons:
        warnings.append("No strong profile match found.")
    return ScoreResult(total=min(100, score), reasons=reasons, warnings=warnings)


def _matches(values: list[str], preferences: list[str]) -> list[str]:
    matches: list[str] = []
    for value in values:
        for preference in preferences:
            if preference.lower() in value.lower() or value.lower() in preference.lower():
                matches.append(value)
                break
    return matches


def _text_matches(value: str, preferences: list[str]) -> list[str]:
    return [preference for preference in preferences if preference.lower() in value.lower() or value.lower() in preference.lower()]
