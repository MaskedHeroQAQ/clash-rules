import unittest
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from scripts.check_sync_window import PUBLISH_STEP, sync_is_due

NOW = datetime(2026, 12, 3, 7, 41, tzinfo=timezone.utc)


class SyncWindowTests(unittest.TestCase):
    def check(self, records):
        def api_get(path):
            url = urlsplit(path)
            if url.path.endswith("/runs"):
                params = parse_qs(url.query)
                self.assertEqual(params["branch"], ["main"])
                self.assertEqual(params["status"], ["success"])
                return {"workflow_runs": [
                    {"id": i, "event": event, "updated_at": updated}
                    for i, event, updated, _, _ in records
                ]}
            run_id = int(url.path.split("/")[-2])
            record = next(row for row in records if row[0] == run_id)
            return {"jobs": [{"name": "sync", "conclusion": "success", "steps": [
                {"name": PUBLISH_STEP, "conclusion": record[3], "completed_at": record[4]}
            ]}]}

        return sync_is_due(api_get, NOW, 99)

    def test_missing_run_is_due(self):
        self.assertTrue(self.check([]))

    def test_skipped_checks_do_not_count(self):
        self.assertTrue(self.check([
            (1, "schedule", "2026-12-03T07:00:00Z", "skipped", None),
        ]))

    def test_previous_window_does_not_count(self):
        self.assertTrue(self.check([
            (1, "schedule", "2026-12-03T06:04:00Z", "success", "2026-12-03T05:59:59Z"),
        ]))

    def test_real_sync_counts_even_without_a_publish_commit(self):
        for event in ("schedule", "workflow_dispatch"):
            with self.subTest(event=event):
                self.assertFalse(self.check([
                    (2, "schedule", "2026-12-03T07:20:00Z", "skipped", None),
                    (1, event, "2026-12-03T06:41:30Z", "success", "2026-12-03T06:41:25Z"),
                ]))

    def test_ignores_current_or_unrelated_run(self):
        self.assertTrue(self.check([
            (99, "schedule", "2026-12-03T07:00:00Z", "success", "2026-12-03T07:00:00Z"),
            (1, "push", "2026-12-03T07:00:00Z", "success", "2026-12-03T07:00:00Z"),
        ]))


if __name__ == "__main__":
    unittest.main()
