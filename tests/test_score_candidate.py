# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cycles with a candidate: what ships, what is evidence, and what is refused.

This package cannot make the parts of a report that a candidate needs, so the tests
register invented builders for them.
"""

from dataclasses import asdict, replace
from pathlib import Path

import pytest

from conftest import git
from lock_repo import Place, at
from no_parts import without_parts
from open_evaluation import intervals, score
from open_evaluation.candidate import IN_REPOSITORY, CandidateError, InRepository
from open_evaluation.candidate_sections import BUILDERS, Section
from open_evaluation.criteria import (
    BROKE_CAPS,
    EVIDENCE,
    NO_GAIN,
    NOT_WORSE,
    SHIPS,
    SUPERSEDED,
    WITHIN_CAPS,
)
from open_evaluation.cycle_plan import ParametersCandidate
from open_evaluation.engine_run import parse_predictions
from open_evaluation.package_index import PackageIndexError
from open_evaluation.predict import predict
from open_evaluation.release import Release, read_release
from open_evaluation.score_record import ScoreRecordError
from open_evaluation.score_sources import ScoreError
from open_evaluation.source import Package, package_at, running_package
from open_evaluation.standin import generate
from score_repo import SECOND_LOCK, ScorePlace, build_scoring, copy_scoring, published
from test_candidate import LATER_VERSION, changed_fingerprint, engine_candidate, make_wheel
from test_releases import release_text

CHANGE = {"default_rating": 3.1}


def plan(rule: str, candidate: object, reason: str | None = None) -> dict[str, object]:
    return {
        "cycle": 1,
        "rule": rule,
        "candidate": candidate,
        "fitted_value": None,
        "standard_plan": False,
        "standard_plan_reason": None,
        "reason": reason,
    }


@pytest.fixture(scope="session")
def engine_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    """Cycle 1 tests an engine with another version and the locked release's numbers."""
    wheel = make_wheel(tmp_path_factory.mktemp("wheel") / "engine.whl")
    release = read_release(lock_template.repo / "release.json")
    candidate = asdict(engine_candidate(wheel, built_on=release))
    folder = tmp_path_factory.mktemp("engine")
    place = build_scoring(
        lock_template, folder, plan("feature", candidate, "It is | faster."), wheel
    )
    (folder / "engine.whl").write_bytes(wheel.read_bytes())
    return place


def candidate_with(release: Release, change: dict[str, float]) -> dict[str, object]:
    return asdict(
        ParametersCandidate(
            "parameters", release.parameter_set, change, changed_fingerprint(change), release
        )
    )


@pytest.fixture(scope="session")
def parameters_template(
    lock_template: Place, tmp_path_factory: pytest.TempPathFactory
) -> ScorePlace:
    """Cycle 1 tests another start rating, which changes no prediction."""
    release = read_release(lock_template.repo / "release.json")
    folder = tmp_path_factory.mktemp("parameters")
    fields = plan("parameter-set", candidate_with(release, CHANGE))
    return build_scoring(lock_template, folder, fields)


@pytest.fixture
def engine(engine_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(engine_template, tmp_path)


@pytest.fixture
def parameters(parameters_template: ScorePlace, tmp_path: Path, no_flush: None) -> ScorePlace:
    return copy_scoring(parameters_template, tmp_path)


def section(name: str, private: str | None = None, caps: str | None = None) -> Section:
    return Section(
        title=f"Invented {name}",
        body="A line.",
        files={f"{name}.csv": "a,b\n1,2\n"},
        private={private or f"{name}-private.csv": b"private"},
        caps=caps,
    )


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every part of a report can be made, and the change caps hold."""
    monkeypatch.setitem(BUILDERS, "rating_shifts", lambda data: section("shifts"))
    monkeypatch.setitem(BUILDERS, "segments", lambda data: section("segments"))
    monkeypatch.setitem(BUILDERS, "change_caps", lambda data: section("caps", caps="within"))


def wheel_of(place: ScorePlace) -> Path:
    return place.folder / "engine.whl"


def check_refused(
    place: ScorePlace, error: type[Exception], reason: str, **options: object
) -> None:
    before = place.state()
    with pytest.raises(error, match=reason):
        place.score(**options)
    assert place.state() == before


# What a pass is.


@pytest.mark.usefixtures("built")
def test_a_published_candidate_that_passes_ships(engine: ScorePlace) -> None:
    wheel = wheel_of(engine)
    scored = engine.score(candidate_wheel=wheel, index=published(wheel))
    record = engine.public_record()
    release = read_release(engine.repo / "release.json")
    assert record.outcome == "ships"
    assert record.ship == replace(
        release, engine_version=LATER_VERSION, wheel_sha256=record.ship.wheel_sha256
    )
    assert [(one.name, one.passed) for one in record.criteria] == [
        ("non_inferiority", True),
        ("stated_reason", True),
    ]
    # The matches are on too few dates to show the interval that decided.
    assert record.numbers_withheld and record.criteria[0].brier is None
    text = engine.report(scored.commit)
    # The engines predict alike, so every difference is exactly 0.
    assert "| Not worse, in Brier score | 0.0000 | no interval | -0.005 |" in text
    assert SHIPS.format(rule="feature") in text
    assert NOT_WORSE in text
    assert "It is \\| faster." in text
    assert "## Invented shifts" in text
    folder = engine.store.run_folder(1, scored.run)
    assert (folder / "shifts-private.csv").read_bytes() == b"private"
    [locked, candidate] = (
        parse_predictions((folder / f"predictions-{side}.csv").read_bytes())
        for side in ("locked", "candidate")
    )
    assert locked == candidate
    # Until the pin is merged, no run of any kind happens.
    check_refused(engine, ScoreError, "not merged", deviation="Why.", candidate_wheel=wheel)
    engine.merge({"release.json": release_text(record.ship)}, pull=False)
    engine.score(deviation="Why.", candidate_wheel=wheel)


@pytest.mark.usefixtures("built")
def test_an_unpublished_candidate_that_passes_is_evidence(engine: ScorePlace) -> None:
    scored = engine.score(candidate_wheel=wheel_of(engine), index=lambda version: None)
    record = engine.public_record()
    assert (record.outcome, record.ship) == ("evidence", None)
    assert EVIDENCE.format(rule="feature") in engine.report(scored.commit)


@pytest.mark.usefixtures("built")
def test_a_wheel_that_was_published_after_the_lock_is_evidence(engine: ScorePlace) -> None:
    wheel = wheel_of(engine)
    engine.score(candidate_wheel=wheel, index=published(wheel, at(SECOND_LOCK)))
    assert engine.public_record().outcome == "evidence"


@pytest.mark.usefixtures("built")
def test_a_candidate_whose_locked_release_was_replaced_is_superseded(engine: ScorePlace) -> None:
    release = read_release(engine.repo / "release.json")
    newer = replace(release, engine_version="1.2.0", wheel_sha256="9" * 64)
    engine.merge({"release.json": release_text(newer)}, pull=False)
    wheel = wheel_of(engine)
    scored = engine.score(candidate_wheel=wheel, index=published(wheel))
    assert engine.public_record().outcome == "superseded"
    assert engine.public_record().ship is None
    assert SUPERSEDED in engine.report(scored.commit)


@pytest.mark.usefixtures("built")
def test_a_candidate_that_shows_no_gain_does_not_ship(parameters: ScorePlace) -> None:
    scored = parameters.score()
    record = parameters.public_record()
    assert (record.outcome, record.ship) == ("does_not_ship", None)
    assert [(one.name, one.passed) for one in record.criteria] == [
        ("gain", False),
        ("non_inferiority", True),
        ("change_caps", True),
    ]
    text = parameters.report(scored.commit)
    for sentence in (NO_GAIN, NOT_WORSE, WITHIN_CAPS):
        assert sentence in text


@pytest.mark.usefixtures("built")
def test_the_result_of_the_change_caps_comes_from_their_section(
    parameters: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(BUILDERS, "change_caps", lambda data: section("caps", caps="broken"))
    scored = parameters.score()
    assert parameters.public_record().criteria[2].passed is False
    assert BROKE_CAPS in parameters.report(scored.commit)


@pytest.mark.usefixtures("built", "no_flush")
def test_the_decision_reads_the_two_way_interval(
    lock_template: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Another start alone changes no prediction, and then the two intervals would be the same.
    release = read_release(lock_template.repo / "release.json")
    candidate = candidate_with(release, CHANGE | {"rd_shrink_per_match": 0.0801})
    place = build_scoring(lock_template, tmp_path, plan("parameter-set", candidate))
    seen = {}
    real = score.decide

    def decide(**options: object) -> object:
        seen.update(options)
        return real(**options)

    found, shown = [], []
    real_compare = score.compare_candidate

    def compare(*args: object) -> object:
        with pytest.MonkeyPatch.context() as patch:
            # Here a report would show the intervals also on these few dates.
            patch.setattr(intervals, "LEAST_SHOWN_DATES", 4)
            shown.append(real_compare(*args))
        found.append(real_compare(*args))
        return found[0]

    monkeypatch.setattr(score, "decide", decide)
    monkeypatch.setattr(score, "compare_candidate", compare)
    place.score()
    [comparison] = found
    for metric in ("brier", "log_loss"):
        assert seen[metric] is comparison.deciding[metric]
        assert seen[metric] is not None
        assert comparison.differences[metric].two_way is None
        assert seen[metric] == shown[0].differences[metric].two_way
        assert seen[metric] != shown[0].differences[metric].by_date


# What is refused before any score.


@pytest.mark.parametrize("options", [{}, {"submitter_check": None}])
@without_parts
def test_a_locked_run_waits_for_the_parts_of_its_report(
    options: dict[str, object], parameters: ScorePlace
) -> None:
    before = parameters.state()
    with pytest.raises(ScoreError, match="rating-shift summary.*change caps"):
        parameters.score(**options)
    state = parameters.state()
    # Only the refusal is logged, because it lets newer code report on the cycle.
    assert [run.kind for run in parameters.runs().values()] == ["refused"]
    assert {k: state[k] for k in state if k != "records"} == {
        k: before[k] for k in before if k != "records"
    }


@without_parts
def test_a_deviation_says_that_its_report_is_not_complete(parameters: ScorePlace) -> None:
    with pytest.raises(ScoreError, match="cannot make these parts"):
        parameters.score()
    (parameters.repo / "METHOD.md").write_text("Another method.\n")
    git(parameters.repo, "commit", "-qam", "Change the method")
    scored = parameters.score(deviation="Why.")
    text = parameters.report(scored.commit, folder="cycles/01/deviation-1")
    assert "This report is not complete." in text
    assert NO_GAIN not in text
    assert scored.record is None


@pytest.mark.usefixtures("built")
def test_an_index_that_does_not_answer_stops_the_run_before_it_is_logged(
    engine: ScorePlace,
) -> None:
    def silent(version: str) -> None:
        raise PackageIndexError("PyPI did not say")

    options = {"candidate_wheel": wheel_of(engine), "index": silent}
    # The look at the submitters does not need it.
    engine.look(**options)
    check_refused(engine, PackageIndexError, "did not say", **options)


@pytest.mark.usefixtures("built")
def test_a_release_that_the_record_cannot_name_stops_the_run_before_it_is_logged(
    engine: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    ship = Release("1.1.0", "4" * 64, "a set with spaces", "5" * 16)
    monkeypatch.setattr(score, "shipping_release", lambda *args: ship)
    options = {"candidate_wheel": wheel_of(engine)}
    engine.look(**options)
    check_refused(engine, ScoreRecordError, "ship.parameter_set", **options)


@pytest.mark.usefixtures("built")
def test_an_engine_candidate_needs_its_own_wheel(engine: ScorePlace, tmp_path: Path) -> None:
    check_refused(engine, CandidateError, "--candidate-wheel is needed")
    other = make_wheel(tmp_path / "other.whl", edit="# changed\n")
    check_refused(engine, CandidateError, "wheel sha256", candidate_wheel=other)


@pytest.mark.usefixtures("built")
@pytest.mark.parametrize(
    "name",
    ["run.json", "Submitters.csv", "./predictions-locked.csv", "report/more.md", "shifts.txt"],
)
def test_a_private_file_with_a_name_that_is_taken_is_refused(
    name: str, parameters: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(BUILDERS, "rating_shifts", lambda data: section("a", private="shifts.txt"))
    monkeypatch.setitem(BUILDERS, "segments", lambda data: section("b", private=name))
    before = parameters.remote()
    with pytest.raises(ScoreError, match="Invented b.*is taken"):
        parameters.score()
    assert parameters.remote() == before
    folder = parameters.store.run_folder(1, 2)
    assert {path.name for path in folder.iterdir()} == {
        "run.json",
        "submitters.csv",
        "failure.txt",
    }


# Code in this repository.


def test_a_fixed_candidate_in_the_package_runs_as_a_deviation(
    lock_template: Place, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:100])
    entry = InRepository(lambda ledger, cfg, setting: predict(ledger, cfg), {"w": 0.5}, False)
    monkeypatch.setitem(IN_REPOSITORY, "test", entry)
    package = running_package()
    candidate = {
        "kind": "in_repository",
        "name": "test",
        "setting": {"w": 0.4},
        "package_version": package.version,
        "package_sha256": package.sha256,
        "built_on": asdict(read_release(lock_template.repo / "release.json")),
    }
    place = build_scoring(lock_template, tmp_path, plan("feature", candidate, "Why."))
    with pytest.raises(ScoreError, match="cannot make these parts"):
        place.score()
    (place.repo / "src/open_evaluation/extra.py").write_text("# fixed\n")
    git(place.repo, "add", ".")
    git(place.repo, "commit", "-qm", "Fix the candidate")

    def fixed() -> Package:
        return package_at(place.repo, "HEAD")

    monkeypatch.setattr("open_evaluation.score_sources.running_package", fixed)
    monkeypatch.setattr(score, "running_package", fixed)
    scored = place.score(deviation="The code failed on the export.")
    text = place.report(scored.commit, folder="cycles/01/deviation-1")
    assert "src/open\\_evaluation/: the sha256 is" in text
    assert "the candidate: package\\_sha256 is" in text
