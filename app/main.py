from __future__ import annotations

import asyncio
import json
import re
from contextlib import suppress
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from app.ai.providers import list_ollama_models, provider_from_settings
from app.chat.service import answer_chat
from app.db import Database
from app.erasmus.client import ErasmusClient
from app.erasmus.models import Project, normalize_project_card, normalize_project_document
from app.forms.service import draft_form_answers, extract_form_questions, strip_html_form_text
from app.pathways import evaluate_participation_pathways
from app.profile import (
    OrganisationProfile,
    load_profile,
    profile_country,
    profile_name,
    represented_organisation_name,
    save_profile,
)
from app.profile_intake import profile_guidance_questions, profile_update_from_intake
from app.salto.client import SaltoClient
from app.salto.discovery import salto_lookup_query_from_message, select_best_training_offer
from app.salto.models import SaltoSearchFilters, TrainingOffer
from app.salto.scheduler import SaltoDailyScheduler
from app.salto.scoring import score_training_offer
from app.settings import AppSettings, get_settings
from app.workflows import LeadWorkflow, SaltoSyncWorkflow, SyncWorkflow


APP_NAME = "Puente Erasmus"
APP_SUBTITLE = "Encuentra organización, prioriza proyectos y prepara tu solicitud"
ASSET_VERSION = "20260607-ai-selector-v2"

settings = get_settings()
app = FastAPI(title=APP_NAME)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")
db = Database(settings.db_path)
db.init()
_scheduler_task: asyncio.Task[None] | None = None


def _client() -> ErasmusClient:
    return ErasmusClient(rate_limit_seconds=settings.rate_limit_seconds)


def _salto_client() -> SaltoClient:
    return SaltoClient(rate_limit_seconds=settings.rate_limit_seconds)


def _profile() -> OrganisationProfile:
    try:
        return load_profile(settings.profile_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.on_event("startup")
async def start_salto_scheduler() -> None:
    global _scheduler_task
    if settings.salto_scheduler_enabled:
        _scheduler_task = asyncio.create_task(_salto_scheduler_loop())


@app.on_event("shutdown")
async def stop_salto_scheduler() -> None:
    if _scheduler_task:
        _scheduler_task.cancel()
        with suppress(asyncio.CancelledError):
            await _scheduler_task


async def _salto_scheduler_loop() -> None:
    while True:
        try:
            scheduler = SaltoDailyScheduler(
                db,
                SaltoSyncWorkflow(db, _salto_client(), _profile()),
                daily_times=settings.salto_daily_times,
                max_pages=settings.salto_default_max_pages,
                page_size=settings.salto_page_size,
                fetch_details=True,
            )
            await asyncio.to_thread(scheduler.run_pending)
        except Exception as exc:  # noqa: BLE001 - scheduled sync must not kill the app
            db.record_sync_run("error", 0, f"SALTO scheduled sync failed: {exc}")
        await asyncio.sleep(60)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request) -> HTMLResponse:
    profile = _profile()
    opportunities = db.list_opportunities(limit=20)
    training_offers = db.list_training_offers(limit=30)
    saved_leads = [_with_participants(item) for item in db.list_saved_leads(limit=20)]
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_name": APP_NAME,
            "app_subtitle": APP_SUBTITLE,
            "asset_version": ASSET_VERSION,
            "settings": settings,
            "opportunities": opportunities,
            "training_offers": training_offers,
            "saved_leads": saved_leads,
            "profile": profile,
            "pathways": _dashboard_pathways(profile),
            "profile_text": _profile_text(profile),
            "profile_path": settings.profile_path,
            "summary": db.dashboard_summary(),
            "ai_provider": settings.ai_provider,
            "first_reference": opportunities[0]["reference"] if opportunities else "",
        },
    )


def _dashboard_pathways(profile: OrganisationProfile) -> list[dict[str, object]]:
    active_statuses = {"eligible", "possible", "build_profile"}
    return [
        pathway.to_dict()
        for pathway in evaluate_participation_pathways(profile)
        if pathway.status in active_statuses
    ]


@app.post("/api/sync/run")
def run_sync(
    call_year: Annotated[str, Form()] = settings.default_call_year,
    status: Annotated[str, Form()] = settings.default_status,
    max_pages: Annotated[int, Form()] = 1,
    keyword: Annotated[str, Form()] = "",
) -> dict[str, object]:
    workflow = SyncWorkflow(db, _client(), _profile())
    return workflow.run(
        call_year=call_year,
        status=status,
        max_pages=max_pages,
        page_size=settings.page_size,
        keyword=keyword,
    )


@app.post("/api/salto/sync/run")
def run_salto_sync(
    max_pages: Annotated[int, Form()] = settings.salto_default_max_pages,
    keyword: Annotated[str, Form()] = "",
    participating_country: Annotated[str, Form()] = "",
    activity_type: Annotated[str, Form()] = "",
    fetch_details: Annotated[bool, Form()] = True,
) -> dict[str, object]:
    filters = SaltoSearchFilters(
        keyword=keyword,
        participating_country=participating_country,
        activity_type=activity_type,
        deadline_after=date.today().isoformat(),
    )
    workflow = SaltoSyncWorkflow(db, _salto_client(), _profile())
    return workflow.run(
        filters=filters,
        max_pages=max_pages,
        page_size=settings.salto_page_size,
        fetch_details=fetch_details,
    )


@app.post("/api/salto/import-url")
def import_salto_url(canonical_url: Annotated[str, Form()]) -> dict[str, object]:
    url = canonical_url.strip()
    external_id = _salto_training_id_from_url(url)
    if not external_id:
        raise HTTPException(status_code=400, detail="Pega una URL válida de un training SALTO.")
    profile = _profile()
    offer = _salto_client().get_training_detail(TrainingOffer(external_id=external_id, canonical_url=url))
    db.upsert_training_offer(offer)
    score = score_training_offer(offer, profile)
    db.save_training_score(offer.external_id, score)
    return {
        "status": "imported",
        "external_id": offer.external_id,
        "title": offer.title,
        "score": score.total,
        "warnings": score.warnings,
    }


@app.get("/api/training-offers")
def list_training_offers(limit: int = Query(default=50, ge=1, le=500)) -> list[dict[str, object]]:
    return db.list_training_offers(limit=limit)


@app.get("/api/training-offers/{external_id}/data")
def training_offer_data(external_id: str) -> dict[str, object]:
    try:
        offer = db.get_training_offer(external_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Training offer {external_id} not found") from exc
    return {"training": offer}


@app.post("/api/training-offers/{external_id}/status")
def training_offer_status(
    external_id: str,
    status: Annotated[str, Form()] = "interesting",
    notes: Annotated[str, Form()] = "",
) -> dict[str, object]:
    db.set_training_status(external_id, status, notes)
    return {"status": "saved", "external_id": external_id, "application_status": status}


@app.post("/api/profile/save")
def profile_save(
    person_name: Annotated[str, Form()] = "",
    person_country: Annotated[str, Form()] = "",
    person_email: Annotated[str, Form()] = "",
    person_age: Annotated[str, Form()] = "",
    person_role: Annotated[str, Form()] = "",
    person_bio: Annotated[str, Form()] = "",
    person_goals: Annotated[str, Form()] = "",
    availability: Annotated[str, Form()] = "",
    organisation_name: Annotated[str, Form()] = "",
    website: Annotated[str, Form()] = "",
    contact_person: Annotated[str, Form()] = "",
    contact_email: Annotated[str, Form()] = "",
    languages: Annotated[str, Form()] = "",
    expertise: Annotated[str, Form()] = "",
    target_groups: Annotated[str, Form()] = "",
    preferred_topics: Annotated[str, Form()] = "",
    preferred_countries: Annotated[str, Form()] = "",
    preferred_action_types: Annotated[str, Form()] = "",
    organisation_types: Annotated[str, Form()] = "",
    needed_roles: Annotated[str, Form()] = "",
    exclusions: Annotated[str, Form()] = "",
    support_needs: Annotated[str, Form()] = "",
) -> dict[str, object]:
    current = _profile()
    profile = save_profile(
        settings.profile_path,
        {
            "person": {
                "name": person_name,
                "country": person_country,
                "email": person_email,
                "age": person_age,
                "role": person_role,
                "bio": person_bio,
                "goals": person_goals,
                "availability": availability,
            },
            "organisation": {
                "name": organisation_name,
                "country": "",
                "website": website,
                "contact_person": contact_person,
                "contact_email": contact_email,
            },
            "languages": languages,
            "expertise": expertise,
            "target_groups": target_groups,
            "preferred_topics": preferred_topics,
            "preferred_countries": preferred_countries,
            "preferred_action_types": preferred_action_types,
            "support_needs": support_needs,
            "participation": current.participation,
            "partner_preferences": {
                "needed_roles": needed_roles,
                "organisation_types": organisation_types,
                "countries": preferred_countries,
            },
            "exclusions": exclusions,
            "outreach": current.outreach,
        },
    )
    return {"status": "saved", "profile": _profile_payload(profile), "message": "Perfil guardado. Busca oportunidades abiertas para recalcular matches."}


@app.post("/api/profile/intake")
async def profile_intake(
    intake_text: Annotated[str, Form()] = "",
    person_country: Annotated[str, Form()] = "",
    person_role: Annotated[str, Form()] = "",
    upload: Annotated[UploadFile | None, File()] = None,
) -> dict[str, object]:
    upload_text = ""
    if upload and upload.filename:
        upload_text = await _extract_upload_text(upload)
    seed_text = "\n\n".join(part.strip() for part in [intake_text, upload_text] if part.strip())
    if not seed_text and any(value.strip() for value in [person_country, person_role]):
        seed_text = f"Vivo en {person_country}. Soy {person_role}."
    if not seed_text:
        raise HTTPException(status_code=400, detail="Añade una descripción, un CV/carta o al menos país y rol.")
    update = profile_update_from_intake(seed_text, _profile())
    person = dict(update.get("person") or {})
    if person_country.strip():
        person["country"] = person_country.strip()
    if person_role.strip():
        person["role"] = person_role.strip()
    update["person"] = person
    profile = save_profile(settings.profile_path, update)
    next_questions = profile_guidance_questions(profile)
    message = "He actualizado tu perfil personal con lo que he podido inferir."
    if next_questions:
        message = f"{message} Preguntas siguientes: {' '.join(next_questions)}"
    return {
        "status": "saved",
        "profile": _profile_payload(profile),
        "next_questions": next_questions,
        "message": message,
    }


@app.get("/api/opportunities")
def list_opportunities(limit: int = Query(default=50, ge=1, le=500)) -> list[dict[str, object]]:
    return db.list_opportunities(limit=limit)


@app.get("/api/dashboard/summary")
def dashboard_summary() -> dict[str, object]:
    return db.dashboard_summary()


@app.get("/api/opportunities/{reference}/data")
def opportunity_data(reference: str) -> dict[str, object]:
    project = _load_project(reference)
    raw = db.get_project_raw(reference) or project.raw
    try:
        opportunity = db.get_opportunity(reference)
    except KeyError:
        opportunity = {}
    return {
        "reference": reference,
        "opportunity": opportunity,
        "project": project.to_dict(),
        "raw": raw,
        "json_outline": _json_outline(raw),
    }


@app.post("/api/opportunities/{reference}/interesting")
def mark_interesting(reference: str) -> dict[str, object]:
    return LeadWorkflow(db, _client(), settings.downloads_dir).mark_interesting(reference)


@app.post("/api/opportunities/{reference}/download-pdf")
def download_pdf(reference: str) -> dict[str, object]:
    return LeadWorkflow(db, _client(), settings.downloads_dir).download_pdf(reference)


@app.post("/api/forms/analyze")
async def analyze_form(
    reference: Annotated[str | None, Form()] = None,
    form_text: Annotated[str | None, Form()] = None,
    upload: Annotated[UploadFile | None, File()] = None,
) -> dict[str, object]:
    text = form_text or ""
    source_name = "pasted-form.txt"
    if upload and upload.filename:
        source_name = upload.filename
        text = await _extract_upload_text(upload)
    if not text.strip():
        raise HTTPException(status_code=400, detail="Provide pasted form text or upload a file.")
    questions = extract_form_questions(text)
    form_id = db.save_form(reference, source_name, text, [question.to_dict() for question in questions])
    return {"form_id": form_id, "reference": reference, "questions": [question.to_dict() for question in questions]}


@app.post("/api/forms/{form_id}/draft-answers")
def draft_answers(form_id: int, reference: Annotated[str, Form()]) -> dict[str, object]:
    form = db.get_form(form_id)
    if not form:
        raise HTTPException(status_code=404, detail=f"Form {form_id} not found")
    project = _load_project(reference)
    questions = extract_form_questions(form["text"])
    answers = draft_form_answers(questions, _profile(), project, provider_from_settings(settings.ai_settings()))
    db.save_draft(reference, "form_answers", json.dumps([answer.to_dict() for answer in answers], ensure_ascii=False))
    return {"form_id": form_id, "reference": reference, "answers": [answer.to_dict() for answer in answers]}


@app.post("/api/generate/contact")
def generate_contact(reference: Annotated[str, Form()]) -> dict[str, object]:
    project = _load_project(reference)
    profile = _profile()
    provider = provider_from_settings(settings.ai_settings())
    person = profile_name(profile) or "the person"
    organisation_name = represented_organisation_name(profile) or "the organisation you will approach"
    coordinator_name = project.coordinator.name if project.coordinator else "the coordinator"
    prompt = (
        "Draft a concise first-contact email from an individual who needs to find an eligible Erasmus+ organisation. "
        "Include a subject, a short body, and a clear manual next step. "
        "Do not claim the message has been sent."
    )
    content = provider.generate(
        prompt,
        {
            "person_name": person,
            "person_country": profile_country(profile),
            "organisation_name": organisation_name,
            "project_title": project.title,
            "project_reference": project.reference,
            "coordinator": coordinator_name,
            "project_topics": project.topics,
            "project_summary": project.summary[:2500],
            "expertise": profile.expertise,
            "outreach": profile.outreach,
        },
    )
    draft_id = db.save_draft(reference, "contact_email", content)
    return {"draft_id": draft_id, "reference": reference, "content": content}


@app.get("/api/ai/status")
def ai_status() -> dict[str, object]:
    provider = provider_from_settings(settings.ai_settings())
    ollama_models, ollama_error, detected_ollama_url = list_ollama_models(settings.ollama_base_url)
    return {
        "provider": provider.name,
        "configured_provider": settings.ai_provider,
        "ollama_base_url": settings.ollama_base_url,
        "ollama_model": settings.ollama_model,
        "openai_model": settings.openai_model,
        "anthropic_model": settings.anthropic_model,
        "openai_configured": bool(settings.openai_api_key),
        "anthropic_configured": bool(settings.anthropic_api_key),
        "ollama_models": ollama_models,
        "ollama_error": ollama_error,
        "detected_ollama_url": detected_ollama_url,
        "providers": ["none", "ollama", "openai", "anthropic"],
    }


@app.post("/api/chat")
def chat(
    message: Annotated[str, Form()],
    reference: Annotated[str | None, Form()] = None,
    training_id: Annotated[str | None, Form()] = None,
    form_id: Annotated[str | None, Form()] = None,
    ai_provider: Annotated[str | None, Form()] = None,
    ai_model: Annotated[str | None, Form()] = None,
    openai_api_key: Annotated[str | None, Form()] = None,
    anthropic_api_key: Annotated[str | None, Form()] = None,
) -> dict[str, object]:
    if not message.strip():
        raise HTTPException(status_code=400, detail="Provide a message.")
    parsed_form_id = int(form_id) if form_id and form_id.strip() else None
    project = _load_project(reference) if reference else None
    training = _load_training_offer(training_id) if training_id else _resolve_training_from_message(message)
    form = db.get_form(parsed_form_id) if parsed_form_id else None
    provider = provider_from_settings(_chat_ai_settings(ai_provider, ai_model, openai_api_key, anthropic_api_key))
    response = answer_chat(message, _profile(), project, provider, form=form, training=training)
    db.save_chat_message(reference, parsed_form_id, "user", message)
    db.save_chat_message(reference, parsed_form_id, "assistant", response.answer, provider=response.provider, metadata=response.to_dict())
    return response.to_dict()


def _chat_ai_settings(
    ai_provider: str | None,
    ai_model: str | None,
    openai_api_key: str | None,
    anthropic_api_key: str | None,
) -> dict[str, str]:
    values = settings.ai_settings()
    provider = (ai_provider or values["AI_PROVIDER"]).strip().lower()
    model = (ai_model or "").strip()
    values["AI_PROVIDER"] = provider
    if provider == "ollama" and model:
        values["OLLAMA_MODEL"] = model
    elif provider == "openai" and model:
        values["OPENAI_MODEL"] = model
    elif provider in {"anthropic", "claude"} and model:
        values["ANTHROPIC_MODEL"] = model
    if openai_api_key and openai_api_key.strip():
        values["OPENAI_API_KEY"] = openai_api_key.strip()
    if anthropic_api_key and anthropic_api_key.strip():
        values["ANTHROPIC_API_KEY"] = anthropic_api_key.strip()
    return values


def _load_project(reference: str) -> Project:
    raw = db.get_project_raw(reference)
    if raw:
        project = normalize_project_card(raw) if "project" in raw else normalize_project_document(raw)
        return _merge_project_from_opportunity(project, reference)
    detail = _client().get_project_by_reference(reference)
    documents = detail.get("projectDocuments") or []
    if not documents:
        raise HTTPException(status_code=404, detail=f"Project {reference} not found")
    project = normalize_project_document(documents[0])
    db.upsert_project(project)
    return project


def _merge_project_from_opportunity(project: Project, reference: str) -> Project:
    try:
        opportunity = db.get_opportunity(reference)
    except KeyError:
        return project
    project.title = project.title or str(opportunity.get("title") or "")
    project.call_year = project.call_year or str(opportunity.get("call_year") or "")
    project.action_type = project.action_type or str(opportunity.get("action_type") or "")
    project.status = project.status or str(opportunity.get("status") or "")
    project.topics = project.topics or list(opportunity.get("topics") or [])
    project.countries = project.countries or list(opportunity.get("countries") or [])
    return project


def _load_training_offer(external_id: str | None) -> TrainingOffer | None:
    if not external_id:
        return None
    try:
        row = db.get_training_offer(external_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Training offer {external_id} not found") from exc
    return _training_offer_from_row(row)


def _resolve_training_from_message(message: str) -> TrainingOffer | None:
    direct_url = re.search(r"https?://[^\s]+salto-youth\.net/tools/european-training-calendar/training/[^\s]+", message)
    if direct_url:
        external_id = _salto_training_id_from_url(direct_url.group(0))
        if external_id:
            try:
                return _load_training_offer(external_id)
            except HTTPException:
                return _fetch_and_store_training(TrainingOffer(external_id=external_id, canonical_url=direct_url.group(0)))

    query = salto_lookup_query_from_message(message)
    if not query:
        return None

    local_offers = [_training_offer_from_row(row) for row in db.list_training_offers(limit=250)]
    local_match = select_best_training_offer(query, local_offers)
    if local_match:
        return local_match

    try:
        page = _salto_client().get_training_page(
            SaltoSearchFilters(keyword=query, deadline_after=date.today().isoformat()),
            offset=0,
            limit=8,
        )
        match = select_best_training_offer(query, page.offers) or (page.offers[0] if page.offers else None)
        if match:
            return _fetch_and_store_training(match)
    except Exception:
        return None
    return None


def _fetch_and_store_training(offer: TrainingOffer) -> TrainingOffer:
    profile = _profile()
    enriched = _salto_client().get_training_detail(offer)
    db.upsert_training_offer(enriched)
    db.save_training_score(enriched.external_id, score_training_offer(enriched, profile))
    return enriched


def _training_offer_from_row(row: dict[str, object]) -> TrainingOffer:
    return TrainingOffer(
        external_id=str(row.get("external_id") or ""),
        title=str(row.get("title") or ""),
        canonical_url=str(row.get("canonical_url") or ""),
        activity_type=str(row.get("activity_type") or ""),
        date_raw=str(row.get("date_raw") or ""),
        activity_start_date=str(row.get("activity_start_date") or ""),
        activity_end_date=str(row.get("activity_end_date") or ""),
        place=str(row.get("place") or ""),
        activity_city=str(row.get("activity_city") or ""),
        activity_country=str(row.get("activity_country") or ""),
        summary=str(row.get("summary") or ""),
        description=str(row.get("description") or ""),
        objectives=str(row.get("objectives") or ""),
        for_whom=str(row.get("for_whom") or ""),
        application_deadline_raw=str(row.get("application_deadline_raw") or ""),
        application_deadline_date=str(row.get("application_deadline_date") or ""),
        selection_date=str(row.get("selection_date") or ""),
        eligible_participant_groups=list(row.get("eligible_participant_groups") or []),
        eligible_countries=list(row.get("eligible_countries") or []),
        recommended_for=list(row.get("recommended_for") or []),
        working_languages=list(row.get("working_languages") or []),
        participant_count=row.get("participant_count"),
        organiser=str(row.get("organiser") or ""),
        coorganisers=list(row.get("coorganisers") or []),
        contact_name=str(row.get("contact_name") or ""),
        contact_email=str(row.get("contact_email") or ""),
        costs=str(row.get("costs") or ""),
        participation_fee=str(row.get("participation_fee") or ""),
        accommodation_and_food=str(row.get("accommodation_and_food") or ""),
        travel_reimbursement=str(row.get("travel_reimbursement") or ""),
        application_url=str(row.get("application_url") or ""),
        application_method=str(row.get("application_method") or ""),
        raw=dict(row.get("raw") or {}),
    )


def _salto_training_id_from_url(value: str) -> str:
    match = re.search(r"salto-youth\.net/tools/european-training-calendar/training/[^\s?#]+?\.(\d+)/?(?:[?#].*)?$", value)
    return match.group(1) if match else ""


def _profile_payload(profile: OrganisationProfile) -> dict[str, object]:
    return {
        "person": profile.person,
        "organisation": profile.organisation,
        "languages": profile.languages,
        "expertise": profile.expertise,
        "target_groups": profile.target_groups,
        "preferred_topics": profile.preferred_topics,
        "preferred_countries": profile.preferred_countries,
        "preferred_action_types": profile.preferred_action_types,
        "participation": profile.participation,
        "partner_preferences": profile.partner_preferences,
        "support_needs": profile.support_needs,
        "exclusions": profile.exclusions,
    }


def _profile_text(profile: OrganisationProfile) -> dict[str, str]:
    return {
        "person_goals": str(profile.person.get("goals") or ""),
        "person_bio": str(profile.person.get("bio") or ""),
        "support_needs": ", ".join(profile.support_needs),
        "languages": ", ".join(profile.languages),
        "expertise": ", ".join(profile.expertise),
        "target_groups": ", ".join(profile.target_groups),
        "preferred_topics": ", ".join(profile.preferred_topics),
        "preferred_countries": ", ".join(profile.preferred_countries),
        "preferred_action_types": ", ".join(profile.preferred_action_types),
        "organisation_types": ", ".join(profile.partner_preferences.get("organisation_types", []) or []),
        "needed_roles": ", ".join(profile.partner_preferences.get("needed_roles", []) or []),
        "exclusions": ", ".join(profile.exclusions),
    }


def _with_participants(item: dict[str, object]) -> dict[str, object]:
    enriched = dict(item)
    enriched["participants"] = db.get_project_participants(str(item.get("reference") or ""))[:6]
    return enriched


def _json_outline(value: object, depth: int = 0, max_depth: int = 3) -> list[dict[str, object]]:
    if depth >= max_depth:
        return []
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = [(str(index), item) for index, item in enumerate(value[:20])]
    else:
        return []
    outline = []
    for key, child in items:
        outline.append(
            {
                "key": str(key),
                "type": type(child).__name__,
                "count": len(child) if isinstance(child, (dict, list)) else None,
                "children": _json_outline(child, depth + 1, max_depth) if isinstance(child, (dict, list)) else [],
            }
        )
    return outline


async def _extract_upload_text(upload: UploadFile) -> str:
    content = await upload.read()
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf_text(content)
    if suffix == ".docx":
        return _extract_docx_text(content)
    if suffix in {".html", ".htm"}:
        return strip_html_form_text(content.decode("utf-8", errors="ignore"))
    return content.decode("utf-8", errors="ignore")


def _extract_pdf_text(content: bytes) -> str:
    try:
        from io import BytesIO
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="PDF parsing requires pypdf.") from exc
    reader = PdfReader(BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx_text(content: bytes) -> str:
    try:
        from io import BytesIO
        from docx import Document  # type: ignore
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="DOCX parsing requires python-docx.") from exc
    document = Document(BytesIO(content))
    return "\n".join(paragraph.text for paragraph in document.paragraphs)
