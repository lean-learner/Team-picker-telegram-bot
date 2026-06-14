from __future__ import annotations

import json
import os
from pathlib import Path


REGIONAL_INDICATOR_OFFSET = 0x1F1E6 - ord("A")
UK_NATION_FLAGS = {
    "ENG": "\U0001F3F4\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F",
    "SCO": "\U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F",
    "WAL": "\U0001F3F4\U000E0067\U000E0062\U000E0077\U000E006C\U000E0073\U000E007F",
    "NIR": "\U0001F3F4\U000E0067\U000E0062\U000E006E\U000E0069\U000E0072\U000E007F",
}

_teams_cache: dict | None = None


def flag_for(fifa_code: str) -> str:
    code = str(fifa_code or "").upper()
    if not code:
        return ""
    if code in UK_NATION_FLAGS:
        return UK_NATION_FLAGS[code]

    iso2 = _teams().get(code, {}).get("iso2")
    if not _is_iso2(iso2):
        return code

    return "".join(chr(ord(letter) + REGIONAL_INDICATOR_OFFSET) for letter in iso2.upper())


def _teams() -> dict:
    global _teams_cache
    if _teams_cache is not None:
        return _teams_cache

    path = _teams_path()
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError):
        _teams_cache = {}
        return _teams_cache

    teams = data.get("teams", {}) if isinstance(data, dict) else {}
    _teams_cache = teams if isinstance(teams, dict) else {}
    return _teams_cache


def _teams_path() -> Path:
    configured = os.getenv("TEAMS_JSON_PATH")
    if configured:
        return Path(configured)

    candidates = [
        Path("/app/wcdata/teams.json"),
        Path("wcdata/teams.json"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


def _is_iso2(value: object) -> bool:
    return isinstance(value, str) and len(value) == 2 and value.isalpha()
