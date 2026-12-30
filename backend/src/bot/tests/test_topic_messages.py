from decimal import Decimal

from src.bot.messages import TELEGRAM_TEXT_LIMIT, split_text, topic_saved_text, topics_text
from src.use_cases.topics import TopicContract


def topic(thread_id: int, categories: list[str], enabled: bool = True) -> TopicContract:
    return TopicContract(
        chat_id=1,
        thread_id=thread_id,
        name="80 a 99% Tecno",
        min_percent=80,
        max_percent=99,
        categories=categories,
        enabled=enabled,
    )


def test_a_topic_line_shows_its_price_range_only_when_it_has_one() -> None:
    def line(above: str, up_to: str | None) -> str:
        prices = {"above_price": Decimal(above), "max_price": up_to and Decimal(up_to)}
        return topics_text([topic(45, []).model_copy(update=prices)])

    assert "S/" not in line("0", None)
    assert " · hasta S/ 1 · " in line("0.00", "1.00")
    assert " · más de S/ 1 y hasta S/ 5 · " in line("1.00", "5.00")
    assert " · más de S/ 5 · " in line("5.00", None)


def test_a_topic_line_shows_its_thread_name_words_and_state() -> None:
    text = topics_text([topic(45, ["tecnologia", "computo"]), topic(46, [], enabled=False)])

    assert text.splitlines() == [
        "45 · 80 a 99% Tecno · tecnologia, computo · activo",
        "46 · 80 a 99% Tecno · todas las categorías · pausado",
    ]


def test_a_chat_without_topics_says_how_to_make_one() -> None:
    assert "/tema crear" in topics_text([])


def test_saving_a_topic_says_its_thread_so_it_can_be_edited() -> None:
    assert "45" in topic_saved_text(topic(45, ["tecnologia"]))


def test_a_text_under_the_limit_is_one_message() -> None:
    assert split_text("a\nb") == ["a\nb"]


def test_a_long_list_is_split_between_lines_under_the_telegram_limit() -> None:
    lines = [f"{n} " + "x" * 300 for n in range(40)]

    parts = split_text("\n".join(lines))

    assert len(parts) > 1
    assert all(len(part) <= TELEGRAM_TEXT_LIMIT for part in parts)
    assert "\n".join(parts) == "\n".join(lines)  # no line is cut or lost


def test_a_single_line_over_the_limit_is_cut() -> None:
    parts = split_text("y" * (TELEGRAM_TEXT_LIMIT + 10))

    assert [len(part) for part in parts] == [TELEGRAM_TEXT_LIMIT, 10]
