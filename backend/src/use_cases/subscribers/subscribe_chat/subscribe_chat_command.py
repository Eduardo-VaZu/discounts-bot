from dataclasses import dataclass


@dataclass(frozen=True)
class SubscribeChatCommand:
    chat_id: int
    # The worker subscribes its allowed chats at every start: one that said /stop stays out.
    only_if_new: bool = False
