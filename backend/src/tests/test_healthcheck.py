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


def marks(tmp_path: Path, **ages: float) -> Path:
    """The folder of the stores' marks, each one touched that many seconds ago."""
    folder = tmp_path / "rounds"
    folder.mkdir(parents=True)
    for store, age in ages.items():
        touched(folder / store, age)
    return folder


def test_a_live_loop_and_a_recent_round_of_every_store_are_healthy(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 10)
    done = marks(tmp_path, plazavea=3600, oechsle=10)

    assert healthy(beat, done, INTERVAL, LIMIT, NOW)


def test_a_loop_that_stopped_touching_its_heartbeat_is_unhealthy(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 120)
    done = marks(tmp_path, plazavea=10)

    assert not healthy(beat, done, INTERVAL, LIMIT, NOW)


def test_a_store_with_no_round_within_twice_the_interval_plus_the_limit_is_unhealthy(
    tmp_path: Path,
) -> None:
    beat = touched(tmp_path / "beat", 10)
    limit = (2 * INTERVAL + LIMIT) * 60
    just_in_time = marks(tmp_path, plazavea=limit - 1)
    too_old = marks(tmp_path / "other", plazavea=limit + 1)

    assert healthy(beat, just_in_time, INTERVAL, LIMIT, NOW)
    assert not healthy(beat, too_old, INTERVAL, LIMIT, NOW)


def test_one_stale_store_makes_the_worker_unhealthy_though_the_others_are_fresh(
    tmp_path: Path,
) -> None:
    beat = touched(tmp_path / "beat", 10)
    done = marks(tmp_path, plazavea=10, oechsle=(2 * INTERVAL + LIMIT) * 60 + 1, promart=10)

    assert not healthy(beat, done, INTERVAL, LIMIT, NOW)


def test_a_missing_or_empty_folder_or_heartbeat_is_unhealthy(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 10)
    empty = tmp_path / "empty"
    empty.mkdir()

    assert not healthy(beat, tmp_path / "never", INTERVAL, LIMIT, NOW)
    assert not healthy(beat, empty, INTERVAL, LIMIT, NOW)
    assert not healthy(tmp_path / "never", marks(tmp_path, plazavea=10), INTERVAL, LIMIT, NOW)
