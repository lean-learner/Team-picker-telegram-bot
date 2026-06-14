# Telegram Prediction Bot

Private Telegram bot for collecting World Cup win/draw/away predictions, storing them in SQLite, and exporting public-safe prediction JSON to a Pages repo.

## Setup

1. Copy `.env.example` to `.env`.
2. Set `TELEGRAM_BOT_TOKEN` from BotFather.
3. Set `PAGES_REPO_PATH` to a local clone of the Pages repo. For this project, that is currently `../WorldCup26`.
4. Set `PAGES_TARGET_BRANCH`.
5. If using a deploy key, set `PAGES_DEPLOY_KEY_HOST_PATH` to the key on the host, set `PAGES_DEPLOY_KEY_PATH=/run/secrets/wc_deploy_key`, and make sure the Pages repo origin is an SSH URL such as `git@github.com:owner/repo.git`.

The SQLite database is written to `DATABASE_PATH`, which defaults to `./data/predictions.db` locally and `/app/data/predictions.db` in Docker.

The exported `predictions.json` strips private Telegram IDs. It contains only display-safe fields for the public website.

## Run

```bash
docker compose up --build
```

Do not run more than one container with the same bot token. Telegram long polling allows only one active poller per token.

## Local Test

```bash
python3 -m unittest discover -s tests
python3 tools/validate_matches.py wcdata/matches.json
```
