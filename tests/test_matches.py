from datetime import UTC, datetime
import unittest


import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.matches import (
    available_matches_for_day,
    is_locked,
    load_matches,
    parse_match,
    selected_central_date,
)


class MatchTests(unittest.TestCase):
    def test_selected_day_uses_central_date_not_utc_date(self):
        now = datetime(2026, 6, 13, 4, 30, tzinfo=UTC)

        self.assertEqual(selected_central_date("today", now).isoformat(), "2026-06-12")
        self.assertEqual(
            selected_central_date("tomorrow", now).isoformat(), "2026-06-13"
        )


    def test_available_matches_filter_by_central_date_and_utc_lock(self):
        raw_matches = [
            {
                "id": "late-central",
                "n": 1,
                "stage": "Group",
                "group": "A",
                "date": "2026-06-13T04:45:00Z",
                "status": "scheduled",
                "home": {"code": "USA"},
                "away": {"code": "PAR"},
            },
            {
                "id": "started",
                "n": 2,
                "stage": "Group",
                "group": "A",
                "date": "2026-06-13T04:00:00Z",
                "status": "scheduled",
                "home": {"code": "MEX"},
                "away": {"code": "CAN"},
            },
            {
                "id": "missing-team",
                "n": 3,
                "stage": "Group",
                "date": "2026-06-13T05:00:00Z",
                "status": "scheduled",
                "home": None,
                "away": {"code": "BRA"},
            },
        ]
        now = datetime(2026, 6, 13, 4, 30, tzinfo=UTC)

        matches = available_matches_for_day(raw_matches, "today", now)

        self.assertEqual([match.id for match in matches], ["late-central"])


    def test_lock_uses_precise_utc_instant(self):
        match = parse_match(
            {
                "id": "m1",
                "n": 1,
                "stage": "Group",
                "date": "2026-06-13T00:00:00Z",
                "status": "scheduled",
                "home": {"code": "USA"},
                "away": {"code": "PAR"},
            }
        )

        self.assertFalse(is_locked(match, datetime(2026, 6, 12, 23, 59, 59, tzinfo=UTC)))
        self.assertTrue(is_locked(match, datetime(2026, 6, 13, 0, 0, tzinfo=UTC)))


    def test_naive_now_is_rejected(self):
        with self.assertRaises(ValueError):
            selected_central_date("today", datetime(2026, 6, 13, 0, 0))

    def test_load_matches_accepts_tournament_object_shape(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "matches.json"
            path.write_text(
                json.dumps(
                    {
                        "matches": [
                            {
                                "id": "m1",
                                "n": 1,
                                "stage": "Group",
                                "date": "2026-06-13T00:00:00Z",
                                "status": "scheduled",
                                "home": {"code": "USA"},
                                "away": {"code": "PAR"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            matches = load_matches(path)

        self.assertEqual(matches[0]["id"], "m1")


if __name__ == "__main__":
    unittest.main()
