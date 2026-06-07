from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class OrganisationProfile:
    person: dict[str, Any] = field(default_factory=dict)
    organisation: dict[str, Any] = field(default_factory=dict)
    expertise: list[str] = field(default_factory=list)
    target_groups: list[str] = field(default_factory=list)
    preferred_topics: list[str] = field(default_factory=list)
    preferred_countries: list[str] = field(default_factory=list)
    preferred_action_types: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    outreach: dict[str, Any] = field(default_factory=dict)
    participation: dict[str, Any] = field(default_factory=dict)
    partner_preferences: dict[str, Any] = field(default_factory=dict)
    support_needs: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


def load_profile(path: str | Path) -> OrganisationProfile:
    profile_path = Path(path)
    if not profile_path.exists():
        raise FileNotFoundError(f"Profile file not found: {profile_path}")
    raw_text = profile_path.read_text(encoding="utf-8")
    if profile_path.suffix.lower() == ".json":
        data = json.loads(raw_text)
    else:
        data = _load_yaml(raw_text)
    person = dict(data.get("person") or {})
    organisation = dict(data.get("organisation") or {})
    if not person and organisation:
        person = _person_from_legacy_organisation(organisation)
    return OrganisationProfile(
        person=person,
        organisation=organisation,
        expertise=_list(data.get("expertise")),
        target_groups=_list(data.get("target_groups")),
        preferred_topics=_list(data.get("preferred_topics")),
        preferred_countries=_list(data.get("preferred_countries")),
        preferred_action_types=_list(data.get("preferred_action_types")),
        languages=_list(data.get("languages")),
        exclusions=_list(data.get("exclusions")),
        outreach=dict(data.get("outreach") or {}),
        participation=dict(data.get("participation") or {}),
        partner_preferences=dict(data.get("partner_preferences") or {}),
        support_needs=_list(data.get("support_needs")),
        raw=dict(data),
    )


def save_profile(path: str | Path, data: dict[str, Any]) -> OrganisationProfile:
    profile_path = Path(path)
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    normalised = normalise_profile_data(data)
    if profile_path.suffix.lower() == ".json":
        profile_path.write_text(json.dumps(normalised, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        profile_path.write_text(_dump_yaml(normalised), encoding="utf-8")
    return load_profile(profile_path)


def normalise_profile_data(data: dict[str, Any]) -> dict[str, Any]:
    organisation = dict(data.get("organisation") or {})
    person = dict(data.get("person") or {})
    participation = dict(data.get("participation") or {})
    partner_preferences = dict(data.get("partner_preferences") or {})
    return {
        "person": {
            "name": str(person.get("name") or organisation.get("contact_person") or "").strip(),
            "country": str(person.get("country") or organisation.get("country") or "").strip().upper(),
            "city": str(person.get("city") or "").strip(),
            "email": str(person.get("email") or organisation.get("contact_email") or organisation.get("email") or "").strip(),
            "age": str(person.get("age") or "").strip(),
            "role": str(person.get("role") or "").strip(),
            "bio": str(person.get("bio") or "").strip(),
            "goals": str(person.get("goals") or "").strip(),
            "availability": str(person.get("availability") or "").strip(),
        },
        "organisation": {
            "name": str(organisation.get("name") or "").strip(),
            "country": str(organisation.get("country") or "").strip().upper(),
            "website": str(organisation.get("website") or "").strip(),
            "contact_person": str(organisation.get("contact_person") or "").strip(),
            "contact_email": str(organisation.get("contact_email") or organisation.get("email") or "").strip(),
        },
        "languages": _list(data.get("languages")),
        "expertise": _list(data.get("expertise")),
        "target_groups": _list(data.get("target_groups")),
        "preferred_topics": _list(data.get("preferred_topics")),
        "preferred_countries": [item.upper() for item in _list(data.get("preferred_countries"))],
        "preferred_action_types": _list(data.get("preferred_action_types")),
        "exclusions": _list(data.get("exclusions")),
        "support_needs": _list(data.get("support_needs")),
        "participation": {
            "route": str(participation.get("route") or "find_sending_or_host_organisation").strip(),
            "needs_organisation": _bool(participation.get("needs_organisation"), default=True),
            "can_apply_as_informal_group": _bool(participation.get("can_apply_as_informal_group"), default=False),
            "informal_group_status": str(participation.get("informal_group_status") or "").strip(),
        },
        "partner_preferences": {
            "needed_roles": _list(partner_preferences.get("needed_roles")),
            "organisation_types": _list(partner_preferences.get("organisation_types")),
            "countries": [item.upper() for item in _list(partner_preferences.get("countries"))],
        },
        "outreach": dict(data.get("outreach") or {}),
    }


def profile_country(profile: OrganisationProfile) -> str:
    return str(profile.person.get("country") or profile.organisation.get("country") or "").strip().upper()


def profile_name(profile: OrganisationProfile) -> str:
    return str(profile.person.get("name") or profile.organisation.get("contact_person") or profile.organisation.get("name") or "").strip()


def represented_organisation_name(profile: OrganisationProfile) -> str:
    return str(profile.organisation.get("name") or "").strip()


def profile_email(profile: OrganisationProfile) -> str:
    return str(
        profile.person.get("email")
        or profile.organisation.get("contact_email")
        or profile.organisation.get("email")
        or ""
    ).strip()


def _load_yaml(raw_text: str) -> dict[str, Any]:
    try:
        import yaml  # type: ignore
    except ImportError:
        return _minimal_yaml(raw_text)
    loaded = yaml.safe_load(raw_text) or {}
    if not isinstance(loaded, dict):
        raise ValueError("Profile file must contain a mapping at the top level")
    return loaded


def _minimal_yaml(raw_text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    current_key: str | None = None
    for raw_line in raw_text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        if not line.startswith(" ") and ":" in line:
            key, value = line.split(":", 1)
            current_key = key.strip()
            value = value.strip()
            data[current_key] = value if value else {}
            continue
        if current_key and line.lstrip().startswith("- "):
            if not isinstance(data.get(current_key), list):
                data[current_key] = []
            data[current_key].append(line.lstrip()[2:].strip().strip('"'))
        elif current_key and ":" in line:
            key, value = line.strip().split(":", 1)
            if not isinstance(data.get(current_key), dict):
                data[current_key] = {}
            data[current_key][key.strip()] = value.strip().strip('"')
    return data


def _dump_yaml(data: dict[str, Any]) -> str:
    try:
        import yaml  # type: ignore
    except ImportError:
        return json.dumps(data, ensure_ascii=False, indent=2)
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def _list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [str(value)]


def _bool(value: Any, default: bool = False) -> bool:
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "si", "sí", "y"}


def _person_from_legacy_organisation(organisation: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": str(organisation.get("contact_person") or "").strip(),
        "country": str(organisation.get("country") or "").strip().upper(),
        "email": str(organisation.get("contact_email") or organisation.get("email") or "").strip(),
    }
