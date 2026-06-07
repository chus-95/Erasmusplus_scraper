from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SaltoSearchFilters:
    keyword: str = ""
    country: str = ""
    participating_country: str = ""
    activity_type: str = ""
    organizer_types: list[str] = field(default_factory=list)
    order: str = "applicationDeadline"
    begin_after: str = ""
    begin_before: str = ""
    deadline_after: str = ""
    deadline_before: str = ""
    accessible_for_disabled: bool = False

    def to_query(self, offset: int = 0, limit: int = 10) -> dict[str, str | list[str]]:
        query: dict[str, str | list[str]] = {
            "b_offset": str(offset),
            "b_limit": str(limit),
            "b_order": self.order,
            "b_keyword": self.keyword,
            "b_begin_date_after_day": "",
            "b_begin_date_after_month": "",
            "b_begin_date_after_year": "",
            "b_begin_date_before_day": "",
            "b_begin_date_before_month": "",
            "b_begin_date_before_year": "",
            "b_end_date_after_day": "",
            "b_end_date_after_month": "",
            "b_end_date_after_year": "",
            "b_end_date_before_day": "",
            "b_end_date_before_month": "",
            "b_end_date_before_year": "",
            "b_activity_type": self.activity_type,
            "b_country": self.country,
            "b_participating_countries": self.participating_country,
            "b_application_deadline_after_day": "",
            "b_application_deadline_after_month": "",
            "b_application_deadline_after_year": "",
            "b_application_deadline_before_day": "",
            "b_application_deadline_before_month": "",
            "b_application_deadline_before_year": "",
        }
        _assign_date(query, "b_begin_date_after", self.begin_after)
        _assign_date(query, "b_begin_date_before", self.begin_before)
        _assign_date(query, "b_application_deadline_after", self.deadline_after)
        _assign_date(query, "b_application_deadline_before", self.deadline_before)
        if self.accessible_for_disabled:
            query["b_accessible_for_disabled"] = "1"
        if self.organizer_types:
            query["b_training_organizer_type[]"] = self.organizer_types
        return query


@dataclass
class TrainingOffer:
    external_id: str
    title: str = ""
    canonical_url: str = ""
    source: str = "salto"
    activity_type: str = ""
    date_raw: str = ""
    activity_start_date: str = ""
    activity_end_date: str = ""
    place: str = ""
    activity_city: str = ""
    activity_country: str = ""
    summary: str = ""
    description: str = ""
    objectives: str = ""
    for_whom: str = ""
    application_deadline_raw: str = ""
    application_deadline_date: str = ""
    selection_date: str = ""
    eligible_participant_groups: list[str] = field(default_factory=list)
    eligible_countries: list[str] = field(default_factory=list)
    recommended_for: list[str] = field(default_factory=list)
    working_languages: list[str] = field(default_factory=list)
    participant_count: int | None = None
    organiser: str = ""
    coorganisers: list[str] = field(default_factory=list)
    contact_name: str = ""
    contact_email: str = ""
    costs: str = ""
    participation_fee: str = ""
    accommodation_and_food: str = ""
    travel_reimbursement: str = ""
    application_url: str = ""
    application_method: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def merged_with(self, other: "TrainingOffer") -> "TrainingOffer":
        data = self.to_dict()
        for key, value in other.to_dict().items():
            if key == "raw":
                data["raw"] = {**self.raw, **other.raw}
            elif isinstance(value, list):
                merged = _merge_list(data.get(key) or [], value)
                if merged:
                    data[key] = merged
            elif value not in (None, "", 0):
                data[key] = value
        return TrainingOffer(**data)


@dataclass
class TrainingPage:
    total: int
    offers: list[TrainingOffer]
    next_offset: int | None = None


def _assign_date(query: dict[str, str | list[str]], prefix: str, value: str) -> None:
    if not value:
        return
    try:
        year, month, day = value.split("-", 2)
    except ValueError:
        return
    query[f"{prefix}_day"] = str(int(day))
    query[f"{prefix}_month"] = str(int(month))
    query[f"{prefix}_year"] = str(int(year))


def _merge_list(first: list[Any], second: list[Any]) -> list[Any]:
    merged: list[Any] = []
    seen: set[str] = set()
    for item in [*first, *second]:
        key = str(item).strip().lower()
        if key and key not in seen:
            seen.add(key)
            merged.append(item)
    return merged
