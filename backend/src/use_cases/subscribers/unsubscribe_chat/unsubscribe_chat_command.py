from dataclasses import dataclass


@dataclass(frozen=True)
class UnsubscribeChatCommand:
    chat_id: int
