from __future__ import annotations

from dataclasses import asdict, dataclass, field

from app.profile import OrganisationProfile
from app.salto.models import TrainingOffer


ESC_PORTAL_ES = "https://youth.europa.eu/solidarity_es"
ESC_OFFICIAL_ABOUT = "https://youth.europa.eu/solidarity/young-people/about_en"
ERASMUS_YOUTH_EXCHANGES = "https://erasmus-plus.ec.europa.eu/programme-guide/part-b/key-action-1/youth-exchanges"


@dataclass
class ParticipationPathway:
    id: str
    title: str
    status: str
    age_rule: str
    reason: str
    actions: list[str] = field(default_factory=list)
    source_url: str = ""

    @property
    def status_label(self) -> str:
        return _status_label(self.status)

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["status_label"] = self.status_label
        return data


def _status_label(status: str) -> str:
    return {
        "eligible": "Encaja",
        "possible": "Posible",
        "build_profile": "Construir perfil",
        "not_primary": "No principal",
        "needs_data": "Faltan datos",
        "not_eligible": "No elegible",
    }.get(status, status.replace("_", " "))


def evaluate_participation_pathways(
    profile: OrganisationProfile,
    training: TrainingOffer | None = None,
) -> list[ParticipationPathway]:
    age = _profile_age(profile)
    role_text = _profile_role_text(profile)
    pathways = [
        _salto_training_pathway(age, role_text),
        _esc_volunteering_pathway(age),
        _esc_humanitarian_pathway(age),
        _youth_exchange_participant_pathway(age),
        _youth_exchange_group_leader_pathway(age),
    ]
    if training and _training_targets_specialised_roles(training) and not _has_specialised_training_role(role_text):
        pathways.append(_trainer_mentor_bridge_pathway(training))
    return pathways


def _salto_training_pathway(age: int | None, role_text: str) -> ParticipationPathway:
    age_prefix = f"Con {age}, " if age is not None else ""
    if age is not None and age < 18:
        status = "not_eligible"
        reason = "La mayoría de trainings SALTO para youth workers/trainers requieren participantes adultos."
    elif _has_adult_learning_role(role_text):
        status = "possible"
        reason = f"{age_prefix}puedes encajar: los trainings SALTO para youth workers, trainers, mentors, project coordinators o NGO staff suelen tener mínimo 18 y sin límite superior general; decide el rol/experiencia."
    else:
        status = "possible"
        reason = f"{age_prefix}no se descarta SALTO por edad; falta reforzar o documentar rol de youth worker, trainer, mentor, coordinator, NGO staff o facilitador/a."
    return ParticipationPathway(
        id="salto_training_courses",
        title="SALTO Training Courses",
        status=status,
        age_rule="Normalmente mínimo 18; sin límite superior general en muchas formaciones.",
        reason=reason,
        actions=[
            "Buscar trainings SALTO por temas: first aid, preparedness, wellbeing, digital safety, mentoring.",
            "Completar perfil con rol, experiencia facilitando talleres, idiomas y disponibilidad.",
            "Si el training es senior, pedir al organiser qué experiencia mínima aceptan.",
        ],
        source_url="https://www.salto-youth.net/tools/european-training-calendar/browse/",
    )


def _esc_volunteering_pathway(age: int | None) -> ParticipationPathway:
    if age is None:
        status = "needs_data"
        reason = "Necesito tu edad para evaluar el límite oficial del voluntariado estándar."
        actions = ["Completar edad en el perfil antes de priorizar voluntariado ESC estándar."]
    elif 18 <= age <= 30:
        status = "eligible"
        reason = "Puedes explorar voluntariado ESC estándar si cumples residencia/país y otros requisitos de la oportunidad."
        actions = [
            "Registrarte en el portal ESC y buscar organizaciones con Quality Label.",
            "Filtrar oportunidades estándar por tema, país, duración e idioma.",
        ]
    elif age > 30:
        status = "not_primary"
        reason = f"Con {age}, el voluntariado estándar ESC 18-30 ya no sería la ruta principal."
        actions = [
            "No priorizar voluntariado ESC estándar como participante.",
            "Usar el ecosistema ESC para identificar organizaciones con Quality Label y proponer colaboración, mentoring o apoyo formativo.",
        ]
    else:
        status = "not_eligible"
        reason = "Aún no llegas al mínimo de 18 para iniciar la actividad."
        actions = ["Esperar a cumplir el mínimo de edad o explorar actividades juveniles no ESC con una organización local."]
    return ParticipationPathway(
        id="esc_volunteering",
        title="European Solidarity Corps normal",
        status=status,
        age_rule="18-30 al inicio de la actividad.",
        reason=reason,
        actions=actions,
        source_url=ESC_OFFICIAL_ABOUT,
    )


def _esc_humanitarian_pathway(age: int | None) -> ParticipationPathway:
    if age is None:
        status = "needs_data"
        reason = "Necesito tu edad para confirmar la ventana de Humanitarian Aid."
        actions = ["Completar edad en el perfil y revisar oportunidades Humanitarian Aid en el portal ESC."]
    elif 18 <= age <= 35:
        status = "possible"
        reason = f"Con {age}, Humanitarian Aid dentro del Cuerpo Europeo de Solidaridad sigue siendo una vía posible si cumples los demás requisitos."
        actions = [
            f"Comprobar registro y oportunidades en {ESC_PORTAL_ES}.",
            "Buscar experiencia previa en voluntariado, seguridad, primeros auxilios, preparación y apoyo comunitario.",
            "Priorizar entidades con proyectos humanitarios o de resiliencia comunitaria.",
        ]
    elif age > 35:
        status = "not_primary"
        reason = "La vía Humanitarian Aid deja de ser principal por edad si superas 35 al inicio."
        actions = [
            "Usar Humanitarian Aid como mapa de entidades y competencias, no como ruta principal de participación.",
            "Buscar roles profesionales, formativos o de colaboración con organizaciones humanitarias.",
        ]
    else:
        status = "not_eligible"
        reason = "Aún no llegas al mínimo de 18."
        actions = ["Esperar a cumplir el mínimo de edad y construir experiencia comunitaria mientras tanto."]
    return ParticipationPathway(
        id="esc_humanitarian_aid",
        title="European Solidarity Corps Humanitarian Aid",
        status=status,
        age_rule="18 hasta 35 al inicio de la actividad.",
        reason=reason,
        actions=actions,
        source_url=ESC_OFFICIAL_ABOUT,
    )


def _youth_exchange_participant_pathway(age: int | None) -> ParticipationPathway:
    if age is None:
        status = "needs_data"
        reason = "Necesito edad para evaluar si puedes ir como participante joven."
        actions = ["Completar edad antes de priorizar esta ruta."]
    elif 13 <= age <= 30:
        status = "eligible"
        reason = "Puedes entrar como participante joven si encajas con el grupo y país de la organización."
        actions = [
            "Buscar una organización de envío/acogida que organice Youth Exchanges sobre tus temas.",
            "Preparar motivación, disponibilidad y encaje con el grupo participante.",
        ]
    elif age > 30:
        status = "not_primary"
        reason = f"Con {age}, la vía de participante joven 13-30 deja de ser principal."
        actions = [
            "No priorizar esta ruta como participante joven.",
            "Pasar la búsqueda a group leader, facilitator, mentor o apoyo adulto dentro de una organización.",
        ]
    else:
        status = "not_eligible"
        reason = "Aún no llegas al mínimo de 13."
        actions = ["Explorar actividades locales con una organización juvenil hasta cumplir el mínimo."]
    return ParticipationPathway(
        id="youth_exchange_participant",
        title="Youth Exchange como participante",
        status=status,
        age_rule="13-30 como participante joven.",
        reason=reason,
        actions=actions,
        source_url=ERASMUS_YOUTH_EXCHANGES,
    )


def _youth_exchange_group_leader_pathway(age: int | None) -> ParticipationPathway:
    if age is None:
        status = "needs_data"
        reason = "Necesito edad, aunque el punto clave es ser mayor de 18 y tener una organización/grupo."
    elif age >= 18:
        status = "possible"
        reason = f"Con {age} puedes explorar Youth Exchanges como group leader, facilitator o apoyo adulto si una organización te incorpora."
    else:
        status = "not_eligible"
        reason = "El group leader debe ser adulto."
    return ParticipationPathway(
        id="youth_exchange_group_leader",
        title="Youth Exchange como group leader",
        status=status,
        age_rule="Mínimo 18 como group leader; no aplica el límite de participante joven.",
        reason=reason,
        actions=[
            "Contactar youth NGOs, asociaciones locales o grupos informales que organicen intercambios.",
            "Presentar tu experiencia en talleres, bienestar digital, privacidad, primeros auxilios o preparación.",
            "Pedir rol de group leader, facilitator, mentor o apoyo de preparación del grupo.",
        ],
        source_url=ERASMUS_YOUTH_EXCHANGES,
    )


def _trainer_mentor_bridge_pathway(training: TrainingOffer) -> ParticipationPathway:
    return ParticipationPathway(
        id="trainer_mentor_bridge",
        title="Ruta puente hacia trainings senior",
        status="build_profile",
        age_rule="La edad no bloquea; bloquea más el rol/experiencia específica.",
        reason=f"El training {training.title or training.external_id} apunta a trainers, mentors o project coordinators. Si todavía no tienes ese rol, conviene construirlo antes de aplicar.",
        actions=[
            f"Registrarte o revisar opciones en el Cuerpo Europeo de Solidaridad: {ESC_PORTAL_ES}.",
            "Colaborar con una organización de apoyo/acogida, youth NGO o entidad con voluntariado ESC.",
            "Ofrecer talleres de preparedness, primeros auxilios, bienestar digital o privacidad para ganar experiencia demostrable.",
            "Buscar trainings puente sobre mentoring, youth work, ESC, facilitation o crisis preparedness.",
            "Escribir al organiser/National Agency preguntando qué experiencia mínima aceptarían.",
        ],
        source_url=training.canonical_url or "https://www.salto-youth.net/tools/european-training-calendar/browse/",
    )


def _profile_age(profile: OrganisationProfile) -> int | None:
    raw = str(profile.person.get("age") or "").strip()
    return int(raw) if raw.isdigit() else None


def _profile_role_text(profile: OrganisationProfile) -> str:
    return " ".join(
        [
            str(profile.person.get("role") or ""),
            *profile.expertise,
            *profile.target_groups,
            *profile.preferred_action_types,
            *profile.support_needs,
        ]
    ).lower()


def _has_adult_learning_role(text: str) -> bool:
    return any(
        marker in text
        for marker in [
            "youth worker",
            "trainer",
            "mentor",
            "coordinator",
            "ngo",
            "facilitator",
            "facilitation",
            "educator",
            "workshop",
            "project manager",
            "technology consultant",
        ]
    )


def _training_targets_specialised_roles(training: TrainingOffer) -> bool:
    text = " ".join([training.for_whom, " ".join(training.recommended_for)]).lower()
    return any(marker in text for marker in ["trainer", "mentor", "project coordinator", "coordinator"])


def _has_specialised_training_role(text: str) -> bool:
    return any(marker in text for marker in ["trainer", "mentor", "mentoring", "project coordinator", "coordinator", "youth worker"])
