from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo


CENTRAL_TZ = ZoneInfo("America/Chicago")


@dataclass(frozen=True)
class Match:
    id: str
    number: int | str | None
    stage: str
    group: str
    kickoff_utc: datetime
    central_date: date
    status: str
    home_code: str
    away_code: str

    @property
    def label(self) -> str:
        kickoff = self.kickoff_utc.astimezone(CENTRAL_TZ).strftime("%-I:%M %p")
        return f"{self.home_code} vs {self.away_code} - {kickoff} CT"


def load_matches(path: str | Path) -> list[dict]:
    with Path(path).open("r", encoding="utf-8") as file:
        data = json.load(file)
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("matches"), list):
        return data["matches"]
    raise ValueError("matches.json must contain a JSON array or a matches array")


def selected_central_date(day: str, now_utc: datetime | None = None) -> date:
    if day not in {"today", "tomorrow"}:
        raise ValueError(f"Unsupported day selector: {day}")
    now = ensure_utc(now_utc or datetime.now(UTC))
    today = now.astimezone(CENTRAL_TZ).date()
    return today if day == "today" else today + timedelta(days=1)


def available_matches_for_day(
    raw_matches: list[dict],
    day: str,
    now_utc: datetime | None = None,
) -> list[Match]:
    now = ensure_utc(now_utc or datetime.now(UTC))
    target_date = selected_central_date(day, now)
    matches: list[Match] = []

    for raw_match in raw_matches:
        match = parse_match(raw_match)
        if match is None:
            continue
        if match.status != "scheduled":
            continue
        if match.kickoff_utc <= now:
            continue
        if match.central_date != target_date:
            continue
        matches.append(match)

    return sorted(matches, key=lambda item: item.kickoff_utc)


def find_available_match(
    raw_matches: list[dict],
    match_id: str,
    now_utc: datetime | None = None,
) -> Match | None:
    now = ensure_utc(now_utc or datetime.now(UTC))
    for raw_match in raw_matches:
        match = parse_match(raw_match)
        if match and match.id == match_id and match.status == "scheduled":
            if match.kickoff_utc > now:
                return match
            return None
    return None


def prediction_label(match: Match, prediction: str) -> str:
    labels = {
        "home": f"{match.home_code} wins",
        "draw": "Draw",
        "away": f"{match.away_code} wins",
    }
    return labels[prediction]


def is_locked(match: Match, now_utc: datetime | None = None) -> bool:
    now = ensure_utc(now_utc or datetime.now(UTC))
    return now >= match.kickoff_utc


def parse_match(raw_match: dict) -> Match | None:
    home = raw_match.get("home")
    away = raw_match.get("away")
    if not isinstance(home, dict) or not isinstance(away, dict):
        return None

    home_code = home.get("code")
    away_code = away.get("code")
    if not home_code or not away_code:
        return None

    kickoff_utc = parse_utc_datetime(raw_match["date"])
    return Match(
        id=str(raw_match["id"]),
        number=raw_match.get("n"),
        stage=str(raw_match.get("stage", "")),
        group=str(raw_match.get("group", "")),
        kickoff_utc=kickoff_utc,
        central_date=kickoff_utc.astimezone(CENTRAL_TZ).date(),
        status=str(raw_match.get("status", "")),
        home_code=str(home_code),
        away_code=str(away_code),
    )


def parse_utc_datetime(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError(f"Match date must include timezone: {value}")
    return parsed.astimezone(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("Expected timezone-aware datetime")
    return value.astimezone(UTC)
