from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys


REQUIRED_TOP_LEVEL = ["id", "n", "stage", "date", "status", "home", "away"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate matches.json shape.")
    parser.add_argument("path", nargs="?", default="matches.json")
    args = parser.parse_args()

    errors = validate_matches(Path(args.path))
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1

    print(f"{args.path} is valid")
    return 0


def validate_matches(path: Path) -> list[str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [f"{path}: file not found"]
    except json.JSONDecodeError as error:
        return [f"{path}: invalid JSON: {error}"]

    if isinstance(data, dict) and isinstance(data.get("matches"), list):
        data = data["matches"]
    elif not isinstance(data, list):
        return [f"{path}: expected a JSON array or an object with matches[]"]

    errors: list[str] = []
    seen_ids: set[str] = set()

    for index, match in enumerate(data):
        label = f"match[{index}]"
        if not isinstance(match, dict):
            errors.append(f"{label}: expected object")
            continue

        for key in REQUIRED_TOP_LEVEL:
            if key not in match:
                errors.append(f"{label}: missing required field {key!r}")

        match_id = match.get("id")
        if match_id is not None:
            match_id = str(match_id)
            if match_id in seen_ids:
                errors.append(f"{label}: duplicate id {match_id!r}")
            seen_ids.add(match_id)

        date_value = match.get("date")
        if isinstance(date_value, str):
            try:
                parsed = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            except ValueError:
                errors.append(f"{label}: date is not ISO format: {date_value!r}")
            else:
                if parsed.tzinfo is None:
                    errors.append(f"{label}: date must include timezone")
        elif "date" in match:
            errors.append(f"{label}: date must be a string")

        for side in ("home", "away"):
            team = match.get(side)
            if team is None:
                continue
            if not isinstance(team, dict):
                errors.append(f"{label}: {side} must be object or null")
                continue
            if not team.get("code"):
                errors.append(f"{label}: {side}.code is required when {side} is set")

    return errors


if __name__ == "__main__":
    raise SystemExit(main())
