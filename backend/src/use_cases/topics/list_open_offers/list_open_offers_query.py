from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class ListOpenOffersQuery:
    # An older offer is never ended: nobody reads its message anymore.
    window: timedelta = timedelta(days=7)
