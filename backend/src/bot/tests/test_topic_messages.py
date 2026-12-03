from src.bot.messages import topic_saved_text, topics_text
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
