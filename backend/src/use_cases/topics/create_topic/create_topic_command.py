from dataclasses import dataclass


@dataclass(frozen=True)
class CreateTopicCommand:
    chat_id: int
    thread_id: int
    name: str
    min_percent: int
    max_percent: int
    # Empty: every category.
    categories: tuple[str, ...] = ()
