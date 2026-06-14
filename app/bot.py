from __future__ import annotations

import asyncio
from contextlib import suppress
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from app.config import Settings
from app.db import PredictionsDatabase, TelegramIdentity
from app.flags import flag_for
from app.matches import (
    available_matches_for_day,
    find_available_match,
    is_locked,
    load_matches,
    prediction_label,
)
from app.persistence import save_prediction_and_export
from app.reports import daily_report_loop, send_predictions_csv, username_is_allowed


LOGGER = logging.getLogger(__name__)
LOCKED_MESSAGE = "Predictions for this match are locked because kickoff has passed."


def build_application(settings: Settings) -> Application:
    database = PredictionsDatabase(settings.database_path, settings.matches_json_path)
    app = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .post_init(start_background_tasks)
        .post_shutdown(stop_background_tasks)
        .build()
    )
    app.bot_data["settings"] = settings
    app.bot_data["database"] = database

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("report_chat_id", report_chat_id))
    app.add_handler(CommandHandler("get_csv", get_csv))
    app.add_handler(CallbackQueryHandler(done, pattern=r"^done$"))
    app.add_handler(CallbackQueryHandler(review_open_predictions, pattern=r"^review_open$"))
    app.add_handler(CallbackQueryHandler(make_prediction, pattern=r"^make_prediction$"))
    app.add_handler(CallbackQueryHandler(day_selected, pattern=r"^day:(today|tomorrow)$"))
    app.add_handler(CallbackQueryHandler(match_selected, pattern=r"^match:.+$"))
    app.add_handler(CallbackQueryHandler(prediction_selected, pattern=r"^pred:.+:(home|draw|away)$"))
    app.add_handler(CallbackQueryHandler(save_prediction, pattern=r"^save:.+:(home|draw|away)$"))
    app.add_handler(CallbackQueryHandler(change_prediction, pattern=r"^change:.+$"))
    return app


async def start_background_tasks(application: Application) -> None:
    application.bot_data["daily_report_task"] = asyncio.create_task(
        daily_report_loop(application)
    )


async def stop_background_tasks(application: Application) -> None:
    task = application.bot_data.get("daily_report_task")
    if not task:
        return
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    identity = ensure_identity(update, context)
    if not identity:
        return
    database: PredictionsDatabase = context.bot_data["database"]
    open_predictions = database.get_open_predictions(identity.telegram_user_id)

    if update.message:
        await update.message.reply_text(f"Hi {identity.display_name or 'there'}!")
        await update.message.reply_text(
            open_predictions_status_text(len(open_predictions)),
            reply_markup=open_predictions_keyboard(len(open_predictions)),
        )


async def report_chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat and update.message:
        await update.message.reply_text(f"Chat ID: {update.effective_chat.id}")


async def get_csv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settings: Settings = context.bot_data["settings"]
    username = update.effective_user.username if update.effective_user else None
    if not username_is_allowed(username, settings.report_allowed_usernames):
        LOGGER.warning("Rejected /get_csv request from username=%s", username or "")
        if update.message:
            await update.message.reply_text("Sorry, that report is restricted.")
        return

    if not update.effective_chat or not update.message:
        return

    database: PredictionsDatabase = context.bot_data["database"]
    await send_predictions_csv(
        context.bot,
        update.effective_chat.id,
        database,
        settings.report_csv_path,
        caption="Latest predictions CSV",
    )
    LOGGER.info("Sent on-demand predictions CSV to %s", username)


async def done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()
    context.user_data.pop("selected_day", None)
    await query.message.reply_text("All set. Send /start when you're ready for more.")


async def send_day_selector(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Today's games", callback_data="day:today"),
                InlineKeyboardButton("Tomorrow's games", callback_data="day:tomorrow"),
            ],
            [InlineKeyboardButton("Done", callback_data="done")],
        ]
    )
    text = "Choose prediction day:"
    if update.callback_query:
        await update.callback_query.message.reply_text(text, reply_markup=keyboard)
    elif update.message:
        await update.message.reply_text(text, reply_markup=keyboard)


async def review_open_predictions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    identity = ensure_identity(update, context)
    if not identity:
        await query.message.reply_text("Send /start to begin again.")
        return
    database: PredictionsDatabase = context.bot_data["database"]
    open_predictions = database.get_open_predictions(identity.telegram_user_id)
    if not open_predictions:
        await query.message.reply_text("No open picks yet.", reply_markup=after_review_keyboard())
        return

    lines = [review_prediction_line(row) for row in open_predictions]
    await query.message.reply_text("\n".join(lines), reply_markup=after_review_keyboard())


async def make_prediction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()
    await send_day_selector(update, context)


async def day_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    day = query.data.split(":", 1)[1]
    context.user_data["selected_day"] = day
    await render_matches_for_day(query, context, day)


async def render_matches_for_day(query, context: ContextTypes.DEFAULT_TYPE, day: str) -> None:
    settings: Settings = context.bot_data["settings"]
    matches = available_matches_for_day(load_matches(settings.matches_json_path), day)
    picked_by_match = open_prediction_map(context)

    if not matches:
        await query.message.reply_text(
            f"No available {day} matches.",
            reply_markup=no_matches_keyboard(),
        )
        return

    keyboard = [
        [
            InlineKeyboardButton(
                match_choice_label(match, picked_by_match),
                callback_data=f"match:{match.id}",
            )
        ]
        for match in matches
    ]
    keyboard.append(
        [
            InlineKeyboardButton("Switch day", callback_data="change:day"),
            InlineKeyboardButton("Done", callback_data="done"),
        ]
    )
    await query.message.reply_text(
        slate_status_text(day, matches, picked_by_match),
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def match_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    match_id = query.data.split(":", 1)[1]
    match = current_match(context, match_id)
    if not match:
        await query.message.reply_text(LOCKED_MESSAGE)
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"{match.home_code} wins", callback_data=f"pred:{match.id}:home"
                ),
                InlineKeyboardButton("Draw", callback_data=f"pred:{match.id}:draw"),
                InlineKeyboardButton(
                    f"{match.away_code} wins", callback_data=f"pred:{match.id}:away"
                ),
            ],
            [
                InlineKeyboardButton("Back to games", callback_data="change:matches"),
                InlineKeyboardButton("Done", callback_data="done"),
            ],
        ]
    )
    await query.message.reply_text(
        f"Pick prediction:\nMatch: {formatted_match_label(match)}",
        reply_markup=keyboard,
    )


async def prediction_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    _, match_id, prediction = query.data.split(":", 2)
    match = current_match(context, match_id)
    if not match:
        await query.message.reply_text(LOCKED_MESSAGE)
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Save", callback_data=f"save:{match.id}:{prediction}"),
                InlineKeyboardButton("Change", callback_data=f"match:{match.id}"),
            ],
            [InlineKeyboardButton("Done", callback_data="done")],
        ]
    )
    await query.message.reply_text(
        "\n".join(
            [
                f"You picked: {prediction_label(match, prediction)}",
                f"Match: {formatted_match_label(match)}",
            ]
        ),
        reply_markup=keyboard,
    )


async def save_prediction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    identity = ensure_identity(update, context)
    if not identity:
        await query.message.reply_text("Send /start to begin again.")
        return

    _, match_id, prediction = query.data.split(":", 2)
    match = current_match(context, match_id)
    if not match or is_locked(match):
        await query.message.reply_text(LOCKED_MESSAGE)
        return

    database: PredictionsDatabase = context.bot_data["database"]
    save_prediction_and_export(
        database,
        context.bot_data["settings"],
        identity,
        match,
        prediction,
    )
    await query.message.reply_text(
        "\n".join(
            [
                f"✅ Saved: {formatted_prediction_label(match, prediction)} — {formatted_match_label(match)}",
                "Next up?",
            ]
        ),
        reply_markup=post_save_keyboard(context.user_data.get("selected_day", "today")),
    )


async def change_prediction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    selected = query.data.split(":", 1)[1]
    if selected == "day":
        await send_day_selector(update, context)
        return
    day = context.user_data.get("selected_day", "today")
    await render_matches_for_day(query, context, day)


def current_match(context: ContextTypes.DEFAULT_TYPE, match_id: str):
    settings: Settings = context.bot_data["settings"]
    return find_available_match(load_matches(settings.matches_json_path), match_id)


def open_predictions_status_text(count: int) -> str:
    if count:
        return f"You have {count} open prediction{'s' if count != 1 else ''}."
    return "You have no open predictions yet."


def open_predictions_keyboard(count: int) -> InlineKeyboardMarkup:
    buttons = []
    if count:
        buttons.append(InlineKeyboardButton("Review my picks", callback_data="review_open"))
    buttons.append(InlineKeyboardButton("Make a prediction", callback_data="make_prediction"))
    return InlineKeyboardMarkup([buttons, [InlineKeyboardButton("Done", callback_data="done")]])


def after_review_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Make a prediction", callback_data="make_prediction")],
            [InlineKeyboardButton("Done", callback_data="done")],
        ]
    )


def no_matches_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Switch day", callback_data="make_prediction")],
            [InlineKeyboardButton("Done", callback_data="done")],
        ]
    )


def post_save_keyboard(day: str) -> InlineKeyboardMarkup:
    day_label = "Today" if day == "today" else "Tomorrow"
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"Pick another {day_label} game", callback_data=f"day:{day}")],
            [
                InlineKeyboardButton("Switch day", callback_data="make_prediction"),
                InlineKeyboardButton("Review picks", callback_data="review_open"),
            ],
            [InlineKeyboardButton("Done", callback_data="done")],
        ]
    )


def open_prediction_map(context: ContextTypes.DEFAULT_TYPE) -> dict[str, str]:
    identity = context.user_data.get("identity")
    if not identity:
        return {}
    database: PredictionsDatabase = context.bot_data["database"]
    return {
        str(row["match_id"]): str(row["prediction"])
        for row in database.get_open_predictions(identity.telegram_user_id)
    }


def slate_status_text(day: str, matches, picked_by_match: dict[str, str]) -> str:
    picked_count = sum(1 for match in matches if match.id in picked_by_match)
    remaining = len(matches) - picked_count
    day_label = "Today" if day == "today" else "Tomorrow"
    if remaining == 0:
        return f"{day_label}'s slate is complete. Tap any ✅ game to change it."
    return f"{day_label}: {remaining} left. ✅ means picked."


def match_choice_label(match, picked_by_match: dict[str, str]) -> str:
    prediction = picked_by_match.get(match.id)
    if prediction:
        return f"✅ {match.label} · {prediction_label(match, prediction)}"
    return f"▫️ {match.label}"


def ensure_identity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> TelegramIdentity | None:
    if update.effective_user:
        identity = identity_from_user(update.effective_user)
        context.user_data["identity"] = identity
        return identity
    return context.user_data.get("identity")


def review_prediction_line(row: dict) -> str:
    home = str(row["home_team"])
    away = str(row["away_team"])
    pick = prediction_label_from_codes(home, away, str(row["prediction"]))
    return f"{flag_for(home)} {home} vs {away} {flag_for(away)} — you picked: {pick}"


def formatted_match_label(match) -> str:
    return (
        f"{flag_for(match.home_code)} {match.home_code} vs "
        f"{match.away_code} {flag_for(match.away_code)}"
    )


def formatted_prediction_label(match, prediction: str) -> str:
    if prediction == "home":
        return f"{flag_for(match.home_code)} {match.home_code} wins"
    if prediction == "away":
        return f"{match.away_code} wins {flag_for(match.away_code)}"
    return "Draw"


def prediction_label_from_codes(home: str, away: str, prediction: str) -> str:
    if prediction == "home":
        return f"{home} wins"
    if prediction == "away":
        return f"{away} wins"
    return "Draw"


def identity_from_user(user) -> TelegramIdentity:
    display_name = " ".join(
        part for part in [user.first_name, user.last_name] if part
    ).strip()
    return TelegramIdentity(
        telegram_user_id=user.id,
        username=user.username or "",
        display_name=display_name,
    )
