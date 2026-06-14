from __future__ import annotations

import csv
from datetime import UTC, datetime, time, timedelta
import logging
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.config import Settings
from app.db import PredictionsDatabase


LOGGER = logging.getLogger(__name__)
REPORT_COLUMNS = [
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


def write_latest_predictions_csv(database: PredictionsDatabase, output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = database.all_predictions()

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in REPORT_COLUMNS})

    return path


def username_is_allowed(username: str | None, allowed_usernames: str) -> bool:
    if not username:
        return False
    normalized = username.lstrip("@").casefold()
    allowed = {
        item.strip().lstrip("@").casefold()
        for item in allowed_usernames.split(",")
        if item.strip()
    }
    return normalized in allowed


async def send_predictions_csv(
    bot: Any,
    chat_id: int | str,
    database: PredictionsDatabase,
    output_path: str | Path,
    caption: str = "Latest World Cup predictions",
) -> Path:
    path = write_latest_predictions_csv(database, output_path)
    with path.open("rb") as file:
        await bot.send_document(
            chat_id=chat_id,
            document=file,
            filename=path.name,
            caption=caption,
        )
    return path


async def send_predictions_report(application: Any) -> None:
    settings: Settings = application.bot_data["settings"]
    if not settings.report_chat_id:
        LOGGER.info("Daily predictions CSV report skipped: REPORT_CHAT_ID is not set")
        return

    database: PredictionsDatabase = application.bot_data["database"]
    await send_predictions_csv(
        application.bot,
        settings.report_chat_id,
        database,
        settings.report_csv_path,
    )
    LOGGER.info("Daily predictions CSV report sent to %s", settings.report_chat_id)


async def daily_report_loop(application: Any) -> None:
    settings: Settings = application.bot_data["settings"]
    zone = ZoneInfo(settings.report_timezone)
    LOGGER.info(
        "Daily predictions CSV report scheduled for %s %s",
        settings.report_time.strftime("%H:%M"),
        settings.report_timezone,
    )
    while True:
        await _sleep_until_next_report(settings.report_time, zone)
        try:
            await send_predictions_report(application)
        except Exception:
            LOGGER.exception("Daily predictions CSV report failed")


async def _sleep_until_next_report(report_time: time, zone: ZoneInfo) -> None:
    import asyncio

    now = datetime.now(zone)
    next_run = datetime.combine(now.date(), report_time, tzinfo=zone)
    if next_run <= now:
        next_run += timedelta(days=1)
    await asyncio.sleep((next_run - now).total_seconds())
