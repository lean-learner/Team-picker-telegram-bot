from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    matches_json_path: str
    database_path: str
    pages_repo_path: str
    pages_target_branch: str
    pages_output_filename: str = "predictions.json"
    pages_deploy_key_path: str = ""


def load_settings() -> Settings:
    return Settings(
        telegram_bot_token=_required_env("TELEGRAM_BOT_TOKEN"),
        matches_json_path=os.getenv("MATCHES_JSON_PATH", "/app/matches.json"),
        database_path=os.getenv("DATABASE_PATH", "/app/data/predictions.db"),
        pages_repo_path=_required_env("PAGES_REPO_PATH"),
        pages_target_branch=os.getenv("PAGES_TARGET_BRANCH", "main"),
        pages_output_filename=os.getenv("PAGES_OUTPUT_FILENAME", "predictions.json"),
        pages_deploy_key_path=os.getenv("PAGES_DEPLOY_KEY_PATH", ""),
    )


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value
