from datetime import UTC, datetime
import csv
from tempfile import TemporaryDirectory
import unittest

from app.db import PredictionsDatabase, TelegramIdentity
from app.matches import parse_match
from app.reports import username_is_allowed, write_latest_predictions_csv


class ReportTests(unittest.TestCase):
    def test_latest_predictions_csv_includes_current_rows(self):
        with TemporaryDirectory() as directory:
            db_path = f"{directory}/predictions.db"
            csv_path = f"{directory}/latest_predictions.csv"
            database = PredictionsDatabase(db_path)
            match = parse_match(
                {
                    "id": "m1",
                    "n": 1,
                    "stage": "Group",
                    "group": "A",
                    "date": "2026-06-13T00:00:00Z",
                    "status": "scheduled",
                    "home": {"code": "USA"},
                    "away": {"code": "PAR"},
                }
            )
            database.upsert_prediction(
                TelegramIdentity(telegram_user_id=123, username="user", display_name="User"),
                match,
                "home",
                datetime(2026, 6, 12, 1, 0, tzinfo=UTC),
            )

            write_latest_predictions_csv(database, csv_path)

            with open(csv_path, encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))

        self.assertEqual(rows[0]["prediction_key"], "123_m1")
        self.assertEqual(rows[0]["telegram_user_id"], "123")
        self.assertEqual(rows[0]["prediction"], "home")

    def test_username_is_allowed_accepts_only_configured_user(self):
        self.assertTrue(username_is_allowed("leanlearner", "leanlearner"))
        self.assertTrue(username_is_allowed("@LeanLearner", "leanlearner"))
        self.assertTrue(username_is_allowed("abrahamnegash_vvd", "leanlearner,abrahamnegash_vvd"))
        self.assertTrue(username_is_allowed("@AbrahamNegash_VVD", "leanlearner, abrahamnegash_vvd"))
        self.assertFalse(username_is_allowed("someoneelse", "leanlearner"))
        self.assertFalse(username_is_allowed(None, "leanlearner"))


if __name__ == "__main__":
    unittest.main()
