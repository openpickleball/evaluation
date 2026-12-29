# SPDX-License-Identifier: AGPL-3.0-or-later
"""The candidate team-weight in a real cycle: its check, its lock, its score and its report."""

import csv
import io
import json
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest
from open_engine import Config

from conftest import git
from few_matches import part
from holds import lift_the_hold
from lock_repo import Place
from open_evaluation import segments, team_weight
from open_evaluation.cli import main
from open_evaluation.criteria import APPROVED_MOVES, BROKE_CAPS
from open_evaluation.cycle_plan import parse_cycle_plan
from open_evaluation.dataset import read_matches
from open_evaluation.engine_run import parse_predictions
from open_evaluation.lock_record import LockRecord
from open_evaluation.predict import predict
from open_evaluation.releases import shipping_release
from open_evaluation.team_weight import TeamWeightError, predict_weighted
from open_evaluation.typed_json import decode
from score_repo import FEW, ScorePlace, build_scoring, copy_scoring
from segment_cycles import club_rows
from shift_cycles import public_files, score_command
from test_lock import in_repository, merge_plan, refused
from test_release import RELEASE
from test_score_candidate import plan

__all__ = ["refused"]  # a fixture

W = 0.6
REASON = "The older matches point to it."
MOVE = {"setting": "w", "from": 0.5, "to": W, "reason": REASON}
FITTED = {"name": "w", "value": W, "data_version": "a" * 12, "cutoff": "2027-02-22"}
MOVED = "| `w` | none for a new setting | 0.5 to 0.6 |"


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    monkeypatch.setattr(segments, "RESAMPLES", FEW)
    lift_the_hold(monkeypatch)


def weight_plan(place: Place, *moves: object, **setting: object) -> dict[str, object]:
    candidate = in_repository(place, name="team-weight", setting=setting)
    fields = plan("parameter-set", candidate)
    if setting == {"w": W}:
        fields["fitted_value"] = FITTED
    return fields | ({"approved_moves": list(moves)} if moves else {})


type Check = Callable[[Mapping[str, object]], tuple[int, list[str]]]


@pytest.fixture
def check(place: Place, capsys: pytest.CaptureFixture[str]) -> Check:
    """Run check-cycles on a branch with this plan. Returns the exit code and the lines shown."""

    def run(fields: Mapping[str, object]) -> tuple[int, list[str]]:
        git(place.repo, "switch", "-qc", "proposal")
        folder = place.repo / "cycles/01"
        folder.mkdir(parents=True)
        (folder / "cycle.json").write_text(json.dumps(fields))
        (folder / "plan.md").write_text("Our plan.\n")
        git(place.repo, "add", "cycles")
        git(place.repo, "commit", "-qm", "Plan a cycle")
        code = main(["check-cycles", "--repo", str(place.repo), "--base", "origin/main"])
        git(place.repo, "switch", "-q", "main")
        shown = capsys.readouterr()
        return code, (shown.out + shown.err).splitlines()

    return run


# The plan and the lock.


def test_a_plan_with_an_approved_weight_passes_the_check(place: Place, check: Check) -> None:
    code, shown = check(weight_plan(place, MOVE, w=W))
    assert code == 0
    assert not any("WARNING" in line for line in shown)


def test_a_weight_that_nobody_approved_gets_a_warning(place: Place, check: Check) -> None:
    code, shown = check(weight_plan(place, w=W))
    assert code == 0
    [warning] = [line for line in shown if "WARNING" in line]
    assert "the candidate moves w from 0.5 to 0.6, which is past the change caps" in warning


@pytest.mark.parametrize("setting", [{"w": 0.5}, {"w": 1.5}, {"w": "0.6"}, {"w": 0.6, "x": 1}])
def test_a_wrong_setting_stops_the_check_and_the_lock(
    setting: dict[str, object], place: Place, check: Check, refused: Callable
) -> None:
    fields = weight_plan(place, **setting)
    code, shown = check(fields)
    assert code != 0
    [line] = [line for line in shown if "WARNING" not in line]
    assert "cycles/01/cycle.json: candidate.setting of team-weight must hold only w," in line
    assert "above 0.5 and below 1" in line
    merge_plan(place, **fields)
    refused("candidate.setting of team-weight must hold only w, .*above 0.5 and below 1")


def test_an_unknown_engine_stops_the_check_and_the_lock(
    place: Place, check: Check, refused: Callable, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(team_weight, "KNOWN_ENGINES", frozenset())
    fields = weight_plan(place, MOVE, w=W)
    code, [line] = check(fields)
    assert code != 0
    assert f"does not know engine {RELEASE.engine_version}" in line and "KNOWN_ENGINES" in line
    merge_plan(place, **fields)
    says = f"does not know engine {RELEASE.engine_version}.*KNOWN_ENGINES.*RUNBOOK.md"
    refused(says, TeamWeightError)


# The whole cycle.


@pytest.fixture(scope="module")
def approved_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    folder = tmp_path_factory.mktemp("approved")
    with pytest.MonkeyPatch.context() as patch:
        lift_the_hold(patch)
        place = build_scoring(lock_template, folder, weight_plan(lock_template, MOVE, w=W))
    place.write_export(club_rows(3))
    return place


@pytest.fixture
def approved(approved_template: ScorePlace, tmp_path: Path) -> ScorePlace:
    return copy_scoring(approved_template, tmp_path)


def test_the_plan_is_locked_once_its_parity_is_shown(approved: ScorePlace) -> None:
    """A candidate that fails its parity test gets the standard plan in place of its own."""
    record = decode(LockRecord, approved.store.lock(1))
    assert (record.rule, record.standard_plan_reason) == ("parameter-set", None)
    assert record.candidate is not None and record.candidate.kind == "in_repository"
    # Code in this repository is evidence at most, so nothing is asked of the package index.
    planned = parse_cycle_plan((approved.repo / "cycles/01/cycle.json").read_bytes(), 1)
    assert planned.candidate is not None
    assert shipping_release(planned.candidate, record, lambda version: pytest.fail(version)) is None
    text = git(approved.repo, "show", "cycle-01-lock:cycles/01/lock.md")
    assert "- Plan: as merged" in text and "| Kind | code in this repository |" in text


def rows(files: Mapping[str, str], name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(files[f"cycles/01/{name}"])))


def test_the_cycle_is_scored_with_every_part_of_its_report(
    approved: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    assert score_command(approved) == 0
    assert score_command(approved, "--submitter-check", "nothing-found") == 0
    capsys.readouterr()
    files = public_files(approved, "score/cycle-01")
    report = files["cycles/01/report.md"]
    assert "Status: locked result." in report and "This report is not complete" not in report
    caps = part(report, "Change caps")
    assert f"{MOVED} yes, 0.5 to 0.6 | {REASON} |" in caps
    assert APPROVED_MOVES in report
    assert part(report, "Rating shifts") and rows(files, "rating-shifts.csv")
    sides = {row["side"] for row in rows(files, "segments.csv")}
    assert sides == {"", "locked", "candidate"}

    # The candidate's numbers are those of the code at 0.6, and not those of the release.
    [path] = (approved.records / "scores").rglob("predictions-candidate.csv")
    kept = parse_predictions(path.read_bytes())
    ledger = [one.match for one in read_matches(approved.data / "matches.csv")]
    cfg = Config.published(RELEASE.parameter_set)
    weighted = {one.match_id: one for one in predict_weighted(ledger, cfg, {"w": W})}
    released = {one.match_id: one for one in predict(ledger, cfg)}
    assert kept
    for name, one in kept.items():
        found = (one.expected, one.win_probability)
        assert found == (weighted[name].expected, weighted[name].win_probability)
    assert any(one.expected != released[name].expected for name, one in kept.items())


def test_without_the_approved_move_the_report_says_that_the_caps_are_broken(
    lock_template: Place, tmp_path: Path
) -> None:
    place = build_scoring(lock_template, tmp_path, weight_plan(lock_template, w=W))
    text = place.report(place.score().commit)
    [caps] = [one for one in place.public_record().criteria if one.name == "change_caps"]
    assert caps.passed is False
    assert BROKE_CAPS in text
    assert f"{MOVED} no | none |" in part(text, "Change caps")
