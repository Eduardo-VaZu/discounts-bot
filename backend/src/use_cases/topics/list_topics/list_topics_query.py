from dataclasses import dataclass


@dataclass(frozen=True)
class ListTopicsQuery:
    chat_id: int
