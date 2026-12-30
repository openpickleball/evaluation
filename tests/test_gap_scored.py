# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rating gap comparison in whole scores: with, without and with a broken estimates.csv."""

import json
import logging
import re
from copy import copy
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Literal

import pytest

from conftest import git, player
from cycle_ends import ended
from lock_repo import FakeClock, Place
from open_evaluation import rating_gap
from open_evaluation.dataset import InputError, parse_matches
from open_evaluation.estimates import EstimatesError, estimates_csv
from open_evaluation.gap_comparison_report import TITLE
from open_evaluation.rating_gap import Outcome
from open_evaluation.score import Scored
from open_evaluation.score_sources import ScoreError
from open_evaluation.standin import generate_estimates
from score_repo import (
    AFTER,
    HISTORY,
    LATE,
    LATER,
    SECOND_LOCK,
    SECOND_STOP,
    UNREADABLE,
    WINDOW,
    ScorePlace,
    add_third_lock,
    copy_scoring,
    read_the_unreadable,
)
from test_cycle_report import part
from test_ended_cycles_scored import REASON
from test_older_windows import row
from test_score_candidate import built, parameters_template
from test_score_command import Run, run
from test_score_deviation import change_method
from test_score_standin import to_its_score
from test_times_of_deleted_exports import publish

__all__ = ["built", "parameters_template", "run"]  # fixtures

ESTIMATES = {player(number): 2.5 + number / 4 for number in range(1, 9)}
# Its last row has a code that no match has, and a value of its own to look for.
BROKEN = estimates_csv(ESTIMATES) + f"{player(77)},6.66\n".encode()


def give(place: ScorePlace, data: bytes | None = None) -> None:
    """Put an estimates.csv into the data folder."""
    data = estimates_csv(ESTIMATES) if data is None else data
    (place.data / "estimates.csv").write_bytes(data)


def finds(monkeypatch: pytest.MonkeyPatch, outcome: Outcome) -> None:
    """Have the rule give this outcome, which so few players cannot reach."""
    monkeypatch.setattr(rating_gap, "read_rule", lambda *args: outcome)


def test_a_score_reads_the_estimates_and_publishes_one_of_five_words(scoring: ScorePlace) -> None:
    give(scoring)
    scoring.score()
    assert scoring.public_record().rating_gap == "not enough data"
    [look, locked] = scoring.runs().values()
    assert look.estimates_sha256 == locked.estimates_sha256 is not None


def test_a_score_without_the_file_has_no_word(scoring: ScorePlace) -> None:
    scored = scoring.score()
    assert scoring.public_record().rating_gap is None
    assert "rating_gap" not in scoring.report(scored.tagged, "score.json")


@pytest.mark.parametrize("submitter_check", [None, "nothing-found"])
def test_a_broken_file_stops_a_locked_run_before_it_is_logged(
    submitter_check: str | None, scoring: ScorePlace
) -> None:
    give(scoring, BROKEN)
    before = scoring.state()
    with pytest.raises(EstimatesError, match="estimates.csv: line 10: player must") as refused:
        scoring.score(submitter_check=submitter_check)
    assert scoring.state() == before
    assert scoring.runs() == {}
    assert player(77) not in str(refused.value) and "6.66" not in str(refused.value)


def test_a_broken_file_is_no_reason_for_a_refused_run(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A code that lacks a part logs its refusal, and that allows a deviation."""
    give(scoring, BROKEN)
    monkeypatch.setattr("open_evaluation.score.with_lacking", lambda plan, parts: ("baselines",))
    with pytest.raises(EstimatesError):
        scoring.score()
    assert scoring.runs() == {}


def test_a_deviation_goes_on_with_a_broken_file(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refused run fixed an export that nobody can change any more."""
    scoring.write_export(UNREADABLE)
    give(scoring, BROKEN)
    with pytest.raises(InputError, match="games must be"):
        scoring.score()
    assert [one.kind for one in scoring.runs().values()] == ["refused"]
    change_method(scoring)
    read_the_unreadable(monkeypatch)
    scoring.score(deviation="The locked code cannot read the export.")
    [*_, last] = scoring.runs().values()
    assert last.kind == "deviation"


def test_a_deviation_says_that_only_the_estimates_are_others(scored_place: ScorePlace) -> None:
    give(scored_place)
    scored = scored_place.score(deviation="To see the comparison.")
    text = scored_place.report(scored.commit, folder="cycles/01/deviation-1")
    assert "The estimates differ" in text
    assert "The counts" not in text.partition("What differs from the lock")[2].split("\n\n")[1]


@pytest.mark.parametrize("counts", [False, True])
def test_a_refused_deviation_says_what_differs_on_the_same_matches(
    counts: bool, scoring: ScorePlace
) -> None:
    """The data version is that of both exports, so it alone tells nothing."""
    give(scoring)
    scoring.score(submitter_check=None)
    scoring.merge(ended(1, REASON), pull=False)
    give(scoring, estimates_csv(ESTIMATES | {player(1): 5.0}))
    if counts:
        scoring.write_export(corrected_window_chains=2)
    says = "The counts and the estimates differ" if counts else "The estimates differ"
    with pytest.raises(ScoreError, match="of the locked code read another export") as refused:
        scoring.score(deviation="Another file.")
    assert says in str(refused.value)
    assert "the same matches" in str(refused.value)


def test_an_error_in_the_calculation_ends_no_run(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(*args: object) -> None:
        raise KeyError(player(1))

    give(scoring)
    monkeypatch.setattr("open_evaluation.gap_comparison.read_gap", fail)
    with caplog.at_level(logging.WARNING):
        scoring.score()
    assert scoring.public_record().rating_gap is None
    assert "The comparison with the players' own estimates failed: KeyError" in caplog.text
    assert player(1) not in caplog.text


@pytest.mark.parametrize(
    ("data", "says"),
    [
        (None, "The export has no estimates.csv"),
        (b"player,estimated_rating\n", None),
    ],
)
def test_the_look_says_when_the_file_is_missing(
    data: bytes | None, says: str | None, scoring: ScorePlace, run: Run
) -> None:
    if data is not None:
        give(scoring, data)
    code, out, _ = run(scoring)
    assert code == 0
    assert ("estimates.csv" in out) == (says is not None)
    assert (says or "") in out


def test_the_look_of_a_deviation_says_that_the_file_is_broken(
    scored_place: ScorePlace, run: Run
) -> None:
    give(scored_place, BROKEN)
    code, out, _ = run(scored_place, "--deviation", "Another file.")
    assert code == 0
    assert "estimates.csv: line 10: player must" in out
    # Another export would be refused where the deviation is bound to this one.
    assert "Export again" not in out and "leave the file out" not in out
    assert out.count("no comparison") == 1
    assert player(77) not in out and "6.66" not in out


# What a report says


def comparison_in(text: str) -> str:
    """The part on the comparison, which is the last one for information only."""
    return part(text, "For information only").partition(f"### {TITLE}\n")[2]


def without_comparison(text: str) -> str:
    before, found, _ = text.partition(f"### {TITLE}\n")
    assert found
    return before + "\n## " + text.partition("\n## Singles and rally matches\n")[2]


def public_files(place: ScorePlace, scored: Scored) -> dict[str, str]:
    names = git(place.repo, "ls-tree", "--name-only", scored.commit, "cycles/01/").split()
    return {Path(name).name: place.report(scored.commit, Path(name).name) for name in names}


@pytest.mark.parametrize("template", ["scoring_template", "parameters_template"])
@pytest.mark.parametrize("outcome", [None, Outcome.ABOVE])
def test_the_file_changes_nothing_else_that_is_public(
    template: str,
    outcome: Outcome | None,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    no_flush: None,
    built: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Also not the decision on a candidate, when the comparison has a verdict with shares."""
    if outcome is not None:
        finds(monkeypatch, outcome)
    files = []
    for name in ("with", "without"):
        (tmp_path / name).mkdir()
        place = copy_scoring(request.getfixturevalue(template), tmp_path / name)
        if name == "with":
            give(place)
        files.append(public_files(place, place.score()))
    given, plain = files
    assert given.keys() == plain.keys() and len(given) > 5
    assert "Result: " in comparison_in(given["report.md"])
    assert without_comparison(given["report.md"]) == without_comparison(plain["report.md"])
    records = [json.loads(one["score.json"]) for one in files]
    assert "rating_gap" in records[0] and "rating_gap" not in records[1]
    for record in records:
        record.pop("rating_gap", None)
        record["files"].pop("report.md")
    assert records[0] == records[1]
    others = given.keys() - {"report.md", "score.json"}
    assert {name for name in others if given[name] != plain[name]} == set()
    # No player's code, and no estimate as the file has it but where the reports have it anyway.
    assert not any(code in text for text in given.values() for code in ESTIMATES)
    added = comparison_in(given["report.md"])
    assert not any(f"{estimate:.2f}" in added for estimate in ESTIMATES.values())


@pytest.mark.parametrize(
    ("data", "says"),
    [
        (None, "because the export had no `estimates.csv`."),
        (b"player,estimated_rating\n", "- Usable matches: 0"),
    ],
)
def test_the_report_tells_no_file_from_an_empty_one(
    data: bytes | None, says: str, scoring: ScorePlace
) -> None:
    if data is not None:
        give(scoring, data)
    assert says in comparison_in(scoring.report(scoring.score().commit))


def test_the_report_of_a_deviation_says_that_the_file_is_broken(scored_place: ScorePlace) -> None:
    give(scored_place, BROKEN)
    scored = scored_place.score(deviation="To see the comparison.")
    text = scored_place.report(scored.commit, folder="cycles/01/deviation-1")
    assert "`estimates.csv` of the export could not be read" in comparison_in(text)
    assert player(77) not in text and "6.66" not in text


# Two reports in a row


def second_report(place: ScorePlace) -> str:
    """Score cycle 2 on enough matches for a result, with estimates."""
    add_third_lock(place)
    more = [row(800 + at, SECOND_STOP - timedelta(days=at % 9)) for at in range(18)]
    window = (SECOND_LOCK + timedelta(days=1), SECOND_STOP)
    place.write_export((*HISTORY, LATE, *WINDOW, *AFTER, *more), window=window, exported_at=LATER)
    give(place)
    scored = place.score(2, clock=FakeClock(LATER + timedelta(hours=1)))
    return comparison_in(place.report(scored.commit, folder="cycles/02"))


def test_the_second_report_above_the_range_reopens_the_decision(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    finds(monkeypatch, Outcome.ABOVE)
    give(scoring)
    first = scoring.score()
    assert "reopened.**" not in comparison_in(scoring.report(first.commit))
    publish(scoring, first.commit, 1)
    text = second_report(scoring)
    assert "**The reports of cycles 1 and 2 are two in a row above the range, so" in text


def test_a_first_report_without_the_comparison_breaks_the_row(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    finds(monkeypatch, Outcome.ABOVE)
    publish(scoring, scoring.score().commit, 1)
    assert "So far no two official reports in a row" in second_report(scoring)


def test_a_cycle_that_ended_has_no_result_of_its_deviation(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    finds(monkeypatch, Outcome.ABOVE)
    give(scoring)
    scoring.merge(ended(1, REASON), pull=False)
    scored = scoring.score(deviation="Try.")
    folder = "cycles/01/deviation-1"
    text = scoring.report(scored.commit, folder=folder)
    assert "Only official reports count for this" in comparison_in(text)
    scoring.merge({f"{folder}/report.md": text}, pull=False)
    assert "So far no two official reports in a row" in second_report(scoring)


# A whole cycle of the stand-in, whose 189 players are too few for a verdict


@pytest.fixture(scope="module")
def stand_in(
    lock_template: Place, tmp_path_factory: pytest.TempPathFactory
) -> tuple[ScorePlace, dict[str, object]]:
    """The stand-in with its made-up estimates, once cycle 1 can be scored."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        place, _, options = to_its_score(lock_template, tmp_path_factory.mktemp("stand-in"))
    players = {
        code
        for one in parse_matches((place.data / "matches.csv").read_bytes())
        for code in one.match.team_a + one.match.team_b
    }
    estimates = {code: one for code, one in generate_estimates(1).items() if code in players}
    give(place, estimates_csv(estimates))
    return place, options


# Limits under which each result comes from the calculation itself.
WITHIN_REACH = {"LEAST_PLAYERS": 1, "LEAST_USABLE": 1, "WIDEST": 1.0, "LARGEST_DIFFERENCE": 1.0}
LIMITS = {
    Outcome.NOT_ENOUGH: {},
    Outcome.DISAGREE: WITHIN_REACH | {"LARGEST_DIFFERENCE": -1.0},
    Outcome.ABOVE: WITHIN_REACH | {"RANGE": (0.0, 0.01)},
    Outcome.BELOW: WITHIN_REACH | {"RANGE": (0.99, 1.0)},
    Outcome.NO_LARGE_MISS: WITHIN_REACH | {"RANGE": (0.01, 0.99)},
}


@pytest.mark.parametrize("outcome", Outcome)
def test_a_cycle_of_the_stand_in_has_each_result(
    outcome: Outcome,
    stand_in: tuple[ScorePlace, dict[str, object]],
    tmp_path: Path,
    no_flush: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    template, options = stand_in
    for name, value in LIMITS[outcome].items():
        monkeypatch.setattr(rating_gap, name, value)
    place = copy_scoring(template, tmp_path)
    scored = place.score(**options | {"clock": copy(options["clock"])})
    assert place.public_record().rating_gap == outcome
    text = comparison_in(place.report(scored.commit))
    assert f"**Result: {outcome}.**" in text
    assert ("The stronger team won" in text) == (outcome is not Outcome.NOT_ENOUGH)
    assert int(re.search(r"Usable matches: (\d+)", text)[1]) > 400


# Two reports of one cycle, side by side. Only the stand-in has enough matches for a share.


@dataclass(frozen=True)
class Shown:
    """What one of the two reports has: whose estimates, if any, and whether there is a share."""

    players: Literal["all", "some"] | None
    share: bool = True


def report_beside(
    template: ScorePlace,
    options: dict[str, object],
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    shown: tuple[Shown, Shown],
) -> list[str]:
    """The locked report and that of a deviation on the same matches and counts."""
    place = copy_scoring(template, folder)
    everyone = (place.data / "estimates.csv").read_bytes()
    lines = everyone.splitlines(keepends=True)
    files = {"all": everyone, "some": b"".join(lines[:1] + lines[1::2])}
    texts = []
    for one, reason in zip(shown, (None, "To see the comparison."), strict=True):
        (place.data / "estimates.csv").unlink(missing_ok=True)
        if one.players is not None:
            give(place, files[one.players])
        given = options | {"clock": copy(options["clock"])}
        if reason is not None:
            given["deviation"] = reason
        with monkeypatch.context() as patch:
            for name, value in LIMITS[Outcome.NO_LARGE_MISS].items() if one.share else ():
                patch.setattr(rating_gap, name, value)
            scored = (
                place.score(**given) if reason is None else place.score(**given, deviation=reason)
            )
        where = "cycles/01" if reason is None else "cycles/01/deviation-1"
        texts.append(place.report(scored.commit, folder=where))
        has_share = "The stronger team won" in comparison_in(texts[-1])
        assert has_share == (one.share and one.players is not None)
    assert "Privacy warning." not in texts[0]
    return texts


def usable_in(text: str) -> int:
    return int(re.search(r"Usable matches: (\d+)", text)[1])


def test_other_matches_behind_the_shares_carry_the_privacy_warning(
    stand_in: tuple[ScorePlace, dict[str, object]],
    tmp_path: Path,
    no_flush: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both reports show a share on the same matches, and other estimates make others usable."""
    shown = (Shown("all"), Shown("some"))
    first, second = report_beside(*stand_in, tmp_path, monkeypatch, shown)
    assert usable_in(first) > usable_in(second) > 0
    assert "**Privacy warning.** This report and another one of this cycle are not built" in second


@pytest.mark.parametrize(
    "shown",
    [
        (Shown("all"), Shown("all")),
        (Shown(None), Shown("all")),
        (Shown("all"), Shown(None)),
        (Shown("all", share=False), Shown("some")),
        (Shown("all"), Shown("some", share=False)),
        (Shown("all", share=False), Shown("some", share=False)),
    ],
)
def test_no_warning_comes_from_a_comparison_whose_matches_are_the_same_or_not_shown_twice(
    shown: tuple[Shown, Shown],
    stand_in: tuple[ScorePlace, dict[str, object]],
    tmp_path: Path,
    no_flush: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every other result of the two is built on the same matches."""
    second = report_beside(*stand_in, tmp_path, monkeypatch, shown)[1]
    assert "Privacy warning." not in second
