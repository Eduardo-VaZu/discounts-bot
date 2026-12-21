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


def slow_store(folder: Path, interval_minutes: int, seconds_ago: float) -> None:
    """A mark of a store with its own interval, which the loop wrote in it."""
    (folder / "slow").write_text(str(interval_minutes))
    touched(folder / "slow", seconds_ago)  # after the write, which sets the time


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


def test_a_store_with_its_own_interval_is_judged_by_it(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 10)
    fresh = marks(tmp_path / "a", plazavea=10)
    slow_store(fresh, 360, (2 * 360 + LIMIT) * 60 - 1)  # a round every 6 hours
    stale = marks(tmp_path / "b", plazavea=10)
    slow_store(stale, 360, (2 * 360 + LIMIT) * 60 + 1)

    assert healthy(beat, fresh, INTERVAL, LIMIT, NOW)
    assert not healthy(beat, stale, INTERVAL, LIMIT, NOW)


def test_a_mark_that_says_nothing_about_its_interval_uses_the_general_one(tmp_path: Path) -> None:
    beat = touched(tmp_path / "beat", 10)
    folder = marks(tmp_path, plazavea=10)
    slow_store(folder, 0, (2 * INTERVAL + LIMIT) * 60 + 1)  # 0 is not an interval

    assert not healthy(beat, folder, INTERVAL, LIMIT, NOW)
