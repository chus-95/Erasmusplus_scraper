from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from app.ai.providers import AIProvider
from app.erasmus.models import Project
from app.pathways import evaluate_participation_pathways
from app.profile import OrganisationProfile, profile_country, profile_email, profile_name, represented_organisation_name
from app.salto.models import TrainingOffer


SUMMARY_LIMIT = 1800
FORM_TEXT_LIMIT = 1200
PROFILE_TEXT_LIMIT = 900
ESC_PORTAL_ES = "https://youth.europa.eu/solidarity_es"


@dataclass
class ChatAnswer:
    answer: str
    provider: str
    sources: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def answer_chat(
    message: str,
    profile: OrganisationProfile,
    project: Project | None,
    provider: AIProvider,
    form: dict[str, Any] | None = None,
    training: TrainingOffer | None = None,
) -> ChatAnswer:
    missing_fields = _missing_profile_fields(profile)
    sources = ["profile.person", "profile.expertise"]
    if project:
        sources.append(f"project.{project.reference}")
    if training:
        sources.append(f"training.{training.external_id}")
    if form:
        sources.append(f"form.{form.get('id')}")

    context = _context(message, profile, project, form, missing_fields, training)
    if provider.name == "none":
        answer = _deterministic_answer(message, profile, project, form, missing_fields, training)
    else:
        answer = provider.generate(_system_prompt(message), context)

    return ChatAnswer(
        answer=answer,
        provider=provider.name,
        sources=sources,
        missing_fields=missing_fields,
        suggestions=_suggestions(project, form, missing_fields, training),
    )


def _context(
    message: str,
    profile: OrganisationProfile,
    project: Project | None,
    form: dict[str, Any] | None,
    missing_fields: list[str],
    training: TrainingOffer | None = None,
) -> dict[str, Any]:
    return {
        "user_message": message,
        "profile": {
            "person": _compact_mapping(profile.person, PROFILE_TEXT_LIMIT),
            "organisation": _compact_mapping(profile.organisation, 500),
            "expertise": _compact_list(profile.expertise),
            "target_groups": _compact_list(profile.target_groups),
            "languages": _compact_list(profile.languages),
            "preferred_topics": _compact_list(profile.preferred_topics),
            "preferred_countries": _compact_list(profile.preferred_countries),
            "preferred_action_types": _compact_list(profile.preferred_action_types),
            "participation": _compact_mapping(profile.participation, 300),
            "partner_preferences": _compact_mapping(profile.partner_preferences, 300),
            "support_needs": _compact_list(profile.support_needs),
            "outreach": _compact_mapping(profile.outreach, 500),
        },
        "project": _project_context(project),
        "training": _training_context(training),
        "participation_pathways": _pathway_context(profile, training),
        "form": _form_context(form),
        "missing_profile_fields": missing_fields,
    }


def _project_context(project: Project | None) -> dict[str, Any] | None:
    if not project:
        return None
    coordinator = project.coordinator.to_dict() if project.coordinator else {}
    partners = [partner.to_dict() for partner in project.partners[:8]]
    return {
        "reference": project.reference,
        "title": project.title,
        "call_year": project.call_year,
        "action_type": project.action_type,
        "key_action": project.key_action,
        "status": project.status,
        "topics": project.topics[:12],
        "countries": project.countries[:12],
        "summary": _truncate(project.summary, SUMMARY_LIMIT),
        "coordinator": _compact_organisation(coordinator),
        "partners": [_compact_organisation(partner) for partner in partners],
    }


def _training_context(training: TrainingOffer | None) -> dict[str, Any] | None:
    if not training:
        return None
    return {
        "external_id": training.external_id,
        "title": training.title,
        "activity_type": training.activity_type,
        "canonical_url": training.canonical_url,
        "activity_start_date": training.activity_start_date,
        "activity_end_date": training.activity_end_date,
        "activity_country": training.activity_country,
        "application_deadline_date": training.application_deadline_date,
        "eligible_participant_groups": training.eligible_participant_groups,
        "eligible_countries": training.eligible_countries[:20],
        "working_languages": training.working_languages,
        "recommended_for": training.recommended_for,
        "summary": _truncate(training.summary, SUMMARY_LIMIT),
        "description": _truncate(training.description, SUMMARY_LIMIT),
        "for_whom": _truncate(training.for_whom, 900),
        "costs": _truncate(training.costs, 900),
        "participation_fee": _truncate(training.participation_fee, 500),
        "accommodation_and_food": _truncate(training.accommodation_and_food, 500),
        "travel_reimbursement": _truncate(training.travel_reimbursement, 500),
        "organiser": training.organiser,
        "contact_name": training.contact_name,
        "contact_email": training.contact_email,
        "application_url": training.application_url,
    }


def _pathway_context(profile: OrganisationProfile, training: TrainingOffer | None) -> list[dict[str, Any]]:
    return [
        {
            "title": pathway.title,
            "status": pathway.status,
            "age_rule": pathway.age_rule,
            "reason": _truncate(pathway.reason, 240),
            "next_actions": [_truncate(action, 140) for action in pathway.actions[:2]],
        }
        for pathway in evaluate_participation_pathways(profile, training=training)
    ]


def _form_context(form: dict[str, Any] | None) -> dict[str, Any] | None:
    if not form:
        return None
    questions = json.loads(form.get("questions_json") or "[]")
    return {
        "id": form.get("id"),
        "reference": form.get("reference"),
        "source_name": form.get("source_name"),
        "questions": questions[:30],
        "text_excerpt": _truncate(str(form.get("text") or ""), FORM_TEXT_LIMIT),
    }


def _compact_organisation(organisation: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": organisation.get("name", ""),
        "country": organisation.get("country", ""),
        "website": organisation.get("website", ""),
        "role": organisation.get("role", ""),
        "city": organisation.get("city", ""),
    }


def _compact_mapping(value: dict[str, Any], text_limit: int) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for key, item in value.items():
        if isinstance(item, str):
            compact[key] = _truncate(item, text_limit)
        elif isinstance(item, list):
            compact[key] = _compact_list(item)
        elif isinstance(item, dict):
            compact[key] = _compact_mapping(item, max(120, text_limit // 2))
        else:
            compact[key] = item
    return compact


def _compact_list(values: list[Any], limit: int = 20) -> list[str]:
    return [_truncate(str(item), 160) for item in values[:limit] if str(item).strip()]


def _truncate(value: str, limit: int) -> str:
    text = value.strip()
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}..."


def _system_prompt(message: str) -> str:
    return (
        "You are Puente Erasmus, an Erasmus+ participation assistant for an individual person. "
        "Use only the supplied person profile, represented organisation if any, project, SALTO training offer, form, PDF metadata and JSON context. "
        "Explain that individuals usually participate through an eligible organisation, education provider, company, youth NGO, "
        "or in some youth actions an informal group of young people; never invent that the person can directly submit a grant application. "
        "Help the user define their personal profile, find a suitable sending/host/applicant organisation, prepare outreach, "
        "match SALTO training offers, and draft form answers for manual review. List missing facts instead of inventing them. "
        "When a SALTO training is not a direct fit yet, propose realistic pathway options: relevant organisations, European Solidarity Corps entry routes, "
        "bridge trainings, National Agency/SALTO questions, experience-building steps, ESC Humanitarian Aid up to 35, and Youth Exchange group leader routes. "
        "Answer in Spanish when the user writes Spanish. "
        f"User request: {message}"
    )


def _deterministic_answer(
    message: str,
    profile: OrganisationProfile,
    project: Project | None,
    form: dict[str, Any] | None,
    missing_fields: list[str],
    training: TrainingOffer | None = None,
) -> str:
    person = profile_name(profile) or "tu perfil"
    person_country = profile_country(profile) or "pais pendiente"
    organisation = represented_organisation_name(profile)
    website = str(profile.organisation.get("website") or "")
    expertise = ", ".join(profile.expertise) or "your recorded expertise"
    language_is_spanish = _looks_spanish(message)
    project_line = ""
    if project:
        topics = ", ".join(project.topics[:3]) or project.action_type
        project_line = (
            f"\n\nProyecto seleccionado: {project.title} ({project.reference}). "
            f"Encaje principal: {topics}."
            if language_is_spanish
            else f"\n\nSelected project: {project.title} ({project.reference}). Main fit: {topics}."
        )
    training_line = ""
    pathway_line = ""
    if training:
        eligible = ", ".join(training.eligible_participant_groups[:2] or training.eligible_countries[:4])
        languages = ", ".join(training.working_languages)
        course_link = training.canonical_url or "enlace pendiente"
        apply = training.application_url or "revisar desde la ficha del curso"
        for_whom = _truncate(training.for_whom, 700)
        costs = _training_cost_summary(training, language_is_spanish)
        training_line = (
            f"\n\nTraining seleccionado: {training.title} ({training.external_id}). "
            f"Tipo: {training.activity_type or 'pendiente'}. Deadline: {training.application_deadline_date or 'pendiente'}. "
            f"Elegibilidad: {eligible or 'revisar ficha'}. Idiomas: {languages or 'pendiente'}. "
            f"Para quién: {for_whom or 'revisar ficha'}. {costs}"
            f"Curso: {course_link}. Solicitud: {apply}."
            if language_is_spanish
            else f"\n\nSelected training: {training.title} ({training.external_id}). "
            f"Type: {training.activity_type or 'missing'}. Deadline: {training.application_deadline_date or 'missing'}. "
            f"Eligibility: {eligible or 'review source page'}. Languages: {languages or 'missing'}. "
            f"For whom: {for_whom or 'review source page'}. {costs}"
            f"Course: {course_link}. Application: {apply}."
        )
        if _should_offer_training_pathways(message, profile, training):
            pathway_line = _training_pathway_line(training, language_is_spanish)
    if not pathway_line and _should_list_pathways(message):
        pathway_line = _participation_pathways_line(profile, training, language_is_spanish)
    form_line = ""
    if form:
        questions = json.loads(form.get("questions_json") or "[]")
        labels = ", ".join(str(question.get("label")) for question in questions[:5] if question.get("label"))
        form_line = (
            f"\n\nFormulario detectado: {labels}."
            if language_is_spanish
            else f"\n\nDetected form fields: {labels}."
        )
    missing_line = ""
    if missing_fields:
        missing_text = ", ".join(missing_fields)
        missing_line = (
            f"\n\nDatos que conviene completar en el perfil: {missing_text}."
            if language_is_spanish
            else f"\n\nProfile data to complete: {missing_text}."
        )

    if language_is_spanish:
        if not project and ("perfil" in message.lower() or "buscar" in message.lower() or "definir" in message.lower()):
            return (
                f"Vamos a definir tu perfil personal ({person}, {person_country}). Empieza por completar: edad si aplica, rol "
                "(joven, youth worker, estudiante, educador), idiomas, experiencia, colectivos con los que trabajas, temas que quieres buscar, "
                "paises preferidos, disponibilidad y si necesitas una organizacion de envio, acogida o solicitante. "
                "Con eso puedo ayudarte a encontrar organizaciones y priorizar matches abiertos."
                f"{missing_line}"
            )
        org_line = (
            f"Si representas a {organisation}, usa sus datos como entidad solicitante. "
            if organisation
            else "Como persona, primero necesitas identificar una organizacion elegible o un grupo informal valido antes de rellenar campos de entidad solicitante. "
        )
        return (
            f"{person} puede usar su experiencia en {expertise} para preparar la solicitud. "
            f"{org_line}"
            f"Usa el perfil personal como fuente para identidad, pais ({person_country}), idiomas, experiencia y objetivos; "
            f"usa la web de la entidad solo si existe ({website or 'pendiente'}). "
            "Usa el proyecto como fuente para objetivos, temas, paises, coordinador y socios. "
            "No envíes nada automáticamente: revisa y copia las respuestas finales."
            f"{project_line}{training_line}{pathway_line}{form_line}{missing_line}"
        )
    return (
        f"{person} can use their experience in {expertise} to prepare this request. "
        "As an individual, first identify an eligible organisation or valid informal youth group route before filling applicant-organisation fields. "
        f"Use the person profile for identity, country ({person_country}), expertise and goals; use organisation website only if present ({website or 'missing'}). "
        "Use the project data for objectives, topics, countries and partner facts. "
        "Do not submit anything automatically: review and copy the final answers."
        f"{project_line}{training_line}{pathway_line}{form_line}{missing_line}"
    )


def _missing_profile_fields(profile: OrganisationProfile) -> list[str]:
    organisation = profile.organisation
    required = {
        "person.country": profile.person.get("country") or organisation.get("country"),
        "person.email": profile_email(profile),
        "person.role": profile.person.get("role"),
        "languages": profile.languages,
        "expertise": profile.expertise,
        "target_groups": profile.target_groups,
    }
    return [name for name, value in required.items() if not value]


def _suggestions(
    project: Project | None,
    form: dict[str, Any] | None,
    missing_fields: list[str],
    training: TrainingOffer | None = None,
) -> list[str]:
    suggestions = []
    if project and not project.node_ref:
        suggestions.append("Save the project as interesting to download the Project Card and review participating organisations.")
    if training and training.canonical_url:
        suggestions.append("Open the SALTO course page to review the full training details.")
    if training and training.application_url:
        suggestions.append("Open the SALTO application link and paste the form questions here before final drafting.")
    elif training:
        suggestions.append("Confirm the external application route from the SALTO course page.")
    if training and _training_targets_specialised_roles(training):
        suggestions.append("Ask for rutas alternativas: European Solidarity Corps, support/hosting organisations, bridge trainings and National Agency questions.")
    if form:
        suggestions.append("Run draft answers after checking the extracted fields.")
    if missing_fields:
        suggestions.append("Complete the missing profile fields before generating final application text.")
    return suggestions


def _training_cost_summary(training: TrainingOffer, spanish: bool) -> str:
    lines: list[str] = []
    if training.participation_fee:
        lines.append(("Cuota" if spanish else "Participation fee") + f": {_truncate(training.participation_fee, 260)}")
    if training.accommodation_and_food:
        lines.append(("Alojamiento/comida" if spanish else "Accommodation/food") + f": {_truncate(training.accommodation_and_food, 260)}")
    if training.travel_reimbursement:
        lines.append(("Viaje" if spanish else "Travel reimbursement") + f": {_truncate(training.travel_reimbursement, 260)}")
    if not lines and training.costs:
        lines.append(("Costes" if spanish else "Costs") + f": {_truncate(training.costs, 520)}")
    return " ".join(lines) + (" " if lines else "")


def _should_offer_training_pathways(message: str, profile: OrganisationProfile, training: TrainingOffer) -> bool:
    lower = message.lower()
    asks_for_options = any(
        marker in lower
        for marker in [
            "alternativa",
            "alternativas",
            "ruta",
            "camino",
            "no es para mi",
            "no es para mí",
            "not for me",
            "not a fit",
            "does not fit",
            "no encaja",
        ]
    )
    return asks_for_options or (_training_targets_specialised_roles(training) and not _profile_has_specialised_training_role(profile))


def _should_list_pathways(message: str) -> bool:
    lower = message.lower()
    return any(
        marker in lower
        for marker in [
            "opciones",
            "rutas",
            "vías",
            "vias",
            "edad",
            "31",
            "cuerpo europeo",
            "solidarity corps",
            "solidaridad",
            "youth exchange",
            "humanitarian aid",
            "primeros auxilios",
            "preparacionismo",
            "preparedness",
        ]
    )


def _participation_pathways_line(profile: OrganisationProfile, training: TrainingOffer | None, spanish: bool) -> str:
    pathways = evaluate_participation_pathways(profile, training=training)
    selected = [pathway for pathway in pathways if pathway.status in {"eligible", "possible", "build_profile", "not_primary"}]
    if spanish:
        lines = ["\n\nRutas evaluadas para tu perfil:"]
        for pathway in selected:
            actions = " ".join(pathway.actions[:2])
            lines.append(f"- {pathway.title}: {pathway.status_label}. {pathway.age_rule} {pathway.reason} Siguiente: {actions}")
        return "\n".join(lines)
    lines = ["\n\nPathways evaluated for your profile:"]
    for pathway in selected:
        actions = " ".join(pathway.actions[:2])
        lines.append(f"- {pathway.title}: {pathway.status_label}. {pathway.age_rule} {pathway.reason} Next: {actions}")
    return "\n".join(lines)


def _training_targets_specialised_roles(training: TrainingOffer) -> bool:
    text = " ".join([training.for_whom, " ".join(training.recommended_for)]).lower()
    return any(marker in text for marker in ["trainer", "mentor", "project coordinator", "coordinator"])


def _profile_has_specialised_training_role(profile: OrganisationProfile) -> bool:
    text = " ".join(
        [
            str(profile.person.get("role") or ""),
            *profile.expertise,
            *profile.target_groups,
            *profile.preferred_action_types,
        ]
    ).lower()
    return any(marker in text for marker in ["trainer", "mentor", "mentoring", "project coordinator", "coordinator", "youth worker"])


def _training_pathway_line(training: TrainingOffer, spanish: bool) -> str:
    if spanish:
        return (
            "\n\nLectura honesta: este training no parece un encaje directo todavía si no trabajas ya como trainer, mentor "
            "o project coordinator con el Cuerpo Europeo de Solidaridad. Rutas alternativas: 1. comprobar si puedes registrarte en el "
            f"Cuerpo Europeo de Solidaridad ({ESC_PORTAL_ES}); el portal oficial lo orienta a jóvenes de 18 a 30 años, con ayuda humanitaria "
            "hasta 35, y conecta a jóvenes registrados con organizaciones subvencionadas; 2. entrar primero colaborando con una organización "
            "de apoyo/acogida, una youth NGO local o una entidad con voluntariado ESC; 3. ofrecer tus workshops de bienestar digital, "
            "privacidad y preparación a una entidad que trabaje con voluntariado ESC para construir experiencia real; 4. buscar trainings puente "
            "sobre mentoring, youth work, European Solidarity Corps o preparedness para participantes menos senior; 5. escribir al organiser o a tu National Agency "
            "preguntando qué experiencia mínima aceptarían y qué pasos recomiendan antes de aplicar. "
            f"Curso de referencia: {training.canonical_url or 'enlace pendiente'}."
        )
    return (
        "\n\nHonest read: this training does not look like a direct fit yet unless you already work as a trainer, mentor "
        "or project coordinator in European Solidarity Corps. Alternative routes: 1. check whether you can register in the European Solidarity Corps "
        f"({ESC_PORTAL_ES}); the official portal targets young people aged 18 to 30, with humanitarian volunteering up to 35, and connects registered "
        "young people with funded organisations; 2. start with a support/hosting organisation, local youth NGO or entity working with ESC volunteers; "
        "3. offer your digital well-being, privacy and preparedness workshops to an organisation working with ESC volunteers; 4. look for bridge trainings "
        "on mentoring, youth work, European Solidarity Corps or preparedness for less senior participants; 5. ask the organiser or your National Agency what minimum experience they expect "
        f"and what steps they recommend before applying. Reference course: {training.canonical_url or 'missing link'}."
    )


def _looks_spanish(message: str) -> bool:
    lower = message.lower()
    return any(
        word in lower
        for word in [
            "rellenar",
            "formulario",
            "ayuda",
            "datos",
            "proyecto",
            "perfil",
            "solicitud",
            "alternativa",
            "alternativas",
            "ruta",
            "camino",
            "este",
            "para mi",
            "para mí",
        ]
    )
