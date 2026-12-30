"""The commands that configure the topics of a forum group: /tema and /temas. An edge, like
telegram_router: it reads the message, makes the topic in Telegram, calls a use case and answers
with a text from messages.py."""

from collections.abc import Awaitable, Callable
from dataclasses import replace

from aiogram import Bot, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from src.bot.allowed_chat import allowed_chat
from src.bot.base_topics import BASE_TOPICS
from src.bot.messages import (
    admins_only_text,
    base_topics_text,
    not_a_forum_text,
    split_text,
    topic_failed_text,
    topic_gone_text,
    topic_not_found_text,
    topic_saved_text,
    topic_usage_text,
    topics_text,
)
from src.bot.topic_args import parse_topic_spec, topic_title
from src.use_cases.topics import TopicContract
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.delete_topic import DeleteTopicCommand
from src.use_cases.topics.list_topics import ListTopicsQuery
from src.use_cases.topics.update_topic import UpdateTopicCommand

# Given by the worker to the dispatcher; aiogram passes it to a handler by its name.
type CreateTopic = Callable[[CreateTopicCommand], Awaitable[TopicContract]]
type UpdateTopic = Callable[[UpdateTopicCommand], Awaitable[TopicContract | None]]
type DeleteTopic = Callable[[DeleteTopicCommand], Awaitable[bool]]
type ListTopics = Callable[[ListTopicsQuery], Awaitable[list[TopicContract]]]
# Publishes in a topic, (chat id, thread id), the offers the database already holds.
type FillTopic = Callable[[int, int], Awaitable[None]]

router = Router()
router.message.filter(allowed_chat)


@router.message(Command("tema"))
async def topic(
    message: Message,
    command: CommandObject,
    bot: Bot,
    create_topic: CreateTopic,
    update_topic: UpdateTopic,
    delete_topic: DeleteTopic,
    list_topics: ListTopics,
    fill_topic: FillTopic,
) -> None:
    if not message.chat.is_forum:
        await message.answer(not_a_forum_text())
        return
    action, _, text = (command.args or "").strip().partition(" ")
    try:
        if not await is_admin(message, bot):
            await message.answer(admins_only_text())
            return
        match action.lower():
            case "base":
                await make_base(message, bot, create_topic, update_topic, list_topics, fill_topic)
            case "crear":
                await create(message, bot, text, create_topic, fill_topic)
            case "editar":
                await edit(message, bot, text, update_topic, fill_topic)
            case "pausar":
                await switch(message, text, update_topic, fill_topic, enabled=False)
            case "reanudar":
                await switch(message, text, update_topic, fill_topic, enabled=True)
            case "borrar":
                await remove(message, bot, text, delete_topic)
            case _:
                await message.answer(topic_usage_text())
    except TelegramAPIError as error:
        # Usually the bot lacks the right to manage topics: the answer says so.
        await message.answer(topic_failed_text(error.message))


@router.message(Command("temas"))
async def topics(message: Message, list_topics: ListTopics) -> None:
    text = topics_text(await list_topics(ListTopicsQuery(chat_id=message.chat.id)))
    for part in split_text(text):
        await message.answer(part)


async def is_admin(message: Message, bot: Bot) -> bool:
    if message.from_user is None:
        return False
    member = await bot.get_chat_member(message.chat.id, message.from_user.id)
    return member.status in (ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR)


async def create(
    message: Message, bot: Bot, text: str, create_topic: CreateTopic, fill_topic: FillTopic
) -> None:
    spec = parse_topic_spec(text)
    if spec is None:
        await message.answer(topic_usage_text())
        return
    saved = await make_topic(
        message.chat.id,
        bot,
        create_topic,
        CreateTopicCommand(
            chat_id=message.chat.id,
            thread_id=0,
            name=topic_title(spec),
            min_percent=spec.min_percent,
            max_percent=spec.max_percent,
            categories=spec.categories,
        ),
    )
    await message.answer(topic_saved_text(saved))
    await fill_topic(message.chat.id, saved.thread_id)


async def make_base(
    message: Message,
    bot: Bot,
    create_topic: CreateTopic,
    update_topic: UpdateTopic,
    list_topics: ListTopics,
    fill_topic: FillTopic,
) -> None:
    """The base topics this group does not have yet, by name, and today's rules for the ones it
    has: running it twice repeats nothing. A topic the administrator made or edited by hand is
    never touched, since /tema editar gives it a name with its range."""
    chat_id = message.chat.id
    have = {t.name: t for t in await list_topics(ListTopicsQuery(chat_id=chat_id))}
    outdated = [
        (t.thread_id, b)
        for b in BASE_TOPICS
        if (t := have.get(b.name)) is not None
        and (t.min_percent, t.max_percent, tuple(t.categories), t.above_price, t.max_price)
        != (b.min_percent, b.max_percent, b.categories, b.above_price, b.max_price)
    ]
    for thread_id, b in outdated:
        await update_topic(
            UpdateTopicCommand(
                chat_id=chat_id,
                thread_id=thread_id,
                min_percent=b.min_percent,
                max_percent=b.max_percent,
                categories=b.categories,
                above_price=b.above_price,
                max_price=b.max_price,
            )
        )
    missing = [b for b in BASE_TOPICS if b.name not in have]
    saved = [
        await make_topic(
            chat_id,
            bot,
            create_topic,
            CreateTopicCommand(
                chat_id=chat_id,
                thread_id=0,
                name=b.name,
                min_percent=b.min_percent,
                max_percent=b.max_percent,
                categories=b.categories,
                above_price=b.above_price,
                max_price=b.max_price,
            ),
        )
        for b in missing
    ]
    await message.answer(
        base_topics_text(
            created=len(saved), existing=len(BASE_TOPICS) - len(saved), updated=len(outdated)
        )
    )
    for topic_saved in saved:
        await fill_topic(chat_id, topic_saved.thread_id)


async def make_topic(
    chat_id: int, bot: Bot, create_topic: CreateTopic, command: CreateTopicCommand
) -> TopicContract:
    """The topic in Telegram, then its rules saved under the thread id it got."""
    forum_topic = await bot.create_forum_topic(chat_id=chat_id, name=command.name)
    try:
        return await create_topic(replace(command, thread_id=forum_topic.message_thread_id))
    except Exception:
        # Without its rules the topic is an empty page nobody lists: take it back out.
        await bot.delete_forum_topic(
            chat_id=chat_id, message_thread_id=forum_topic.message_thread_id
        )
        raise


async def edit(
    message: Message, bot: Bot, text: str, update_topic: UpdateTopic, fill_topic: FillTopic
) -> None:
    thread, _, spec_text = text.strip().partition(" ")
    spec = parse_topic_spec(spec_text)
    if not thread.isdecimal() or spec is None:
        await message.answer(topic_usage_text())
        return
    title = topic_title(spec)
    updated = await update_topic(
        UpdateTopicCommand(
            chat_id=message.chat.id,
            thread_id=int(thread),
            name=title,
            min_percent=spec.min_percent,
            max_percent=spec.max_percent,
            categories=spec.categories,
        )
    )
    if updated is None:
        await message.answer(topic_not_found_text())
        return
    try:
        await bot.edit_forum_topic(
            chat_id=message.chat.id, message_thread_id=int(thread), name=title
        )
    except TelegramBadRequest as error:
        # Only the words changed, so the title is the same one and Telegram refuses the rename.
        if "TOPIC_NOT_MODIFIED" not in error.message:
            raise
    await message.answer(topic_saved_text(updated))
    await fill_topic(message.chat.id, updated.thread_id)


async def switch(
    message: Message,
    text: str,
    update_topic: UpdateTopic,
    fill_topic: FillTopic,
    enabled: bool,
) -> None:
    thread = text.strip()
    if not thread.isdecimal():
        await message.answer(topic_usage_text())
        return
    updated = await update_topic(
        UpdateTopicCommand(chat_id=message.chat.id, thread_id=int(thread), enabled=enabled)
    )
    if updated is None:
        await message.answer(topic_not_found_text())
        return
    await message.answer(topic_saved_text(updated))
    if enabled:
        await fill_topic(message.chat.id, updated.thread_id)


async def remove(message: Message, bot: Bot, text: str, delete_topic: DeleteTopic) -> None:
    thread = text.strip()
    if not thread.isdecimal():
        await message.answer(topic_usage_text())
        return
    if not await delete_topic(DeleteTopicCommand(chat_id=message.chat.id, thread_id=int(thread))):
        await message.answer(topic_not_found_text())
        return
    try:
        await bot.delete_forum_topic(chat_id=message.chat.id, message_thread_id=int(thread))
    except TelegramBadRequest as error:
        # Someone deleted it by hand in Telegram: its rules are forgotten now, which is all that
        # was left to do, and it is no matter of rights.
        if "TOPIC_ID_INVALID" not in error.message:
            raise
        await message.answer(topic_gone_text())
