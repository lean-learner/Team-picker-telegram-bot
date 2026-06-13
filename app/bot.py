from __future__ import annotations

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
from app.matches import (
    available_matches_for_day,
    find_available_match,
    is_locked,
    load_matches,
    prediction_label,
)
from app.persistence import save_prediction_and_export


LOGGER = logging.getLogger(__name__)
LOCKED_MESSAGE = "Predictions for this match are locked because kickoff has passed."


def build_application(settings: Settings) -> Application:
    database = PredictionsDatabase(settings.database_path)
    app = Application.builder().token(settings.telegram_bot_token).build()
    app.bot_data["settings"] = settings
    app.bot_data["database"] = database

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(day_selected, pattern=r"^day:(today|tomorrow)$"))
    app.add_handler(CallbackQueryHandler(match_selected, pattern=r"^match:.+$"))
    app.add_handler(CallbackQueryHandler(prediction_selected, pattern=r"^pred:.+:(home|draw|away)$"))
    app.add_handler(CallbackQueryHandler(save_prediction, pattern=r"^save:.+:(home|draw|away)$"))
    app.add_handler(CallbackQueryHandler(change_prediction, pattern=r"^change:.+$"))
    return app


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user:
        context.user_data["identity"] = identity_from_user(update.effective_user)
    await send_day_selector(update, context)


async def send_day_selector(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Today's games", callback_data="day:today"),
                InlineKeyboardButton("Tomorrow's games", callback_data="day:tomorrow"),
            ]
        ]
    )
    text = "Choose prediction day:"
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=keyboard)
    elif update.message:
        await update.message.reply_text(text, reply_markup=keyboard)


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

    if not matches:
        await query.edit_message_text(f"No available {day} matches.")
        return

    keyboard = [
        [InlineKeyboardButton(match.label, callback_data=f"match:{match.id}")]
        for match in matches
    ]
    keyboard.append([InlineKeyboardButton("Back", callback_data="change:day")])
    await query.edit_message_text(
        "Choose a match:",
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
        await query.edit_message_text(LOCKED_MESSAGE)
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
            [InlineKeyboardButton("Back", callback_data="change:matches")],
        ]
    )
    await query.edit_message_text(
        f"Pick prediction:\nMatch: {match.home_code} vs {match.away_code}",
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
        await query.edit_message_text(LOCKED_MESSAGE)
        return

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Save", callback_data=f"save:{match.id}:{prediction}"),
                InlineKeyboardButton("Change", callback_data=f"match:{match.id}"),
            ]
        ]
    )
    await query.edit_message_text(
        "\n".join(
            [
                f"You picked: {prediction_label(match, prediction)}",
                f"Match: {match.home_code} vs {match.away_code}",
            ]
        ),
        reply_markup=keyboard,
    )


async def save_prediction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    if update.effective_user:
        context.user_data["identity"] = identity_from_user(update.effective_user)

    _, match_id, prediction = query.data.split(":", 2)
    match = current_match(context, match_id)
    if not match or is_locked(match):
        await query.edit_message_text(LOCKED_MESSAGE)
        return

    database: PredictionsDatabase = context.bot_data["database"]
    save_prediction_and_export(
        database,
        context.bot_data["settings"],
        context.user_data["identity"],
        match,
        prediction,
    )
    await query.edit_message_text(
        f"Prediction saved: {prediction_label(match, prediction)} for "
        f"{match.home_code} vs {match.away_code}."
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


def identity_from_user(user) -> TelegramIdentity:
    display_name = " ".join(
        part for part in [user.first_name, user.last_name] if part
    ).strip()
    return TelegramIdentity(
        telegram_user_id=user.id,
        username=user.username or "",
        display_name=display_name,
    )
