from abc import ABC, abstractmethod
from uuid import UUID


class BaseRepository[TModel](ABC):
    @abstractmethod
    async def find_all(self) -> list[TModel]: ...

    @abstractmethod
    async def find_by_id(self, id: UUID) -> TModel | None: ...

    @abstractmethod
    async def save(self, model: TModel) -> TModel: ...
