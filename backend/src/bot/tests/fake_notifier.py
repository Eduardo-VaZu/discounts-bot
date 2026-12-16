from src.notifications import Notifier


class FakeNotifier(Notifier):
    def __init__(self, texts_delivered: bool = True) -> None:
        self._texts_delivered = texts_delivered
        self.texts: list[tuple[int, int | None, str]] = []
        self.images: list[str | None] = []

    async def subscribers(self) -> list[int]:
        return []

    async def notify_topic(
        self, chat_id: int, thread_id: int | None, text: str, image_url: str | None = None
    ) -> int | None:
        self.texts.append((chat_id, thread_id, text))
        self.images.append(image_url)
        return 20 if self._texts_delivered else None

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        return True
