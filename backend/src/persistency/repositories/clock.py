from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, DateTime, func


def since(window: timedelta) -> ColumnElement[datetime]:
    """The time `window` ago by the database clock, the same one that stamps the rows, so no
    clock of this process is involved."""
    return func.clock_timestamp(type_=DateTime(timezone=True)) - window
