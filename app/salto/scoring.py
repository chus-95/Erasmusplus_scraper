from __future__ import annotations

import re
from datetime import date

from app.profile import OrganisationProfile, profile_country
from app.scoring.service import ScoreResult
from app.salto.models import TrainingOffer


COUNTRY_NAMES = {
    "ES": "Spain",
    "IE": "Ireland",
    "IT": "Italy",
    "FR": "France",
    "PT": "Portugal",
    "DE": "Germany",
    "NL": "Netherlands",
    "BE": "Belgium",
    "PL": "Poland",
}

CONCEPT_ALIASES = {
    "digital skills": ["digital", "digital safety", "digital related", "technology"],
    "non-formal and experiential learning": ["non-formal", "experiential", "gamification", "escape rooms", "workshop"],
    "gamified learning": ["gamification", "escape rooms", "playful learning"],
    "workshop facilitation": ["workshop", "facilitation", "facilitator"],
    "well-being": ["well-being", "wellbeing", "mental health"],
    "physical and mental health, well-being": ["well-being", "wellbeing", "mental health"],
    "first aid and preparedness": ["first aid", "preparedness", "emergency", "crisis response", "outdoor safety", "resilience"],
    "first aid and emergency preparedness": [
        "first aid",
        "preparedness",
        "emergency",
        "crisis response",
        "outdoor safety",
        "resilience",
    ],
    "personal development and wellbeing": [
        "personal development",
        "self-awareness",
        "self awareness",
        "well-being",
        "wellbeing",
        "values",
        "habits",
        "conscious",
    ],
    "personal and conscious development": [
        "personal development",
        "self-awareness",
        "self awareness",
        "well-being",
        "wellbeing",
        "values",
        "habits",
        "conscious",
    ],
}

PROGRAMME_COUNTRY_CODES = {
    "AT",
    "BE",
    "BG",
    "HR",
    "CY",
    "CZ",
    "DK",
    "EE",
    "FI",
    "FR",
    "DE",
    "GR",
    "HU",
    "IS",
    "IE",
    "IT",
    "LV",
    "LI",
    "LT",
    "LU",
    "MT",
    "NL",
    "NO",
    "PL",
    "PT",
    "RO",
    "RS",
    "SK",
    "SI",
    "ES",
    "SE",
    "CH",
    "TR",
}


def score_training_offer(offer: TrainingOffer, profile: OrganisationProfile, today: date | None = None) -> ScoreResult:
    total = 0
    reasons: list[str] = []
    warnings: list[str] = []
    text = _offer_text(offer)
    country_code = profile_country(profile)

    if _country_eligible(country_code, offer):
        total += 25
        reasons.append(f"Eligible for {country_code}")
    elif country_code:
        warnings.append(f"Profile country {country_code} is not clearly eligible")

    language_matches = _matches(offer.working_languages, profile.languages)
    if language_matches:
        total += 15
        reasons.append(f"Language match: {', '.join(language_matches)}")
    elif offer.working_languages:
        warnings.append("No language match with working languages")

    topic_matches = _concept_matches(profile.preferred_topics, text)
    if topic_matches:
        total += min(25, 10 + 5 * len(topic_matches))
        reasons.append(f"Topic match: {', '.join(topic_matches)}")

    expertise_matches = _concept_matches(profile.expertise, text)
    if expertise_matches:
        total += min(30, 10 + 5 * len(expertise_matches))
        reasons.append(f"Expertise match: {', '.join(expertise_matches)}")

    target_matches = _concept_matches(profile.target_groups, text)
    if target_matches:
        total += min(15, 5 + 5 * len(target_matches))
        reasons.append(f"Target group match: {', '.join(target_matches)}")

    if "training course" in offer.activity_type.lower() and _prefers_training(profile):
        total += 10
        reasons.append("Training format matches youth-worker mobility interests")

    warnings.extend(_eligibility_warnings(offer, profile, text))

    deadline = _date_or_none(offer.application_deadline_date)
    if deadline and deadline < (today or date.today()):
        total = max(0, total - 35)
        warnings.append(f"Application deadline has passed: {offer.application_deadline_date}")

    if not reasons:
        warnings.append("No strong profile match found")
    return ScoreResult(total=min(100, total), reasons=reasons, warnings=warnings)


def _country_eligible(country_code: str, offer: TrainingOffer) -> bool:
    if not country_code:
        return False
    country_name = COUNTRY_NAMES.get(country_code, country_code)
    if any(country_name.lower() == country.lower() for country in offer.eligible_countries):
        return True
    groups = " ".join(offer.eligible_participant_groups).lower()
    return country_code in PROGRAMME_COUNTRY_CODES and "erasmus+ youth programme countries" in groups


def _prefers_training(profile: OrganisationProfile) -> bool:
    values = " ".join([*profile.preferred_action_types, str(profile.person.get("role") or "")]).lower()
    return any(marker in values for marker in ["youth worker", "mobility of youth workers", "training", "educator"])


def _matches(values: list[str], preferences: list[str]) -> list[str]:
    matches: list[str] = []
    for value in values:
        for preference in preferences:
            if value.lower() in preference.lower() or preference.lower() in value.lower():
                matches.append(value)
                break
    return matches


def _concept_matches(values: list[str], text: str) -> list[str]:
    matches: list[str] = []
    for value in values:
        lower = value.lower()
        aliases = CONCEPT_ALIASES.get(lower, [])
        tokens = [token for token in lower.replace(",", " ").split() if len(token) >= 5]
        if lower in text or any(alias in text for alias in aliases) or any(token in text for token in tokens):
            matches.append(value)
    return matches


def _offer_text(offer: TrainingOffer) -> str:
    return " ".join(
        [
            offer.title,
            offer.activity_type,
            offer.summary,
            offer.description,
            offer.objectives,
            offer.for_whom,
            " ".join(offer.recommended_for),
            " ".join(offer.eligible_participant_groups),
            " ".join(offer.eligible_countries),
        ]
    ).lower()


def _eligibility_warnings(offer: TrainingOffer, profile: OrganisationProfile, text: str) -> list[str]:
    warnings: list[str] = []
    age = _profile_age(profile)
    if re.search(r"at least\s+18|18\s+years old|\+18|18\+", text):
        if age is None:
            warnings.append("Requires participants to be at least 18; profile age is missing")
        elif age < 18:
            warnings.append("Requires participants to be at least 18; profile age appears below 18")

    for_whom_text = " ".join([offer.for_whom, " ".join(offer.recommended_for)]).lower()
    specialised_markers = ["trainer", "mentor", "project coordinator", "coordinator"]
    if any(marker in for_whom_text for marker in specialised_markers) and not _profile_matches_specialised_role(profile):
        warnings.append("For whom targets trainers, mentors or project coordinators; confirm your role fits")
    return warnings


def _profile_age(profile: OrganisationProfile) -> int | None:
    raw = str(profile.person.get("age") or "").strip()
    if not raw.isdigit():
        return None
    return int(raw)


def _profile_matches_specialised_role(profile: OrganisationProfile) -> bool:
    values = " ".join(
        [
            str(profile.person.get("role") or ""),
            *profile.expertise,
            *profile.target_groups,
            *profile.preferred_action_types,
        ]
    ).lower()
    return any(
        marker in values
        for marker in [
            "trainer",
            "mentor",
            "mentoring",
            "project coordinator",
            "coordinator",
            "facilitation",
            "facilitator",
            "youth worker",
        ]
    )


def _date_or_none(value: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
