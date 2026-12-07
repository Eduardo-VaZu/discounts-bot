from collections.abc import Sequence
from uuid import UUID

from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.repositories.base_repository import BaseRepository


class BaseRepositoryAdapter[TModel: SQLModel](BaseRepository[TModel]):
    def __init__(self, session: AsyncSession, model: type[TModel]) -> None:
        self._session = session
        self._model = model

    async def find_all(self) -> list[TModel]:
        return list((await self._session.exec(select(self._model))).all())

    async def find_by_id(self, id: UUID) -> TModel | None:
        return await self._session.get(self._model, id)

    async def save(self, model: TModel) -> TModel:
        self._session.add(model)
        await self._session.flush()  # never commit here: the unit of work does
        return model

    async def save_all(self, models: Sequence[TModel]) -> None:
        self._session.add_all(models)
        await self._session.flush()  # one flush: SQLAlchemy batches the inserts and updates
