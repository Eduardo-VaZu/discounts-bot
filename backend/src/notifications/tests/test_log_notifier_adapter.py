from src.notifications.log_notifier_adapter import LogNotifierAdapter


async def test_a_topic_text_counts_as_delivered() -> None:
    assert await LogNotifierAdapter().notify_topic(-100, 45, "offers")
