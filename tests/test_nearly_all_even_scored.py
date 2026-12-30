# SPDX-License-Identifier: AGPL-3.0-or-later
"""The public record of a cycle with nearly all calls even, and what comes after such a cycle.

METHOD.md, sections 3, 9 and 11.
"""

import json
from dataclasses import replace

import pytest

from break_places import add_second_window, kept, report_of, scored_at, totals_of
from few_matches import make_parts, part
from main_data import MANY, calls, main_cycle, varied
from open_evaluation import cycle_data, score
from open_evaluation.criteria import NEARLY_ALL_EVEN
from open_evaluation.cycle_data import CycleData
from open_evaluation.score_record import ScoreRecordError, parse_score_record
from report_data import result_of
from score_data import wide_ledger
from score_repo import LATER, ScorePlace
from shift_cycles import changelog, to_report
from test_candidate_ratings import code_ratings, register
from test_score_candidate import parameters, parameters_template
from test_too_few_ratings import data_of

__all__ = ["parameters", "parameters_template"]  # fixtures

FEW_SCORED = "ewer than 20 matches were scored"


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def nearly_even(data: CycleData, apart: int = 3) -> CycleData:
    """The cycle in which the locked release called all but so many scored matches even."""
    even = {match.match_id for match in data.scored[apart:]}
    locked = {
        name: replace(one, win_probability=0.5) if name in even else one
        for name, one in data.locked.items()
    }
    return replace(data, locked=locked)


def score_even(place: ScorePlace, **options: object) -> str:
    """Score with a release that called nearly all matches even, and give the commit."""
    real = score.build_cycle_data

    def even(*args: object, **given: object) -> CycleData:
        return nearly_even(real(*args, **given))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "build_cycle_data", even)
        return place.score(**options).commit


# What the data say.


def test_the_reason_for_no_result() -> None:
    chances = [0.8] * MANY
    assert main_cycle(calls(20, 0), chances).no_result is None
    even = main_cycle(calls(19, 0), chances, [varied(n) for n in range(MANY)])
    assert (even.no_result, even.too_few, even.untested) == ("nearly_all_even", False, True)
    # With too few matches that is the reason, whatever was called.
    few = replace(even, scored=even.scored[:19])
    assert (few.no_result, few.too_few) == ("too_few", True)


def test_nothing_is_replayed_for_such_a_report(monkeypatch: pytest.MonkeyPatch) -> None:
    register(monkeypatch, code_ratings)
    assert data_of(wide_ledger()).candidate_ratings is not None
    monkeypatch.setattr(cycle_data, "nearly_all_even", lambda matches, predictions: True)
    register(monkeypatch, lambda *given: 1 / 0)
    data = data_of(wide_ledger())
    assert (data.locked_ratings, data.candidate_ratings) == (None, None)


def test_a_result_of_such_a_cycle_cannot_hold_numbers() -> None:
    with pytest.raises(ValueError, match="nearly all calls even gives no results"):
        result_of(main_cycle(calls(19, 0), [0.8] * MANY))


# A whole score.


@pytest.mark.parametrize("candidate", [False, True])
def test_the_record_and_the_report(candidate: bool, request: pytest.FixtureRequest) -> None:
    place: ScorePlace = request.getfixturevalue("parameters" if candidate else "scoring")
    commit = score_even(place)
    record = place.public_record()
    assert record.nearly_all_even and record.scored_matches >= 20
    outcome = "too_few_matches" if candidate else "no_candidate"
    assert (record.outcome, record.criteria, record.ship) == (outcome, (), None)
    assert record.candidate_predictions_sha256 is None and not record.numbers_withheld
    assert set(record.files) == {"report.md"}
    text = place.report(commit)
    assert (f"**{NEARLY_ALL_EVEN}**" in text) is candidate
    assert FEW_SCORED not in text
    summary = part(text, "In plain language")
    assert f"{record.scored_matches} matches of side-out doubles were scored" in summary
    assert "called nearly all of them even" in summary
    assert "within one millionth of 50%" in summary
    assert "called nearly all of the scored side-out doubles even" in part(text, "Limitations")
    assert "fewer than 20" not in text
    # A second run of the same cycle has the same reason.
    again = score_even(place, deviation="To see it again.")
    text = place.report(again, folder="cycles/01/deviation-1")
    assert NEARLY_ALL_EVEN not in text and "called nearly all of them even" in text


def test_a_record_that_contradicts_itself_is_refused(parameters: ScorePlace) -> None:
    fields = json.loads(parameters.report(score_even(parameters), "score.json"))
    assert fields["nearly_all_even"] is True
    assert parse_score_record(json.dumps(fields).encode(), 1).nearly_all_even
    digest = "7" * 64
    for changes, message in (
        ({"nearly_all_even": False}, "nearly_all_even must be left out"),
        ({"scored_matches": 19}, "nearly_all_even"),
        ({"files": fields["files"] | {"rows.csv": digest}}, "files must name only report.md"),
        ({"numbers_withheld": True}, "numbers_withheld must be false"),
        ({"outcome": "does_not_ship"}, "outcome must be"),
    ):
        with pytest.raises(ScoreRecordError, match=message):
            parse_score_record(json.dumps(fields | changes).encode(), 1)


def test_an_ordinary_record_has_no_such_field(parameters: ScorePlace) -> None:
    fields = json.loads(parameters.report(parameters.score().commit, "score.json"))
    assert "nearly_all_even" not in fields and fields["criteria"]
    with pytest.raises(ScoreRecordError, match="nearly_all_even"):
        parse_score_record(json.dumps(fields | {"nearly_all_even": True}).encode(), 1)


def test_the_changelog_gives_the_right_reason(
    parameters: ScorePlace, capsys: pytest.CaptureFixture[str]
) -> None:
    score_even(parameters)
    to_report(parameters)
    capsys.readouterr()
    assert changelog(parameters) == 0
    text = capsys.readouterr().out
    assert NEARLY_ALL_EVEN in text
    assert "too few matches" not in text and "ewer than 20" not in text
    assert "no rating shifts, because the locked release called nearly all" in text


def test_a_later_cycle_adds_nothing_of_it(scoring: ScorePlace) -> None:
    score_even(scoring)
    assert not kept(scoring).exists()
    add_second_window(scoring)
    scored = scored_at(scoring, 2, LATER)
    text = report_of(scoring, scored)
    assert "missing or damaged" not in text and "- Cycle 2: engine" in text
    assert "- Cycle 1: engine" not in text
    assert "called nearly all of its scored matches even" in text
    counts = {row["group"]: 0 for row in totals_of(scoring, scored)}
    for row in totals_of(scoring, scored):
        if row["measure"] in ("brier", "waiting"):
            counts[row["group"]] += int(row["count"])
    second = json.loads(scoring.report(scored.commit, "score.json", "cycles/02"))
    assert sum(counts.values()) == second["scored_matches"]
