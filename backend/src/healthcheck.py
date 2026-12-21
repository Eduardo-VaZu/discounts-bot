"""The container healthcheck of the worker: `python -m src.healthcheck` exits 0 when healthy."""

import sys
import time
from pathlib import Path

from src.config import get_settings

HEARTBEAT = Path("/tmp/worker-heartbeat")
# A folder with one file for each store, touched when a round of that store read something.
ROUND_MARKS = Path("/tmp/worker-rounds")
HEARTBEAT_MAX_AGE_SECONDS = 90


def healthy(
    heartbeat: Path,
    round_marks: Path,
    interval_minutes: int,
    round_limit_minutes: int,
    now: float,
) -> bool:
    """The loop is alive (it touches the heartbeat every 30 s) and every store finished a round
    within two intervals plus the limit of one round: a store that hangs or reads nothing turns
    the worker unhealthy even while the others go on. File times are wall clock: the laptop
    suspends, and a monotonic clock would not move while it sleeps."""
    try:
        beat_age = now - heartbeat.stat().st_mtime
        round_ages = [now - mark.stat().st_mtime for mark in round_marks.iterdir()]
    except FileNotFoundError:
        return False
    max_round_age = (2 * interval_minutes + round_limit_minutes) * 60
    return (
        beat_age <= HEARTBEAT_MAX_AGE_SECONDS
        and bool(round_ages)
        and all(age <= max_round_age for age in round_ages)
    )


if __name__ == "__main__":
    settings = get_settings()
    ok = healthy(
        HEARTBEAT,
        ROUND_MARKS,
        settings.scrape_interval_minutes,
        settings.scrape_round_limit_minutes,
        time.time(),
    )
    sys.exit(0 if ok else 1)
