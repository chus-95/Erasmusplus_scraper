import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from app.db import Database
from app.salto.scheduler import SaltoDailyScheduler


class CountingWorkflow:
    def __init__(self) -> None:
        self.calls = 0

    def run(self, max_pages=1, page_size=10, fetch_details=True):
        self.calls += 1
        return {"status": "success", "total_seen": self.calls}


class SaltoSchedulerTests(unittest.TestCase):
    def test_scheduler_runs_each_configured_daily_slot_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "radar.sqlite3")
            db.init()
            workflow = CountingWorkflow()
            scheduler = SaltoDailyScheduler(db, workflow, daily_times=["09:00", "18:00"], max_pages=1, page_size=10)

            first = scheduler.run_pending(datetime.fromisoformat("2026-06-07T09:05:00"))
            duplicate = scheduler.run_pending(datetime.fromisoformat("2026-06-07T09:45:00"))
            second = scheduler.run_pending(datetime.fromisoformat("2026-06-07T18:02:00"))

        self.assertEqual(first["ran"], ["2026-06-07T09:00"])
        self.assertEqual(duplicate["ran"], [])
        self.assertEqual(second["ran"], ["2026-06-07T18:00"])
        self.assertEqual(workflow.calls, 2)


if __name__ == "__main__":
    unittest.main()
