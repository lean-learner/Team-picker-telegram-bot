from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import subprocess

from app.db import PredictionsDatabase


LOGGER = logging.getLogger(__name__)
PUBLIC_PREDICTION_FIELDS = [
    "display_name",
    "home_team",
    "away_team",
    "prediction",
    "match_id",
    "match_number",
    "stage",
    "group",
    "updated_at",
]


@dataclass(frozen=True)
class ExportSettings:
    db_path: str
    pages_repo_path: str
    target_branch: str
    output_filename: str = "predictions.json"
    deploy_key_path: str = ""


def export_and_push(settings: ExportSettings) -> bool:
    output_path = export_predictions_json(
        db_path=settings.db_path,
        pages_repo_path=settings.pages_repo_path,
        output_filename=settings.output_filename,
    )
    if not settings.deploy_key_path:
        LOGGER.info("push disabled; JSON exported locally")
        return True

    return commit_and_push(
        repo_path=settings.pages_repo_path,
        target_branch=settings.target_branch,
        output_path=output_path,
        deploy_key_path=settings.deploy_key_path,
    )


def export_predictions_json(
    db_path: str | Path,
    pages_repo_path: str | Path,
    output_filename: str = "predictions.json",
) -> Path:
    database = PredictionsDatabase(db_path)
    predictions = [
        _public_prediction(row)
        for row in database.public_predictions()
    ]

    repo_path = Path(pages_repo_path)
    repo_path.mkdir(parents=True, exist_ok=True)
    output_path = repo_path / output_filename
    output_path.write_text(
        json.dumps(predictions, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return output_path


def commit_and_push(
    repo_path: str | Path,
    target_branch: str,
    output_path: str | Path,
    deploy_key_path: str = "",
) -> bool:
    repo = Path(repo_path)
    exported_file = Path(output_path)
    relative_output = exported_file.relative_to(repo)
    env = _git_env(deploy_key_path)

    try:
        if deploy_key_path and not _origin_uses_ssh(repo, env):
            LOGGER.error(
                "Prediction export push skipped: deploy key is configured but "
                "remote origin is not an SSH URL"
            )
            return False
        _run_git(repo, ["add", str(relative_output)], env)
        if not _has_staged_changes(repo, env):
            LOGGER.info("No prediction export changes to push")
            return True
        _run_git(
            repo,
            [
                "-c",
                "user.name=goal-diggers-bot",
                "-c",
                "user.email=bot@localhost",
                "commit",
                "-m",
                "Update predictions export",
            ],
            env,
        )
        _run_git(repo, ["push", "origin", target_branch], env)
    except subprocess.CalledProcessError as error:
        LOGGER.exception("Prediction export push failed: %s", error.stderr)
        return False

    return True


def _public_prediction(row: dict) -> dict:
    return {field: row.get(field, "") for field in PUBLIC_PREDICTION_FIELDS}


def _git_env(deploy_key_path: str = "") -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    if deploy_key_path:
        env["GIT_SSH_COMMAND"] = (
            f"ssh -i {deploy_key_path} -o IdentitiesOnly=yes -o BatchMode=yes"
        )
    return env


def _run_git(repo_path: Path, args: list[str], env: dict[str, str]) -> None:
    subprocess.run(
        ["git", "-c", f"safe.directory={repo_path}", *args],
        cwd=repo_path,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _has_staged_changes(repo_path: Path, env: dict[str, str]) -> bool:
    result = subprocess.run(
        ["git", "-c", f"safe.directory={repo_path}", "diff", "--cached", "--quiet"],
        cwd=repo_path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.returncode == 1


def _origin_uses_ssh(repo_path: Path, env: dict[str, str]) -> bool:
    result = subprocess.run(
        ["git", "-c", f"safe.directory={repo_path}", "remote", "get-url", "origin"],
        cwd=repo_path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        LOGGER.error("Could not read git origin URL: %s", result.stderr)
        return False

    origin = result.stdout.strip()
    return origin.startswith("git@") or origin.startswith("ssh://")
