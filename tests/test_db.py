from datetime import UTC, datetime
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from app.db import PredictionsDatabase, TelegramIdentity
from app.matches import parse_match


class DatabaseTests(unittest.TestCase):
    def test_upsert_same_prediction_key_updates_one_row(self):
        with TemporaryDirectory() as directory:
            db_path = f"{directory}/predictions.db"
            database = PredictionsDatabase(db_path)
            identity = TelegramIdentity(telegram_user_id=123, username="user", display_name="User")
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
                identity,
                match,
                "home",
                datetime(2026, 6, 12, 1, 0, tzinfo=UTC),
            )
            database.upsert_prediction(
                identity,
                match,
                "away",
                datetime(2026, 6, 12, 2, 0, tzinfo=UTC),
            )

            with sqlite3.connect(db_path) as connection:
                rows = connection.execute(
                    """
                    SELECT prediction, created_at, updated_at
                    FROM predictions
                    """
                ).fetchall()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "away")
        self.assertEqual(rows[0][1], "2026-06-12T01:00:00+00:00")
        self.assertEqual(rows[0][2], "2026-06-12T02:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
