from dataclasses import dataclass


@dataclass(frozen=True)
class SubscribeChatCommand:
    chat_id: int
