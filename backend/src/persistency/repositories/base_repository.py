from abc import ABC, abstractmethod
from collections.abc import Sequence
from uuid import UUID


class BaseRepository[TModel](ABC):
    @abstractmethod
    async def find_all(self) -> list[TModel]: ...

    @abstractmethod
    async def find_by_id(self, id: UUID) -> TModel | None: ...

    @abstractmethod
    async def save(self, model: TModel) -> TModel: ...

    @abstractmethod
    async def save_all(self, models: Sequence[TModel]) -> None:
        """Saves all of them in one flush, not one round trip each."""
