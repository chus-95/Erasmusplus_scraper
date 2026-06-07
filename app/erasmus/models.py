from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping


@dataclass
class Organisation:
    name: str
    country: str = ""
    website: str = ""
    pic: str = ""
    role: str = ""
    region: str = ""
    city: str = ""
    phone: str = ""
    address: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Project:
    reference: str
    title: str
    project_id: str = ""
    node_ref: str = ""
    call_year: str = ""
    action_type: str = ""
    key_action: str = ""
    status: str = ""
    topics: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    summary: str = ""
    start_date: str = ""
    end_date: str = ""
    grant_amount: float | None = None
    coordinator: Organisation | None = None
    partners: list[Organisation] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_project_document(raw: Mapping[str, Any]) -> Project:
    topics = _split_pipe(raw.get("projectTags"))
    countries = _split_pipe(raw.get("projectCoverage"))
    coordinator = _normalise_search_organisation(raw.get("coordinator") or {}, "coordinator")
    partners = [_normalise_search_organisation(item, "partner") for item in raw.get("partners") or []]
    summary_parts = [
        raw.get("projectDescription"),
        raw.get("projectDescriptionBackground"),
        raw.get("projectDescriptionObjectives"),
        raw.get("projectDescriptionImplementation"),
        raw.get("projectDescriptionResults"),
    ]
    return Project(
        reference=str(raw.get("projectName") or raw.get("projectReference") or ""),
        title=str(raw.get("projectTitle") or raw.get("title") or ""),
        project_id=str(raw.get("projectId") or ""),
        call_year=str(raw.get("projectCallYear") or ""),
        action_type=str(raw.get("projectLevel3Label") or ""),
        key_action=str(raw.get("projectLevel2Label") or ""),
        status=str(raw.get("projectStatus") or ""),
        topics=topics,
        countries=countries,
        summary=_join_text(summary_parts),
        start_date=str(raw.get("projectStartDate") or ""),
        end_date=str(raw.get("projectEndDate") or ""),
        grant_amount=_float_or_none(raw.get("projectGrantedEuAmount")),
        coordinator=coordinator,
        partners=partners,
        raw=dict(raw),
    )


def normalize_project_card(raw: Mapping[str, Any]) -> Project:
    project = raw.get("project") or {}
    coordinator = _normalise_card_organisation(raw.get("coordinating") or {}, "coordinator")
    partners = [_normalise_card_organisation(item, "partner") for item in raw.get("partners") or []]
    summary = _join_text(
        [
            project.get("summaryObjectives"),
            project.get("summaryActivities"),
            project.get("summaryImpact"),
            project.get("reportSummaryBackground"),
            project.get("reportSummaryObjectives"),
            project.get("reportSummaryImplementation"),
            project.get("reportSummaryResults"),
        ]
    )
    return Project(
        reference=str(project.get("projectReference") or project.get("identifier") or ""),
        title=str(project.get("title") or ""),
        project_id=_node_uuid(project.get("nodeRef")),
        node_ref=str(project.get("nodeRef") or ""),
        call_year=str(project.get("callYear") or ""),
        action_type=str(project.get("level3Label") or ""),
        key_action=str(project.get("level2Label") or ""),
        status=str(project.get("projectStatus") or ""),
        topics=_split_pipe(project.get("tags")),
        countries=_split_country_values(project.get("countries")),
        summary=summary,
        start_date=str(project.get("startDate") or ""),
        end_date=str(project.get("endDate") or ""),
        grant_amount=_float_or_none(project.get("grantedAmount")),
        coordinator=coordinator,
        partners=partners,
        raw=dict(raw),
    )


def _normalise_search_organisation(raw: Mapping[str, Any], role: str) -> Organisation:
    return Organisation(
        name=str(raw.get("organisationName") or ""),
        country=str(raw.get("organisationCountry") or ""),
        website=str(raw.get("organisationWebsite") or ""),
        pic=str(raw.get("organisationPIC") or ""),
        role=str(raw.get("organisationRole") or role),
        region=str(raw.get("organisationRegion") or ""),
        city=str(raw.get("organisationCity") or ""),
        raw=dict(raw),
    )


def _normalise_card_organisation(raw: Mapping[str, Any], role: str) -> Organisation:
    return Organisation(
        name=str(raw.get("name") or ""),
        country=_country_value(raw.get("country")),
        website=str(raw.get("website") or ""),
        pic=str(raw.get("pic") or ""),
        role=role,
        region=str(raw.get("region") or ""),
        city=str(raw.get("city") or ""),
        phone=str(raw.get("phone") or ""),
        address=str(raw.get("address") or ""),
        raw=dict(raw),
    )


def _split_pipe(value: Any) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in str(value).split("|") if part and part.strip()]


def _split_country_values(value: Any) -> list[str]:
    return [part for part in _split_pipe(value) if _country_value(part)]


def _country_value(value: Any) -> str:
    country = str(value or "").strip()
    if country.isdigit():
        return ""
    return country


def _join_text(parts: list[Any]) -> str:
    return "\n\n".join(str(part).strip() for part in parts if part and str(part).strip())


def _float_or_none(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _node_uuid(node_ref: Any) -> str:
    if not node_ref:
        return ""
    return str(node_ref).rstrip("/").split("/")[-1]
