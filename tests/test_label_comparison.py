# SPDX-License-Identifier: AGPL-3.0-or-later
"""The comparison of two engines, with engines that were changed in one place each.

Each compared quantity has to be able to fail alone. Else a check that forgot one of them
would still pass here.
"""

import json
import math
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from open_engine import Config

from open_evaluation.label_change import Differences, LabelChangeError, Trace, compare, run_engine
from open_evaluation.label_matches import made_up_matches
from open_evaluation.release import Release
from test_candidate import ENGINE_FOLDER
from test_release import RELEASE as CURRENT

RELEASE = replace(CURRENT, wheel_sha256="4" * 64)
MATCHES, DECLINED = 6996, 6
LAST = "M-TEST-0000-6400"
SAME = Differences(MATCHES, 0, 0, 0, 0, 0, ())

# The predictions are not made with record, so what follows it here reaches no prediction.
AFTER_RECORD = """
import math
from ._engine import RatingEngine
_record = RatingEngine.record
def record(self, match, **options):
    result = _record(self, match, **options)
    state = self.players[match.team_a[0]].ratings[match.rating_format] if result.counted else None
    CHANGE
    return result
RatingEngine.record = record
"""
ONLY_RATING = f"if match.match_id == '{LAST}': state.rating = math.nextafter(state.rating, 9)"
ONLY_RD = f"if match.match_id == '{LAST}': state.rd = math.nextafter(state.rd, 9)"
ONLY_COUNTING = "result.counted = True"
ONLY_ABSENT = """
from dataclasses import replace as _replace
from ._engine import RatingEngine
_summary = RatingEngine.player_summary
def player_summary(self, player_id, rating_format, as_of=None):
    found = _summary(self, player_id, rating_format, as_of)
    away = (as_of - found.last_played).days
    return _replace(found, rd=found.rd + 0.0001) if 1000 <= away < 1500 else found
RatingEngine.player_summary = player_summary
"""
PREDICTIONS = """
import math
from dataclasses import replace as _replace
from ._evaluation import prequential_predictions as _predictions
def prequential_predictions(*args, **options):
    first, *rest = _predictions(*args, **options)
    CHANGE
"""
ONLY_WIN = (
    "return [_replace(first, win_probability=math.nextafter(first.win_probability, 1)), *rest]"
)
ONLY_SHARE = "return [_replace(first, expected=math.nextafter(first.expected, 1)), *rest]"
ONLY_PREDICTED = "return rest"
NO_CHANCE = "return [_replace(first, win_probability=math.nan), *rest]"
SETTING = """
import math
from dataclasses import replace as _replace
from ._config import Config
_published = Config.published
def published(label):
    cfg = _published(label)
    return _replace(cfg, params_version=None, CHANGE)
Config.published = published
"""


def engine(folder: Path, edit: str = "", change: str = "") -> Path:
    """A folder with the installed engine and more code at its end."""
    shutil.copytree(
        ENGINE_FOLDER, folder / "open_engine", ignore=shutil.ignore_patterns("__pycache__")
    )
    with (folder / "open_engine/__init__.py").open("a") as file:
        file.write(edit.replace("CHANGE", change))
    return folder


def with_settings(**changes: object) -> Release:
    """The release with these settings, whose fingerprint they change."""
    cfg = replace(Config.published(RELEASE.parameter_set), params_version=None, **changes)
    return replace(RELEASE, parameter_fingerprint=cfg.parameter_fingerprint())


@pytest.fixture(scope="session")
def matches() -> bytes:
    return made_up_matches()


@pytest.fixture(scope="session")
def current(matches: bytes) -> Trace:
    return run_engine(ENGINE_FOLDER.parent, RELEASE, matches, "the engine")


def test_the_same_engine_gives_the_same(current: Trace, matches: bytes, tmp_path: Path) -> None:
    again = run_engine(engine(tmp_path), RELEASE, matches, "the engine")
    assert compare(current, again) == SAME
    assert not compare(current, again).any
    assert len(current.states) == MATCHES
    # A match that is declined is not predicted.
    assert len(current.predictions) == MATCHES - DECLINED


@pytest.mark.parametrize(
    "setting",
    [
        "established_reliability_threshold=70.0",
        "connectivity_reliability_cap=20.0",
        "established_min_verified_matches=9",
    ],
)
def test_a_label_changes_nothing(
    setting: str, current: Trace, matches: bytes, tmp_path: Path
) -> None:
    name, value = setting.split("=")
    release = with_settings(**{name: json.loads(value)})
    assert release != RELEASE
    found = run_engine(engine(tmp_path, SETTING, setting), release, matches, "the engine")
    assert compare(current, found) == SAME


@pytest.mark.parametrize(
    ("edit", "change", "expected"),
    [
        (AFTER_RECORD, ONLY_RATING, replace(SAME, states=1)),
        (AFTER_RECORD, ONLY_RD, replace(SAME, states=1)),
        (AFTER_RECORD, ONLY_COUNTING, replace(SAME, counted=DECLINED)),
        (ONLY_ABSENT, "", replace(SAME, shown_after=(400,))),
        (PREDICTIONS, ONLY_WIN, replace(SAME, win_probabilities=1)),
        (PREDICTIONS, ONLY_SHARE, replace(SAME, shares=1)),
        (PREDICTIONS, ONLY_PREDICTED, replace(SAME, predicted=1)),
        (PREDICTIONS, NO_CHANCE, replace(SAME, win_probabilities=1)),
    ],
    ids=["rating", "rd", "counting", "absent", "win", "share", "predicted", "no-chance"],
)
def test_each_quantity_can_differ_alone(
    edit: str, change: str, expected: Differences, current: Trace, matches: bytes, tmp_path: Path
) -> None:
    """Each in the last bit of one number, where it is a number that is not rounded."""
    changed = run_engine(engine(tmp_path, edit, change), RELEASE, matches, "the engine")
    assert compare(current, changed) == compare(changed, current) == expected
    assert expected.any


def test_a_setting_that_moves_by_the_last_bit_is_found(
    current: Trace, matches: bytes, tmp_path: Path
) -> None:
    k_max = math.nextafter(Config.published(RELEASE.parameter_set).k_max, 9)
    release = with_settings(k_max=k_max)
    found = run_engine(engine(tmp_path, SETTING, f"k_max={k_max!r}"), release, matches, "it")
    differences = compare(current, found)
    assert differences.states > 6000 and differences.shares > 1000


def test_two_missing_win_probabilities_are_equal(matches: bytes, tmp_path: Path) -> None:
    folder = engine(tmp_path, PREDICTIONS, NO_CHANCE)
    one, other = (run_engine(folder, RELEASE, matches, "the engine") for _ in range(2))
    assert compare(one, other) == SAME


# An engine that cannot be compared.


def refused(folder: Path, reason: str, release: Release = RELEASE) -> str:
    with pytest.raises(LabelChangeError, match=reason) as error:
        run_engine(folder, release, made_up_matches(), "the current engine")
    assert str(error.value).startswith("the current engine ")
    return str(error.value)


def test_an_engine_with_other_parameters_is_refused(tmp_path: Path) -> None:
    refused(engine(tmp_path), "fingerprint", replace(RELEASE, parameter_fingerprint="0" * 16))


def test_an_engine_that_fails_repeats_no_code(tmp_path: Path) -> None:
    folder = engine(tmp_path, AFTER_RECORD, "raise ValueError(f'no {match.match_id}')")
    assert "M-TEST" not in refused(folder, "failed: ValueError: no ")


def test_an_engine_that_prints_something_else_is_refused(tmp_path: Path) -> None:
    refused(engine(tmp_path, "print('M-TEST-0000-0001')\n"), "printed something other")
