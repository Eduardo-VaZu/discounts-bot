from aiogram.filters.callback_data import CallbackData


class ShowOffers(CallbackData, prefix="of"):
    """A tap on a category: show its offers. The name is cut to fit Telegram's 64 bytes.
    `department`: the name is a whole department of /categorias, not text to look for."""

    name: str
    department: bool = False


class ShowExcel(CallbackData, prefix="xl"):
    """A tap on the Excel button of a category."""

    name: str
    department: bool = False
