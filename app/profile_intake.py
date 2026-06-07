from __future__ import annotations

import re
from typing import Any

from app.profile import OrganisationProfile


TOPIC_KEYWORDS = {
    "inclusion": "Inclusion",
    "inclusión": "Inclusion",
    "mental": "Physical and mental health, well-being",
    "well-being": "Physical and mental health, well-being",
    "wellbeing": "Physical and mental health, well-being",
    "bienestar": "Physical and mental health, well-being",
    "digital": "Digital skills",
    "empleabilidad": "Employability",
    "employability": "Employability",
    "sostenibilidad": "Environment and climate change",
    "climate": "Environment and climate change",
    "participacion": "Participation in democratic life",
    "participación": "Participation in democratic life",
    "democratic": "Participation in democratic life",
    "primeros auxilios": "First aid and preparedness",
    "first aid": "First aid and preparedness",
    "preparedness": "First aid and preparedness",
    "emergency": "First aid and preparedness",
    "crisis": "First aid and preparedness",
    "desarrollo personal": "Personal development and wellbeing",
    "personal development": "Personal development and wellbeing",
    "self-awareness": "Personal development and wellbeing",
    "autoconocimiento": "Personal development and wellbeing",
    "conscious": "Personal development and wellbeing",
}

ROLE_KEYWORDS = {
    "youth worker": "youth worker",
    "trabajador juvenil": "youth worker",
    "educador": "educator",
    "educadora": "educator",
    "student": "student",
    "estudiante": "student",
    "young person": "young person",
    "joven": "young person",
    "volunteer": "volunteer",
    "voluntario": "volunteer",
    "voluntaria": "volunteer",
}

ACTION_KEYWORDS = {
    "youth exchange": "Mobility of young people",
    "intercambio juvenil": "Mobility of young people",
    "training course": "Mobility of youth workers",
    "curso": "Mobility of youth workers",
    "youth worker": "Mobility of youth workers",
    "cooperation": "Cooperation partnerships",
    "cooperacion": "Cooperation partnerships",
    "cooperación": "Cooperation partnerships",
}

EXPERTISE_KEYWORDS = {
    "software developer": "software development",
    "desarrolladora de código": "software development",
    "desarrollador de código": "software development",
    "project manager": "project management",
    "manager de proyectos": "project management",
    "energy sector": "energy sector",
    "sector energético": "energy sector",
    "artificial intelligence": "artificial intelligence",
    "inteligencia artificial": "artificial intelligence",
    " ai ": "artificial intelligence",
    "privacy": "privacy and data protection",
    "privacidad": "privacy and data protection",
    "sensitive data": "privacy and data protection",
    "datos sensibles": "privacy and data protection",
    "personal data": "privacy and data protection",
    "digital safety": "digital safety",
    "digital security": "digital safety",
    "phishing": "digital safety",
    "password": "digital safety",
    "workshops": "workshop facilitation",
    "talleres": "workshop facilitation",
    "group discussions": "group facilitation",
    "reflective exercises": "reflective facilitation",
    "coaching": "coaching/mentoring",
    "mentoring": "coaching/mentoring",
    "gamification": "gamified learning",
    "gamificación": "gamified learning",
    "escape rooms": "gamified learning",
    "well-being app": "well-being app development",
    "bienestar app": "well-being app development",
    "desarrollo personal": "personal and conscious development",
    "personal development": "personal and conscious development",
    "conscious development": "personal and conscious development",
    "self-awareness": "personal and conscious development",
    "autoconocimiento": "personal and conscious development",
    "spiritual": "personal and conscious development",
    "espiritualidad": "personal and conscious development",
    "primeros auxilios": "first aid and emergency preparedness",
    "first aid": "first aid and emergency preparedness",
    "preparedness": "first aid and emergency preparedness",
    "emergency": "first aid and emergency preparedness",
    "crisis": "first aid and emergency preparedness",
    "trekking": "outdoor activities",
    "hiking": "outdoor activities",
    "kayak": "outdoor activities",
    "surf": "outdoor activities",
    "climbing": "outdoor activities",
    "escalada": "outdoor activities",
}

TARGET_GROUP_KEYWORDS = {
    "young people": "young people",
    "jóvenes": "young people",
    "jovenes": "young people",
    "community members": "community members",
    "community": "community members",
    "comunidad": "community members",
    "participants": "participants",
    "participantes": "participants",
    "coaching sessions": "coaching/mentoring clients",
    "coaching": "coaching/mentoring clients",
    "personas": "people seeking well-being and self-awareness",
    "self-awareness": "people seeking well-being and self-awareness",
    "autoconocimiento": "people seeking well-being and self-awareness",
}

LONG_TEXT_LIMIT = 900


def profile_update_from_intake(text: str, profile: OrganisationProfile) -> dict[str, Any]:
    clean = " ".join(text.split())
    lower = clean.lower()
    person = dict(profile.person)
    organisation = dict(profile.organisation)
    participation = dict(profile.participation)
    partner_preferences = dict(profile.partner_preferences)

    email = _first_match(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", clean)
    if email:
        person["email"] = email
    age = _first_match(r"\b(\d{2})\s*(?:años|anos|years old|yo)\b", lower)
    if age:
        person["age"] = age
    country = _country_from_text(clean)
    if country:
        person["country"] = country
    name = _name_from_text(clean)
    if name:
        person["name"] = name

    role = _keyword_value(lower, ROLE_KEYWORDS)
    role = _role_from_text(lower) or role
    if role:
        person["role"] = role
    availability = _availability_from_text(clean, str(person.get("availability") or ""))
    if availability:
        person["availability"] = availability
    person["bio"] = _profile_summary(clean)
    if any(word in lower for word in ["busco", "quiero", "me interesa", "looking for", "interested in"]):
        person["goals"] = _goals_summary(clean)
    else:
        person["goals"] = _compact_text(str(person.get("goals") or ""), LONG_TEXT_LIMIT)

    languages = _merge_list(profile.languages, _languages_from_text(clean))
    expertise = _merge_list(profile.expertise, _keyword_values(f" {lower} ", EXPERTISE_KEYWORDS))
    target_groups = _merge_list(profile.target_groups, _keyword_values(lower, TARGET_GROUP_KEYWORDS))
    topics = _merge_list(profile.preferred_topics, _keyword_values(lower, TOPIC_KEYWORDS))
    topics = _merge_list(topics, _topic_values(lower))
    actions = _merge_list(profile.preferred_action_types, _keyword_values(lower, ACTION_KEYWORDS))
    support_needs = _support_needs(lower, profile.support_needs)

    participation.setdefault("route", "find_sending_or_host_organisation")
    participation["needs_organisation"] = True
    if "grupo informal" in lower or "informal group" in lower:
        participation["can_apply_as_informal_group"] = True
        participation["informal_group_status"] = "mentioned_by_user"
    partner_preferences["needed_roles"] = _merge_list(
        partner_preferences.get("needed_roles") or [],
        ["sending organisation", "host organisation"],
    )

    return {
        "person": person,
        "organisation": organisation,
        "languages": languages,
        "expertise": expertise,
        "target_groups": target_groups,
        "preferred_topics": topics,
        "preferred_countries": profile.preferred_countries,
        "preferred_action_types": actions,
        "exclusions": profile.exclusions,
        "support_needs": support_needs,
        "participation": participation,
        "partner_preferences": partner_preferences,
        "outreach": profile.outreach,
    }


def profile_guidance_questions(profile: OrganisationProfile) -> list[str]:
    questions: list[str] = []
    country = str(profile.person.get("country") or "").strip()
    role = str(profile.person.get("role") or "").strip()
    availability = str(profile.person.get("availability") or "").strip()
    topic_text = " ".join(profile.preferred_topics).lower()
    expertise_text = " ".join(profile.expertise).lower()

    if not role:
        questions.append("¿Qué rol quieres presentar en SALTO: joven participante, youth worker, formador/a, educador/a o emprendedor/a social?")
    if not availability:
        questions.append("¿Qué fechas, duración y formato te encajan mejor para viajar o participar: presencial, online, fines de semana o semanas completas?")
    if "first aid" not in topic_text and "preparedness" not in topic_text and "primeros auxilios" not in expertise_text:
        questions.append("¿Quieres que incluya primeros auxilios, preparedness, crisis response u outdoor safety como líneas de búsqueda?")
    if not profile.languages:
        questions.append("¿En qué idiomas puedes participar cómodamente en un training: inglés, español u otros?")
    if not country:
        questions.append("¿Desde qué país aplicarías oficialmente? Esto afecta mucho a la elegibilidad SALTO/Erasmus+.")
    if not profile.target_groups:
        questions.append("¿Con qué personas quieres trabajar o aprender: jóvenes, youth workers, comunidades, personas con necesidades específicas u otro colectivo?")
    if not profile.support_needs:
        questions.append("¿Quieres que también te ayude a encontrar organización de envío, revisar formularios y preparar mensajes de contacto?")
    if not profile.preferred_countries:
        questions.append("¿Hay países, regiones o tipos de entorno que prefieras o que quieras evitar?")
    if "privacy" in expertise_text and "digital skills" not in topic_text and "privacy" not in topic_text:
        questions.append("Por tu trabajo con datos sensibles, ¿priorizo trainings sobre privacidad, ética tecnológica y seguridad digital?")
    if "personal" not in topic_text and "wellbeing" not in topic_text and "well-being" not in topic_text:
        questions.append("¿Quieres que busque también desarrollo personal, autoconocimiento, bienestar y relación saludable con la tecnología?")
    return questions[:4]


def _first_match(pattern: str, value: str) -> str:
    match = re.search(pattern, value, flags=re.IGNORECASE)
    if not match:
        return ""
    return str(match.group(1) if match.groups() else match.group(0)).strip()


def _name_from_text(value: str) -> str:
    explicit = _first_match(r"(?:me llamo|mi nombre es|my name is)\s+([A-Za-zÀ-ÿ' -]{2,60})", value)
    if explicit:
        return _clean_name(explicit)
    soy = _first_match(r"\bsoy\s+([A-ZÁÉÍÓÚÑ][A-Za-zÀ-ÿ' -]{1,50})(?:,|\.|\s+vivo|\s+soy|\s+and|\s+with)", value)
    if soy and soy.lower().strip() not in {"una persona", "un persona", "a person"}:
        name = _clean_name(soy)
        if _looks_like_person_name(name):
            return name
    signature = _first_match(r"(?:best regards|saludos|atentamente),?\s+([A-ZÁÉÍÓÚÑ][A-Za-zÀ-ÿ' -]{2,60})", value)
    name = _clean_name(signature)
    return name if _looks_like_person_name(name) else ""


def _clean_name(value: str) -> str:
    name = re.split(r"\s+(?:vivo|soy|and|with)\b|,|\.", value.strip(), maxsplit=1, flags=re.IGNORECASE)[0].strip()
    parts = name.split()
    return " ".join(parts[:3])


def _looks_like_person_name(value: str) -> bool:
    if not value:
        return False
    lower = value.lower()
    role_markers = {
        "consultant",
        "technology",
        "developer",
        "project",
        "manager",
        "student",
        "youth",
        "worker",
        "educator",
        "volunteer",
        "persona",
        "person",
    }
    parts = lower.split()
    return not any(part in role_markers for part in parts)


def _country_from_text(value: str) -> str:
    country_names = {
        "españa": "ES",
        "spain": "ES",
        "italia": "IT",
        "italy": "IT",
        "francia": "FR",
        "france": "FR",
        "portugal": "PT",
        "ireland": "IE",
        "irlanda": "IE",
        "germany": "DE",
        "alemania": "DE",
    }
    lower = value.lower()
    for name, code in country_names.items():
        if name in lower:
            return code
    upper = value.upper()
    for code in ["ES", "IE", "IT", "FR", "PT", "DE", "NL", "BE", "EL", "PL", "BG", "IS"]:
        if re.search(rf"\b{code}\b", upper):
            return code
    return ""


def _keyword_value(text: str, mapping: dict[str, str]) -> str:
    values = _keyword_values(text, mapping)
    return values[0] if values else ""


def _keyword_values(text: str, mapping: dict[str, str]) -> list[str]:
    return [value for keyword, value in mapping.items() if keyword in text]


def _role_from_text(text: str) -> str:
    if "consultant in technology" in text or "technology consultant" in text:
        return "technology consultant"
    if "software developer" in text or "desarrolladora de código" in text or "desarrollador de código" in text:
        if "project manager" in text or "manager de proyectos" in text:
            return "software developer / project manager"
        return "software developer"
    if "coach" in text or "mentor" in text:
        return "coach/mentor"
    return ""


def _languages_from_text(text: str) -> list[str]:
    lower = text.lower()
    languages: list[str] = []
    if any(marker in lower for marker in ["españa", "español", "desarrollo", "bienestar", "propósito", "jóvenes"]):
        languages.append("Spanish")
    if any(marker in lower for marker in [" i am ", " my ", "young people", "well-being", "privacy", "best regards"]):
        languages.append("English")
    return languages


def _topic_values(text: str) -> list[str]:
    topics: list[str] = []
    if any(marker in text for marker in ["privacy", "privacidad", "digital safety", "digital security", "phishing", "sensitive data", "datos sensibles"]):
        topics.append("Privacy and digital safety")
    if any(marker in text for marker in ["artificial intelligence", "inteligencia artificial", " ai ", "technology", "tecnología"]):
        topics.append("Artificial intelligence and digital transformation")
    if any(marker in text for marker in ["gamification", "gamificación", "escape rooms", "workshops", "talleres"]):
        topics.append("Non-formal and experiential learning")
    if any(marker in text for marker in ["nature", "naturaleza", "trekking", "hiking", "environment", "environmental"]):
        topics.append("Environment and climate change")
    if any(marker in text for marker in ["personal development", "desarrollo personal", "spiritual", "espiritualidad", "purpose", "values", "self-awareness", "autoconocimiento", "conscious"]):
        topics.append("Personal development and wellbeing")
    if any(marker in text for marker in ["primeros auxilios", "first aid", "preparedness", "emergency", "crisis response", "outdoor safety"]):
        topics.append("First aid and preparedness")
    return topics


def _availability_from_text(text: str, existing: str) -> str:
    if existing:
        return existing
    lower = text.lower()
    if not any(
        marker in lower
        for marker in [
            "available",
            "availability",
            "disponible",
            "disponibilidad",
            "puedo viajar",
            "puedo participar",
            "me encajan",
            "fechas",
            "dates",
            "duration",
            "duración",
        ]
    ):
        return ""
    markers = [
        "available",
        "availability",
        "disponible",
        "disponibilidad",
        "puedo viajar",
        "puedo participar",
        "me encajan",
        "fechas",
        "dates",
        "duration",
        "duración",
        "weekend",
        "fin de semana",
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
    ]
    sentences = _sentences(text)
    selected = _select_sentences(sentences, markers)
    return _compact_text(" ".join(selected[:2]), 260)


def _support_needs(text: str, existing: list[str]) -> list[str]:
    needs = list(existing)
    if "organizacion" in text or "organización" in text or "organisation" in text or "organization" in text:
        needs.append("find an eligible organisation to apply through")
    if "formulario" in text or "application form" in text:
        needs.append("application form support")
    if "contact" in text or "contactar" in text:
        needs.append("outreach message support")
    return _merge_list([], needs)


def _merge_list(existing: list[str], new_values: list[str]) -> list[str]:
    merged: list[str] = []
    for item in [*existing, *new_values]:
        value = str(item).strip()
        if value and value.lower() not in {current.lower() for current in merged}:
            merged.append(value)
    return merged


def _merge_text(existing: Any, new_value: str) -> str:
    old = str(existing or "").strip()
    if not old:
        return new_value
    if new_value.lower() in old.lower():
        return old
    return f"{old}\n{new_value}"


def _profile_summary(text: str) -> str:
    sentences = _sentences(text)
    selected = _select_sentences(
        sentences,
        [
            "consultant",
            "software developer",
            "project manager",
            "artificial intelligence",
            "workshops",
            "talleres",
            "well-being app",
            "wellbeing app",
            "well-being",
            "wellbeing",
            "privacy",
            "sensitive data",
            "digital tools",
            "conscious technology",
            "coaching",
            "desarrollo personal",
            "personal development",
            "self-awareness",
            "values",
            "habits",
            "primeros auxilios",
            "first aid",
            "preparedness",
            "espiritualidad",
            "nature",
            "trekking",
        ],
    )
    return _compact_text(" ".join(selected or sentences[:4]), LONG_TEXT_LIMIT)


def _goals_summary(text: str) -> str:
    sentences = _sentences(text)
    selected = _select_sentences(
        sentences,
        [
            "interest",
            "opportunity",
            "goal",
            "hope",
            "want",
            "quiero",
            "me interesa",
            "multiply the impact",
            "impact",
            "support people",
            "human well-being",
            "well-being",
            "wellbeing",
            "privacy",
            "ethical",
            "ethically",
            "safety",
            "safe",
            "ayudar",
            "community",
            "comunidad",
        ],
    )
    return _compact_text(" ".join(selected or sentences[:3]), LONG_TEXT_LIMIT)


def _sentences(text: str) -> list[str]:
    rough = re.split(r"(?<=[.!?])\s+", text.strip())
    return [item.strip() for item in rough if len(item.strip()) > 20]


def _select_sentences(sentences: list[str], markers: list[str]) -> list[str]:
    selected: list[str] = []
    for sentence in sentences:
        lower = sentence.lower()
        if any(marker in lower for marker in markers):
            selected.append(sentence)
        if len(" ".join(selected)) >= LONG_TEXT_LIMIT:
            break
    return selected


def _compact_text(value: str, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}..."
