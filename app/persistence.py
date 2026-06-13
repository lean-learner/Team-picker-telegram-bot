from __future__ import annotations

import logging

from app.config import Settings
from app.db import PredictionsDatabase, TelegramIdentity
from app.export import ExportSettings, export_and_push
from app.matches import Match


LOGGER = logging.getLogger(__name__)


def save_prediction_and_export(
    database: PredictionsDatabase,
    settings: Settings,
    identity: TelegramIdentity,
    match: Match,
    prediction: str,
) -> bool:
    database.upsert_prediction(identity, match, prediction)
    ok = export_and_push(
        ExportSettings(
            db_path=settings.database_path,
            pages_repo_path=settings.pages_repo_path,
            target_branch=settings.pages_target_branch,
            output_filename=settings.pages_output_filename,
            deploy_key_path=settings.pages_deploy_key_path,
        )
    )
    if not ok:
        LOGGER.error("Prediction was saved locally, but export/push failed")
    return ok
