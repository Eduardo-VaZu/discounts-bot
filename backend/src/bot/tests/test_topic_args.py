import pytest

from src.bot.topic_args import TopicSpec, parse_topic_spec, topic_title


def test_a_spec_has_a_range_a_name_and_category_words() -> None:
    assert parse_topic_spec("80-99 Tecno: tecnologia, computo") == TopicSpec(
        min_percent=80, max_percent=99, label="Tecno", categories=("tecnologia", "computo")
    )


def test_a_spec_without_words_takes_every_category() -> None:
    assert parse_topic_spec("  40-49 Todo  ") == TopicSpec(40, 49, "Todo", ())


def test_a_name_may_have_spaces_and_empty_words_are_dropped() -> None:
    spec = parse_topic_spec("50-59 Hogar y cocina: hogar,, cocina ,")

    assert spec == TopicSpec(50, 59, "Hogar y cocina", ("hogar", "cocina"))


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Tecno",
        "80 Tecno",
        "80-99",
        "80-99 : tecnologia",
        "99-80 Tecno",  # the range goes backwards
        "0-50 Tecno",  # 0% is no discount
        "50-100 Tecno",  # a price above zero never has 100% off
        "80-99 " + "x" * 101,  # the topic name would pass the 128 characters of Telegram
    ],
)
def test_a_bad_spec_is_refused(text: str) -> None:
    assert parse_topic_spec(text) is None


def test_the_title_shows_the_range_and_the_name() -> None:
    assert topic_title(TopicSpec(80, 99, "Tecno", ())) == "80 a 99% Tecno"
