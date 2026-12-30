from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from aiogram.exceptions import TelegramBadRequest

from src.bot.base_topics import BASE_TOPICS, BaseTopic
from src.bot.messages import (
    admins_only_text,
    base_topics_text,
    not_a_forum_text,
    topic_failed_text,
    topic_gone_text,
    topic_not_found_text,
    topic_saved_text,
    topic_usage_text,
    topics_text,
)
from src.bot.topic_router import topic, topics
from src.use_cases.topics import TopicContract
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.delete_topic import DeleteTopicCommand
from src.use_cases.topics.list_topics import ListTopicsQuery
from src.use_cases.topics.update_topic import UpdateTopicCommand

CHAT = -1001234567890


def saved(thread_id: int = 45, enabled: bool = True) -> TopicContract:
    return TopicContract(
        chat_id=CHAT,
        thread_id=thread_id,
        name="80 a 99% Tecno",
        min_percent=80,
        max_percent=99,
        categories=["tecnologia"],
        enabled=enabled,
    )


class Fixture:
    """A forum group where an administrator types a command."""

    def __init__(self, args: str | None) -> None:
        self.message, self.command, self.bot = AsyncMock(), AsyncMock(), AsyncMock()
        self.message.chat.id = CHAT
        self.message.chat.is_forum = True
        self.message.from_user.id = 5
        self.bot.get_chat_member.return_value.status = "administrator"
        self.bot.create_forum_topic.return_value.message_thread_id = 45
        self.command.args = args
        self.create_topic, self.update_topic = AsyncMock(), AsyncMock()
        self.delete_topic, self.fill_topic = AsyncMock(), AsyncMock()
        self.list_topics = AsyncMock(return_value=[])
        self.create_topic.return_value = saved()
        self.update_topic.return_value = saved()
        self.delete_topic.return_value = True

    async def run(self) -> None:
        await topic(
            self.message,
            self.command,
            self.bot,
            self.create_topic,
            self.update_topic,
            self.delete_topic,
            self.list_topics,
            self.fill_topic,
        )

    @property
    def answer(self) -> str:
        return self.message.answer.call_args.args[0]

    def nothing_was_changed(self) -> None:
        self.bot.create_forum_topic.assert_not_called()
        self.bot.edit_forum_topic.assert_not_called()
        self.bot.delete_forum_topic.assert_not_called()
        self.create_topic.assert_not_called()
        self.update_topic.assert_not_called()
        self.delete_topic.assert_not_called()
        self.fill_topic.assert_not_called()


async def test_create_makes_the_telegram_topic_and_saves_its_rules() -> None:
    f = Fixture("crear 80-99 Tecno: tecnologia")

    await f.run()

    f.bot.create_forum_topic.assert_awaited_once_with(chat_id=CHAT, name="80 a 99% Tecno")
    f.create_topic.assert_awaited_once_with(
        CreateTopicCommand(
            chat_id=CHAT,
            thread_id=45,
            name="80 a 99% Tecno",
            min_percent=80,
            max_percent=99,
            categories=("tecnologia",),
        )
    )
    assert f.answer == topic_saved_text(saved())
    # The new topic is not left empty: it gets the offers the database already holds.
    f.fill_topic.assert_awaited_once_with(CHAT, 45)


async def test_a_chat_that_is_not_a_forum_gets_no_topic() -> None:
    f = Fixture("crear 80-99 Tecno")
    f.message.chat.is_forum = None

    await f.run()

    f.nothing_was_changed()
    assert f.answer == not_a_forum_text()


async def test_only_administrators_manage_topics() -> None:
    f = Fixture("crear 80-99 Tecno")
    f.bot.get_chat_member.return_value.status = "member"

    await f.run()

    f.nothing_was_changed()
    assert f.answer == admins_only_text()


async def test_a_bad_spec_shows_the_usage_and_changes_nothing() -> None:
    f = Fixture("crear 99-80 Tecno")

    await f.run()

    f.nothing_was_changed()
    assert f.answer == topic_usage_text()


async def test_no_action_or_an_unknown_one_shows_the_usage() -> None:
    for args in (None, "", "bailar"):
        f = Fixture(args)

        await f.run()

        f.nothing_was_changed()
        assert f.answer == topic_usage_text()


async def test_when_telegram_refuses_the_topic_nothing_is_saved() -> None:
    f = Fixture("crear 80-99 Tecno")
    f.bot.create_forum_topic.side_effect = TelegramBadRequest(
        method=MagicMock(), message="not enough rights to create a topic"
    )

    await f.run()

    f.create_topic.assert_not_called()
    assert f.answer == topic_failed_text("not enough rights to create a topic")


async def test_when_the_rules_cannot_be_saved_the_telegram_topic_is_removed() -> None:
    f = Fixture("crear 80-99 Tecno")
    f.create_topic.side_effect = RuntimeError("database down")

    with pytest.raises(RuntimeError, match="database down"):
        await f.run()

    # No empty topic stays in the group without rules behind it.
    f.bot.delete_forum_topic.assert_awaited_once_with(chat_id=CHAT, message_thread_id=45)
    f.fill_topic.assert_not_called()


async def test_edit_changes_the_rules_and_renames_the_telegram_topic() -> None:
    f = Fixture("editar 45 70-79 Tecno: laptops")

    await f.run()

    f.update_topic.assert_awaited_once_with(
        UpdateTopicCommand(
            chat_id=CHAT,
            thread_id=45,
            name="70 a 79% Tecno",
            min_percent=70,
            max_percent=79,
            categories=("laptops",),
        )
    )
    f.bot.edit_forum_topic.assert_awaited_once_with(
        chat_id=CHAT, message_thread_id=45, name="70 a 79% Tecno"
    )
    assert f.answer == topic_saved_text(saved())
    # The new range may have offers the topic has not shown yet.
    f.fill_topic.assert_awaited_once_with(CHAT, 45)


async def test_editing_only_the_words_keeps_the_title_and_still_fills_the_topic() -> None:
    f = Fixture("editar 45 80-99 Tecno: laptops")
    # Same range and label as before: Telegram refuses a rename that changes nothing.
    f.bot.edit_forum_topic.side_effect = TelegramBadRequest(
        method=MagicMock(), message="Bad Request: TOPIC_NOT_MODIFIED"
    )

    await f.run()

    assert f.answer == topic_saved_text(saved())
    f.fill_topic.assert_awaited_once_with(CHAT, 45)


async def test_a_rename_telegram_refuses_for_another_reason_is_reported() -> None:
    f = Fixture("editar 45 70-79 Tecno")
    f.bot.edit_forum_topic.side_effect = TelegramBadRequest(
        method=MagicMock(), message="not enough rights to manage topics"
    )

    await f.run()

    assert f.answer == topic_failed_text("not enough rights to manage topics")
    f.fill_topic.assert_not_called()


async def test_when_telegram_cannot_tell_if_the_user_is_an_admin_the_user_hears_it() -> None:
    f = Fixture("crear 80-99 Tecno")
    f.bot.get_chat_member.side_effect = TelegramBadRequest(
        method=MagicMock(), message="chat not found"
    )

    await f.run()

    f.nothing_was_changed()
    assert f.answer == topic_failed_text("chat not found")


async def test_editing_an_unknown_topic_does_not_touch_telegram() -> None:
    f = Fixture("editar 404 70-79 Tecno")
    f.update_topic.return_value = None

    await f.run()

    f.bot.edit_forum_topic.assert_not_called()
    f.fill_topic.assert_not_called()
    assert f.answer == topic_not_found_text()


async def test_resuming_a_topic_fills_it_but_pausing_does_not() -> None:
    for action, filled in (("pausar", False), ("reanudar", True)):
        f = Fixture(f"{action} 45")

        await f.run()

        assert f.fill_topic.await_count == (1 if filled else 0)


async def test_pause_and_resume_only_flip_the_switch() -> None:
    for action, enabled in (("pausar", False), ("reanudar", True)):
        f = Fixture(f"{action} 45")
        f.update_topic.return_value = saved(enabled=enabled)

        await f.run()

        f.update_topic.assert_awaited_once_with(
            UpdateTopicCommand(chat_id=CHAT, thread_id=45, enabled=enabled)
        )
        f.bot.edit_forum_topic.assert_not_called()
        assert f.answer == topic_saved_text(saved(enabled=enabled))


async def test_a_thread_that_is_not_a_number_shows_the_usage() -> None:
    f = Fixture("pausar tecno")

    await f.run()

    f.nothing_was_changed()
    assert f.answer == topic_usage_text()


async def test_delete_forgets_the_rules_and_removes_the_telegram_topic() -> None:
    f = Fixture("borrar 45")

    await f.run()

    f.delete_topic.assert_awaited_once_with(DeleteTopicCommand(chat_id=CHAT, thread_id=45))
    f.bot.delete_forum_topic.assert_awaited_once_with(chat_id=CHAT, message_thread_id=45)


async def test_deleting_a_topic_telegram_no_longer_has_is_not_a_permission_error() -> None:
    f = Fixture("borrar 45")
    f.bot.delete_forum_topic.side_effect = TelegramBadRequest(
        method=MagicMock(), message="Bad Request: TOPIC_ID_INVALID"
    )

    await f.run()

    # The rules are forgotten all the same, and the answer says what happened.
    f.delete_topic.assert_awaited_once_with(DeleteTopicCommand(chat_id=CHAT, thread_id=45))
    assert f.answer == topic_gone_text()


async def test_another_telegram_refusal_when_deleting_still_names_the_permissions() -> None:
    f = Fixture("borrar 45")
    f.bot.delete_forum_topic.side_effect = TelegramBadRequest(
        method=MagicMock(), message="Bad Request: not enough rights to delete the topic"
    )

    await f.run()

    assert f.answer == topic_failed_text("Bad Request: not enough rights to delete the topic")


async def test_deleting_an_unknown_topic_does_not_touch_telegram() -> None:
    f = Fixture("borrar 404")
    f.delete_topic.return_value = False

    await f.run()

    f.bot.delete_forum_topic.assert_not_called()
    assert f.answer == topic_not_found_text()


async def test_topics_lists_the_topics_of_the_chat() -> None:
    message, list_topics = AsyncMock(), AsyncMock()
    message.chat.id = CHAT
    list_topics.return_value = [saved()]

    await topics(message, list_topics)

    list_topics.assert_awaited_once_with(ListTopicsQuery(chat_id=CHAT))
    assert message.answer.call_args.args[0] == topics_text([saved()])


async def test_base_makes_every_base_topic_with_its_rules() -> None:
    f = Fixture("base")
    f.bot.create_forum_topic.side_effect = [
        MagicMock(message_thread_id=100 + n) for n in range(len(BASE_TOPICS))
    ]

    await f.run()

    assert [c.kwargs["name"] for c in f.bot.create_forum_topic.await_args_list] == [
        b.name for b in BASE_TOPICS
    ]
    assert f.create_topic.await_args_list == [
        call(
            CreateTopicCommand(
                chat_id=CHAT,
                thread_id=100 + n,
                name=b.name,
                min_percent=b.min_percent,
                max_percent=b.max_percent,
                categories=b.categories,
                above_price=b.above_price,
                max_price=b.max_price,
            )
        )
        for n, b in enumerate(BASE_TOPICS)
    ]
    assert f.fill_topic.await_count == len(BASE_TOPICS)
    assert f.answer == base_topics_text(created=len(BASE_TOPICS), existing=0)


def as_saved(base: BaseTopic) -> TopicContract:
    """A base topic as the group has it, with the rules of today."""
    return saved().model_copy(
        update={
            "name": base.name,
            "min_percent": base.min_percent,
            "max_percent": base.max_percent,
            "categories": list(base.categories),
            "above_price": base.above_price,
            "max_price": base.max_price,
        }
    )


async def test_base_does_not_repeat_a_topic_the_group_already_has() -> None:
    f = Fixture("base")
    first = BASE_TOPICS[0]
    f.list_topics.return_value = [as_saved(first)]

    await f.run()

    names = [c.kwargs["name"] for c in f.bot.create_forum_topic.await_args_list]
    assert first.name not in names and len(names) == len(BASE_TOPICS) - 1
    assert f.answer == base_topics_text(created=len(BASE_TOPICS) - 1, existing=1)


async def test_base_run_twice_creates_nothing_the_second_time() -> None:
    f = Fixture("base")
    f.list_topics.return_value = [as_saved(b) for b in BASE_TOPICS]

    await f.run()

    f.nothing_was_changed()
    assert f.answer == base_topics_text(created=0, existing=len(BASE_TOPICS))


async def test_base_brings_the_rules_of_an_older_base_topic_up_to_date() -> None:
    f = Fixture("base")
    old = as_saved(BASE_TOPICS[1]).model_copy(update={"categories": ["tecnología"]})
    f.list_topics.return_value = [as_saved(b) for b in BASE_TOPICS if b.name != old.name] + [old]

    await f.run()

    f.bot.create_forum_topic.assert_not_called()
    f.update_topic.assert_awaited_once_with(
        UpdateTopicCommand(
            chat_id=CHAT,
            thread_id=old.thread_id,
            min_percent=BASE_TOPICS[1].min_percent,
            max_percent=BASE_TOPICS[1].max_percent,
            categories=BASE_TOPICS[1].categories,
            above_price=BASE_TOPICS[1].above_price,
            max_price=BASE_TOPICS[1].max_price,
        )
    )
    assert f.answer == "Los temas base ya estaban en este grupo; 1 actualizado."


async def test_base_gives_the_price_range_to_a_topic_from_before_it() -> None:
    f = Fixture("base")
    old = as_saved(BASE_TOPICS[0]).model_copy(update={"above_price": Decimal(0)})
    f.list_topics.return_value = [old, *(as_saved(b) for b in BASE_TOPICS[1:])]

    await f.run()

    command = f.update_topic.await_args_list[0].args[0]
    assert (command.above_price, command.max_price) == (Decimal(5), None)
    f.bot.create_forum_topic.assert_not_called()


async def test_base_takes_back_the_telegram_topic_when_its_rules_fail_to_save() -> None:
    f = Fixture("base")
    f.create_topic.side_effect = RuntimeError("database down")

    with pytest.raises(RuntimeError):
        await f.run()

    f.bot.delete_forum_topic.assert_awaited_once_with(chat_id=CHAT, message_thread_id=45)


async def test_base_is_for_administrators_only() -> None:
    f = Fixture("base")
    f.bot.get_chat_member.return_value.status = "member"

    await f.run()

    f.nothing_was_changed()
    assert f.answer == admins_only_text()


async def test_temas_with_many_long_topics_is_sent_as_several_messages_under_the_limit() -> None:
    message = AsyncMock()
    message.chat.id = CHAT
    long_topics = [
        saved(thread_id=n).model_copy(
            update={"categories": [f"categoria{n}-{i}" for i in range(15)]}
        )
        for n in range(20)
    ]
    list_topics = AsyncMock(return_value=long_topics)

    await topics(message, list_topics)

    sent = [c.args[0] for c in message.answer.await_args_list]
    assert len(sent) > 1
    assert all(len(text) <= 4096 for text in sent)
    assert "\n".join(sent) == topics_text(long_topics)
