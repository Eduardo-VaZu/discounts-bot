from collections.abc import Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RecordMissesCommand:
    # Skus by store. `seen`: read buyable this round. `gone`: asked for and not found buyable.
    seen: Mapping[str, Sequence[str]]
    gone: Mapping[str, Sequence[str]]
