from aiogram.types import InlineKeyboardMarkup

from src.bot.category_callbacks import ShowExcel, ShowOffers
from src.bot.keyboards import categories_keyboard, excel_keyboard
from src.use_cases.products import CategoryContract


def buttons(keyboard: InlineKeyboardMarkup) -> list[tuple[str, str]]:
    return [(b.text, b.callback_data or "") for row in keyboard.inline_keyboard for b in row]


def test_each_category_is_a_button_with_its_offers_that_shows_them() -> None:
    keyboard = categories_keyboard(
        [CategoryContract(name="Bebidas", offers=194), CategoryContract(name="Packs", offers=62)]
    )

    assert buttons(keyboard) == [
        ("Bebidas (194)", ShowOffers(name="Bebidas", department=True).pack()),
        ("Packs (62)", ShowOffers(name="Packs", department=True).pack()),
    ]


def test_the_buttons_go_two_by_row() -> None:
    names = ["A", "B", "C"]

    keyboard = categories_keyboard([CategoryContract(name=n, offers=1) for n in names])

    assert [len(row) for row in keyboard.inline_keyboard] == [2, 1]


def test_a_long_name_is_cut_so_telegram_accepts_the_button() -> None:
    name = "Ñandú " * 20  # two bytes per accented letter: the worst case for the 64-byte limit

    (_, data), *_ = buttons(categories_keyboard([CategoryContract(name=name, offers=1)]))

    assert len(data.encode()) <= 64
    assert name.startswith(ShowOffers.unpack(data).name)


def test_a_name_of_emoji_still_fits_in_64_bytes_and_still_unpacks() -> None:
    name = "🛒" * 30  # four bytes each: 30 characters are 120 bytes

    (_, data), *_ = buttons(categories_keyboard([CategoryContract(name=name, offers=1)]))
    ((_, excel_data),) = buttons(excel_keyboard(name))

    assert len(data.encode()) <= 64
    assert len(excel_data.encode()) <= 64
    assert name.startswith(ShowOffers.unpack(data).name)
    assert name.startswith(ShowExcel.unpack(excel_data).name)


def test_the_excel_button_of_a_department_keeps_that_it_is_one() -> None:
    ((_, data),) = buttons(excel_keyboard("Bebidas", department=True))

    assert ShowExcel.unpack(data) == ShowExcel(name="Bebidas", department=True)


def test_the_excel_button_asks_for_that_category() -> None:
    keyboard = excel_keyboard("Bebidas")

    assert buttons(keyboard) == [("Descargar Excel de Bebidas", ShowExcel(name="Bebidas").pack())]
