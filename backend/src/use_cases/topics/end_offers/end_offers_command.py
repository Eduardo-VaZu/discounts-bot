from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class EndOffersCommand:
    # The (store, sku) of the products just saved, to end only their offers; None looks at every
    # live offer, which is also what retries an edit that failed.
    keys: Sequence[tuple[str, str]] | None = None
