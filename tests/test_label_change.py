# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval check-label-change, with a repacked wheel as the current engine.

The installed engine is the new release, and the invented one on main has its code under
another version. So the two are the same, unless a test edits the wheel.
"""

import hashlib
import json
from dataclasses import asdict, replace
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import csv_bytes, git, match_row
from lock_repo import TERM, FakeClock, Place
from open_evaluation import OpenEvalError, label_change
from open_evaluation.cli import main
from open_evaluation.dataset import data_version, matches_csv
from open_evaluation.ended import ENDED_FILE
from open_evaluation.label_change import (
    LabelChangeError,
    MadeUp,
    check_label_change,
    newest_export,
    parse_label_change,
)
from open_evaluation.label_matches import made_up_matches
from open_evaluation.paths import PrivatePathError
from open_evaluation.publish import IdentifierError
from open_evaluation.records import RecordsError, read_export
from open_evaluation.release import EngineMismatchError, Release, read_release
from open_evaluation.score_record import score_record_bytes
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import ForbiddenTermError
from open_evaluation.typed_json import encode
from proposal import release_text
from score_repo import NOW, SECOND_LOCK, ScorePlace, copy_scoring
from test_candidate import make_wheel
from test_engine_release import propose, publish
from test_label_comparison import AFTER_RECORD
from test_score_candidate import engine_template
from test_score_record import SHIPPED, SUPERSEDED

__all__ = ["engine_template"]  # a fixture

FILE = "label-changes/01.json"
REASON = "The threshold of established moves to the value of issue 28."
OLD_VERSION = "0.9.0"
MATCHES, PLAYERS = 6996, 208


def old_release(place: Place, wheel: Path) -> Release:
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    new = read_release(place.repo / "release.json")
    return replace(new, engine_version=OLD_VERSION, wheel_sha256=digest)


def old_wheel(place: Place) -> Path:
    return place.folder / "old.whl"


def on_the_old_engine(place: ScorePlace, edit: str = "") -> ScorePlace:
    """Put an older engine on main, and stand on the pull request that moves to the new one."""
    place.to_main()
    new = (place.repo / "release.json").read_text()
    wheel = make_wheel(old_wheel(place), OLD_VERSION, init=edit)
    place.merge({"release.json": release_text(old_release(place, wheel))})
    propose(place, {"release.json": new})
    return place


@pytest.fixture(scope="session")
def label_template(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """Two cycles without a candidate have locked, and the pull request is open."""
    place = copy_scoring(scoring_template, tmp_path_factory.mktemp("label"))
    return on_the_old_engine(place)


@pytest.fixture(scope="session")
def waiting_template(
    engine_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """The first cycle has a candidate and no result."""
    place = copy_scoring(engine_template, tmp_path_factory.mktemp("waiting"))
    return on_the_old_engine(place)


@pytest.fixture
def label(label_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(label_template, tmp_path)


@pytest.fixture
def waiting(waiting_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(waiting_template, tmp_path)


def command(place: Place) -> list[str]:
    options = {
        "--repo": place.repo,
        "--records": place.records,
        "--current-wheel": old_wheel(place),
        "--reason": REASON,
    }
    return ["check-label-change", *(str(part) for pair in options.items() for part in pair)]


def check(place: Place, **changes: object) -> label_change.LabelChangeRecord:
    place.assert_local()
    given = {"wheel": old_wheel(place), "reason": REASON} | changes
    return check_label_change(place.repo, place.records, **given)


def check_refused(
    place: ScorePlace, error: type[OpenEvalError], says: str, **changes: object
) -> None:
    before = place.state()
    with pytest.raises(error, match=says) as found:
        check(place, **changes)
    assert found.value.exit_code == (1 if error in (IdentifierError, ForbiddenTermError) else 2)
    assert place.state() == before


# A release that changes only a label.


def test_an_equal_engine_gets_its_record(
    label: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    before = label.state()
    assert main(command(label)) == 0
    out = capsys.readouterr().out
    after = label.state()
    assert after.pop("status") == f"?? {FILE}\n"
    before.pop("status")
    assert after == before
    data = (label.repo / FILE).read_bytes()
    export = read_export(newest_folder(label))
    found = json.loads(data)
    assert found == {
        "format": 1,
        "number": 1,
        "release": asdict(read_release(label.repo / "release.json")),
        "replaces": asdict(old_release(label, old_wheel(label))),
        "reason": REASON,
        "made_up": {
            "sha256": hashlib.sha256(made_up_matches()).hexdigest(),
            "matches": MATCHES,
            "players": PLAYERS,
            "predicted": MATCHES - 6,
        },
        "export": {
            "data_version": export.data_version,
            "matches": found["export"]["matches"],
            "players": 8,
            "predicted": found["export"]["predicted"],
        },
    }
    # The history of ten days with two matches each, a match that was cancelled, and the window.
    assert found["export"]["matches"] == export.matches.count(b"\n") - 1 == 20 + 1 + 22 + 5
    assert 0 < found["export"]["predicted"] <= found["export"]["matches"]
    assert asdict(parse_label_change(data, 1)) == found
    assert FILE in out and export.data_version in out and "just before the merge" in out
    assert "Engine 1.2.0 with v2 gives exactly" in out and "of engine 0.9.0 with v2." in out
    # CI accepts the pull request with the file, and not without it.
    git(label.repo, "fetch", "-q", "--tags", "origin", "main:refs/remotes/origin/main")
    ci = ["check-cycles", "--repo", str(label.repo), "--base", "origin/main"]
    assert main(ci) == 1
    git(label.repo, "add", FILE)
    git(label.repo, "commit", "-qm", "Record the check")
    capsys.readouterr()
    assert main(ci) == 0, capsys.readouterr().err


def newest_folder(place: Place) -> Path:
    """The folder of the export that the second lock read."""
    lock = json.loads(place.store.lock(2))
    return place.records / "exports" / lock["data_version"]


def test_the_next_free_number_is_that_of_main(label: ScorePlace, no_engine: None) -> None:
    release = (label.repo / "release.json").read_text()
    names = [f"label-changes/{number:02d}.json" for number in range(1, 10)]
    label.merge(dict.fromkeys(names, "{}\n"), pull=False)
    propose(label, {"release.json": release})
    assert check(label).number == 10
    assert (label.repo / "label-changes/10.json").exists()


def test_without_a_held_export_the_record_says_so(
    label: ScorePlace, no_engine: None, capsys: pytest.CaptureFixture[str]
) -> None:
    label.delete_exports()
    assert main(command(label)) == 0
    assert json.loads((label.repo / FILE).read_text())["export"] is None
    assert "No export with matches is held" in capsys.readouterr().out


def test_the_public_record_is_checked_for_every_code_of_the_export(
    label: ScorePlace, no_engine: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = {}
    monkeypatch.setattr(
        label_change, "write_public_texts", lambda out, texts, **checks: given.update(checks)
    )
    check(label)
    assert {"M-TEST-0000-0101", "P-TEST-0001", "C-TEST-0009"} <= given["codes"]


# A release that changes more.


@pytest.mark.parametrize(
    ("where", "says"),
    [
        ("match.match_id == 'M-TEST-0000-6400'", "6996 made-up matches"),
        (
            "match.match_id == 'M-TEST-0000-0122' and match.played_on.year == 2027",
            "48 matches of the export",
        ),
    ],
)
def test_a_difference_in_either_set_writes_nothing(
    where: str,
    says: str,
    scoring_template: ScorePlace,
    tmp_path: Path,
    no_flush: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The last bit of one rating, after the last match of one set."""
    change = f"if {where}: state.rating = math.nextafter(state.rating, 9)"
    edit = AFTER_RECORD.replace("CHANGE", change)
    place = on_the_old_engine(copy_scoring(scoring_template, tmp_path), edit)
    before = place.state()
    assert main(command(place)) == 1
    assert place.state() == before
    found = capsys.readouterr()
    assert "TEST" not in found.out + found.err
    assert f"Of the {says}: 1 with another rating or RD after it. Nothing" in found.err
    assert "candidate of a cycle" in found.err


def test_the_message_has_every_kind_of_difference() -> None:
    found = label_change.Differences(9, 1, 2, 3, 4, 5, (0, 400))
    assert found.in_words == (
        "2 with another rating or RD after it, 1 that only one engine counts, 3 that only one "
        "predicts, 4 with another expected share, 5 with another win probability, and another "
        "shown RD 0 and 400 days after the last match"
    )
    assert replace(found, counted=0, predicted=0, shares=0, win_probabilities=0).in_words == (
        "2 with another rating or RD after it, and another shown RD 0 and 400 days after the "
        "last match"
    )


# What is refused before any engine runs.


@pytest.fixture
def no_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every engine gives the same, and none is asked."""
    trace = label_change.Trace({"one": (True, "a")}, {"one": ("0x1p-1", "0x1p-1")}, ("a",) * 3)
    monkeypatch.setattr(label_change, "run_engine", lambda *args: trace)


@pytest.fixture
def none_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise AssertionError("an engine was run")

    monkeypatch.setattr(label_change, "run_engine", fail)


@pytest.mark.usefixtures("none_asked")
@pytest.mark.parametrize(
    ("reason", "error", "says"),
    [
        ("", LabelChangeError, "one line of printable ASCII"),
        ("  ", LabelChangeError, "one line of printable ASCII"),
        ("Two\nlines", LabelChangeError, "one line of printable ASCII"),
        ("A na\u00efve label", LabelChangeError, "one line of printable ASCII"),
        ("After M-TEST-9999-0001", IdentifierError, "form of a code"),
        (f"A {TERM} label", ForbiddenTermError, "--reason"),
    ],
)
def test_a_reason_that_no_report_could_show_is_refused(
    reason: str, error: type[OpenEvalError], says: str, label: ScorePlace
) -> None:
    check_refused(label, error, says, reason=reason)


@pytest.mark.usefixtures("none_asked")
def test_an_unclean_checkout_is_refused(label: ScorePlace) -> None:
    (label.repo / "notes.txt").write_text("x")
    check_refused(label, LabelChangeError, "uncommitted changes")


@pytest.mark.usefixtures("none_asked")
def test_records_in_a_checkout_are_refused(label: ScorePlace) -> None:
    with pytest.raises(PrivatePathError):
        check_label_change(
            label.repo, label.repo / "records", wheel=old_wheel(label), reason=REASON
        )


@pytest.mark.usefixtures("none_asked")
def test_a_temporary_folder_in_a_checkout_is_refused(
    label: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(label.repo))
    check_refused(label, LabelChangeError, "TMPDIR")


@pytest.mark.usefixtures("none_asked")
def test_records_without_a_lock_of_origin_are_refused(label: ScorePlace, tmp_path: Path) -> None:
    """Else a wrong folder would look like one whose exports were all deleted."""
    before = label.state()
    (tmp_path / "empty").mkdir()
    for name, says in (("empty", "has no lock of cycle 1"), ("typo", "is not a folder")):
        with pytest.raises(LabelChangeError, match=says):
            check_label_change(label.repo, tmp_path / name, wheel=old_wheel(label), reason=REASON)
    assert label.state() == before


@pytest.mark.usefixtures("none_asked")
def test_another_running_package_is_refused(label: ScorePlace) -> None:
    release = (label.repo / "release.json").read_text()
    propose(label, {"release.json": release, "src/open_evaluation/extra.py": "# more\n"})
    check_refused(label, ScoreError, "running package")


@pytest.mark.usefixtures("none_asked")
def test_the_installed_engine_must_be_the_new_release(label: ScorePlace) -> None:
    release = read_release(label.repo / "release.json")
    propose(label, {"release.json": release_text(replace(release, engine_version="9.0.0"))})
    check_refused(label, EngineMismatchError, "not 9.0.0")


@pytest.mark.usefixtures("none_asked")
def test_the_current_release_is_refused(label: ScorePlace) -> None:
    label.merge({"release.json": (label.repo / "release.json").read_text()}, pull=False)
    check_refused(label, LabelChangeError, "is the current one")


@pytest.mark.usefixtures("none_asked")
def test_an_early_version_is_refused(label: ScorePlace, monkeypatch: pytest.MonkeyPatch) -> None:
    release = read_release(label.repo / "release.json")
    early = replace(release, engine_version="1.2.0rc1")
    real = label_change.read_running
    monkeypatch.setattr(
        label_change,
        "read_running",
        lambda *args: replace(real(*args), engine=replace(real(*args).engine, release=early)),
    )
    check_refused(label, LabelChangeError, "final version")


@pytest.mark.usefixtures("none_asked")
def test_only_the_wheel_of_the_current_release_is_taken(label: ScorePlace, tmp_path: Path) -> None:
    other = make_wheel(tmp_path / "other.whl", OLD_VERSION, "# another\n")
    check_refused(label, OpenEvalError, "wheel sha256", wheel=other)
    # Main can also name a wheel of another version than it says.
    release = old_release(label, old_wheel(label))
    label.merge(
        {"release.json": release_text(replace(release, engine_version="0.8.0"))}, pull=False
    )
    check_refused(label, OpenEvalError, "version 0.9.0, not 0.8.0")


@pytest.mark.usefixtures("none_asked")
def test_an_unmerged_ship_is_refused(label: ScorePlace) -> None:
    publish(label, 2, score_record_bytes(SHIPPED))
    check_refused(label, LabelChangeError, "the ship that cycle 2 decided is not merged")


@pytest.mark.usefixtures("none_asked")
def test_a_record_that_is_there_already_is_refused(label: ScorePlace) -> None:
    release = (label.repo / "release.json").read_text()
    propose(label, {"release.json": release})
    (label.repo / "label-changes").mkdir()
    (label.repo / FILE).write_text("{}\n")
    git(label.repo, "add", "-A")
    git(label.repo, "commit", "-qm", "Record a check")
    check_refused(label, LabelChangeError, "has label-changes/01.json already")


# A locked cycle with a candidate.


@pytest.mark.usefixtures("none_asked")
def test_a_candidate_without_a_result_is_refused(waiting: ScorePlace) -> None:
    check_refused(waiting, LabelChangeError, "cycle 1 has a candidate")
    # A declaration counts once it is on main.
    release = (waiting.repo / "release.json").read_text()
    ended = json.dumps({"cycle": 1, "reason": "The run could not finish."})
    propose(waiting, {"release.json": release, f"cycles/01/{ENDED_FILE}": ended})
    check_refused(waiting, LabelChangeError, "cycle 1 has a candidate")


@pytest.mark.parametrize("over", ["ended", "locked late", "scored"])
def test_a_candidate_whose_cycle_is_over_holds_nothing_up(
    over: str, waiting: ScorePlace, no_engine: None
) -> None:
    if over == "scored":
        publish(waiting, 1, score_record_bytes(replace(SUPERSEDED, cycle=1)))
    else:
        ended = json.dumps({"cycle": 1, "reason": over})
        waiting.merge({f"cycles/01/{ENDED_FILE}": ended}, pull=False)
    assert check(waiting).number == 1


# The newest export.


def test_the_newest_export_is_the_one_that_was_read_last(label: ScorePlace) -> None:
    store = label.store
    locked = newest_export(store)
    assert locked == (newest_folder(label) / "matches.csv").read_bytes()
    # Counted after the lock.
    label.write_data(match_row(1))
    store.keep_export(read_export(label.data))
    label.write_run(SECOND_LOCK + timedelta(days=7), None, cycle=2)
    assert newest_export(store) == csv_bytes(match_row(1))
    # Kept later, and read by nothing that is recorded.
    label.write_data(match_row(2))
    store.keep_export(read_export(label.data))
    assert newest_export(store) == csv_bytes(match_row(1))
    # Once it is deleted, the one before it is the newest.
    folder = label.records / "exports" / data_version(csv_bytes(match_row(1)))
    (folder / "matches.csv").unlink()
    folder.rmdir()
    assert newest_export(store) == locked


def test_the_export_of_a_score_run_counts(label: ScorePlace) -> None:
    label.to_tag()
    label.look()
    [run] = label.runs().values()
    assert newest_export(label.store) == (label.data / "matches.csv").read_bytes()
    assert run.started_at.date() > SECOND_LOCK


def test_a_later_run_on_an_old_export_does_not_make_it_the_newest(label: ScorePlace) -> None:
    label.to_tag()
    label.look()
    scored = newest_export(label.store)
    label.write_data(match_row(1))
    label.store.keep_export(read_export(label.data))
    label.write_run(NOW.date() + timedelta(days=7), None, cycle=2)
    counted = newest_export(label.store)
    assert counted == csv_bytes(match_row(1)) != scored
    label.write_export()
    label.look(clock=FakeClock(NOW + timedelta(days=30)))
    [first, again] = label.runs().values()
    assert first.matches_sha256 == again.matches_sha256
    assert newest_export(label.store) == counted


def count_after_the_export(place: ScorePlace) -> bytes:
    """Count another export on the day after the scoring export was made."""
    data = csv_bytes(match_row(1))
    kept = {path: path.read_bytes() for path in place.data.iterdir()}
    place.write_data(match_row(1))
    place.store.keep_export(read_export(place.data))
    place.write_run(NOW.date() + timedelta(days=1), None, cycle=2)
    for path, content in kept.items():
        path.write_bytes(content)
    return data


def test_a_late_first_run_does_not_make_an_export_newer_than_it_is(label: ScorePlace) -> None:
    label.to_tag()
    counted = count_after_the_export(label)
    label.look(clock=FakeClock(NOW + timedelta(days=2)))
    assert newest_export(label.store) == counted


def test_without_the_time_of_an_export_its_first_run_gives_it(label: ScorePlace) -> None:
    label.to_tag()
    label.look()
    [run] = label.runs().values()
    folder = label.store.export_folder(run.data_version)
    [counts] = folder.glob("window_counts*")
    counts.write_text("{}")
    assert newest_export(label.store) == (folder / "matches.csv").read_bytes()
    assert newest_export(label.store) != count_after_the_export(label)
    assert newest_export(label.store) == csv_bytes(match_row(1))


def test_an_export_that_is_counted_again_is_the_newest_again(label: ScorePlace) -> None:
    for week, number in enumerate((1, 2, 1), start=1):
        label.write_data(match_row(number))
        label.store.keep_export(read_export(label.data))
        label.write_run(SECOND_LOCK + timedelta(weeks=week), None, cycle=2)
        assert newest_export(label.store) == csv_bytes(match_row(number))


def count_without_matches(place: ScorePlace) -> None:
    """Count an export with only a header, a week after the last lock."""
    (place.data / "matches.csv").write_bytes(matches_csv([]))
    place.store.keep_export(read_export(place.data))
    place.write_run(SECOND_LOCK + timedelta(days=7), None, cycle=2)


def test_an_export_without_matches_is_not_the_newest(label: ScorePlace) -> None:
    locked = newest_export(label.store)
    count_without_matches(label)
    assert newest_export(label.store) == locked


def test_the_record_says_so_when_no_held_export_has_matches(
    label: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    label.delete_exports()
    count_without_matches(label)
    assert main(command(label)) == 0, capsys.readouterr().err
    assert json.loads((label.repo / FILE).read_bytes())["export"] is None
    assert "No export with matches is held" in capsys.readouterr().out


@pytest.mark.usefixtures("none_asked")
def test_an_export_that_changed_is_refused(label: ScorePlace) -> None:
    path = newest_folder(label) / "matches.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    check_refused(label, RecordsError, "not the file that the record names")


@pytest.mark.usefixtures("none_asked")
def test_an_export_that_cannot_be_read_is_refused_without_a_code(label: ScorePlace) -> None:
    label.write_data(match_row(1, games="x"))
    label.store.keep_export(read_export(label.data))
    label.write_run(SECOND_LOCK + timedelta(days=7), None, cycle=2)
    before = label.state()
    with pytest.raises(LabelChangeError, match="cannot be read") as found:
        check(label)
    assert "TEST" not in str(found.value)
    assert label.state() == before


# The record.


def record() -> dict[str, object]:
    release = Release("1.2.0", "9" * 64, "v2", "8" * 16)
    return {
        "format": 1,
        "number": 3,
        "release": asdict(release),
        "replaces": asdict(replace(release, engine_version="1.1.0", wheel_sha256="7" * 64)),
        "reason": REASON,
        "made_up": asdict(MadeUp("6" * 64, 10, 5, 9)),
        "export": {"data_version": "a" * 12, "matches": 4, "players": 4, "predicted": 0},
    }


def test_a_record_is_read_as_it_was_written() -> None:
    for fields in (record(), record() | {"export": None}):
        found = parse_label_change(json.dumps(fields).encode(), 3)
        assert json.loads(encode(found)) == fields


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"format": 2, "more": 1}, "format must be 1"),
        ({"number": 2}, "number must be 3"),
        ({"note": "more"}, "exactly these fields"),
        ({"reason": ""}, "one line of printable ASCII"),
        ({"reason": "After M-TEST-9999-0001"}, "form of a code"),
        ({"replaces": record()["release"]}, "is the current one"),
        ({"release": record()["release"] | {"engine_version": "1.2.0rc1"}}, "final version"),
        ({"made_up": record()["made_up"] | {"matches": 0}}, "made_up.matches"),
        ({"made_up": record()["made_up"] | {"players": 0}}, "made_up.players"),
        ({"made_up": record()["made_up"] | {"predicted": 0}}, "made_up.predicted"),
        ({"made_up": record()["made_up"] | {"predicted": 11}}, "made_up.predicted"),
        ({"export": record()["export"] | {"matches": 0}}, "export.matches"),
        ({"export": record()["export"] | {"predicted": 5}}, "export.predicted"),
        ({"export": record()["export"] | {"data_version": "P-TEST-0001"}}, "export.data_version"),
    ],
)
def test_a_record_that_shows_no_check_is_refused(changes: dict[str, object], says: str) -> None:
    with pytest.raises(LabelChangeError, match=says) as found:
        parse_label_change(json.dumps(record() | changes).encode(), 3)
    assert "TEST" not in str(found.value)
