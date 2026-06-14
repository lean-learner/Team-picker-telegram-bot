import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.db import PredictionsDatabase, TelegramIdentity
from app.export import ExportSettings, commit_and_push, export_and_push, export_predictions_json
from app.matches import parse_match


class ExportTests(unittest.TestCase):
    def test_export_strips_telegram_user_id(self):
        with TemporaryDirectory() as directory:
            db_path = f"{directory}/predictions.db"
            pages_repo = f"{directory}/pages"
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
            )

            output_path = export_predictions_json(db_path, pages_repo)
            exported = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertNotIn("telegram_user_id", exported[0])
        self.assertEqual(
            sorted(exported[0].keys()),
            [
                "away_team",
                "display_name",
                "group",
                "home_team",
                "match_id",
                "match_number",
                "prediction",
                "stage",
                "updated_at",
            ],
        )

    def test_commit_sets_identity_without_global_gitconfig(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory)
            output_path = repo / "predictions.json"
            output_path.write_text("[]\n", encoding="utf-8")

            with (
                patch("app.export._run_git") as run_git,
                patch("app.export._has_staged_changes", return_value=True),
            ):
                ok = commit_and_push(repo, "main", output_path)

        self.assertTrue(ok)
        commit_call = run_git.call_args_list[1].args[1]
        self.assertEqual(
            commit_call[:5],
            [
                "-c",
                "user.name=goal-diggers-bot",
                "-c",
                "user.email=bot@localhost",
                "commit",
            ],
        )

    def test_export_with_push_disabled_writes_json_without_git_calls(self):
        with TemporaryDirectory() as directory:
            db_path = f"{directory}/predictions.db"
            pages_repo = f"{directory}/pages"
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
                "draw",
            )

            with (
                patch("app.export._run_git") as run_git,
                patch("app.export._has_staged_changes") as has_staged_changes,
                patch("app.export._origin_uses_ssh") as origin_uses_ssh,
            ):
                ok = export_and_push(
                    ExportSettings(
                        db_path=db_path,
                        pages_repo_path=pages_repo,
                        target_branch="main",
                        deploy_key_path="",
                    )
                )

            output_path = Path(pages_repo) / "predictions.json"
            exported = json.loads(output_path.read_text(encoding="utf-8"))

        self.assertTrue(ok)
        self.assertEqual(exported[0]["prediction"], "draw")
        run_git.assert_not_called()
        has_staged_changes.assert_not_called()
        origin_uses_ssh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
