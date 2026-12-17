from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class MarkOffersEndedCommand:
    ids: Sequence[UUID]
