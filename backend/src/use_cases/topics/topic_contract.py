from pydantic import BaseModel


class TopicContract(BaseModel):
    """A topic as the bot lists it: where it is and what it shows."""

    chat_id: int
    thread_id: int
    name: str
    min_percent: int
    max_percent: int
    categories: list[str]
    enabled: bool
