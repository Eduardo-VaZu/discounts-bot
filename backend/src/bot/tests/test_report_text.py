from src.bot.messages import report_text
from src.use_cases.topics.report_topics import TopicReport


def report(published: int, ended: int, best: list[str]) -> TopicReport:
    return TopicReport(chat_id=-100, thread_id=7, published=published, ended=ended, best=best)


def test_the_report_counts_what_the_topic_published_and_lists_its_best() -> None:
    text = report_text(report(12, 2, ["<b>-90%</b> A", "<b>-80%</b> B"]))

    assert text == (
        "<b>Resumen de la última hora</b>\n"
        "12 ofertas publicadas · 2 terminadas\n\n"
        "<b>Las 2 mejores</b>\n\n"
        "<b>-90%</b> A\n\n"
        "<b>-80%</b> B"
    )


def test_a_report_with_one_offer_and_none_ended_reads_in_the_singular() -> None:
    text = report_text(report(1, 0, ["<b>-90%</b> A"]))

    assert text == (
        "<b>Resumen de la última hora</b>\n1 oferta publicada\n\n<b>La mejor</b>\n\n<b>-90%</b> A"
    )


def test_one_ended_offer_reads_in_the_singular() -> None:
    text = report_text(report(3, 1, ["<b>-90%</b> A"]))

    assert "3 ofertas publicadas · 1 terminada\n" in text
