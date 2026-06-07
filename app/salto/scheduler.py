from __future__ import annotations

from datetime import datetime, time
from typing import Any

from app.db import Database


class SaltoDailyScheduler:
    def __init__(
        self,
        db: Database,
        workflow: Any,
        daily_times: list[str],
        max_pages: int = 1,
        page_size: int = 10,
        fetch_details: bool = True,
    ) -> None:
        self.db = db
        self.workflow = workflow
        self.daily_times = daily_times
        self.max_pages = max_pages
        self.page_size = page_size
        self.fetch_details = fetch_details

    def run_pending(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now()
        ran: list[str] = []
        skipped: list[str] = []
        for slot in sorted(_parse_time(value) for value in self.daily_times):
            slot_at = datetime.combine(current.date(), slot)
            slot_key = slot_at.strftime("%Y-%m-%dT%H:%M")
            if slot_at > current:
                skipped.append(slot_key)
                continue
            if self.db.has_scheduled_run("salto", slot_key):
                skipped.append(slot_key)
                continue
            result = self.workflow.run(max_pages=self.max_pages, page_size=self.page_size, fetch_details=self.fetch_details)
            self.db.record_scheduled_run("salto", slot_key, "success", result)
            ran.append(slot_key)
        return {"ran": ran, "skipped": skipped}


def _parse_time(value: str) -> time:
    hour, minute = value.split(":", 1)
    return time(hour=int(hour), minute=int(minute))
