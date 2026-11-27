"""The buttons under the bot's messages. Telegram sends a tap back as the callback data."""

from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.bot.category_callbacks import ShowExcel, ShowOffers
from src.use_cases.products import CategoryContract

# Callback data holds 64 bytes, "of:" included, and a letter with an accent takes two. The
# category search is "contains", so the start of a name finds the same department.
MAX_NAME = 30
PER_ROW = 2


def categories_keyboard(categories: Sequence[CategoryContract]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"{c.name} ({c.offers})",
            callback_data=ShowOffers(name=c.name[:MAX_NAME]).pack(),
        )
        for c in categories
    ]
    rows = [buttons[i : i + PER_ROW] for i in range(0, len(buttons), PER_ROW)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def excel_keyboard(category: str) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(
        text=f"Descargar Excel de {category}",
        callback_data=ShowExcel(name=category[:MAX_NAME]).pack(),
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])
