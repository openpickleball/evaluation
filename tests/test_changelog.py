# SPDX-License-Identifier: AGPL-3.0-or-later
"""A scored cycle in the form of the engine's parameter changelog, from public files only."""

import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from open_engine import Config

from conftest import git
from few_matches import make_parts
from lock_repo import Place
from new_settings import same_ratings
from open_evaluation import engine_caps
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.changelog import Public, entry
from open_evaluation.criteria import (
    APPROVED_MOVES,
    BROKE_CAPS,
    EVIDENCE,
    GAIN_ON_BOTH,
    NO_CAPS,
    NO_GAIN,
    NOT_SHOWN_NOT_WORSE,
    NOT_WORSE,
    SHIPS,
    SUPERSEDED,
    TOO_FEW,
    TOO_FEW_BY_BOTH,
    WITHIN_CAPS,
)
from open_evaluation.cycle_plan import parse_cycle_plan
from open_evaluation.release import read_release
from open_evaluation.score_record import Bound, ScoredCriterion, ScoreRecord
from open_evaluation.standin import generate
from score_repo import HISTORY, WINDOW, ScorePlace, build_scoring, copy_scoring, published
from shift_cycles import MANY, changelog, parameters_plan, real_parts, to_report
from test_candidate_ratings import code_ratings
from test_lock import in_repository
from test_release import RELEASE
from test_releases import release_text
from test_score_candidate import engine, engine_template, plan, wheel_of

__all__ = ["engine", "engine_template"]  # fixtures

HEADINGS = [
    "### Reason",
    "### Values",
    "### Data",
    "### Rule and result",
    "### Shift summary",
    "### Fingerprints",
    "### Evidence",
]
MOVE = {"setting": "default_rating", "from": 3.0, "to": 3.1, "reason": "Two | sources agree."}
CHANGES = {"default_rating": 3.1, "k_min": 0.23}
TABLES = ("rating-shifts.csv", "change-caps.csv")

type Print = Callable[..., str]


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch, no_flush: None) -> None:
    real_parts(monkeypatch)


@pytest.fixture
def shown(capsys: pytest.CaptureFixture[str]) -> Print:
    """What the command prints on a cycle, once it ended well."""

    def run(place: ScorePlace | Path) -> str:
        capsys.readouterr()
        code = changelog(place)
        out, err = capsys.readouterr()
        assert (code, err) == (0, "")
        return out

    return run


@pytest.fixture
def refused(capsys: pytest.CaptureFixture[str]) -> Print:
    """What the command says when it refuses."""

    def run(place: ScorePlace, cycle: int = 1) -> str:
        capsys.readouterr()
        assert changelog(place, cycle) == 2
        out, err = capsys.readouterr()
        assert out == ""
        return err

    return run


@pytest.fixture(scope="module")
def moved_template(lock_template: Place, tmp_path_factory: pytest.TempPathFactory) -> ScorePlace:
    """A cycle with 40 players whose candidate moves one setting past its cap, as approved."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        real_parts(patch)
        place = build_scoring(
            lock_template,
            tmp_path_factory.mktemp("moved"),
            parameters_plan(lock_template, MOVE, **CHANGES),
        )
        place.write_export(MANY)
        place.score()
    to_report(place)
    return place


@pytest.fixture
def moved(moved_template: ScorePlace, tmp_path: Path) -> ScorePlace:
    return copy_scoring(moved_template, tmp_path)


def section(text: str, name: str) -> str:
    return text.split(f"\n### {name}\n\n")[1].split("\n\n### ")[0]


# The entry.


def test_the_entry_has_the_form_of_the_engines_changelog(moved: ScorePlace, shown: Print) -> None:
    text = shown(moved)
    assert text.startswith("## Cycle 1\n\n")
    assert [line for line in text.splitlines() if line.startswith("### ")] == HEADINGS
    assert "**This candidate does not ship.**" in text.split("### Reason")[0]
    assert section(text, "Reason").endswith("We refit it.")
    values = section(text, "Values")
    assert "| Setting | From | To | Change cap | Approved past the cap |" in values
    assert (
        "| `default_rating` | 3.0 | 3.1 | no move | yes, 3.0 to 3.1: Two \\| sources agree. |"
        in values
    )
    assert (
        "| `k_min` | 0.24604316546762586 | 0.23 | 20% of the current value | not needed |" in values
    )
    record = moved.public_record()
    data = section(text, "Data")
    assert f"{record.scored_matches} matches" in data
    assert f"`{record.data_version}`" in data
    assert "2027-03-01" in data and "2027-03-02" in data
    result = section(text, "Rule and result")
    for sentence in (NO_GAIN, NOT_WORSE, APPROVED_MOVES):
        assert sentence in result
    assert "`parameter-set`" in result
    # Its matches are on too few dates to show the intervals that decided.
    assert "The numbers that decided are withheld" in result
    assert "Brier score: " not in result
    shifts = section(text, "Shift summary")
    assert "Doubles, 40 players" in shifts
    assert "Singles: fewer than 20 players" in shifts
    prints = section(text, "Fingerprints")
    assert RELEASE.parameter_fingerprint in prints
    fields = json.loads(git(moved.repo, "show", "cycle-01-lock:cycles/01/cycle.json"))
    assert fields["candidate"]["parameter_fingerprint"] in prints
    evidence = section(text, "Evidence")
    for commit in ("cycle-01-score", "cycle-01-lock"):
        assert git(moved.repo, "rev-parse", commit).strip() in evidence
        assert f"`{commit}`" in evidence
    assert "cycles/01/report.md" in evidence


def test_it_reads_public_files_only_and_writes_nothing(
    moved: ScorePlace, shown: Print, tmp_path: Path
) -> None:
    text = shown(moved)
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(moved.repo), str(clone))
    for private in (moved.records, moved.data):
        shutil.rmtree(private)
    before = {path: path.read_bytes() for path in clone.rglob("*") if path.is_file()}
    assert shown(clone) == text
    assert {path: path.read_bytes() for path in clone.rglob("*") if path.is_file()} == before


def test_no_code_is_in_it(moved: ScorePlace, shown: Print) -> None:
    assert "-TEST-" not in shown(moved)


# Every outcome.


def test_a_ship(engine: ScorePlace, shown: Print) -> None:
    wheel = wheel_of(engine)
    engine.score(candidate_wheel=wheel, index=published(wheel))
    to_report(engine)
    text = shown(engine)
    top = text.split("### Reason")[0]
    assert "**This candidate ships.**" in top
    assert "not" not in top.split("**")[1]
    assert SHIPS.format(rule="feature") in text
    assert section(text, "Reason").endswith("It is \\| faster.")
    assert "no parameter value is the change under test" in section(text, "Values")
    assert "engine `9.0.0`" in section(text, "Fingerprints")
    # Eight players only.
    assert "Doubles: fewer than 20 players" in section(text, "Shift summary")


def test_evidence_is_no_ship(engine: ScorePlace, shown: Print) -> None:
    engine.score(candidate_wheel=wheel_of(engine), index=lambda version: None)
    to_report(engine)
    text = shown(engine)
    assert "**This is evidence only. The candidate does not ship.**" in text
    assert EVIDENCE.format(rule="feature") in text
    assert "ships.**" not in text


def test_a_superseded_candidate(engine: ScorePlace, shown: Print) -> None:
    release = read_release(engine.repo / "release.json")
    newer = replace(release, engine_version="1.2.0", wheel_sha256="9" * 64)
    engine.merge({"release.json": release_text(newer)}, pull=False)
    engine.score(candidate_wheel=wheel_of(engine), index=published(wheel_of(engine)))
    to_report(engine)
    text = shown(engine)
    assert (
        "**This candidate does not ship, because the release that it was tested against was "
        "replaced.**"
    ) in text
    assert SUPERSEDED in text


def test_too_few_matches(engine: ScorePlace, shown: Print) -> None:
    engine.write_export((*HISTORY, *WINDOW[:6]))
    engine.score(candidate_wheel=wheel_of(engine), index=lambda version: None)
    assert engine.public_record().outcome == "too_few_matches"
    git(engine.repo, "fetch", "-q", "--tags", "origin")
    # There is no table to read, so the commit of the tag is enough.
    git(engine.repo, "switch", "-q", "--detach", "cycle-01-score")
    text = shown(engine)
    assert (
        "**This candidate was not tested, because there were too few matches. It does not ship.**"
        in text
    )
    assert TOO_FEW in text
    assert "no rating shifts" in section(text, "Shift summary")
    for zero in ("0.0000", "fewer than 20 players"):
        assert zero not in text


def test_a_cycle_without_a_candidate(
    scored_template: ScorePlace, shown: Print, tmp_path: Path
) -> None:
    place = copy_scoring(scored_template, tmp_path)
    git(place.repo, "fetch", "-q", "--tags", "origin")
    text = shown(place)
    assert text == ("Cycle 1 tested no candidate, so there is nothing to enter in the changelog.\n")


# The records that a cycle here cannot reach.


@pytest.fixture
def public(moved_template: ScorePlace) -> Public:
    place = moved_template
    folder = "cycles/01"
    return Public(
        record=place.public_record(),
        score_commit="a" * 40,
        plan=parse_cycle_plan(place.report("HEAD", "cycle.json").encode(), 1),
        lock_text=place.report("HEAD", "lock.md"),
        tables={name: place.report("HEAD", name, folder) for name in TABLES},
    )


GOOD, BAD = Bound(0.0, 0.01, 0.002, 0.02), Bound(0.0, -0.01, -0.02, 0.001)


def with_criteria(
    public: Public, gain: Bound | None, passed: bool, caps: bool | None, **changes: object
) -> Public:
    worse = None if gain is None else replace(gain, bar=-0.005)
    criteria = (
        ScoredCriterion("gain", passed, gain, gain),
        ScoredCriterion("non_inferiority", passed, worse, None),
        ScoredCriterion("change_caps", caps, None, None),
    )
    record: ScoreRecord = replace(
        public.record, criteria=criteria, **{"numbers_withheld": False} | changes
    )
    return replace(public, record=record)


def test_each_criterion_has_its_sentence(public: Public) -> None:
    good = entry(with_criteria(public, GOOD, True, True, outcome="evidence"))
    for sentence in (GAIN_ON_BOTH, NOT_WORSE, APPROVED_MOVES):
        assert sentence in good
    for metric in ("Brier score", "Log loss"):
        assert f"{metric}: +0.010000, interval [+0.002000, +0.020000]." in good
    bad = entry(with_criteria(public, BAD, False, False))
    for sentence in (NO_GAIN, NOT_SHOWN_NOT_WORSE, BROKE_CAPS):
        assert sentence in bad
    none = entry(with_criteria(public, None, False, None))
    assert NO_CAPS in none
    reason = "because the matches that both sides predicted are on 3 dates or fewer"
    assert f"Brier score: no interval, {reason}." in none


def test_withheld_numbers_are_said_to_be_withheld(public: Public) -> None:
    for passed, outcome in ((True, "evidence"), (False, "does_not_ship")):
        given = with_criteria(public, None, passed, True, outcome=outcome, numbers_withheld=True)
        text = section(entry(given), "Rule and result")
        assert "The numbers that decided are withheld" in text
        # It can be only the ends of the intervals that the report does not have.
        assert "The report says which numbers it gives." in text
        assert "no interval" not in text
        # Nobody can say on which of the two metrics the gain was.
        assert ("The gain criterion was met." in text) is passed
        assert (NO_GAIN in text) is not passed


def test_a_candidate_within_its_caps(public: Public) -> None:
    row = "setting,cap,from,to,within_cap\nk_min,20% of the current value,0.1,0.11,yes\n"
    text = entry(replace(public, tables=dict(public.tables) | {"change-caps.csv": row}))
    assert WITHIN_CAPS in text and APPROVED_MOVES not in text
    empty = "setting,cap,from,to,within_cap\n"
    text = entry(replace(public, tables=dict(public.tables) | {"change-caps.csv": empty}))
    assert "The candidate moved no setting." in section(text, "Values")


@pytest.mark.parametrize(
    ("to", "says"),
    [
        ("3.05", "yes, 3.0 to 3.1: Two \\| sources agree."),
        ("3.2", "no, the plan approves only 3.0 to 3.1: Two \\| sources agree."),
    ],
)
def test_a_move_past_a_cap_says_what_was_approved(to: str, says: str, public: Public) -> None:
    rows = f"setting,cap,from,to,within_cap\ndefault_rating,no move,3.0,{to},no\n"
    rows += 'mode,none for a new setting,null,"""a b""",no\n'
    text = entry(replace(public, tables=dict(public.tables) | {"change-caps.csv": rows}))
    assert f"| `default_rating` | 3.0 | {to} | no move | {says} |" in text
    assert '| `mode` | null | "a b" | none for a new setting | no |' in text


def test_a_candidate_that_only_one_side_predicted_was_not_tested(public: Public) -> None:
    record = replace(
        public.record, criteria=(), outcome="too_few_matches", candidate_predictions_sha256=None
    )
    tables = {name: text for name, text in public.tables.items() if name == "rating-shifts.csv"}
    text = entry(replace(public, record=record, tables=tables))
    assert TOO_FEW_BY_BOTH in text and TOO_FEW not in text
    values = section(text, "Values")
    assert "not compared with the change caps" in values
    assert "`default_rating`: 3.1" in values and "`k_min`: 0.23" in values
    assert "Doubles, 40 players" in section(text, "Shift summary")


def test_players_whom_only_one_side_rates_are_said(public: Public) -> None:
    rows = (
        "format,measure,players,q1,median,q3,one_side_only,hidden\n"
        "doubles,change,37,-0.1,0.0,0.1,3,\n"
        "doubles,size,37,0.1,0.1,0.2,3,\n"
        "singles,change,,,,,,fewer than 20\n"
        "singles,size,,,,,,fewer than 20\n"
    )
    tables = dict(public.tables) | {"rating-shifts.csv": rows}
    shifts = section(entry(replace(public, tables=tables)), "Shift summary")
    assert "3 more have a rating on one side only" in shifts
    assert "median 0.0000, quartiles -0.1000 to +0.1000" in shifts


def test_code_in_this_repository(
    lock_template: Place, tmp_path: Path, shown: Print, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("open_evaluation.candidate.generate", lambda seed: generate(seed)[:60])

    def ratings(ledger: Any, cfg: Config, setting: Any, stop: date) -> Any:
        return code_ratings(ledger, cfg, {"start": cfg.default_rating}, stop)

    code = InRepository(same_ratings, {"w": 0.5}, True, ratings)
    monkeypatch.setitem(IN_REPOSITORY, "test", code)
    candidate = in_repository(lock_template)
    place = build_scoring(lock_template, tmp_path / "cycle", plan("parameter-set", candidate))
    place.score()
    to_report(place)
    text = shown(place)
    assert "the plan gives no reason in `cycle.json`" in section(text, "Reason").lower()
    values = section(text, "Values")
    assert "| `w` | 0.5 | 0.4 | none for a new setting | no |" in values
    assert "where the code repeats the locked release" in values
    prints = section(text, "Fingerprints")
    assert candidate["package_sha256"] in prints
    assert "no parameter fingerprint" in prints


def test_a_release_without_caps(public: Public) -> None:
    rows = "setting,cap,from,to,within_cap\ndefault_rating,no caps,3.0,3.1,no caps\n"
    given = with_criteria(public, BAD, False, None)
    text = entry(replace(given, tables=dict(public.tables) | {"change-caps.csv": rows}))
    assert "| `default_rating` | 3.0 | 3.1 | no caps | not needed |" in text
    assert NO_CAPS in text
    assert engine_caps.CAPS_BY_RELEASE["1.0.0"] is None


# What stops it.


def test_a_cycle_that_is_not_scored(scoring_template: ScorePlace, refused: Print) -> None:
    said = refused(scoring_template)
    assert "there is no tag cycle-01-score" in said
    assert "git fetch --tags" in said


@pytest.mark.parametrize("name", TABLES)
def test_a_table_that_is_not_there(name: str, moved: ScorePlace, refused: Print) -> None:
    git(moved.repo, "rm", "-q", f"cycles/01/{name}")
    git(moved.repo, "commit", "-qm", "Take it away")
    said = refused(moved)
    assert f"cycles/01/{name}" in said
    assert "is not in this checkout" in said


@pytest.mark.parametrize("name", TABLES)
def test_a_table_that_was_changed(name: str, moved: ScorePlace, refused: Print) -> None:
    path = moved.repo / "cycles/01" / name
    path.write_text(path.read_text().replace("3.1", "3.5001").replace("40", "41"))
    git(moved.repo, "commit", "-qam", "Change it")
    said = refused(moved)
    assert f"cycles/01/{name}" in said and "sha256" in said


def test_a_change_that_is_not_committed_is_not_read(moved: ScorePlace, shown: Print) -> None:
    text = shown(moved)
    (moved.repo / "cycles/01/change-caps.csv").write_text("nothing\n")
    (moved.repo / "cycles/01/cycle.json").write_text("nothing\n")
    assert shown(moved) == text


def test_a_plan_that_changed_after_the_lock_is_not_read(moved: ScorePlace, shown: Print) -> None:
    text = shown(moved)
    path = moved.repo / "cycles/01/cycle.json"
    path.write_text(path.read_text().replace("We refit it.", "Another reason."))
    git(moved.repo, "commit", "-qam", "Change the plan")
    assert shown(moved) == text


def test_another_lock_than_that_of_the_result(moved: ScorePlace, refused: Print) -> None:
    git(moved.repo, "tag", "-f", "cycle-01-lock", "main")
    assert "cycle-01-lock" in refused(moved)
    git(moved.repo, "tag", "-d", "cycle-01-lock")
    assert "cycle-01-lock" in refused(moved)


def test_a_result_without_the_tables(lock_template: Place, tmp_path: Path, refused: Print) -> None:
    """Code that made no such table scored the cycle, so nothing can stand in for it."""
    with pytest.MonkeyPatch.context() as patch:
        make_parts(patch)
        fields = parameters_plan(lock_template, default_rating=3.1)
        place = build_scoring(lock_template, tmp_path / "cycle", fields)
        place.score()
    to_report(place)
    assert "names no rating-shifts.csv" in refused(place)


# The name of a set, and what an approval says.


def test_a_published_set_is_named(engine: ScorePlace, shown: Print) -> None:
    wheel = wheel_of(engine)
    engine.score(candidate_wheel=wheel, index=published(wheel))
    to_report(engine)
    assert "Candidate: the published set `v2`, with the fingerprint " in shown(engine)


@pytest.mark.parametrize("parameters", [None, {"default_rating": 3.1}])
def test_a_ship_asks_only_for_a_name_that_is_not_known(
    parameters: dict[str, float] | None, public: Public
) -> None:
    given = with_criteria(public, GOOD, True, True, outcome="ships")
    candidate = replace(given.plan.candidate, parameter_set="v3", parameters=parameters)
    text = entry(replace(given, plan=replace(given.plan, candidate=candidate)))
    top = text.split("### Reason")[0]
    prints = section(text, "Fingerprints")
    if parameters is None:
        assert "The set is `v3`, so that name goes in the place of this heading." in top
        assert "Candidate: the published set `v3`, with the fingerprint " in prints
    else:
        assert "put its name in the place of this heading" in top
        assert "`v3`" not in text


def test_evidence_can_ship_only_on_the_release_that_it_was_tested_against(public: Public) -> None:
    top = entry(with_criteria(public, GOOD, True, True, outcome="evidence")).split("###")[0]
    assert (
        "can still ship on this evidence, but only if the locked release that this candidate was "
        "tested against is still the current one then"
    ) in top


def test_an_approval_from_another_value_says_so(public: Public) -> None:
    rows = "setting,cap,from,to,within_cap\ndefault_rating,no move,2.9,3.1,no\n"
    text = entry(replace(public, tables=dict(public.tables) | {"change-caps.csv": rows}))
    assert "| no, the approved move starts at another value: 3.0 to 3.1: Two " in text
