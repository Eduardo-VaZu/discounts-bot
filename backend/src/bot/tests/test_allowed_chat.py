from aiogram.types import CallbackQuery, Chat, Message, User

from src.bot.allowed_chat import allowed_chat


def message_from(chat_id: int) -> Message:
    return Message.model_construct(chat=Chat.model_construct(id=chat_id))


def press_in(chat_id: int) -> CallbackQuery:
    return CallbackQuery.model_construct(message=message_from(chat_id))


async def test_with_no_list_no_chat_is_allowed() -> None:
    assert await allowed_chat(message_from(5), []) is False
    assert await allowed_chat(press_in(5), []) is False


async def test_a_listed_chat_is_allowed() -> None:
    assert await allowed_chat(message_from(5), [4, 5]) is True


async def test_an_unlisted_chat_is_not() -> None:
    assert await allowed_chat(message_from(6), [4, 5]) is False


async def test_a_button_press_is_judged_by_the_chat_of_its_message() -> None:
    assert await allowed_chat(press_in(5), [4, 5]) is True
    assert await allowed_chat(press_in(6), [4, 5]) is False


async def test_a_press_with_no_message_is_judged_by_who_pressed() -> None:
    callback = CallbackQuery.model_construct(message=None, from_user=User.model_construct(id=5))

    assert await allowed_chat(callback, [5]) is True
    assert await allowed_chat(callback, [4]) is False
