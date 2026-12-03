from dataclasses import dataclass


@dataclass(frozen=True)
class BackfillTopicCommand:
    chat_id: int
    thread_id: int
