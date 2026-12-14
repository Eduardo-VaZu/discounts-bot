from pydantic import BaseModel


class TopicReport(BaseModel):
    """What one topic published in the last hour: how many offers, how many of them ended, and the
    text each of its best ones was published with."""

    chat_id: int
    thread_id: int
    published: int
    ended: int
    best: list[str]
