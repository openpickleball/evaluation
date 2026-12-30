# SPDX-License-Identifier: AGPL-3.0-or-later
"""The published study of a rating gap follows from its own table of the leagues.

Nothing here simulates a league. Only `open-eval study --compare` checks the leagues themselves.
"""

import csv
from collections import Counter
from collections.abc import Iterable
from functools import cache
from pathlib import Path

import pytest
from open_engine import Config

from open_evaluation.intervals import Interval
from open_evaluation.rating_gap import GapReading, Outcome, read_rule
from open_evaluation.simulations.gap_leagues import BASE, CELLS, Courts
from open_evaluation.simulations.gap_report import (
    CSV_NAMES,
    FIGURE,
    REPORT_NAME,
    csv_files,
    markdown,
)
from open_evaluation.simulations.gap_study import (
    ERROR_BAR,
    RATE_BAR,
    SEED,
    SIZES,
    CellRow,
    GapResults,
    Look,
    Recovery,
    blocked_by_cell,
    blocked_rows,
    cell_rows,
    check_works,
    is_sound,
    is_strict,
    method_recovers,
    verdict_rows,
)
from open_evaluation.simulations.weight_study import Rate

REPOSITORY = Path(__file__).parents[2]
PUBLISHED = REPOSITORY / "reports" / "rating-gap-2026-12"
SMALL, LARGE = SIZES.matches
HABITS = ("understated", "form", "changing level")

type Row = dict[str, str]


def number(text: str) -> float | None:
    return float(text) if text else None


def look_of(row: Row) -> Look:
    main = None
    if row["share"]:
        main = Interval(float(row["share"]), float(row["low_95"]), float(row["high_95"]))
    size = int(row["usable_matches"])
    return Look(
        cell=row["cell"],
        league=int(row["league"]),
        size=size,
        reading=GapReading(
            players=int(row["players"]),
            usable=size,
            main=main,
            check=number(row["check"]),
            outcome=Outcome(row["outcome"]),
        ),
        direct=number(row["direct"]),
        by_match=number(row["by_match"]),
    )


@cache
def published() -> GapResults:
    with (PUBLISHED / "leagues.csv").open(encoding="utf-8") as file:
        looks = tuple(look_of(row) for row in csv.DictReader(file))
    return GapResults(SEED, SIZES, CELLS, looks)


def test_every_league_of_the_design_is_published_once() -> None:
    design = [
        (cell.name, league, size)
        for cell in CELLS
        for league in range(SIZES.leagues)
        for size in SIZES.matches
    ]
    looks = published().looks
    assert Counter((one.cell, one.league, one.size) for one in looks) == Counter(design)
    assert len(looks) == 8_000
    assert {path.name for path in PUBLISHED.iterdir()} == {*CSV_NAMES, FIGURE, REPORT_NAME}


def test_every_outcome_follows_from_the_rule() -> None:
    for look in published().looks:
        one = look.reading
        assert read_rule(one.players, one.usable, one.main, one.check) is one.outcome, look


def test_every_csv_file_follows_from_the_leagues() -> None:
    files = csv_files(published())
    assert files.keys() == set(CSV_NAMES)
    for name, text in files.items():
        assert text.encode() == (PUBLISHED / name).read_bytes(), name


def test_the_whole_report_follows_from_the_leagues() -> None:
    assert markdown(published()).encode() == (PUBLISHED / REPORT_NAME).read_bytes()


# What was corrected in the report after the first run


def test_the_report_says_where_other_units_could_change_the_study() -> None:
    """The parameter set v2 cuts ratings off at both ends, and each sooner than v1 does."""
    old, new = BASE.cfg, Config.published("v2")
    [factor] = {
        new.scale_by_scoring[scoring] / scale for scoring, scale in old.scale_by_scoring.items()
    }
    below = (old.default_rating - old.min_rating) * factor
    above = (old.max_rating - old.default_rating) * factor
    assert new.default_rating - new.min_rating < below
    assert new.max_rating - new.default_rating < above
    report = (PUBLISHED / REPORT_NAME).read_text(encoding="utf-8")
    for text in (markdown(published()), report):
        assert (
            "The scale of the engine cancels in the calculation, so `v2` should change little "
            "except where a rating is cut off at an end of the scale. `v2` cuts ratings off "
            "sooner than `v1` at both ends.\n"
        ) in text


def test_the_report_says_what_was_corrected() -> None:
    report = (PUBLISHED / REPORT_NAME).read_text(encoding="utf-8")
    for text in (markdown(published()), report):
        assert (
            "\n- After the first run, one text was corrected: what `v2` changes where a rating is "
            "cut off. The report was then built again from the leagues of that run. No number, "
            "cell, bar or rule of the study changed. The first output is in commit a602af0.\n"
        ) in text


# What the README and the method say about the study


@pytest.fixture(scope="module")
def readme() -> str:
    text = (REPOSITORY / "README.md").read_text(encoding="utf-8")
    _, found, rest = text.partition("\n## What a rating gap means, on simulated leagues\n")
    assert found, "the README has no section on the study"
    return rest.partition("\n## ")[0]


@pytest.fixture(scope="module")
def rule() -> str:
    """The part of METHOD.md, section 11, with the rule."""
    text = (REPOSITORY / "METHOD.md").read_text(encoding="utf-8")
    _, found, rest = text.partition("\n### What would reopen the meaning of a rating gap\n")
    assert found, "the method has no rule on a rating gap"
    return rest.partition("\n## ")[0]


def points(value: float | None) -> str:
    """An error in percentage points, without its sign."""
    assert value is not None
    return f"{100 * abs(value):.1f}"


def percent(rate: Rate) -> str:
    assert rate.share is not None
    return f"{rate.share:.1%}"


def total(rates: Iterable[Rate]) -> str:
    found = list(rates)
    return f"{sum(one.count for one in found):,} of {sum(one.of for one in found):,}"


def row_of(courts: Courts, size: int, habit: str = "") -> CellRow:
    """The row of a cell with a true result of 11-4."""
    [row] = [
        row
        for row in cell_rows(published())
        if (row.cell.courts, row.size, row.cell.habit, row.cell.against) == (courts, size, habit, 4)
    ]
    return row


def test_the_readme_has_the_outcome_and_how_narrow_it_was(readme: str) -> None:
    results = published()
    assert method_recovers(results) and check_works(results)
    assert "**Both conditions hold, the second one narrowly.**" in readme
    small, large = blocked_rows(results)
    ends = small.rate.interval
    assert ends is not None
    assert (
        f"{total([small.rate])} at {SMALL:,} ({percent(small.rate)}, "
        f"95% interval {ends.low:.2%} to {ends.high:.1%})"
    ) in readme
    assert f"{large.rate.count} of {large.rate.of:,} at {LARGE:,}" in readme
    one_more = Rate(small.rate.count + 1, small.rate.of).interval
    assert one_more is not None and one_more.low > RATE_BAR
    assert "With one more blocked league the condition would have failed." in readme
    by_rating = sum(
        row.rate.count
        for row in blocked_by_cell(results)
        if row.size == SMALL and row.cell is not None and row.cell.courts is Courts.RATING
    )
    assert f"{by_rating} of the {small.rate.count} were in leagues with groups by rating" in readme


def test_the_readme_has_the_errors_of_the_sound_leagues(readme: str) -> None:
    rows = [row for row in cell_rows(published()) if is_sound(row.cell)]
    large = [row.error for row in rows if row.size == LARGE and row.error is not None]
    mixed = [
        row.error
        for row in rows
        if row.size == SMALL and row.cell.courts is Courts.MIXED and row.error is not None
    ]
    assert (len(large), len(mixed)) == (9, 3)
    assert f"{points(min(large))} points too low to {points(max(large))} too high" in readme
    assert min(large) < 0 < max(large)
    assert f"{points(max(mixed))} to {points(min(mixed))} points too low" in readme
    assert max(mixed) < 0


def test_the_readme_has_the_weak_spots(readme: str) -> None:
    results = published()
    verdicts = {
        size: [row for row in verdict_rows(results) if row.size == size] for size in SIZES.matches
    }
    assert (
        f"{total(row.rate for row in verdicts[LARGE])} at {LARGE:,} and "
        f"{total(row.rate for row in verdicts[SMALL])} at {SMALL:,}"
    ) in readme
    ready = sum(row.ready for row in verdicts[SMALL])
    assert f"only {ready} of those {sum(row.rate.of for row in verdicts[SMALL])}" in readme

    half, own = row_of(Courts.HALF_OWN, LARGE), row_of(Courts.OWN, LARGE)
    assert f"{points(half.error)} points too high" in readme
    assert f"stopped only {percent(half.outcomes[Outcome.DISAGREE])}" in readme
    assert f'{percent(half.outcomes[Outcome.NO_LARGE_MISS])} ended in "no large miss' in readme
    assert f"{points(own.error)} points too high" in readme

    groups = {
        size: total(
            row.narrow
            for row in cell_rows(results)
            if row.size == size and row.cell.courts in (Courts.LEVEL, Courts.RATING)
            if is_sound(row.cell)
        )
        for size in SIZES.matches
    }
    assert f"in {groups[SMALL]} leagues at {SMALL:,}, and in {groups[LARGE]} at {LARGE:,}" in readme
    strict = total(
        row.narrow for row in cell_rows(results) if is_strict(row.cell) and row.size == LARGE
    )
    assert f"in {strict} leagues even at {LARGE:,}" in readme

    understated = row_of(Courts.MIXED, LARGE, "understated")
    assert understated.recovery is Recovery.FAILS
    assert understated.outcomes[Outcome.NO_LARGE_MISS].share == 1
    assert f"{points(understated.error)} points too high with mixed courts" in readme
    form = row_of(Courts.LEVEL, LARGE, "form")
    assert form.recovery is Recovery.NOT_SETTLED and form.error is not None and form.error < 0
    assert f"{points(form.error)} points too low with three groups" in readme


def blocked_by_rating(size: int) -> Rate:
    """How often the check blocks a ready league with groups by rating, over all three results."""
    rows = [
        row
        for row in blocked_by_cell(published())
        if row.size == size and row.cell is not None and row.cell.courts is Courts.RATING
    ]
    assert len(rows) == 3
    return Rate(sum(row.rate.count for row in rows), sum(row.rate.of for row in rows))


def test_the_readme_has_the_blocked_leagues_with_groups_by_rating(readme: str) -> None:
    small, large = blocked_by_rating(SMALL), blocked_by_rating(LARGE)
    assert small.share is not None
    assert (
        f"With groups by rating it blocked {total([small])} at {SMALL:,} ({small.share:.0%}) "
        f"and {total([large])} at {LARGE:,}"
    ) in readme


def test_the_readme_does_not_call_a_blocked_sound_league_rare(readme: str) -> None:
    assert f"does not clearly stop more than {RATE_BAR:.0%} of the sound results" in readme
    assert "rarely" not in readme


def test_the_readme_has_the_understated_leagues_with_groups(readme: str) -> None:
    row = row_of(Courts.LEVEL, LARGE, "understated")
    assert row.recovery is Recovery.NOT_PRECISE and row.error is not None and row.error > 0
    assert (
        f"With three groups by level it also read {points(row.error)} points too high, but was "
        f"precise enough for a verdict in only {total([row.narrow])} leagues."
    ) in readme


def test_the_readme_has_the_form_with_mixed_courts(readme: str) -> None:
    small, large = (row_of(Courts.MIXED, size, "form") for size in SIZES.matches)
    assert (small.recovery, large.recovery) == (Recovery.NOT_SETTLED, Recovery.RECOVERS)
    assert small.error is not None and small.error < 0
    assert f"{points(small.error)} points too low with mixed courts at {SMALL:,}" in readme


def test_the_readme_has_the_unusual_leagues_with_groups(readme: str) -> None:
    rows = [row_of(Courts.LEVEL, SMALL, habit) for habit in HABITS]
    assert {row.recovery for row in rows} == {Recovery.NOT_PRECISE}
    assert f"precise enough in only {total(row.narrow for row in rows)} leagues at {SMALL:,}" in (
        readme
    )


def test_the_study_ran_with_the_settings_that_the_texts_name(readme: str, rule: str) -> None:
    assert BASE.cfg.params_version == "v1"
    for text in (readme, rule):
        assert "The study used `v1`." in text
        assert "the study was not run with `v2`" in text


def test_the_method_has_the_leagues_by_own_estimates(rule: str) -> None:
    half = row_of(Courts.HALF_OWN, LARGE)
    stopped = half.outcomes[Outcome.DISAGREE].share
    assert half.error is not None and stopped is not None
    assert (
        f"When half of the rounds were, the calculation read {100 * half.error:.0f} points too "
        f"high at {LARGE:,} usable matches, and the check stopped only {stopped:.0%} of the "
        "leagues."
    ) in rule
    for size in SIZES.matches:
        own = row_of(Courts.OWN, size).outcomes
        assert own[Outcome.DISAGREE].count > 0
        assert not any(
            own[one].count for one in (Outcome.ABOVE, Outcome.BELOW, Outcome.NO_LARGE_MISS)
        )
    assert (
        "In the study the check stopped every league that was made this way in every round and "
        "had enough data for a verdict."
    ) in rule


def test_the_method_limits_what_was_found_to_the_sound_leagues(rule: str) -> None:
    sound = {cell.courts for cell in CELLS if is_sound(cell)}
    assert sound == {Courts.MIXED, Courts.LEVEL, Courts.RATING}
    assert sum(is_sound(cell) for cell in CELLS) == 9
    for row in cell_rows(published()):
        if is_sound(row.cell):
            holds = row.size == LARGE or row.cell.courts is Courts.MIXED
            assert row.recovery is (Recovery.RECOVERS if holds else Recovery.NOT_PRECISE), row
    assert (
        f"On made-up leagues with {LARGE:,} usable matches, the typical error (the median) was "
        f"within {100 * ERROR_BAR:.0f} points of share for each of the nine kinds of league with "
        "mixed courts, or with three groups by level or by current rating, where nothing else "
        "was unusual, with true results of 11-3, 11-4 and 11-5 "
        "([the study](reports/rating-gap-2026-12/rating-gap.md)). "
        f"At {SMALL:,} it was so with mixed courts, while with three groups the interval was "
        "mostly too wide for a verdict."
    ) in rule


def test_the_method_has_the_blocked_leagues_with_groups_by_rating(rule: str) -> None:
    small, large = blocked_by_rating(SMALL), blocked_by_rating(LARGE)
    assert large.count == 0
    assert (
        f"At {SMALL:,} the check also blocked {small.count} of the {small.of} leagues with groups "
        f"by rating that were ready for a verdict, and at {LARGE:,} none of {large.of}."
    ) in rule
