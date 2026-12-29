# SPDX-License-Identifier: AGPL-3.0-or-later
"""open-eval check-engine-release, on a cycle whose engine candidate became evidence.

Only one engine is installed here. So most tests replace check_engine_against, which
then takes the installed engine for the new release, whose code is the same. The tests
of a release that predicts something else also replace the predictions.
"""

import json
from collections.abc import Iterable
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from open_engine import Config, Match

from conftest import git, match_id, player
from lock_repo import TERM, Place
from open_evaluation import engine_release, score_sources
from open_evaluation.candidate_sections import BUILDERS
from open_evaluation.cli import main
from open_evaluation.engine_release import (
    Comparison,
    EngineReleaseError,
    ParityError,
    check_engine_release,
    compare,
)
from open_evaluation.engine_run import Prediction, parse_predictions
from open_evaluation.paths import PrivatePathError
from open_evaluation.predict import predict
from open_evaluation.records import RecordsError
from open_evaluation.release import EngineMismatchError, EngineRecord, Release, parse_release
from open_evaluation.score_record import score_record_bytes
from open_evaluation.score_sources import ScoreError
from open_evaluation.terms import term_hash
from proposal import release_text
from score_repo import SCORE_TAG, ScorePlace, copy_scoring
from test_candidate import LATER_VERSION
from test_release import RELEASE
from test_score_candidate import engine_template, section, wheel_of
from test_score_record import SHIPPED

__all__ = ["engine_template"]  # a fixture

FILE = "cycles/01/engine-release.json"


def new_release(place: ScorePlace) -> Release:
    """The engine of the candidate, as its later release."""
    plan = json.loads(git(place.repo, "show", "cycle-01-lock:cycles/01/cycle.json"))
    fields = ("engine_version", "wheel_sha256", "parameter_set", "parameter_fingerprint")
    return Release(**{name: plan["candidate"][name] for name in fields})


def propose(place: ScorePlace, files: dict[str, str]) -> None:
    """Stand on the commit of a pull request with these files."""
    git(place.repo, "fetch", "-q", "origin", "main")
    git(place.repo, "switch", "-q", "--detach", "FETCH_HEAD")
    for name, text in files.items():
        (place.repo / name).write_text(text)
    git(place.repo, "add", "-A")
    git(place.repo, "commit", "-q", "--allow-empty", "-m", "Move to the new engine")


@pytest.fixture(scope="session")
def evidence_template(
    engine_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """Cycle 1 is scored with the outcome evidence, and the new engine's pull request is open."""
    place = copy_scoring(engine_template, tmp_path_factory.mktemp("evidence"))
    with pytest.MonkeyPatch.context() as patch:
        for part in ("rating_shifts", "segments"):
            patch.setitem(BUILDERS, part, lambda data, part=part: section(part))
        place.score(candidate_wheel=wheel_of(place), index=lambda version: None)
    assert place.public_record().outcome == "evidence"
    propose(place, {"release.json": release_text(new_release(place))})
    return place


@pytest.fixture
def evidence(evidence_template: ScorePlace, tmp_path: Path) -> ScorePlace:
    return copy_scoring(evidence_template, tmp_path)


@pytest.fixture
def installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The installed engine counts as the one that release.json names."""
    monkeypatch.setattr(
        score_sources,
        "check_engine_against",
        lambda release, uv_lock, where: EngineRecord(release, "2" * 64),
    )


def check(place: ScorePlace) -> engine_release.EngineReleaseRecord:
    place.assert_local()
    return check_engine_release(place.repo, place.records, 1)


def check_refused(place: ScorePlace, error: type[Exception], reason: str) -> None:
    before = place.state()
    with pytest.raises(error, match=reason):
        check(place)
    assert place.state() == before


def kept(place: ScorePlace) -> dict[str, Prediction]:
    return parse_predictions(place.store.run_file(1, 2, "predictions-candidate.csv"))


# The comparison.


def test_the_comparison_counts_both_numbers_and_both_sides() -> None:
    def one(name: str, expected: float, win: float) -> dict[str, Prediction]:
        return {name: Prediction(name, expected, win)}

    first = one("a", 0.0, 0.5) | one("b", 0.5, 0.0) | one("c", 0.25, 0.25)
    assert compare(first, dict(reversed(first.items()))) == Comparison(3, 0, 0, 0.0)
    # Exactly at the limit is within it.
    assert compare(first, first | one("a", 1e-12, 0.5)) == Comparison(3, 0, 0, 1e-12)
    assert compare(first, first | one("a", 1.1e-12, 0.5)) == Comparison(3, 1, 0, 1.1e-12)
    assert compare(first, first | one("b", 0.5, 0.25)) == Comparison(3, 1, 0, 0.25)
    # A match that only one side predicted differs, whichever side it is.
    fewer = {name: first[name] for name in ("a", "b")}
    assert compare(first, fewer) == compare(fewer, first) == Comparison(2, 0, 1, 0.0)


# A release that repeats the candidate.


@pytest.mark.usefixtures("installed")
def test_a_release_that_repeats_the_candidate_gets_its_record(
    evidence: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    before = evidence.state()
    command = ["check-engine-release", "--repo", evidence.repo, "--records", evidence.records]
    assert main([*map(str, command), "--cycle", "1"]) == 0
    out = capsys.readouterr().out
    after = evidence.state()
    assert after.pop("status") == f"?? {FILE}\n"
    before.pop("status")
    assert after == before
    found = json.loads((evidence.repo / FILE).read_text())
    assert found == {
        "format": 1,
        "cycle": 1,
        "release": asdict(new_release(evidence)),
        "score_commit": evidence.remote()[SCORE_TAG],
        "data_version": evidence.public_record().data_version,
        "matches": len(kept(evidence)),
        "largest_difference": 0.0,
    }
    assert FILE in out and "The report of cycle 1" in out
    # CI accepts the pull request with the file, and not without it.
    git(evidence.repo, "fetch", "-q", "--tags", "origin")
    ci = ["check-cycles", "--repo", str(evidence.repo), "--base", "origin/main"]
    git(evidence.repo, "fetch", "-q", "origin", "main:refs/remotes/origin/main")
    assert main(ci) == 1
    git(evidence.repo, "add", FILE)
    git(evidence.repo, "commit", "-qm", "Record the check")
    # The report of the cycle has to be there first, or to come with it.
    git(evidence.repo, "merge", "-q", "--no-ff", "-m", "Add the report", "score/cycle-01")
    capsys.readouterr()
    assert main(ci) == 0, capsys.readouterr().err


@pytest.mark.usefixtures("installed")
def test_the_new_engine_predicts_the_window_from_the_ledger_through_the_stop(
    evidence: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = {}

    def look(ledger: Iterable[Match], cfg: Config, score_from: object) -> list[object]:
        seen.update(ledger=list(ledger), cfg=cfg, score_from=score_from)
        return predict(seen["ledger"], cfg, score_from)

    monkeypatch.setattr(engine_release, "predict", look)
    check(evidence)
    days = [match.played_on for match in seen["ledger"]]
    assert (str(min(days)), str(max(days))) == ("2027-02-15", "2027-03-12")
    assert str(seen["score_from"]) == "2027-03-02"
    assert seen["cfg"] == Config.published(RELEASE.parameter_set)


@pytest.mark.usefixtures("installed")
def test_the_record_is_checked_for_every_code_of_the_export(
    evidence: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    given = {}
    monkeypatch.setattr(
        engine_release, "write_public_texts", lambda out, texts, **checks: given.update(checks)
    )
    check(evidence)
    # A match and a player of the window, a match after the stop, and a club.
    assert {match_id(101), player(1), match_id(301), "C-TEST-0001"} <= given["codes"]
    assert given["hashes"] == {term_hash(TERM)}


# A release that does not.


@pytest.mark.usefixtures("installed")
@pytest.mark.parametrize("change", ["share", "win", "fewer", "more"])
def test_a_release_that_predicts_something_else_gets_none(
    change: str,
    evidence: ScorePlace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def other(*args: object) -> list[Prediction]:
        first, *rest = [
            Prediction(one.match_id, one.expected, one.win_probability) for one in predict(*args)
        ]
        match change:
            case "share":
                return [replace(first, expected=first.expected + 1e-9), *rest]
            case "win":
                return [*rest, replace(first, win_probability=first.win_probability - 1e-9)]
            case "fewer":
                return rest
            case _:
                return [first, *rest, replace(first, match_id="M-TEST-9999-9999")]

    monkeypatch.setattr(engine_release, "predict", other)
    check_refused(evidence, ParityError, "1 of the .* matches")
    command = ["check-engine-release", "--repo", evidence.repo, "--records", evidence.records]
    before = evidence.state()
    assert main([*map(str, command), "--cycle", "1"]) == 1
    assert evidence.state() == before
    found = capsys.readouterr()
    assert "M-TEST" not in found.out + found.err
    assert ("The largest difference is 0.0," in found.err) == (change in ("fewer", "more"))
    assert "later cycle" in found.err


# What is refused before anything is predicted.


@pytest.fixture
def no_prediction(installed: None, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object) -> None:
        raise AssertionError("a match was predicted")

    monkeypatch.setattr(engine_release, "predict", fail)


def test_the_installed_engine_must_be_the_new_release(evidence: ScorePlace) -> None:
    check_refused(
        evidence, EngineMismatchError, f"version {RELEASE.engine_version}, not {LATER_VERSION}"
    )


@pytest.mark.usefixtures("no_prediction")
def test_an_unclean_checkout_is_refused(evidence: ScorePlace) -> None:
    (evidence.repo / "notes.txt").write_text("x")
    check_refused(evidence, EngineReleaseError, "uncommitted changes")


@pytest.mark.usefixtures("no_prediction")
def test_records_in_a_checkout_are_refused(evidence: ScorePlace) -> None:
    with pytest.raises(PrivatePathError):
        check_engine_release(evidence.repo, evidence.repo / "records", 1)


@pytest.mark.usefixtures("no_prediction")
def test_another_running_package_is_refused(evidence: ScorePlace) -> None:
    release = (evidence.repo / "release.json").read_text()
    propose(evidence, {"release.json": release, "src/open_evaluation/extra.py": "# more\n"})
    check_refused(evidence, ScoreError, "running package")


@pytest.mark.usefixtures("no_prediction")
def test_a_cycle_without_a_result_is_refused(evidence: ScorePlace) -> None:
    git(evidence.origin, "tag", "-d", "cycle-01-score")
    check_refused(evidence, EngineReleaseError, "cycle 1 has no result on origin")


@pytest.mark.usefixtures("no_prediction")
def test_a_release_of_no_change_is_refused(evidence: ScorePlace) -> None:
    propose(evidence, {})
    check_refused(evidence, EngineReleaseError, "tested against")


@pytest.mark.usefixtures("no_prediction")
def test_an_early_version_is_refused(evidence: ScorePlace) -> None:
    early = replace(new_release(evidence), engine_version="1.1.0rc1")
    propose(evidence, {"release.json": release_text(early)})
    check_refused(evidence, EngineReleaseError, "final version")


@pytest.mark.usefixtures("no_prediction")
def test_evidence_against_a_replaced_release_is_refused(evidence: ScorePlace) -> None:
    newer = replace(new_release(evidence), engine_version="1.2.0", wheel_sha256="9" * 64)
    evidence.merge({"release.json": release_text(newer)}, pull=False)
    check_refused(evidence, EngineReleaseError, "no longer the current release")


def publish(place: Place, cycle: int, data: bytes) -> None:
    """Put a score tag on origin whose commit has this record, on main."""
    git(place.folder, "clone", "-q", str(place.origin), "third")
    clone = place.folder / "third"
    path = clone / f"cycles/{cycle:02d}/score.json"
    path.write_bytes(data)
    git(clone, "add", ".")
    git(clone, "commit", "-qm", "Score")
    git(clone, "push", "-q", "-f", "origin", f"HEAD:refs/tags/cycle-{cycle:02d}-score")


@pytest.mark.usefixtures("no_prediction")
def test_an_unmerged_ship_is_refused(evidence: ScorePlace) -> None:
    publish(evidence, 2, score_record_bytes(SHIPPED))
    check_refused(evidence, EngineReleaseError, "the ship that cycle 2 decided is not merged")


@pytest.mark.usefixtures("no_prediction")
def test_a_cycle_whose_candidate_is_no_evidence_is_refused(evidence: ScorePlace) -> None:
    record = replace(evidence.public_record(), outcome="superseded")
    publish(evidence, 1, score_record_bytes(record))
    check_refused(evidence, EngineReleaseError, "outcome of cycle 1 is superseded")


@pytest.mark.usefixtures("no_prediction")
def test_only_the_run_of_the_public_result_counts(evidence: ScorePlace) -> None:
    record = replace(evidence.public_record(), scored_matches=22)
    publish(evidence, 1, score_record_bytes(record))
    check_refused(evidence, EngineReleaseError, "does not have the run")


@pytest.mark.usefixtures("no_prediction")
def test_another_export_than_the_public_one_is_refused(evidence: ScorePlace) -> None:
    """The log and the public file disagree on the export of the run."""
    path = evidence.records / "scores/cycle-01/run-2/run.json"
    run = json.loads(path.read_text())
    path.write_text(json.dumps(run | {"matches_sha256": run["matches_sha256"][:12] + "0" * 52}))
    check_refused(evidence, EngineReleaseError, "another export")


@pytest.mark.usefixtures("no_prediction")
@pytest.mark.parametrize("name", ["matches.csv", "window_counts-*.json"])
def test_a_kept_export_that_changed_or_is_gone_is_refused(name: str, evidence: ScorePlace) -> None:
    version = evidence.public_record().data_version
    [path] = (evidence.records / "exports" / version).glob(name)
    data = path.read_bytes()
    path.write_bytes(data + b"\n")
    check_refused(evidence, RecordsError, "not the file that the record names")
    path.unlink()
    check_refused(evidence, RecordsError, "a record needs it")


@pytest.mark.usefixtures("no_prediction")
def test_missing_predictions_are_refused(evidence: ScorePlace) -> None:
    (evidence.records / "scores/cycle-01/run-2/predictions-candidate.csv").unlink()
    check_refused(evidence, RecordsError, "has no predictions-candidate.csv")


@pytest.mark.usefixtures("no_prediction")
def test_a_record_that_is_there_already_is_not_replaced(evidence: ScorePlace) -> None:
    release = (evidence.repo / "release.json").read_text()
    propose(evidence, {"release.json": release, FILE: "x\n"})
    check_refused(evidence, EngineReleaseError, "is there already")


def test_the_release_is_read_from_the_commit(evidence: ScorePlace, installed: None) -> None:
    """Git can be told to ignore a change in the checkout, and then calls it clean."""
    git(evidence.repo, "update-index", "--assume-unchanged", "release.json")
    (evidence.repo / "release.json").write_text("{}")
    committed = git(evidence.repo, "show", "HEAD:release.json").encode()
    assert check(evidence).release == parse_release(committed, "release.json")
