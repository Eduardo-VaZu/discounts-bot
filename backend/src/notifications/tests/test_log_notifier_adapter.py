from src.notifications.log_notifier_adapter import LogNotifierAdapter


async def test_a_topic_text_counts_as_delivered() -> None:
    assert await LogNotifierAdapter().notify_topic(-100, 45, "offers") is not None


async def test_a_topic_photo_counts_as_delivered() -> None:
    assert (
        await LogNotifierAdapter().notify_topic_photo(-100, 45, "https://x/p.jpg", "cap", [])
        is not None
    )


async def test_an_edit_counts_as_done() -> None:
    assert await LogNotifierAdapter().edit_topic_message(-100, 1, "text")


async def test_the_log_has_one_stand_in_subscriber() -> None:
    assert await LogNotifierAdapter().subscribers() == [0]
