from dataclasses import dataclass


@dataclass(frozen=True)
class DeleteTopicCommand:
    chat_id: int
    thread_id: int
