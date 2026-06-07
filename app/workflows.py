from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from app.db import Database
from app.erasmus.client import ErasmusClient
from app.erasmus.models import Organisation, Project, normalize_project_card, normalize_project_document
from app.profile import OrganisationProfile
from app.scoring.service import score_project
from app.salto.client import SaltoClient
from app.salto.models import SaltoSearchFilters
from app.salto.scoring import score_training_offer


class SyncWorkflow:
    def __init__(self, db: Database, client: ErasmusClient, profile: OrganisationProfile) -> None:
        self.db = db
        self.client = client
        self.profile = profile

    def run(
        self,
        call_year: str = "2024",
        status: str = "ongoing",
        max_pages: int | None = 1,
        page_size: int = 100,
        keyword: str = "",
    ) -> dict[str, Any]:
        payload = self.client.build_search_payload(
            call_year=call_year,
            status=status,
            from_offset=0,
            size=page_size,
            keyword=keyword,
        )
        total_seen = 0
        for page in self.client.iter_search_pages(payload, max_pages=max_pages):
            for raw in page.get("projectDocuments") or []:
                project = normalize_project_document(raw)
                if not project.reference:
                    continue
                self.db.upsert_project(project)
                self.db.save_score(project.reference, score_project(project, self.profile))
                total_seen += 1
        self.db.record_sync_run("success", total_seen, f"Synced {total_seen} projects.")
        return {"status": "success", "total_seen": total_seen}


class LeadWorkflow:
    def __init__(self, db: Database, client: ErasmusClient, downloads_dir: str | Path) -> None:
        self.db = db
        self.client = client
        self.downloads_dir = Path(downloads_dir)

    def mark_interesting(self, reference: str) -> dict[str, Any]:
        self.db.set_lead_status(reference, "interesting")
        return self.download_pdf(reference)

    def download_pdf(self, reference: str) -> dict[str, Any]:
        detail = self.client.get_project_by_reference(reference)
        documents = detail.get("projectDocuments") or []
        if not documents:
            raise ValueError(f"No Erasmus+ project found for reference {reference}")
        search_project = normalize_project_document(documents[0])
        project_id = documents[0].get("projectId")
        if not project_id:
            raise ValueError(f"Project {reference} does not include projectId")
        card = self.client.get_project_card(project_id)
        project = _merge_card_with_search_project(normalize_project_card(card), search_project)
        if not project.reference:
            project.reference = reference
        self.db.upsert_project(project)
        if not project.node_ref:
            raise ValueError(f"Project {reference} does not include nodeRef for PDF export")
        destination = self.downloads_dir / _safe_name(reference) / "project-card.pdf"
        size = self.client.download_project_pdf(project.node_ref, reference, destination)
        stored_path = _stored_path(destination)
        self.db.save_pdf(reference, stored_path, size)
        self.db.set_lead_status(reference, "pdf_downloaded")
        return {"status": "pdf_downloaded", "reference": reference, "pdf_path": stored_path, "size_bytes": size}


class SaltoSyncWorkflow:
    def __init__(self, db: Database, client: SaltoClient, profile: OrganisationProfile) -> None:
        self.db = db
        self.client = client
        self.profile = profile

    def run(
        self,
        filters: SaltoSearchFilters | None = None,
        max_pages: int | None = 1,
        page_size: int = 10,
        fetch_details: bool = True,
    ) -> dict[str, Any]:
        if filters is None:
            filters = SaltoSearchFilters(deadline_after=date.today().isoformat())
        total_seen = 0
        detail_errors = 0
        for page in self.client.iter_training_pages(filters=filters, max_pages=max_pages, page_size=page_size):
            for offer in page.offers:
                if not offer.external_id:
                    continue
                stored_offer = offer
                if fetch_details:
                    try:
                        stored_offer = self.client.get_training_detail(offer)
                    except Exception as exc:  # noqa: BLE001 - keep browse result when a detail page fails
                        detail_errors += 1
                        stored_offer.raw = {**stored_offer.raw, "detail_error": str(exc)}
                self.db.upsert_training_offer(stored_offer)
                self.db.save_training_score(stored_offer.external_id, score_training_offer(stored_offer, self.profile))
                total_seen += 1
        message = f"Synced {total_seen} SALTO training offers."
        if detail_errors:
            message += f" Detail fetch errors: {detail_errors}."
        self.db.record_sync_run("success", total_seen, message)
        return {"status": "success", "total_seen": total_seen, "detail_errors": detail_errors}


def _safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_") or "project"


def _stored_path(path: Path) -> str:
    if not path.is_absolute():
        return str(path)
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def _merge_card_with_search_project(card_project: Project, search_project: Project) -> Project:
    card_project.reference = card_project.reference or search_project.reference
    card_project.title = card_project.title or search_project.title
    card_project.call_year = card_project.call_year or search_project.call_year
    card_project.action_type = card_project.action_type or search_project.action_type
    card_project.key_action = card_project.key_action or search_project.key_action
    card_project.status = card_project.status or search_project.status
    card_project.topics = card_project.topics or search_project.topics
    card_project.countries = card_project.countries or search_project.countries
    card_project.summary = card_project.summary or search_project.summary
    card_project.coordinator = _merge_organisation(card_project.coordinator, search_project.coordinator)
    card_project.partners = _merge_organisations(card_project.partners, search_project.partners)
    return card_project


def _merge_organisations(card_orgs: list[Organisation], search_orgs: list[Organisation]) -> list[Organisation]:
    merged: list[Organisation] = []
    for index, card_org in enumerate(card_orgs):
        fallback = search_orgs[index] if index < len(search_orgs) else None
        merged.append(_merge_organisation(card_org, fallback) or card_org)
    if not merged:
        merged = search_orgs
    return merged


def _merge_organisation(card_org: Organisation | None, search_org: Organisation | None) -> Organisation | None:
    if not card_org:
        return search_org
    if search_org and not card_org.country:
        card_org.country = search_org.country
    if search_org and not card_org.website:
        card_org.website = search_org.website
    return card_org
