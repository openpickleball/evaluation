# SPDX-License-Identifier: AGPL-3.0-or-later
"""A cycle with fewer than 20 scored matches has no result (METHOD.md, section 3)."""

from collections.abc import Iterator, Mapping
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from open_engine import Match

import retention_repo
from cycle_ends import LATE_REASON, activity, ended
from few_matches import Published, Publisher, few_cycle, make_parts, part, plan
from lock_repo import FakeClock, at
from open_evaluation import score
from open_evaluation.cycle_data import CycleData
from open_evaluation.export_day import export_time
from open_evaluation.window import Stop
from score_repo import (
    AFTER,
    HISTORY,
    LATE,
    LATER,
    SECOND_LOCK,
    SECOND_STOP,
    WINDOW,
    ScorePlace,
    _days,
    add_third_lock,
    copy_scoring,
)
from test_retention import is_due
from test_score_candidate import parameters, parameters_template

__all__ = ["parameters", "parameters_template"]  # fixtures

FEW_SCORED = (
    "Fewer than 20 matches were scored, so the candidate was not tested. It does not ship and "
    "can be tested again in a later cycle."
)
SMALL = WINDOW[:12]
RESULT_WORDS = ("Brier", "log loss", "95%", "%", "| --- |", "](", "Bar for", "share won")


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("few")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def check_no_result(text: str) -> None:
    assert [word for word in RESULT_WORDS if word.lower() in text.lower()] == []


@pytest.mark.parametrize("deviation", [False, True])
@pytest.mark.parametrize("candidate", [None, ()])
@pytest.mark.parametrize("scored", [0, 1, 19, 20, 21])
def test_a_report_has_results_from_20_scored_matches_on(
    scored: int, candidate: tuple[int, ...] | None, deviation: bool, publisher: Publisher
) -> None:
    found = publisher(few_cycle(scored, candidate=candidate), deviation=deviation)
    assert f"Scored matches: {scored}\n" in found.text
    if scored >= 20:
        assert {"report.md", "rows.csv", "reliability.svg"} < set(found.files)
        assert "Brier score" in found.text and "## Criteria" in found.text
        assert FEW_SCORED not in found.text
        return
    assert set(found.files) == {"report.md"}
    check_no_result(found.text)
    assert "## Criteria" not in found.text
    assert (FEW_SCORED in found.text) == (candidate is not None and not deviation)


def test_the_report_still_says_what_a_reader_has_to_know(publisher: Publisher) -> None:
    text = publisher(few_cycle(19)).text
    assert "fewer than 20" in part(text, "In plain language")
    scored = part(text, "What was scored")
    assert "Eligible matches in the window: 19\n" in scored and "Wheel sha256" in scored
    assert "Deviations" in text and "## Limitations" in text
    play = part(text, "Self-submitted play")
    # The counts of the export, by chain.
    for words in (
        "found nothing unusual",
        "disputed: 1",
        "held as a possible duplicate: 1",
        "with no event: 3",
        "pending: 2",
        "Corrected at least once and do count: 1",
    ):
        assert words in play


def flipped(data: CycleData) -> CycleData:
    """The same cycle, in which the other team won every match of the window."""

    def turn(match: Match) -> Match:
        if match.played_on < data.window_start:
            return match
        return replace(match, games=tuple((b, a) for a, b in match.games))

    return replace(
        data,
        records=tuple(replace(one, match=turn(one.match)) for one in data.records),
        eligible_window=tuple(map(turn, data.eligible_window)),
        scored=tuple(map(turn, data.scored)),
    )


@pytest.mark.parametrize("deviation", [False, True])
def test_other_results_change_no_byte(deviation: bool, publisher: Publisher) -> None:
    data = few_cycle(19, candidate=())
    first, second = (publisher(one, deviation=deviation) for one in (data, flipped(data)))
    assert first.files == second.files
    # The same turn does change a report with results.
    data = few_cycle(20, candidate=())
    assert publisher(data).files != publisher(flipped(data)).files


def test_no_result_is_computed(publisher: Publisher, monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*args: object, **given: object) -> None:
        raise AssertionError("a result was computed")

    for name in ("build_table", "compare_candidate", "build_information", "build_sections"):
        monkeypatch.setattr(score, name, never)
    assert set(publisher(few_cycle(19, candidate=())).files) == {"report.md"}


def test_the_reason_of_a_feature_is_still_given(publisher: Publisher) -> None:
    text = publisher(replace(few_cycle(19, candidate=()), plan=plan("feature"))).text
    assert "It is \\| faster." in text and FEW_SCORED in text


# A whole score.


def test_the_result_of_a_small_cycle_with_a_candidate(parameters: ScorePlace) -> None:
    parameters.write_export((*HISTORY, LATE, *SMALL))
    scored = parameters.score()
    record = parameters.public_record()
    assert 0 < record.scored_matches < 20
    assert (record.outcome, record.criteria, record.ship) == ("too_few_matches", (), None)
    assert record.candidate_predictions_sha256 is None
    assert set(record.files) == {"report.md"}
    text = parameters.report(scored.commit)
    assert f"**{FEW_SCORED}**" in text
    check_no_result(text)


def test_the_result_of_a_small_cycle_without_one(scoring: ScorePlace) -> None:
    scoring.write_export((*HISTORY, LATE, *SMALL))
    scoring.score()
    record = scoring.public_record()
    assert (record.outcome, set(record.files)) == ("no_candidate", {"report.md"})


def test_a_deviation_beside_a_small_result_gives_nothing_away(scoring: ScorePlace) -> None:
    """No report of the cycle has a result, so none can be read beside another."""
    scoring.write_export((*HISTORY, LATE, *SMALL))
    first = scoring.score()
    # The first one is published, as a pull request does it.
    texts = {"cycles/01/report.md": scoring.report(first.commit)}
    scoring.merge(texts, pull=False)
    scoring.write_export((*HISTORY, LATE, *WINDOW[:13]))
    for number in (1, 2):
        again = scoring.score(deviation="A corrected export.")
        folder = f"cycles/01/deviation-{number}"
        text = scoring.report(again.commit, folder=folder)
        assert "Privacy warning" not in text
        check_no_result(text)
        scoring.merge({f"{folder}/report.md": text}, pull=False)


def test_a_published_report_that_lost_its_numbers_is_still_not_known(scoring: ScorePlace) -> None:
    scoring.score()
    again = scoring.score(deviation="To see it again.")
    folder = "cycles/01/deviation-1"
    scoring.merge({f"{folder}/report.md": scoring.report(again.commit, folder=folder)}, pull=False)
    text = scoring.report(
        scoring.score(deviation="Once more.").commit, folder="cycles/01/deviation-2"
    )
    assert "Another report of this cycle could not be compared" in text


# The cycles around a small one.


def second(place: ScorePlace, **options: object) -> str:
    clock = FakeClock(LATER + timedelta(hours=1))
    return place.report(place.score(2, clock=clock, **options).commit, folder="cycles/02")


def second_window(place: ScorePlace, *rows: Mapping[str, str]) -> None:
    """Cycle 2 can be scored, with these matches, and the first one of cycle 1 is gone."""
    add_third_lock(place)
    window = (SECOND_LOCK + timedelta(days=1), SECOND_STOP)
    place.write_export((*HISTORY, LATE, *WINDOW[1:], *rows), window=window, exported_at=LATER)


def test_a_small_cycle_after_one_that_ended(scoring: ScorePlace) -> None:
    second_window(scoring, *AFTER[-6:])
    scoring.merge(ended(1, "The locked code needs more memory."), pull=False)
    text = second(scoring)
    check_no_result(text)
    assert "Cycle 01 was declared ended without a result" in text


def test_an_ordinary_cycle_after_a_small_one(scoring: ScorePlace) -> None:
    """The small result counts as a result, and its window is compared as any other."""
    scoring.write_export((*HISTORY, LATE, *SMALL))
    scoring.score()
    second_window(scoring, *AFTER, *_days(SECOND_LOCK + timedelta(days=1), SECOND_STOP, 501))
    text = second(scoring)
    more = len(WINDOW) - len(SMALL)
    assert f"1 of its matches no longer count and {more} count only now." in text
    assert "Brier score" in text and "ended without a result" not in text


def test_a_small_deviation_that_is_not_published_is_named(scoring: ScorePlace) -> None:
    scoring.write_export((*HISTORY, LATE, *SMALL))
    scoring.score()
    scoring.score(deviation="To see it again.")
    add_third_lock(scoring)
    text = second(scoring)
    assert "cycle 01" in text.lower() and "not public" in text


def test_a_small_cycle_after_a_late_lock(scoring: ScorePlace) -> None:
    """Cycle 2 locked too late, cycle 3 took its place, and its window has few matches."""
    place, times = scoring, activity({2: SECOND_LOCK})
    third = SECOND_LOCK + timedelta(weeks=1)
    place.to_main()
    place.write_data(*HISTORY, LATE, *WINDOW, *AFTER[:10])
    place.merge(ended(2))
    place.lock(3, FakeClock(at(third)), late_reason=LATE_REASON, lock_times=times)
    place.merge_lock(3)
    place.write_export()
    place.to_tag()
    place.score(lock_times=times)
    stop, fourth = date(2027, 4, 2), date(2027, 4, 5)
    rows = (*HISTORY, LATE, *WINDOW, *AFTER[:10], *_days(date(2027, 3, 30), stop, 401))
    place.to_main()
    place.write_data(*rows)
    place.write_run(fourth, Stop(stop, True, fourth, "c" * 12), cycle=3)
    place.lock(4, FakeClock(at(fourth)), lock_times=times)
    due = export_time(stop, fourth)
    place.write_export(rows, window=(third + timedelta(days=1), stop), exported_at=due)
    place.to_tag(3)
    clock = FakeClock(due + timedelta(hours=1))
    scored = place.score(3, clock=clock, lock_times=times)
    assert 0 < scored.record.scored_matches < 20 and set(scored.record.files) == {"report.md"}
    text = place.report(scored.commit, folder="cycles/03")
    check_no_result(text)
    assert "Cycle 02" in text and "too late" in text


@pytest.mark.parametrize("outcome", ["no_candidate", "too_few_matches"])
def test_a_small_result_starts_the_days_of_an_export(
    outcome: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small = replace(
        retention_repo.NO_CANDIDATE,
        scored_matches=19,
        outcome=outcome,
        files={"report.md": "7" * 64},
    )
    monkeypatch.setattr(retention_repo, "NO_CANDIDATE", small)
    place = retention_repo.build(tmp_path)
    assert is_due(place, retention_repo.AT_FIRST_LOCK)


def test_published_is_what_a_score_writes(scoring: ScorePlace, publisher: Publisher) -> None:
    """The reports of these tests come from the code of a score, down to the last byte."""
    seen: list[CycleData] = []
    real = score.build_cycle_data

    def keep(*args: object, **given: object) -> CycleData:
        seen.append(real(*args, **given))
        return seen[-1]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "build_cycle_data", keep)
        written = scoring.score()
    found: Published = publisher(seen[-1])
    assert found.files["rows.csv"] == scoring.report(written.commit, "rows.csv")
