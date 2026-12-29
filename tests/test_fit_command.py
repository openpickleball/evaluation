# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval fit-team-weight: its files, its screen, the earlier fits, and the plan it leads to."""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path

import pytest
from open_engine import Match

from conftest import engine_match, git, match_row
from holds import lift_the_hold
from lock_repo import FakeClock, Place, at
from made_up_leagues import league
from open_evaluation import OpenEvalError, fit_command, weight_fit
from open_evaluation.candidate import IN_REPOSITORY, InRepository, check_fitted_value
from open_evaluation.cli import main
from open_evaluation.codes import looks_like_code
from open_evaluation.cycle_plan import (
    CyclePlan,
    CyclePlanError,
    FittedValue,
    InRepositoryCandidate,
)
from open_evaluation.dataset import write_matches
from open_evaluation.fit_command import FitError, FitRecord, Fitted, run_fit
from open_evaluation.intervals import Interval
from open_evaluation.paths import PrivatePathError
from open_evaluation.predict import predict
from open_evaluation.score_sources import CycleNames, ScoreError, read_base
from open_evaluation.source import running_package
from open_evaluation.standin import generate
from open_evaluation.team_weight import TeamWeightError
from open_evaluation.typed_json import decode
from open_evaluation.weight_fit import Reason, WeightFit
from score_data import NO_CANDIDATE, RELEASE, plan_with, records_of
from test_lock import merge_plan, refused
from test_release import RELEASE as CURRENT
from test_score_candidate import plan

__all__ = ["refused"]  # a fixture

EXPORT_DATE = date(2027, 8, 30)  # a Monday, a week after the last night of the league
LAST_DAY = date(2027, 9, 27)
NOW = at(EXPORT_DATE, 8)
NO_VALUE = "no candidate: the fit gives no value that a plan can use"
FOUND = WeightFit(
    matches=432,
    dates=24,
    losses=tuple((n + 1) / 1000 for n in range(11)),
    best=0.7,
    fit=0.7312,
    two_way=Interval(0.7312, 0.6123, 0.8456),
    by_date=Interval(0.7312, 0.6677, 0.7989),
    other_k=None,
    offered=0.73,
    reason=None,
)


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch, no_flush: None, lock_template: Place) -> None:
    """One K, and a checkout whose last commit holds this code even while it is being changed."""
    monkeypatch.setattr(weight_fit, "K_FACTORS", (1.0,))
    monkeypatch.setattr(fit_command, "code_checkout", lambda: lock_template.repo)
    lift_the_hold(monkeypatch)


@pytest.fixture
def folders(tmp_path: Path) -> tuple[Path, Path]:
    """An export with one match, and the folder of all fits."""
    data, out = tmp_path / "export", tmp_path / "fits"
    data.mkdir()
    out.mkdir()
    write(data, [engine_match(1, day=180)])  # two days before the date of the export
    return data, out


def write(data: Path, matches: list[Match]) -> None:
    write_matches(data / "matches.csv", records_of(matches))


@pytest.fixture
def canned(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Have the fit find this, for a test of what the command makes of it."""

    def give(found: WeightFit = FOUND) -> None:
        monkeypatch.setattr(fit_command, "fit_team_weight", lambda ledger, cfg, jobs: found)

    return give


def fit(folders: tuple[Path, Path], day: date = EXPORT_DATE, now: datetime = NOW) -> Fitted:
    return run_fit(folders[0], day, folders[1], 1, FakeClock(now))


def command(folders: tuple[Path, Path], day: date = EXPORT_DATE, now: datetime = NOW) -> int:
    """The command itself, with an invented clock."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(fit_command, "run_fit", partial(run_fit, clock=FakeClock(now)))
        data, out = map(str, folders)
        options = ["--data", data, "--export-date", str(day), "--out", out, "--jobs", "1"]
        return main(["fit-team-weight", *options])


# From an export to a plan.


def plan_from(text: str, place: Place) -> dict[str, object]:
    """The cycle.json that the text for the plan gives, with what the text leaves to its reader."""
    [block] = re.findall(r"```json\n(.*?)```", text, re.DOTALL)
    given = json.loads(block)
    package = running_package()
    candidate = given["candidate"] | {
        "package_version": package.version,
        "package_sha256": package.sha256,
        "built_on": json.loads((place.repo / "release.json").read_text()),
    }
    return plan("parameter-set", None) | given | {"candidate": candidate}


def test_an_effect_gives_a_value_whose_text_makes_a_plan_that_passes(
    folders: tuple[Path, Path], place: Place, capsys: pytest.CaptureFixture[str]
) -> None:
    write(folders[0], league(0.75, 26))
    assert command(folders) == 0
    shown = capsys.readouterr().out
    [path] = folders[1].glob("*.json")
    record = decode(FitRecord, path.read_bytes())
    assert record.value is not None and 0.65 < record.value < 0.85
    assert f"offered value: w = {record.value:.2f}" in shown.splitlines()
    text = path.with_suffix(".md").read_text()
    assert record.plan_text is not None and record.plan_text in text
    fields = plan_from(text, place)
    assert fields["fitted_value"] == {
        "name": "w",
        "value": record.value,
        "data_version": record.data_version,
        "cutoff": "2027-08-30",
    }
    folder = place.repo / "cycles/01"
    folder.mkdir(parents=True)
    (folder / "cycle.json").write_text(json.dumps(fields))
    (folder / "plan.md").write_text(record.plan_text)
    git(place.repo, "add", "cycles")
    git(place.repo, "commit", "-qm", "Plan a cycle")
    assert main(["check-cycles", "--repo", str(place.repo), "--base", "origin/main"]) == 0
    assert "WARNING" not in capsys.readouterr().out


def test_the_stand_in_gives_no_candidate(
    folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    write_matches(folders[0] / "matches.csv", generate(1))
    assert command(folders) == 0
    assert NO_VALUE in capsys.readouterr().out.splitlines()
    [path] = folders[1].glob("*.json")
    assert decode(FitRecord, path.read_bytes()).plan_text is None


# What the files and the screen say.


@pytest.mark.parametrize(
    ("reason", "changes", "why"),
    [
        ("flat", {"best": None, "fit": None}, "The losses point to no weight"),
        ("grid_end", {"best": 1.0, "fit": None}, "The lowest loss is at 1.00"),
        ("one_date", {"two_way": None}, "The matches are on 3 dates or fewer"),
        ("not_above", {"two_way": Interval(0.7, 0.4712, 0.9234)}, "runs from 0.47 to 0.92"),
        ("rounded", {"fit": 0.5031}, "The fit is 0.503,"),
    ],
)
def test_the_file_has_the_exact_reason_and_the_screen_never_does(
    reason: Reason,
    changes: dict[str, object],
    why: str,
    folders: tuple[Path, Path],
    canned: Callable[..., None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    canned(replace(FOUND, offered=None, reason=reason, **changes))
    assert command(folders) == 0
    [path] = folders[1].glob("*.json")
    record = decode(FitRecord, path.read_bytes())
    assert (record.value, record.plan_text) == (None, None)
    assert why in record.verdict and record.verdict in path.with_suffix(".md").read_text()
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        f"data_version: {record.data_version}",
        NO_VALUE,
        "last day for a plan: 2027-09-27",
        f"files: {path} and {path.with_suffix('.md').name}",
    ]


def test_too_few_matches_are_named_on_the_screen(
    folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    assert command(folders) == 0
    line = "no candidate: fewer than 400 matches can be used for the fit"
    assert line in capsys.readouterr().out.splitlines()
    [path] = folders[1].glob("*.json")
    record = decode(FitRecord, path.read_bytes())
    assert (record.fit.reason, record.fit.matches) == ("too_few_matches", 0)
    exact = "There are 0 matches to fit on, and 400 are needed."
    assert record.verdict == f"No candidate. {exact}"
    assert exact in path.with_suffix(".md").read_text()


def test_an_export_that_is_too_old_is_fitted_and_offers_nothing(
    folders: tuple[Path, Path], canned: Callable[..., None], capsys: pytest.CaptureFixture[str]
) -> None:
    canned()
    assert fit(folders, now=at(LAST_DAY, 23)).record.value == 0.73
    late = at(LAST_DAY + timedelta(days=1), 0)
    assert command(folders, now=late) == 0
    shown = capsys.readouterr().out
    line = "no candidate: a plan could use this export until 2027-09-27 only"
    assert line in shown.splitlines()
    [_, path] = sorted(folders[1].glob("*.json"))
    record = decode(FitRecord, path.read_bytes())
    assert (record.value, record.plan_text, record.fit.fit) == (None, None, 0.7312)
    assert "2027-09-27" in record.verdict
    # The screen says the same when the fit itself gives nothing, so it tells nothing of the fit.
    canned(replace(FOUND, offered=None, reason="not_above"))
    assert command(folders, now=late + timedelta(hours=1)) == 0
    assert line in capsys.readouterr().out.splitlines()
    assert "runs from 0.61 to 0.85" in fit(folders, now=late + timedelta(hours=2)).record.verdict


def test_the_files_have_all_that_was_found(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned(replace(FOUND, other_k=weight_fit.OtherK(0.9, 1.2, 0.000456, 0.6, 0.6345)))
    found = fit(folders)
    record, text = found.record, found.text.read_text()
    assert decode(FitRecord, found.path.read_bytes()) == record
    package = running_package()
    assert (record.package, record.export_date) == (package, EXPORT_DATE)
    assert record.release.engine_version == CURRENT.engine_version
    assert (record.fitted_at, record.last_day) == (NOW, LAST_DAY)
    for shown in (
        record.data_version,
        "2027-08-30",
        CURRENT.engine_version,
        package.sha256,
        "432 matches on 24 dates",
        "0.73",
        "| Two-way, which decides | 0.61 | 0.85 |",
        "| Dates only, which is too narrow | 0.67 | 0.80 |",
        "| 0.3 | 0.004000 |",
        "`k_min` times 0.9 and `k_max` times 1.2",
        "0.63",
        "0.000456",
    ):
        assert shown in text
    for path in (found.path, found.text):
        assert path.stat().st_mode & 0o777 == 0o600


WARNINGS = (
    "compressed ratings, skewed skills or fixed partners",
    "by mistake in 16.5% of the leagues for one fit and 17.0% for five looks",
)


@pytest.mark.parametrize("offers", [True, False])
def test_the_warnings_are_always_there(
    offers: bool, folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned(FOUND if offers else replace(FOUND, offered=None, reason="flat"))
    found = fit(folders)
    assert all(warning in found.text.read_text() for warning in WARNINGS)
    if offers:
        assert found.record.plan_text is not None
        assert all(warning in found.record.plan_text for warning in WARNINGS)


def test_the_text_for_the_plan_gives_only_the_value(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    """The plan is public while a window is open, and METHOD.md lets only the value out."""
    canned()
    text = fit(folders).record.plan_text
    assert text is not None and "0.73" in text
    for private in ("0.61", "0.85", "0.67", "0.80", "0.7312", "432", "0.004"):
        assert private not in text
    # check-cycles refuses text in the form of a code.
    assert not any(looks_like_code(line) for line in text.splitlines() if "data" not in line)


def test_the_text_for_the_plan_has_the_whole_rule(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    """METHOD.md section 9: the value is fitted by a rule that is written in the plan."""
    canned()
    text = fit(folders).record.plan_text
    assert text is not None
    for part in (
        '"rule": "parameter-set"',
        "each w from 0 to 1 in steps of 0.1",
        "eligible after the burn-in",
        "lowest point of the parabola through the best w and its two neighbors, rounded to 0.01",
        "Every other setting, K included, stays that of the release: engine "
        f"{CURRENT.engine_version} with the parameter set {CURRENT.parameter_set}",
        "fewer than 400 eligible matches",
        "at an end of the grid",
        "the two-way 95% interval is not wholly above 0.5",
        "The first merge of a plan with this value has to be on or before 2027-09-27",
        "locks under the next number without a new fit",
    ):
        assert part in text


@pytest.mark.parametrize(
    ("pair", "at_edge"), [((0.9, 1.1), False), ((0.8, 1.0), True), ((1.0, 1.2), True)]
)
def test_a_best_k_at_an_edge_is_named(
    pair: tuple[float, float],
    at_edge: bool,
    folders: tuple[Path, Path],
    canned: Callable[..., None],
) -> None:
    canned(replace(FOUND, other_k=weight_fit.OtherK(*pair, 0.000456, 0.6, 0.6345)))
    assert ("at an edge of the values that were tried" in fit(folders).text.read_text()) == at_edge


def test_no_file_and_no_screen_has_a_code(
    folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    write(folders[0], league(0.75, 26))
    assert command(folders) == 0
    shown = capsys.readouterr()
    texts = [path.read_text() for path in folders[1].iterdir()]
    assert len(texts) == 2
    for text in (*texts, shown.out, shown.err):
        assert not re.search("[PMCES]-(TEST|test)", text)


def test_a_bad_row_is_refused_without_its_code(
    folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    row = match_row(7, games="x")
    lines = [",".join(row), ",".join(row.values())]
    (folders[0] / "matches.csv").write_text("\n".join(lines) + "\n")
    assert command(folders) != 0
    shown = capsys.readouterr()
    assert "open-eval validate" in shown.err and "TEST" not in shown.err + shown.out
    assert list(folders[1].iterdir()) == []


# The matches that count.


def test_a_match_after_the_date_of_the_export_changes_only_its_count(
    folders: tuple[Path, Path],
) -> None:
    matches = league(0.75, 26)
    last = max(match.played_on for match in matches)
    before = [match for match in matches if match.played_on < last]
    write(folders[0], before)
    without = fit(folders, day=last - timedelta(days=7)).record
    write(folders[0], matches)
    found = fit(folders, day=last - timedelta(days=7), now=NOW + timedelta(hours=1)).record
    assert (without.left_out, found.left_out) == (0, len(matches) - len(before))
    assert found.left_out > 0
    assert found.fit == without.fit
    # One of the date itself counts.
    on_the_day = fit(folders, day=last, now=NOW + timedelta(hours=2)).record
    assert on_the_day.left_out == 0 and on_the_day.fit.matches > found.fit.matches


@pytest.mark.parametrize(("days", "warned"), [(0, False), (7, False), (8, True), (28, True)])
def test_an_export_date_long_after_the_last_match_gets_a_warning(
    days: int,
    warned: bool,
    folders: tuple[Path, Path],
    canned: Callable[..., None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An old export with a later Monday would get a false last day and a false cutoff."""
    canned()
    last = 182 - days  # the date of the export is day 182
    write(folders[0], [engine_match(1, day=last - 1), engine_match(2, day=last)])
    assert command(folders) == 0
    day = EXPORT_DATE - timedelta(days=days)
    warnings = [line for line in capsys.readouterr().out.splitlines() if "WARNING" in line]
    assert len(warnings) == warned
    for line in warnings:
        assert f"{day}" in line and "2027-08-30 may not be the date of this export" in line
        assert "the last day for a plan would be wrong" in line
    [path] = folders[1].glob("*.json")
    assert decode(FitRecord, path.read_bytes()).last_match == day
    line = f"- Last match on or before the date of the export: {day}"
    assert line in path.with_suffix(".md").read_text().splitlines()


def test_a_match_after_the_date_of_the_export_is_not_its_last_match(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned()
    write(folders[0], [engine_match(1, day=170), engine_match(2, day=183)])
    assert fit(folders).record.last_match == EXPORT_DATE - timedelta(days=12)
    write(folders[0], [engine_match(2, day=183)])
    assert fit(folders, now=NOW + timedelta(hours=1)).record.last_match is None


def test_the_number_of_jobs_changes_no_file(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weight_fit, "K_FACTORS", (0.8, 1.0))
    write(folders[0], league(0.75, 10))
    texts = []
    for jobs in (1, 3):
        out = folders[1] / str(jobs)
        out.mkdir()
        found = run_fit(folders[0], EXPORT_DATE, out, jobs, FakeClock(NOW))
        texts.append((found.path.read_bytes(), found.text.read_bytes()))
    assert texts[0] == texts[1]


# The earlier fits.


def counted(record: FitRecord) -> tuple[int, int]:
    """The other fits before this one, and how many of them found a value."""
    return record.earlier.others, record.earlier.offered


NONE = replace(FOUND, offered=None, reason="not_above")


def test_the_earlier_fits_are_counted_once_for_each_export_and_date(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    def next_fit(day: date = EXPORT_DATE) -> tuple[int, int]:
        hour = len(list(folders[1].glob("*.json")))
        return counted(fit(folders, day=day, now=NOW + timedelta(hours=hour)).record)

    canned(NONE)
    assert next_fit() == (0, 0)
    assert next_fit() == (0, 0)  # the same one again
    canned()
    assert next_fit(EXPORT_DATE - timedelta(days=7)) == (1, 0)  # another date
    canned(NONE)
    write(folders[0], league(0.75, 1)[:2])
    assert next_fit() == (2, 1)  # another export, after one that found a value
    assert next_fit() == (2, 1)
    write(folders[0], league(0.75, 1)[:3])
    canned()
    assert next_fit() == (3, 1)
    text = fit(folders, now=NOW + timedelta(hours=9)).record.plan_text
    assert text is not None
    assert "Other fits before this one: 3. Of these, 1 found a value." in text


@pytest.mark.parametrize("changed", ["release", "package"])
def test_the_same_export_under_other_code_or_another_release_is_another_fit(
    changed: str,
    folders: tuple[Path, Path],
    canned: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    canned()
    fit(folders)
    real = fit_command.read_running

    def other(top: Path, commit: str) -> object:
        running = real(top, commit)
        if changed == "package":
            return replace(running, package=replace(running.package, sha256="7" * 64))
        release = replace(running.engine.release, wheel_sha256="7" * 64)
        return replace(running, engine=replace(running.engine, release=release))

    monkeypatch.setattr(fit_command, "read_running", other)
    assert counted(fit(folders, now=NOW + timedelta(hours=1)).record) == (1, 1)
    assert counted(fit(folders, now=NOW + timedelta(hours=2)).record) == (1, 1)


def test_a_fit_after_the_last_day_counts_by_what_it_found(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned()
    old = fit(folders, day=EXPORT_DATE - timedelta(days=35)).record
    assert (old.value, old.fit.offered) == (None, 0.73)
    assert counted(fit(folders, now=NOW + timedelta(hours=1)).record) == (1, 1)


def test_two_fits_at_a_time_are_refused(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each of them would else miss the other in its count."""
    other = folders[0].parent / "other"
    other.mkdir()
    write(other, league(0.75, 1)[:3])

    def overlapping(*args: object, **options: object) -> WeightFit:
        monkeypatch.setattr(fit_command, "fit_team_weight", lambda *args: FOUND)
        with pytest.raises(FitError, match="another fit is running"):
            fit((other, folders[1]), now=NOW + timedelta(minutes=1))
        return FOUND

    monkeypatch.setattr(fit_command, "fit_team_weight", overlapping)
    fit(folders)
    assert len(list(folders[1].iterdir())) == 2
    after = fit((other, folders[1]), now=NOW + timedelta(minutes=2))
    assert counted(after.record) == (1, 1)


def test_a_fit_that_stopped_does_not_stop_the_next_one(
    folders: tuple[Path, Path], canned: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit_command, "fit_team_weight", never)
    with pytest.raises(AssertionError, match="the fit ran"):
        fit(folders)
    assert list(folders[1].iterdir()) == []
    canned()
    fit(folders)


def test_an_earlier_result_with_a_later_field_is_still_counted(
    folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned()
    path = fit(folders, day=EXPORT_DATE - timedelta(days=7)).path
    fields = json.loads(path.read_text())
    for part in (fields, fields["fit"], fields["release"], fields["package"]):
        part["a_later_field"] = [1]
    del fields["left_out"], fields["fit"]["losses"]  # the count needs neither
    path.write_text(json.dumps(fields))
    assert counted(fit(folders).record) == (1, 1)


@pytest.mark.parametrize(
    "name",
    [
        "fitted_at",
        "export_date",
        "data_version",
        "release",
        "package",
        "fit",
        "fit.offered",
        "release.wheel_sha256",
        "package.sha256",
    ],
)
def test_an_earlier_result_without_a_field_of_the_count_stops_the_fit(
    name: str, folders: tuple[Path, Path], canned: Callable[..., None]
) -> None:
    canned()
    path = fit(folders).path
    fields = json.loads(path.read_text())
    *above, last = name.split(".")
    del (fields[above[0]] if above else fields)[last]
    path.write_text(json.dumps(fields))
    with pytest.raises(FitError, match=f"{last}.*earlier fits"):
        fit(folders, now=NOW + timedelta(hours=1))


def test_no_result_is_written_over(folders: tuple[Path, Path], canned: Callable[..., None]) -> None:
    canned()
    first = fit(folders)
    kept = first.path.read_bytes(), first.text.read_bytes()
    canned(replace(FOUND, offered=None, reason="flat"))
    with pytest.raises(OpenEvalError, match="already there"):
        fit(folders)
    assert (first.path.read_bytes(), first.text.read_bytes()) == kept
    second = fit(folders, now=NOW + timedelta(seconds=1))
    assert (first.path.read_bytes(), first.text.read_bytes()) == kept
    assert second.path != first.path
    version = first.record.data_version
    assert first.path.name == f"team-weight-2027-08-30-{version}-20270830T080000Z.json"


@pytest.mark.parametrize("fault", ["broken", "renamed", "only the text"])
def test_an_earlier_result_that_cannot_be_read_stops_the_fit(
    fault: str,
    folders: tuple[Path, Path],
    canned: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    canned()
    path = fit(folders).path
    if fault == "broken":
        path.write_text("{}")
    elif fault == "renamed":
        path.rename(path.with_stem("team-weight-other"))
    else:
        path.unlink()
    monkeypatch.setattr(fit_command, "fit_team_weight", never)
    with pytest.raises(FitError, match="earlier fits"):
        fit(folders, now=NOW + timedelta(hours=1))


def never(*args: object, **options: object) -> None:
    raise AssertionError("the fit ran")


# What is refused before the fit.


def test_a_folder_in_a_checkout_is_refused(
    folders: tuple[Path, Path], repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit_command, "fit_team_weight", never)
    monkeypatch.setattr(fit_command, "read_export", never)
    for pair in ((folders[0], repo), (repo, folders[1])):
        with pytest.raises(PrivatePathError, match="inside the checkout"):
            fit(pair)


def test_the_two_folders_must_be_apart(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit_command, "read_export", never)
    inside = folders[0] / "fits"
    inside.mkdir()
    for pair in ((folders[0], folders[0]), (folders[0], inside), (inside, folders[0])):
        with pytest.raises(FitError, match="separate folders"):
            fit(pair)


def test_a_folder_that_is_not_there_is_refused(folders: tuple[Path, Path]) -> None:
    """A typing error would else start a new folder, and no earlier fit would be counted."""
    with pytest.raises(FitError, match="is not a folder"):
        fit((folders[0], folders[1] / "typo"))


@pytest.mark.parametrize(
    ("day", "reason"),
    [
        (EXPORT_DATE - timedelta(days=1), "a Monday"),
        (EXPORT_DATE + timedelta(days=7), "after today"),
    ],
)
def test_another_date_is_refused(
    day: date, reason: str, folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit_command, "read_export", never)
    with pytest.raises(FitError, match=reason):
        fit(folders, day=day)


@pytest.mark.parametrize("text", ["2027-8-30", "20270830", "Monday", "2027-02-30"])
def test_a_date_in_another_form_is_refused(text: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["fit-team-weight", "--data", "a", "--out", "b", "--export-date", text])
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_code_that_is_not_the_one_of_the_checkout_is_refused(
    folders: tuple[Path, Path], place: Place, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The result names the package, so what runs has to be what the commit holds."""
    monkeypatch.setattr(fit_command, "code_checkout", lambda: place.repo)
    monkeypatch.setattr(fit_command, "read_export", never)
    place.merge({"src/open_evaluation/weight_fit.py": "changed = True\n"})
    with pytest.raises(OpenEvalError, match="the running package is not the one"):
        fit(folders)


def test_an_unknown_engine_is_refused(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.team_weight.KNOWN_ENGINES", frozenset())
    monkeypatch.setattr(fit_command, "read_export", never)
    with pytest.raises(TeamWeightError, match="KNOWN_ENGINES"):
        fit(folders)


# The fitted value in a plan.


def weighted(value: FittedValue | None, name: str = "team-weight") -> CyclePlan:
    candidate = InRepositoryCandidate(
        "in_repository", name, {"w": 0.62}, "0.1.0", "6" * 64, RELEASE
    )
    return replace(plan_with(candidate), fitted_value=value)


GOOD = FittedValue("w", 0.62, "a" * 12, EXPORT_DATE)
WRONG = [None, replace(GOOD, name="weight"), replace(GOOD, value=0.63)]


def test_a_plan_has_the_fitted_value_of_its_setting() -> None:
    check_fitted_value(weighted(GOOD))
    for value in WRONG:
        with pytest.raises(CyclePlanError, match="fitted_value.*open-eval fit-team-weight"):
            check_fitted_value(weighted(value))


def test_other_candidates_need_no_fitted_value(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = InRepository(lambda ledger, cfg, setting: predict(ledger, cfg), {"w": 0.5}, True)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    check_fitted_value(weighted(None, "test"))
    check_fitted_value(NO_CANDIDATE)


@pytest.mark.parametrize("value", [None, 0.63])
def test_the_check_and_the_lock_refuse_a_plan_without_its_fitted_value(
    value: float | None,
    folders: tuple[Path, Path],
    place: Place,
    refused: Callable,
    canned: Callable[..., None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    canned()
    text = fit(folders).record.plan_text
    assert text is not None
    fields = plan_from(text, place)
    fitted = None if value is None else fields["fitted_value"] | {"value": value}
    merge_plan(place, **fields | {"fitted_value": fitted})
    reason = "fitted_value.*open-eval fit-team-weight"
    refused(reason)
    with pytest.raises(ScoreError, match=reason):
        read_base(place.repo, CycleNames(1), None)
    base = git(place.repo, "rev-parse", "HEAD~1").strip()
    capsys.readouterr()
    assert main(["check-cycles", "--repo", str(place.repo), "--base", base]) == 1
    assert "cycles/01/cycle.json: fitted_value" in capsys.readouterr().err
