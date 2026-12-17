"""The container healthcheck of the worker: `python -m src.healthcheck` exits 0 when healthy."""

import sys
import time
from pathlib import Path

from src.config import get_settings

HEARTBEAT = Path("/tmp/worker-heartbeat")
ROUND_DONE = Path("/tmp/worker-round")
HEARTBEAT_MAX_AGE_SECONDS = 90


def healthy(
    heartbeat: Path,
    round_done: Path,
    interval_minutes: int,
    round_limit_minutes: int,
    now: float,
) -> bool:
    """The loop is alive (it touches the heartbeat every 30 s) and a round finished within two
    intervals plus the limit of one round. File times are wall clock: the laptop suspends, and a
    monotonic clock would not move while it sleeps."""
    try:
        beat_age = now - heartbeat.stat().st_mtime
        round_age = now - round_done.stat().st_mtime
    except FileNotFoundError:
        return False
    return (
        beat_age <= HEARTBEAT_MAX_AGE_SECONDS
        and round_age <= (2 * interval_minutes + round_limit_minutes) * 60
    )


if __name__ == "__main__":
    settings = get_settings()
    ok = healthy(
        HEARTBEAT,
        ROUND_DONE,
        settings.scrape_interval_minutes,
        settings.scrape_round_limit_minutes,
        time.time(),
    )
    sys.exit(0 if ok else 1)
