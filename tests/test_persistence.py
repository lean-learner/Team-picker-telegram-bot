from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.config import Settings
from app.db import PredictionsDatabase, TelegramIdentity
from app.matches import parse_match
from app.persistence import save_prediction_and_export


class PersistenceTests(unittest.TestCase):
    def test_export_runs_after_save(self):
        with TemporaryDirectory() as directory:
            settings = Settings(
                telegram_bot_token="token",
                matches_json_path="matches.json",
                database_path=f"{directory}/predictions.db",
                pages_repo_path=f"{directory}/pages",
                pages_target_branch="main",
            )
            database = PredictionsDatabase(settings.database_path)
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

            with patch("app.persistence.export_and_push", return_value=True) as export:
                ok = save_prediction_and_export(
                    database,
                    settings,
                    TelegramIdentity(telegram_user_id=123, username="user", display_name="User"),
                    match,
                    "draw",
                )

        self.assertTrue(ok)
        export.assert_called_once()


if __name__ == "__main__":
    unittest.main()
