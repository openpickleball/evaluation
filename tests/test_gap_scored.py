# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rating gap comparison in whole scores: with, without and with a broken estimates.csv."""

import logging

import pytest

from conftest import git, player
from open_evaluation import rating_gap
from open_evaluation.dataset import InputError
from open_evaluation.estimates import EstimatesError, estimates_csv
from open_evaluation.rating_gap import Outcome
from score_repo import UNREADABLE, ScorePlace, read_the_unreadable
from test_score_command import Run, run

__all__ = ["run"]  # a fixture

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
    (scoring.repo / "METHOD.md").write_text("Another method.\n")
    git(scoring.repo, "commit", "-qam", "Change the method")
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
    assert player(77) not in out and "6.66" not in out
