from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from collections.abc import Iterator
from collections import Counter
from typing import Any

from app.erasmus.models import Project
from app.scoring.service import ScoreResult
from app.salto.models import TrainingOffer


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def init(self) -> None:
        with self.session() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    reference TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    call_year TEXT,
                    action_type TEXT,
                    key_action TEXT,
                    status TEXT,
                    topics_json TEXT NOT NULL,
                    countries_json TEXT NOT NULL,
                    summary TEXT,
                    coordinator_json TEXT,
                    partners_json TEXT,
                    raw_json TEXT,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS opportunity_scores (
                    reference TEXT PRIMARY KEY,
                    score INTEGER NOT NULL,
                    reasons_json TEXT NOT NULL,
                    warnings_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS lead_status (
                    reference TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'new',
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS pdf_downloads (
                    reference TEXT PRIMARY KEY,
                    path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    downloaded_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS forms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reference TEXT,
                    source_name TEXT,
                    text TEXT NOT NULL,
                    questions_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS generated_drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reference TEXT,
                    draft_type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reference TEXT,
                    form_id INTEGER,
                    role TEXT NOT NULL,
                    provider TEXT,
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS sync_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL,
                    total_seen INTEGER DEFAULT 0,
                    message TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS training_offers (
                    external_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL DEFAULT 'salto',
                    canonical_url TEXT,
                    title TEXT NOT NULL,
                    activity_type TEXT,
                    date_raw TEXT,
                    activity_start_date TEXT,
                    activity_end_date TEXT,
                    place TEXT,
                    activity_city TEXT,
                    activity_country TEXT,
                    summary TEXT,
                    description TEXT,
                    objectives TEXT,
                    for_whom TEXT,
                    application_deadline_raw TEXT,
                    application_deadline_date TEXT,
                    selection_date TEXT,
                    eligible_participant_groups_json TEXT NOT NULL,
                    eligible_countries_json TEXT NOT NULL,
                    recommended_for_json TEXT NOT NULL,
                    working_languages_json TEXT NOT NULL,
                    participant_count INTEGER,
                    organiser TEXT,
                    coorganisers_json TEXT NOT NULL,
                    contact_name TEXT,
                    contact_email TEXT,
                    costs TEXT,
                    participation_fee TEXT,
                    accommodation_and_food TEXT,
                    travel_reimbursement TEXT,
                    application_url TEXT,
                    application_method TEXT,
                    raw_json TEXT,
                    first_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_seen_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS training_scores (
                    external_id TEXT PRIMARY KEY,
                    score INTEGER NOT NULL,
                    reasons_json TEXT NOT NULL,
                    warnings_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS training_status (
                    external_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'new',
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS scheduled_runs (
                    source TEXT NOT NULL,
                    slot_key TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(source, slot_key)
                );
                """
            )
            _ensure_columns(
                connection,
                "training_offers",
                {
                    "participation_fee": "TEXT",
                    "accommodation_and_food": "TEXT",
                    "travel_reimbursement": "TEXT",
                },
            )

    def upsert_project(self, project: Project) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO projects (
                    reference, title, call_year, action_type, key_action, status,
                    topics_json, countries_json, summary, coordinator_json, partners_json, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(reference) DO UPDATE SET
                    title=excluded.title,
                    call_year=excluded.call_year,
                    action_type=excluded.action_type,
                    key_action=excluded.key_action,
                    status=excluded.status,
                    topics_json=excluded.topics_json,
                    countries_json=excluded.countries_json,
                    summary=excluded.summary,
                    coordinator_json=excluded.coordinator_json,
                    partners_json=excluded.partners_json,
                    raw_json=excluded.raw_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    project.reference,
                    project.title,
                    project.call_year,
                    project.action_type,
                    project.key_action,
                    project.status,
                    json.dumps(project.topics, ensure_ascii=False),
                    json.dumps(project.countries, ensure_ascii=False),
                    project.summary,
                    json.dumps(project.coordinator.to_dict() if project.coordinator else {}, ensure_ascii=False),
                    json.dumps([partner.to_dict() for partner in project.partners], ensure_ascii=False),
                    json.dumps(project.raw, ensure_ascii=False),
                ),
            )
            connection.execute(
                "INSERT OR IGNORE INTO lead_status(reference, status) VALUES (?, 'new')",
                (project.reference,),
            )

    def save_score(self, reference: str, score: ScoreResult) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO opportunity_scores(reference, score, reasons_json, warnings_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(reference) DO UPDATE SET
                    score=excluded.score,
                    reasons_json=excluded.reasons_json,
                    warnings_json=excluded.warnings_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    reference,
                    score.total,
                    json.dumps(score.reasons, ensure_ascii=False),
                    json.dumps(score.warnings, ensure_ascii=False),
                ),
            )

    def set_lead_status(self, reference: str, status: str) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO lead_status(reference, status)
                VALUES (?, ?)
                ON CONFLICT(reference) DO UPDATE SET
                    status=excluded.status,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (reference, status),
            )

    def save_pdf(self, reference: str, path: str, size_bytes: int) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO pdf_downloads(reference, path, size_bytes)
                VALUES (?, ?, ?)
                ON CONFLICT(reference) DO UPDATE SET
                    path=excluded.path,
                    size_bytes=excluded.size_bytes,
                    downloaded_at=CURRENT_TIMESTAMP
                """,
                (reference, path, size_bytes),
            )

    def save_form(self, reference: str | None, source_name: str, text: str, questions: list[dict[str, Any]]) -> int:
        with self.session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO forms(reference, source_name, text, questions_json)
                VALUES (?, ?, ?, ?)
                """,
                (reference, source_name, text, json.dumps(questions, ensure_ascii=False)),
            )
            return int(cursor.lastrowid)

    def save_draft(self, reference: str | None, draft_type: str, content: str) -> int:
        with self.session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO generated_drafts(reference, draft_type, content)
                VALUES (?, ?, ?)
                """,
                (reference, draft_type, content),
            )
            return int(cursor.lastrowid)

    def save_chat_message(
        self,
        reference: str | None,
        form_id: int | None,
        role: str,
        content: str,
        provider: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> int:
        with self.session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO chat_messages(reference, form_id, role, provider, content, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (reference, form_id, role, provider, content, json.dumps(metadata or {}, ensure_ascii=False)),
            )
            return int(cursor.lastrowid)

    def get_project_raw(self, reference: str) -> dict[str, Any] | None:
        with self.session() as connection:
            row = connection.execute("SELECT raw_json FROM projects WHERE reference = ?", (reference,)).fetchone()
        if not row:
            return None
        return json.loads(row["raw_json"] or "{}")

    def get_project_participants(self, reference: str) -> list[dict[str, Any]]:
        with self.session() as connection:
            row = connection.execute(
                "SELECT coordinator_json, partners_json FROM projects WHERE reference = ?",
                (reference,),
            ).fetchone()
        if not row:
            return []
        participants: list[dict[str, Any]] = []
        coordinator = json.loads(row["coordinator_json"] or "{}")
        if coordinator.get("name"):
            participants.append(_participant_item(coordinator, "coordinator"))
        for partner in json.loads(row["partners_json"] or "[]"):
            if partner.get("name"):
                participants.append(_participant_item(partner, "partner"))
        return participants

    def get_form(self, form_id: int) -> dict[str, Any] | None:
        with self.session() as connection:
            row = connection.execute("SELECT * FROM forms WHERE id = ?", (form_id,)).fetchone()
        return dict(row) if row else None

    def list_opportunities(self, limit: int = 50, include_closed: bool = False) -> list[dict[str, Any]]:
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT
                    p.reference, p.title, p.call_year, p.action_type, p.status, p.topics_json,
                    p.countries_json, s.score, s.reasons_json, l.status AS lead_status,
                    d.path AS pdf_path
                FROM projects p
                LEFT JOIN opportunity_scores s ON s.reference = p.reference
                LEFT JOIN lead_status l ON l.reference = p.reference
                LEFT JOIN pdf_downloads d ON d.reference = p.reference
                ORDER BY COALESCE(s.score, 0) DESC, p.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        opportunities = [self._opportunity_row(row) for row in rows]
        if not include_closed:
            opportunities = [item for item in opportunities if not _is_closed_status(str(item.get("status") or ""))]
        return opportunities[:limit]

    def list_saved_leads(self, limit: int = 50) -> list[dict[str, Any]]:
        return [
            item
            for item in self.list_opportunities(limit=limit * 2, include_closed=True)
            if item.get("lead_status") in {"interesting", "pdf_downloaded", "form_review", "contacted"}
        ][:limit]

    def get_opportunity(self, reference: str) -> dict[str, Any]:
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT
                    p.reference, p.title, p.call_year, p.action_type, p.status, p.topics_json,
                    p.countries_json, s.score, s.reasons_json, l.status AS lead_status,
                    d.path AS pdf_path
                FROM projects p
                LEFT JOIN opportunity_scores s ON s.reference = p.reference
                LEFT JOIN lead_status l ON l.reference = p.reference
                LEFT JOIN pdf_downloads d ON d.reference = p.reference
                WHERE p.reference = ?
                """,
                (reference,),
            ).fetchone()
        if not row:
            raise KeyError(reference)
        return self._opportunity_row(row)

    def record_sync_run(self, status: str, total_seen: int, message: str = "") -> int:
        with self.session() as connection:
            cursor = connection.execute(
                "INSERT INTO sync_runs(status, total_seen, message) VALUES (?, ?, ?)",
                (status, total_seen, message),
            )
            return int(cursor.lastrowid)

    def upsert_training_offer(self, offer: TrainingOffer) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO training_offers (
                    external_id, source, canonical_url, title, activity_type, date_raw,
                    activity_start_date, activity_end_date, place, activity_city, activity_country,
                    summary, description, objectives, for_whom, application_deadline_raw,
                    application_deadline_date, selection_date, eligible_participant_groups_json,
                    eligible_countries_json, recommended_for_json, working_languages_json,
                    participant_count, organiser, coorganisers_json, contact_name, contact_email,
                    costs, participation_fee, accommodation_and_food, travel_reimbursement,
                    application_url, application_method, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(external_id) DO UPDATE SET
                    source=excluded.source,
                    canonical_url=excluded.canonical_url,
                    title=excluded.title,
                    activity_type=excluded.activity_type,
                    date_raw=excluded.date_raw,
                    activity_start_date=excluded.activity_start_date,
                    activity_end_date=excluded.activity_end_date,
                    place=excluded.place,
                    activity_city=excluded.activity_city,
                    activity_country=excluded.activity_country,
                    summary=excluded.summary,
                    description=excluded.description,
                    objectives=excluded.objectives,
                    for_whom=excluded.for_whom,
                    application_deadline_raw=excluded.application_deadline_raw,
                    application_deadline_date=excluded.application_deadline_date,
                    selection_date=excluded.selection_date,
                    eligible_participant_groups_json=excluded.eligible_participant_groups_json,
                    eligible_countries_json=excluded.eligible_countries_json,
                    recommended_for_json=excluded.recommended_for_json,
                    working_languages_json=excluded.working_languages_json,
                    participant_count=excluded.participant_count,
                    organiser=excluded.organiser,
                    coorganisers_json=excluded.coorganisers_json,
                    contact_name=excluded.contact_name,
                    contact_email=excluded.contact_email,
                    costs=excluded.costs,
                    participation_fee=excluded.participation_fee,
                    accommodation_and_food=excluded.accommodation_and_food,
                    travel_reimbursement=excluded.travel_reimbursement,
                    application_url=excluded.application_url,
                    application_method=excluded.application_method,
                    raw_json=excluded.raw_json,
                    last_seen_at=CURRENT_TIMESTAMP,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    offer.external_id,
                    offer.source,
                    offer.canonical_url,
                    offer.title,
                    offer.activity_type,
                    offer.date_raw,
                    offer.activity_start_date,
                    offer.activity_end_date,
                    offer.place,
                    offer.activity_city,
                    offer.activity_country,
                    offer.summary,
                    offer.description,
                    offer.objectives,
                    offer.for_whom,
                    offer.application_deadline_raw,
                    offer.application_deadline_date,
                    offer.selection_date,
                    json.dumps(offer.eligible_participant_groups, ensure_ascii=False),
                    json.dumps(offer.eligible_countries, ensure_ascii=False),
                    json.dumps(offer.recommended_for, ensure_ascii=False),
                    json.dumps(offer.working_languages, ensure_ascii=False),
                    offer.participant_count,
                    offer.organiser,
                    json.dumps(offer.coorganisers, ensure_ascii=False),
                    offer.contact_name,
                    offer.contact_email,
                    offer.costs,
                    offer.participation_fee,
                    offer.accommodation_and_food,
                    offer.travel_reimbursement,
                    offer.application_url,
                    offer.application_method,
                    json.dumps(offer.raw, ensure_ascii=False),
                ),
            )
            connection.execute(
                "INSERT OR IGNORE INTO training_status(external_id, status) VALUES (?, 'new')",
                (offer.external_id,),
            )

    def save_training_score(self, external_id: str, score: ScoreResult) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO training_scores(external_id, score, reasons_json, warnings_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(external_id) DO UPDATE SET
                    score=excluded.score,
                    reasons_json=excluded.reasons_json,
                    warnings_json=excluded.warnings_json,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (
                    external_id,
                    score.total,
                    json.dumps(score.reasons, ensure_ascii=False),
                    json.dumps(score.warnings, ensure_ascii=False),
                ),
            )

    def set_training_status(self, external_id: str, status: str, notes: str = "") -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO training_status(external_id, status, notes)
                VALUES (?, ?, ?)
                ON CONFLICT(external_id) DO UPDATE SET
                    status=excluded.status,
                    notes=excluded.notes,
                    updated_at=CURRENT_TIMESTAMP
                """,
                (external_id, status, notes),
            )

    def get_training_offer(self, external_id: str) -> dict[str, Any]:
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT
                    t.*, COALESCE(s.score, 0) AS score, s.reasons_json, s.warnings_json,
                    COALESCE(st.status, 'new') AS application_status, COALESCE(st.notes, '') AS notes
                FROM training_offers t
                LEFT JOIN training_scores s ON s.external_id = t.external_id
                LEFT JOIN training_status st ON st.external_id = t.external_id
                WHERE t.external_id = ?
                """,
                (external_id,),
            ).fetchone()
        if not row:
            raise KeyError(external_id)
        return self._training_row(row)

    def list_training_offers(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT
                    t.*, COALESCE(s.score, 0) AS score, s.reasons_json, s.warnings_json,
                    COALESCE(st.status, 'new') AS application_status, COALESCE(st.notes, '') AS notes
                FROM training_offers t
                LEFT JOIN training_scores s ON s.external_id = t.external_id
                LEFT JOIN training_status st ON st.external_id = t.external_id
                ORDER BY COALESCE(s.score, 0) DESC, t.application_deadline_date ASC, t.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._training_row(row) for row in rows]

    def has_scheduled_run(self, source: str, slot_key: str) -> bool:
        with self.session() as connection:
            row = connection.execute(
                "SELECT 1 FROM scheduled_runs WHERE source = ? AND slot_key = ?",
                (source, slot_key),
            ).fetchone()
        return bool(row)

    def record_scheduled_run(self, source: str, slot_key: str, status: str, result: dict[str, Any]) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO scheduled_runs(source, slot_key, status, result_json)
                VALUES (?, ?, ?, ?)
                """,
                (source, slot_key, status, json.dumps(result, ensure_ascii=False)),
            )

    def dashboard_summary(self) -> dict[str, Any]:
        with self.session() as connection:
            project_rows = connection.execute(
                """
                SELECT p.topics_json, p.countries_json, p.status, COALESCE(s.score, 0) AS score
                FROM projects p
                LEFT JOIN opportunity_scores s ON s.reference = p.reference
                """
            ).fetchall()
            statuses = connection.execute("SELECT status, COUNT(*) AS total FROM lead_status GROUP BY status").fetchall()
            pdfs = connection.execute("SELECT COUNT(*) AS total FROM pdf_downloads").fetchone()["total"]
            forms = connection.execute("SELECT COUNT(*) AS total FROM forms").fetchone()["total"]
            drafts = connection.execute("SELECT COUNT(*) AS total FROM generated_drafts").fetchone()["total"]
            chats = connection.execute("SELECT COUNT(*) AS total FROM chat_messages").fetchone()["total"]
            training_total = connection.execute("SELECT COUNT(*) AS total FROM training_offers").fetchone()["total"]
            training_strong = connection.execute(
                "SELECT COUNT(*) AS total FROM training_scores WHERE score >= 70"
            ).fetchone()["total"]

        topics: Counter[str] = Counter()
        countries: Counter[str] = Counter()
        strong_matches = 0
        open_projects = 0
        closed_projects = 0
        for row in project_rows:
            if _is_closed_status(str(row["status"] or "")):
                closed_projects += 1
                continue
            open_projects += 1
            if int(row["score"] or 0) >= 70:
                strong_matches += 1
            topics.update(json.loads(row["topics_json"] or "[]"))
            countries.update(json.loads(row["countries_json"] or "[]"))
        return {
            "projects": len(project_rows),
            "open_projects": open_projects,
            "closed_projects": closed_projects,
            "strong_matches": strong_matches,
            "pdfs": int(pdfs or 0),
            "forms": int(forms or 0),
            "drafts": int(drafts or 0),
            "chat_messages": int(chats or 0),
            "training_offers": int(training_total or 0),
            "strong_training_matches": int(training_strong or 0),
            "lead_statuses": [{"name": row["status"], "count": row["total"]} for row in statuses],
            "top_topics": _counter_items(topics),
            "top_countries": _counter_items(countries),
        }

    def _opportunity_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["topics"] = json.loads(data.pop("topics_json") or "[]")
        data["countries"] = json.loads(data.pop("countries_json") or "[]")
        data["reasons"] = json.loads(data.pop("reasons_json") or "[]")
        data["lead_status"] = data.get("lead_status") or "new"
        if data.get("pdf_path"):
            data["pdf_path"] = _display_path(str(data["pdf_path"]))
        return data

    def _training_row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        for key in [
            "eligible_participant_groups_json",
            "eligible_countries_json",
            "recommended_for_json",
            "working_languages_json",
            "coorganisers_json",
            "reasons_json",
            "warnings_json",
        ]:
            output_key = key.removesuffix("_json")
            data[output_key] = json.loads(data.pop(key) or "[]")
        data["raw"] = json.loads(data.pop("raw_json") or "{}")
        data["application_status"] = data.get("application_status") or "new"
        return data


def _display_path(path_value: str) -> str:
    path = Path(path_value)
    if not path.is_absolute():
        return path_value
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return path_value


def _counter_items(counter: Counter[str], limit: int = 6) -> list[dict[str, Any]]:
    return [{"name": name, "count": count} for name, count in counter.most_common(limit)]


def _participant_item(raw: dict[str, Any], role: str) -> dict[str, Any]:
    return {
        "name": raw.get("name", ""),
        "country": raw.get("country", ""),
        "website": raw.get("website", ""),
        "city": raw.get("city", ""),
        "role": raw.get("role") or role,
    }


def _is_closed_status(status: str) -> bool:
    return status.strip().lower() in {"closed", "completed", "complete", "finalized", "finalised", "finished"}


def _ensure_columns(connection: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
    for name, declaration in columns.items():
        if name not in existing:
            connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
