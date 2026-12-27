# SPDX-License-Identifier: AGPL-3.0-or-later
"""The hold on the candidate team-weight: no value from its fit, and no plan with it."""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import engine_match, git
from holds import lift_the_hold
from lock_repo import Place
from open_evaluation import weight_fit
from open_evaluation.candidate import IN_REPOSITORY, check_fitted_value, check_not_on_hold
from open_evaluation.cli import main
from open_evaluation.cycle_plan import CyclePlanError
from open_evaluation.fit_command import FitRecord
from open_evaluation.score_sources import CycleNames, read_base
from open_evaluation.typed_json import decode
from open_evaluation.weight_fit import WeightFit
from score_data import NO_CANDIDATE
from test_fit_command import (
    EXPORT_DATE,
    FOUND,
    LAST_DAY,
    NONE,
    NOW,
    canned,
    command,
    counted,
    fit,
    folders,
    weighted,
    write,
)
from test_lock import merge_plan, refused
from test_team_weight_cycle import MOVE, Check, W, check, weight_plan

__all__ = ["canned", "check", "folders", "refused"]  # fixtures

DECIDED = "The maintainer decided this on 2026-12-27"
HOLD = f"the candidate team-weight is on hold, so plan the cycle without it. {DECIDED}"
SCREEN = (
    "no value: the candidate team-weight is on hold, whatever the data show. The fit is kept in "
    "the files. It is no offer, and no plan may use it"
)


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch, no_flush: None, lock_template: Place) -> None:
    monkeypatch.setattr("open_evaluation.fit_command.code_checkout", lambda: lock_template.repo)


TOO_FEW = replace(
    FOUND, matches=7, losses=(), best=None, fit=None, two_way=None, by_date=None, offered=None
)


@pytest.mark.parametrize("days", [0, 40])
@pytest.mark.parametrize("found", [FOUND, NONE, replace(TOO_FEW, reason="too_few_matches")])
def test_the_screen_names_the_hold_and_never_what_was_found(
    found: WeightFit,
    days: int,
    folders: tuple[Path, Path],
    canned: Callable[..., None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    canned(found)
    assert command(folders, now=NOW + timedelta(days=days)) == 0
    [path] = folders[1].glob("*.json")
    record = decode(FitRecord, path.read_bytes())
    assert capsys.readouterr().out.splitlines() == [
        f"data_version: {record.data_version}",
        SCREEN,
        f"files: {path} and {path.with_suffix('.md').name}",
    ]


def test_the_warning_of_a_date_speaks_of_no_plan(
    folders: tuple[Path, Path], canned: Callable[..., None], capsys: pytest.CaptureFixture[str]
) -> None:
    canned()
    write(folders[0], [engine_match(1, day=170)])
    assert command(folders) == 0
    [line] = [line for line in capsys.readouterr().out.splitlines() if "WARNING" in line]
    assert "2027-08-30 may not be the date of this export" in line
    assert line.endswith("this fit is saved and counted under a wrong date")


def test_the_file_keeps_the_fit_and_gives_no_value(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned()
    done = fit(folders)
    record, text = decode(FitRecord, done.path.read_bytes()), done.text.read_text()
    assert (record.value, record.plan_text, record.fit) == (None, None, FOUND)
    assert record.on_hold == IN_REPOSITORY["team-weight"].on_hold
    assert record.verdict in text
    assert "No value is given, because the candidate team-weight is on hold. " in text
    assert f"The hold is the reason, whatever the data show. {DECIDED}" in text
    assert "The rule found w = 0.73, with the whole two-way interval above 0.5." in text
    assert "That is no offer, and no plan may use it." in text
    assert "| Two-way, which decides | 0.61 | 0.85 |" in text
    assert "The fit: 0.73" in text
    assert "No plan can be merged with this export while the hold lasts." in text
    for wrong in ("No candidate", "The fit offers", "## For the plan", "```json", f"{LAST_DAY}"):
        assert wrong not in text
    assert all(warning in text for warning in weight_fit.WARNINGS)


def test_a_fit_that_found_nothing_says_so_beside_the_hold(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned(NONE)
    verdict = fit(folders).record.verdict
    hold, data = verdict.split("\n\n")
    assert DECIDED in hold and "0.61" not in hold
    assert data.startswith("What the data show, apart from the hold: The two-way interval runs")
    assert "runs from 0.61 to 0.85" in data and "The rule found" not in data


def test_a_fit_during_the_hold_still_counts_by_what_it_found(
    folders: tuple[Path, Path], canned: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    canned()
    fit(folders, day=EXPORT_DATE - timedelta(days=7))
    assert counted(fit(folders, now=NOW + timedelta(hours=1)).record) == (1, 1)
    canned(NONE)
    fit(folders, day=EXPORT_DATE - timedelta(days=14), now=NOW + timedelta(hours=2))
    lift_the_hold(monkeypatch)
    canned()
    record = fit(folders, now=NOW + timedelta(hours=3)).record
    assert (record.value, record.on_hold, counted(record)) == (0.73, None, (2, 1))
    assert "Other fits before this one: 2. Of these, 1 found a value." in str(record.plan_text)


def test_the_check_and_the_lock_refuse_a_plan_that_is_right_in_all_else(
    place: Place, check: Check, refused: Callable
) -> None:
    fields = weight_plan(place, MOVE, w=W)
    code, [line] = check(fields)
    assert code == 1
    assert f"cycles/01/cycle.json: {HOLD}" in line
    assert "Only a later decision of the maintainer, in a reviewed pull request" in line
    merge_plan(place, **fields)
    refused(re.escape(HOLD))


def test_the_hold_hides_no_code_in_the_plan(place: Place, check: Check) -> None:
    """The person who wrote the plan has to learn of it."""
    fields = weight_plan(place, MOVE | {"reason": "See P-ABCD2345."}, w=W)
    code, [line] = check(fields)
    assert code == 1
    assert "holds text in the form of a code" in line and "P-ABCD2345" not in line


def test_the_same_plan_passes_without_the_hold(
    place: Place, check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    lift_the_hold(monkeypatch)
    assert check(weight_plan(place, MOVE, w=W))[0] == 0


def test_the_score_does_not_ask_for_the_hold(place: Place) -> None:
    """A cycle that has locked can always be finished."""
    merge_plan(place, **weight_plan(place, MOVE, w=W))
    assert read_base(place.repo, CycleNames(1), None).plan.candidate is not None


def test_a_plan_without_its_fitted_value_is_not_sent_to_a_fit_that_gives_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    told = "But it is on hold, so no plan may use it now"
    with pytest.raises(CyclePlanError, match=told):
        check_fitted_value(weighted(None))
    lift_the_hold(monkeypatch)
    with pytest.raises(CyclePlanError) as error:
        check_fitted_value(weighted(None))
    assert told not in str(error.value)


def test_only_the_registered_candidate_is_on_hold() -> None:
    assert [name for name, one in IN_REPOSITORY.items() if one.on_hold] == ["team-weight"]
    [candidate] = [weighted(None).candidate]
    assert candidate is not None
    with pytest.raises(CyclePlanError, match=re.escape(HOLD)):
        check_not_on_hold(candidate)
    assert NO_CANDIDATE.candidate is None


def test_a_stale_plan_is_left_to_the_lock(place: Place, check: Check) -> None:
    """The standard plan takes its place there, and never reads its candidate."""
    fields = json.loads(json.dumps(weight_plan(place, MOVE, w=W)))
    fields["candidate"]["built_on"]["wheel_sha256"] = "7" * 64
    code, shown = check(fields)
    assert code == 0
    assert not any("on hold" in line for line in shown)
    assert git(place.repo, "status", "--short") == ""


def test_the_command_says_it_in_its_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "on hold" in capsys.readouterr().out
