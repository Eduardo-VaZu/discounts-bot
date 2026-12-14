from collections.abc import Sequence

from src.notifications import Notifier


class FakeNotifier(Notifier):
    def __init__(self, photos_delivered: bool = True, texts_delivered: bool = True) -> None:
        self._photos_delivered = photos_delivered
        self._texts_delivered = texts_delivered
        self.photos: list[tuple[int, int | None, str, str, Sequence[tuple[str, str]]]] = []
        self.texts: list[tuple[int, int | None, str]] = []

    async def subscribers(self) -> list[int]:
        return []

    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        self.texts.append((chat_id, thread_id, text))
        return 20 if self._texts_delivered else None

    async def notify_topic_photo(
        self,
        chat_id: int,
        thread_id: int | None,
        photo_url: str,
        caption: str,
        buttons: Sequence[tuple[str, str]],
    ) -> int | None:
        self.photos.append((chat_id, thread_id, photo_url, caption, buttons))
        return 10 if self._photos_delivered else None

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        return True
