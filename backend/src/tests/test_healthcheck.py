import os
from pathlib import Path

from src.healthcheck import healthy

NOW = 1_000_000.0
INTERVAL = 60  # minutes
LIMIT = 60  # minutes: a round may take that long before it is cancelled


def touched(path: Path, seconds_ago: float) -> Path:
    path.touch()
    os.utime(path, (NOW - seconds_ago, NOW - seconds_ago))
    return path


def test_a_live_loop_and_a_recent_round_are_healthy(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 10)
    done = touched(tmp_path / "done", 3600)

    assert healthy(beat, done, INTERVAL, LIMIT, NOW)


def test_a_loop_that_stopped_touching_its_heartbeat_is_unhealthy(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 120)
    done = touched(tmp_path / "done", 10)

    assert not healthy(beat, done, INTERVAL, LIMIT, NOW)


def test_no_round_finished_within_twice_the_interval_plus_the_limit_is_unhealthy(
    tmp_path: Path,
) -> None:
    beat = touched(tmp_path / "beat", 10)
    just_in_time = touched(tmp_path / "in", (2 * INTERVAL + LIMIT) * 60 - 1)
    too_old = touched(tmp_path / "old", (2 * INTERVAL + LIMIT) * 60 + 1)

    assert healthy(beat, just_in_time, INTERVAL, LIMIT, NOW)
    assert not healthy(beat, too_old, INTERVAL, LIMIT, NOW)


def test_a_missing_file_is_unhealthy(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 10)

    assert not healthy(beat, tmp_path / "never", INTERVAL, LIMIT, NOW)
    assert not healthy(tmp_path / "never", beat, INTERVAL, LIMIT, NOW)
