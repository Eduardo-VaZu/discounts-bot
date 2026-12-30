from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class ReportTopicsQuery:
    window: timedelta = timedelta(hours=1)
