# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plan in the place of a late lock's that approves a setting which its engine does not have."""

from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from open_engine import Config

from cycle_ends import activity, ended, with_plan
from lock_repo import FIRST_LOCK, FakeClock, Place, at
from new_settings import candidate_with, wheel_with
from open_evaluation.lock import LockError
from open_evaluation.release import read_release
from test_candidate import make_wheel
from test_replaced_plans import SECOND, move_release

GONE = "max_singles_rating_gap"  # null in engine 1.1.0
REFRESH = "Merge the same plan with these values"

type Again = Callable[[Path | None], str | None]


@pytest.fixture
def wheel(tmp_path: Path) -> Path:
    return wheel_with(tmp_path / "engine.whl", GONE)


@pytest.fixture
def again(place: Place, wheel: Path, monkeypatch: pytest.MonkeyPatch) -> Again:
    """Cycle 1 locked too late, and the release moved since. Lock cycle 2 with the same plan."""
    candidate = asdict(candidate_with(wheel, read_release(place.repo / "release.json"), GONE))
    move = {"setting": GONE, "from": None, "to": 1, "reason": "Just in case."}
    plan = {"rule": "parameter-set", "candidate": candidate, "approved_moves": [move]}
    with_plan(place, 1, **plan)
    assert place.lock(1, candidate_wheel=wheel).record.standard_plan_reason is None
    place.merge(ended(1))
    release = read_release(place.repo / "release.json")
    move_release(place, replace(release, engine_version="9.0.0"), monkeypatch)
    with_plan(place, 2, **plan)

    def lock(given: Path | None) -> str | None:
        late = activity({1: FIRST_LOCK})
        options = {"lock_times": late, "candidate_wheel": given}
        return place.lock(2, FakeClock(at(SECOND)), **options).record.standard_plan_reason

    return lock


def without_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    """The new release does not have the setting any more."""
    real = Config.to_dict

    def to_dict(self: Config) -> dict[str, object]:
        return {name: value for name, value in real(self).items() if name != GONE}

    monkeypatch.setattr(Config, "to_dict", to_dict)


def test_a_plan_that_no_refresh_can_save_gives_way_to_the_standard_plan(
    again: Again, wheel: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither engine has the setting now, so the refreshed plan would be refused for good."""
    without_the_setting(monkeypatch)
    assert again(wheel) == "stale_plan"


def test_a_plan_that_can_be_refreshed_is_asked_for(again: Again, wheel: Path) -> None:
    """Also while this package has no copy of the change caps of the new release."""
    with pytest.raises(LockError, match=REFRESH):
        again(wheel)


@pytest.mark.parametrize("given", ["none", "gone", "other", "text"])
def test_a_wheel_that_cannot_be_read_brings_no_standard_plan(
    given: str, again: Again, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    without_the_setting(monkeypatch)
    path = tmp_path / "given.whl"
    if given == "other":
        make_wheel(path)
    elif given == "text":
        path.write_text("no wheel")
    with pytest.raises(LockError, match=REFRESH):
        again(None if given == "none" else path)
