# SPDX-License-Identifier: AGPL-3.0-or-later
"""How often the repeat limit applies in each world, as the engine itself reports it."""

import csv
import io

import pytest
from small_study import OPEN, made_up, small_study
from test_study_report import rows_of, section

from open_evaluation.simulations import self_reported
from open_evaluation.simulations.self_reported import PARTS, SelfReportedResults
from open_evaluation.simulations.study import SimulatedLeague
from open_evaluation.simulations.study_report import csv_files, markdown


def season(name: str) -> SimulatedLeague:
    (world,) = (world for part in PARTS for world in part.worlds if world.name == name)
    return world.play(1, 0, 26)


def looks(limit: tuple[float, ...]) -> tuple[float, ...]:
    """What is kept of a league: its noise, and then the counts of the limit."""
    return (0.3, 10.0, 0.1, 5.0, *limit)


def told(limit: tuple[float, ...]) -> SelfReportedResults:
    return made_up(lambda *_: OPEN, look=looks(limit))


SELDOM = (1000.0, 1.0, 9.0, 0.0, 0.0, 0.0)
OFTEN = (1000.0, 300.0, 200.0, 0.0, 0.0, 0.0)


def test_the_engine_declines_what_the_plan_says_it_declines() -> None:
    # Entered, declined and at a reduced weight. Each of the 3 pairs of teams meets 26 times.
    # The limit counts 4 of the first 13 and 4 of the others, and only the first at full weight.
    counts = self_reported.limit_counts(season("foursome, no outside play: steady"))
    assert counts[3:] == (78, 54, 21)
    # With every fourth night joint, 36 of 60 and 72 of 120.
    assert self_reported.limit_counts(season("foursome: steady"))[3:5] == (60, 36)
    assert self_reported.limit_counts(season("fixed pairs: steady"))[3:5] == (120, 72)


def test_a_group_s_matches_are_among_all_self_reported_ones() -> None:
    league = season("eight rotating: steady")
    entered, declined, reduced, own, own_declined, own_reduced = self_reported.limit_counts(league)
    assert entered > own > 0
    assert declined >= own_declined
    assert reduced >= own_reduced > 0


def test_a_pool_without_a_group_has_no_matches_of_a_group() -> None:
    entered, declined, reduced, *own = self_reported.limit_counts(season("as league: fixed skill"))
    assert own == [0, 0, 0]
    assert (declined + reduced) / entered < 0.05


def test_the_shares_pool_the_matches_of_all_leagues() -> None:
    shares = self_reported.limit_shares(
        [looks((100.0, 10.0, 20.0, 10.0, 5.0, 1.0)), looks((300.0, 10.0, 0.0, 30.0, 5.0, 1.0))]
    )
    assert (shares.declined, shares.reduced) == (0.05, 0.05)
    assert (shares.group_declined, shares.group_reduced) == (0.25, 0.05)
    without = self_reported.limit_shares([looks(SELDOM)])
    assert (without.group_declined, without.group_reduced) == (None, None)


def test_the_shares_stand_in_a_table_and_in_a_file() -> None:
    results = told((1000.0, 300.0, 200.0, 100.0, 60.0, 30.0))
    text = markdown(results)
    for part in ("Part 1: the weight", "Part 2: the repeat limit"):
        assert "| 30.0% | 20.0% | 60.0% | 30.0% |" in section(text, part)
    rows = list(csv.DictReader(io.StringIO(csv_files(results)["noise.csv"])))
    names = ("limit_declined", "limit_reduced", "group_limit_declined", "group_limit_reduced")
    assert {tuple(row[name] for name in names) for row in rows} == {
        ("0.300000", "0.200000", "0.600000", "0.300000")
    }


def test_the_table_of_a_run_has_the_numbers_of_the_file() -> None:
    text = markdown(small_study())
    rows = csv.DictReader(io.StringIO(csv_files(small_study())["noise.csv"]))
    shown = {
        row[0]: row[1:]
        for part in ("Part 1: the weight", "Part 2: the repeat limit")
        for table in section(text, part).split("\n\n")
        if table.startswith("| World | Declined")
        for row in rows_of(table)[1:]
    }
    names = ("limit_declined", "limit_reduced", "group_limit_declined", "group_limit_reduced")
    expected = {
        row["world"]: [f"{float(row[n]):.1%}" if row[n] else "n/a" for n in names] for row in rows
    }
    assert shown == expected
    assert len(shown) == 4


def test_the_summary_warns_where_the_limit_hardly_applied() -> None:
    warning = "says little about the limit"
    summary = section(markdown(told(SELDOM)), "Summary")
    assert warning in summary
    assert "Part 1: the weight: 14 of 14 worlds" in summary
    assert "Part 2: the repeat limit: 20 of 20 worlds" in summary
    summary = section(markdown(told(OFTEN)), "Summary")
    assert "Part 1: the weight: 0 of 14 worlds" in summary
    assert "Part 2: the repeat limit: 0 of 20 worlds" in summary


@pytest.mark.parametrize(("own", "worlds"), [((90.0, 0.0), 0), ((1.0, 1.0), 20)])
def test_a_world_with_a_group_is_judged_by_the_group_s_own_matches(
    own: tuple[float, float], worlds: int
) -> None:
    others = (0.0, 0.0) if worlds == 0 else (300.0, 200.0)
    results = told((1000.0, *others, 100.0, *own))
    summary = section(markdown(results), "Summary")
    assert f"Part 2: the repeat limit: {worlds} of 20 worlds" in summary


def test_the_noise_comes_first_in_what_is_kept_and_does_not_change() -> None:
    noise = self_reported.entry_noise(season("fixed pairs: steady"))
    kept = PARTS[1].look(season("fixed pairs: steady"))
    assert kept[: len(noise)] == noise
    assert self_reported.noise_ratio([kept]) == self_reported.noise_ratio([noise])
