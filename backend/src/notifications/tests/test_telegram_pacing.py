from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter

from src.notifications.telegram_notifier_adapter import TelegramNotifierAdapter


class Clock:
    """A clock the test moves: sleeping advances it, so the waits can be read afterwards."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.waits: list[float] = []

    def time(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


def adapter(bot: AsyncMock, clock: Clock) -> TelegramNotifierAdapter:
    return TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), clock=clock.time, sleep=clock.sleep
    )


def flood(seconds: int) -> TelegramRetryAfter:
    return TelegramRetryAfter(method=MagicMock(), message="Too Many Requests", retry_after=seconds)


async def test_sends_to_one_group_are_spaced_to_the_groups_limit() -> None:
    bot, clock = AsyncMock(), Clock()
    notifier = adapter(bot, clock)

    for _ in range(3):
        await notifier.notify_topic(-100, 45, "offer")

    # About 20 a minute: the first goes at once, each next one 3 seconds after the previous.
    assert clock.waits == [3.0, 3.0]


async def test_a_private_chat_is_spaced_less_than_a_group() -> None:
    bot, clock = AsyncMock(), Clock()
    notifier = adapter(bot, clock)

    await notifier.notify_topic(5, 1, "offer")
    await notifier.notify_topic(5, 1, "offer")

    assert clock.waits == [1.0]


async def test_a_send_after_the_interval_has_passed_does_not_wait() -> None:
    bot, clock = AsyncMock(), Clock()
    notifier = adapter(bot, clock)

    await notifier.notify_topic(-100, 45, "offer")
    clock.now += 10
    await notifier.notify_topic(-100, 45, "offer")

    assert clock.waits == []


async def test_two_chats_do_not_wait_for_each_other() -> None:
    bot, clock = AsyncMock(), Clock()
    notifier = adapter(bot, clock)

    await notifier.notify_topic(-100, 45, "offer")
    await notifier.notify_topic(-200, 45, "offer")

    assert clock.waits == []


async def test_photos_and_texts_share_the_pace_of_their_chat() -> None:
    bot, clock = AsyncMock(), Clock()
    notifier = adapter(bot, clock)

    await notifier.notify_topic(-100, 45, "offer")
    await notifier.notify_topic_photo(
        -100, 45, "https://img/a.jpg", "caption", [("Ver", "https://u")]
    )

    assert clock.waits == [3.0]


async def test_a_flood_answer_waits_what_telegram_asks_and_sends_again() -> None:
    bot, clock = AsyncMock(), Clock()
    bot.send_message.side_effect = [flood(7), MagicMock(message_id=11)]

    delivered = await adapter(bot, clock).notify_topic(-100, 45, "offer")

    assert delivered == 11
    assert clock.waits == [7.0]
    assert bot.send_message.call_count == 2


async def test_a_second_flood_answer_leaves_the_offer_undelivered() -> None:
    bot, clock = AsyncMock(), Clock()
    bot.send_message.side_effect = [flood(7), flood(7)]

    delivered = await adapter(bot, clock).notify_topic(-100, 45, "offer")

    assert delivered is None  # the next round selects it again


async def test_a_flood_ban_too_long_to_wait_for_is_not_waited_for() -> None:
    bot, clock = AsyncMock(), Clock()
    bot.send_message.side_effect = flood(3600)

    delivered = await adapter(bot, clock).notify_topic(-100, 45, "offer")

    assert delivered is None
    assert clock.waits == []
    assert bot.send_message.call_count == 1


async def test_the_wait_asked_by_a_flood_answer_also_holds_the_next_send() -> None:
    bot, clock = AsyncMock(), Clock()
    bot.send_message.side_effect = [flood(10), MagicMock(message_id=1), MagicMock(message_id=2)]
    notifier = adapter(bot, clock)

    await notifier.notify_topic(-100, 45, "offer")
    await notifier.notify_topic(-100, 45, "offer")

    # Ten for the flood, then the group's 3 seconds before the second offer.
    assert clock.waits == [10.0, 3.0]


async def test_an_edit_takes_one_turn_even_when_it_needs_two_calls() -> None:
    bot, clock = AsyncMock(), Clock()
    bot.edit_message_text.side_effect = TelegramBadRequest(
        method=MagicMock(), message="there is no text in the message to edit"
    )
    notifier = adapter(bot, clock)

    await notifier.notify_topic(-100, 45, "offer")
    edited = await notifier.edit_topic_message(-100, 7, "ended")

    assert edited is True
    assert clock.waits == [3.0]  # not 6: the caption fallback is part of the same edit
