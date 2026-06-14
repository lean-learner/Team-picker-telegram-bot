from dataclasses import dataclass
from datetime import time
import os


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    matches_json_path: str
    database_path: str
    pages_repo_path: str
    pages_target_branch: str
    teams_json_path: str = "/app/wcdata/teams.json"
    pages_output_filename: str = "predictions.json"
    pages_deploy_key_path: str = ""
    report_chat_id: str = ""
    report_allowed_usernames: str = "leanlearner"
    report_csv_path: str = "/app/data/latest_predictions.csv"
    report_time: time = time(hour=8)
    report_timezone: str = "America/Chicago"


def load_settings() -> Settings:
    return Settings(
        telegram_bot_token=_required_env("TELEGRAM_BOT_TOKEN"),
        matches_json_path=os.getenv("MATCHES_JSON_PATH", "/app/matches.json"),
        teams_json_path=os.getenv("TEAMS_JSON_PATH", "/app/wcdata/teams.json"),
        database_path=os.getenv("DATABASE_PATH", "/app/data/predictions.db"),
        pages_repo_path=_required_env("PAGES_REPO_PATH"),
        pages_target_branch=os.getenv("PAGES_TARGET_BRANCH", "main"),
        pages_output_filename=os.getenv("PAGES_OUTPUT_FILENAME", "predictions.json"),
        pages_deploy_key_path=os.getenv("PAGES_DEPLOY_KEY_PATH", ""),
        report_chat_id=os.getenv("REPORT_CHAT_ID", ""),
        report_allowed_usernames=os.getenv("REPORT_ALLOWED_USERNAMES", "leanlearner"),
        report_csv_path=os.getenv("REPORT_CSV_PATH", "/app/data/latest_predictions.csv"),
        report_time=_parse_report_time(os.getenv("REPORT_TIME", "08:00")),
        report_timezone=os.getenv("REPORT_TIMEZONE", "America/Chicago"),
    )


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _parse_report_time(value: str) -> time:
    try:
        hour, minute = value.split(":", 1)
        return time(hour=int(hour), minute=int(minute))
    except (TypeError, ValueError):
        raise RuntimeError("REPORT_TIME must use HH:MM format") from None
