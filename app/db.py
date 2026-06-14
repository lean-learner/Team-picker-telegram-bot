from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import sqlite3
from typing import Any

from app.matches import Match, is_locked, load_matches, parse_match


PREDICTION_COLUMNS = [
    "prediction_key",
    "telegram_user_id",
    "username",
    "display_name",
    "match_id",
    "match_number",
    "stage",
    "group",
    "home_team",
    "away_team",
    "prediction",
    "created_at",
    "updated_at",
]


@dataclass(frozen=True)
class TelegramIdentity:
    telegram_user_id: int
    username: str
    display_name: str


class PredictionsDatabase:
    def __init__(self, db_path: str | Path, matches_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path)
        self.matches_path = Path(matches_path) if matches_path else None
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def initialize(self) -> None:
        with closing(self.connect()) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS predictions (
                    prediction_key TEXT PRIMARY KEY,
                    telegram_user_id INTEGER NOT NULL,
                    username TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    match_id TEXT NOT NULL,
                    match_number INTEGER,
                    stage TEXT NOT NULL,
                    "group" TEXT NOT NULL,
                    home_team TEXT NOT NULL,
                    away_team TEXT NOT NULL,
                    prediction TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def upsert_prediction(
        self,
        identity: TelegramIdentity,
        match: Match,
        prediction: str,
        now_utc: datetime | None = None,
    ) -> None:
        timestamp = (now_utc or datetime.now(UTC)).astimezone(UTC).isoformat()
        prediction_key = f"{identity.telegram_user_id}_{match.id}"
        row = {
            "prediction_key": prediction_key,
            "telegram_user_id": identity.telegram_user_id,
            "username": identity.username,
            "display_name": identity.display_name,
            "match_id": match.id,
            "match_number": match.number,
            "stage": match.stage,
            "group": match.group,
            "home_team": match.home_code,
            "away_team": match.away_code,
            "prediction": prediction,
            "created_at": timestamp,
            "updated_at": timestamp,
        }

        with closing(self.connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO predictions (
                    prediction_key,
                    telegram_user_id,
                    username,
                    display_name,
                    match_id,
                    match_number,
                    stage,
                    "group",
                    home_team,
                    away_team,
                    prediction,
                    created_at,
                    updated_at
                )
                VALUES (
                    :prediction_key,
                    :telegram_user_id,
                    :username,
                    :display_name,
                    :match_id,
                    :match_number,
                    :stage,
                    :group,
                    :home_team,
                    :away_team,
                    :prediction,
                    :created_at,
                    :updated_at
                )
                ON CONFLICT(prediction_key) DO UPDATE SET
                    prediction = excluded.prediction,
                    updated_at = excluded.updated_at
                """,
                row,
            )

    def public_predictions(self) -> list[dict[str, Any]]:
        with closing(self.connect()) as connection:
            rows = connection.execute(
                """
                SELECT
                    display_name,
                    home_team,
                    away_team,
                    prediction,
                    match_id,
                    match_number,
                    stage,
                    "group",
                    updated_at
                FROM predictions
                ORDER BY match_number, display_name, match_id
                """
            ).fetchall()

        return [dict(row) for row in rows]

    def all_predictions(self) -> list[dict[str, Any]]:
        with closing(self.connect()) as connection:
            rows = connection.execute(
                """
                SELECT
                    prediction_key,
                    telegram_user_id,
                    username,
                    display_name,
                    match_id,
                    match_number,
                    stage,
                    "group",
                    home_team,
                    away_team,
                    prediction,
                    created_at,
                    updated_at
                FROM predictions
                ORDER BY updated_at DESC, match_number, display_name
                """
            ).fetchall()

        return [dict(row) for row in rows]

    def get_open_predictions(self, telegram_user_id: int) -> list[dict[str, Any]]:
        if self.matches_path is None:
            return []

        matches_by_id = {
            str(raw_match.get("id")): parse_match(raw_match)
            for raw_match in load_matches(self.matches_path)
            if isinstance(raw_match, dict)
        }

        with closing(self.connect()) as connection:
            rows = connection.execute(
                """
                SELECT
                    prediction_key,
                    telegram_user_id,
                    username,
                    display_name,
                    match_id,
                    match_number,
                    stage,
                    "group",
                    home_team,
                    away_team,
                    prediction,
                    created_at,
                    updated_at
                FROM predictions
                WHERE telegram_user_id = ?
                ORDER BY match_number, match_id
                """,
                (telegram_user_id,),
            ).fetchall()

        open_rows: list[dict[str, Any]] = []
        for row in rows:
            match = matches_by_id.get(str(row["match_id"]))
            if match and not is_locked(match):
                open_rows.append(dict(row))
        return open_rows
