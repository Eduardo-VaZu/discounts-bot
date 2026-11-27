from collections.abc import Sequence

from aiogram.types import CallbackQuery, Message


async def allowed_chat(event: Message | CallbackQuery, allowed_chat_ids: Sequence[int]) -> bool:
    """The router's filter, for messages and for taps on buttons. No list means the bot is open
    to everyone; with one, a chat that is not in it gets no answer. The worker gives
    allowed_chat_ids to the dispatcher."""
    if not allowed_chat_ids:
        return True
    if isinstance(event, Message):
        return event.chat.id in allowed_chat_ids
    chat_id = event.message.chat.id if event.message else event.from_user.id
    return chat_id in allowed_chat_ids
