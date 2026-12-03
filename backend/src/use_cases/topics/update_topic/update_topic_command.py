from dataclasses import dataclass


@dataclass(frozen=True)
class UpdateTopicCommand:
    """Each field left as None keeps what the topic has."""

    chat_id: int
    thread_id: int
    name: str | None = None
    min_percent: int | None = None
    max_percent: int | None = None
    categories: tuple[str, ...] | None = None
    enabled: bool | None = None
