"""The buttons under the bot's messages. Telegram sends a tap back as the callback data."""

from collections.abc import Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from src.bot.category_callbacks import ShowExcel, ShowOffers
from src.use_cases.products import CategoryContract

# Callback data holds 64 bytes: "of:" and ":1" take 5 and a letter with an accent takes two, an
# emoji four. A department name longer than this is cut and its button finds nothing; the longest
# of the three stores is 36 characters.
MAX_NAME_BYTES = 59
PER_ROW = 2


def fit(name: str) -> str:
    """The name cut by bytes, never in the middle of a character."""
    return name.encode()[:MAX_NAME_BYTES].decode(errors="ignore")


def categories_keyboard(categories: Sequence[CategoryContract]) -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"{c.name} ({c.offers})",
            callback_data=ShowOffers(name=fit(c.name), department=True).pack(),
        )
        for c in categories
    ]
    rows = [buttons[i : i + PER_ROW] for i in range(0, len(buttons), PER_ROW)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def excel_keyboard(category: str, department: bool = False) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(
        text=f"Descargar Excel de {category}",
        callback_data=ShowExcel(name=fit(category), department=department).pack(),
    )
    return InlineKeyboardMarkup(inline_keyboard=[[button]])
