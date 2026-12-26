# SPDX-License-Identifier: AGPL-3.0-or-later
"""The sentences of the study's report, under results of every kind.

A sentence that is false, or that says more than the intervals show, is a defect here.
"""

import pytest
from small_study import BETTER, OPEN, SMALL_DIFFERENCE, WORSE, made_up
from test_study_report import rows_of, section

from open_evaluation.intervals import Interval
from open_evaluation.simulations.self_reported import PARTS, SelfReportedResults
from open_evaluation.simulations.study import Verdict, verdict
from open_evaluation.simulations.study_report import markdown

# Not settled, and with no gain of 0.001 in the interval.
BELOW_ZERO = Interval(-0.0008, -0.0014, -0.0002)
AROUND_ZERO = Interval(-0.0008, -0.0021, 0.0005)
# Not settled, and wholly above 0.
SMALL_GAIN = Interval(0.0008, 0.0002, 0.0014)

FIRST = "Part 1: the weight, `v1`"
SECOND = "Part 2: the repeat limit, `v1`"
SOME_BETTER = "At least one setting was better"
STILL_POSSIBLE = "a better setting is not ruled out"
NO_GAIN_LEFT = "no interval reaches a gain of 0.001"
ALL_SETTLED = "every one was settled"


def always(interval: Interval) -> SelfReportedResults:
    return made_up(lambda world, setting, second: interval)


def bullet(results: SelfReportedResults, words: str, heading: str = FIRST) -> str:
    """The one bullet of a summary whose bold heading has these words."""
    found = [
        line
        for line in section(markdown(results), heading).splitlines()
        if line.startswith("- **") and words.lower() in line.split(":**")[0].lower()
    ]
    assert len(found) == 1, (words, found)
    return found[0]


def test_the_intervals_of_these_tests_are_not_settled() -> None:
    for interval in (BELOW_ZERO, AROUND_ZERO, SMALL_GAIN, OPEN):
        assert verdict(interval) is Verdict.NOT_SETTLED


# 1. What "not settled" leaves open


@pytest.mark.parametrize(
    ("interval", "words"),
    [
        (BETTER, SOME_BETTER),
        (WORSE, ALL_SETTLED),
        (SMALL_DIFFERENCE, ALL_SETTLED),
        (OPEN, STILL_POSSIBLE),
        (SMALL_GAIN, STILL_POSSIBLE),
        (BELOW_ZERO, NO_GAIN_LEFT),
        (AROUND_ZERO, NO_GAIN_LEFT),
    ],
)
def test_every_world_is_in_the_group_of_its_intervals(interval: Interval, words: str) -> None:
    results = always(interval)
    for group in (SOME_BETTER, STILL_POSSIBLE, NO_GAIN_LEFT, ALL_SETTLED):
        count = 14 if group == words else 0
        assert f":** {count} of 14 worlds." in bullet(results, group)
        count = 36 if group == words else 0
        assert f":** {count} of 36 worlds and places." in bullet(results, group, SECOND)


def test_a_better_setting_is_ruled_out_where_no_interval_reaches_it() -> None:
    for interval in (BELOW_ZERO, AROUND_ZERO):
        text = bullet(always(interval), NO_GAIN_LEFT)
        assert "not settled" in text
        assert "not ruled out" not in text.split("A loss")[0]
        assert "no material difference" not in text


def test_the_summary_says_how_many_settings_could_still_be_better() -> None:
    def interval(world: str, setting: str, second: bool) -> Interval:
        if world == "noise x2: fixed skill":
            return OPEN if setting in ("weight 0.10", "limit off") else BELOW_ZERO
        return BELOW_ZERO if setting == "weight 1.00" else WORSE

    results = made_up(interval)
    open_ = bullet(results, STILL_POSSIBLE)
    assert ":** 1 of 14 worlds." in open_
    assert "not settled" in open_
    header, *rows = rows_of(section(markdown(results), FIRST))
    column = header.index("not settled, and 0.001 or more is possible")
    counts = {row[0]: (row[header.index("not settled")], row[column]) for row in rows}
    assert counts["noise x2: fixed skill"] == ("12", "2")
    assert counts["as league: fixed skill"] == ("1", "0")


# 11. No long list of worlds that the table has already


def test_worlds_that_are_not_settled_are_counted_and_not_listed() -> None:
    for heading in (FIRST, SECOND):
        text = bullet(always(OPEN), STILL_POSSIBLE, heading)
        assert "the table" in text.lower()
        assert "as league" not in text and "foursome" not in text
    assert "foursome" not in bullet(always(AROUND_ZERO), NO_GAIN_LEFT, SECOND)


def test_a_short_list_without_a_possible_gain_is_given() -> None:
    results = made_up(
        lambda world, setting, second: AROUND_ZERO if world.startswith("one-sided") else WORSE
    )
    text = bullet(results, NO_GAIN_LEFT)
    assert "one-sided: fixed skill" in text and "one-sided: changing skill" in text


# 2. The definition


def test_not_settled_is_defined_by_what_fits_and_not_by_knowing_nothing() -> None:
    summary = section(markdown(always(SMALL_GAIN)), "Summary")
    (line,) = (x for x in summary.splitlines() if x.startswith("- **not settled**"))
    assert "none of the three above" in line
    assert "still possible" in line
    assert "does not show whether" not in line


# 3. The controls


@pytest.mark.parametrize("interval", [SMALL_GAIN, OPEN, BELOW_ZERO, BETTER, WORSE])
def test_a_pair_of_verdicts_is_never_merged(interval: Interval) -> None:
    text = markdown(always(interval))
    controls = section(text, "Controls, `v1`") + section(text, "Controls, `Config()`")
    for merged in ("Neither better", "Only the weight better", "Only the control better"):
        assert merged not in text
    for claim in ("shows no gain", "not shown to help", "also helped"):
        assert claim not in text
    rows = rows_of(section(text, "Controls, `v1`"))[1:]
    assert len(rows) == 14
    assert all(cell.endswith(f" {verdict(interval)}") for row in rows for cell in row[1:])
    assert "not with each other" in controls


# 4. Only controls


def test_a_world_where_only_controls_were_better_is_readable_as_such() -> None:
    def interval(world: str, setting: str, second: bool) -> Interval:
        control = setting.startswith("all weights")
        if world.startswith("as league"):
            return BETTER if control else WORSE
        if world.startswith("noise x3"):
            return BETTER if control or setting == "weight 0.10" else WORSE
        return WORSE

    results = made_up(interval)
    assert ":** 4 of 14 worlds." in bullet(results, SOME_BETTER)
    only = bullet(results, "only controls were better")
    assert ":** 2 of 14 worlds." in only
    assert "speed of all ratings" in only and "not the trust in self-reports" in only
    assert "as league: fixed skill" in only and "noise x3" not in only


def test_the_summary_says_what_a_control_changes_whatever_the_result() -> None:
    for interval in (BETTER, OPEN):
        told = section(markdown(always(interval)), "Part 1: the weight, `Config()`")
        assert "speed of all ratings" in told and "not the trust in self-reports" in told
    # A setting that is no control was better too.
    assert ":** 0 of 14 worlds." in bullet(always(BETTER), "only controls were better")


# 6. The measure


def test_every_group_says_that_it_is_about_the_main_measure() -> None:
    results = made_up(lambda _, __, second: BETTER if second else WORSE)
    for heading in (FIRST, SECOND):
        bullets = [
            line
            for line in section(markdown(results), heading).splitlines()
            if line.startswith("- **")
        ]
        assert len(bullets) >= 4
        assert all("main measure" in line for line in bullets)
    assert ":** 14 of 14 worlds." in bullet(results, ALL_SETTLED)
    assert "| 12 of 12 |" in section(markdown(results), FIRST)


# 7, 8, 10 and 12. What a reader has to know about the numbers


def test_the_noise_was_checked_with_v1_only() -> None:
    told = section(markdown(always(OPEN)), "What this study cannot say")
    assert "checked with `v1` at its present settings only" in told


def test_the_lead_of_v1_is_a_point_estimate_whose_interval_includes_0() -> None:
    told = section(markdown(always(OPEN)), "Summary")
    assert "point estimate" in told
    assert "+0.0047 [-0.0044, +0.0139]" in told
    assert "includes 0" in told


def test_worlds_are_no_independent_confirmations() -> None:
    told = section(markdown(always(OPEN)), "Summary")
    assert "not independent confirmations" in told
    assert all(word in told for word in ("skills", "schedules", "draws"))


def test_a_verdict_comes_from_the_unrounded_numbers() -> None:
    results = always(Interval(0.000998, 0.0002, 0.0018))
    text = markdown(results)
    assert "+0.00100 not settled" in text
    assert "unrounded numbers" in section(text, "Summary")


# 9. Directions and what is counted


def test_the_information_says_its_directions_and_its_matches() -> None:
    told = section(markdown(always(OPEN)), "For information")
    lower = next(line for line in told.splitlines() if "lower is better" in line)
    assert "offset" in lower and "Brier score" in lower
    nights = next(line for line in told.splitlines() if "nights 1 to 8" in line)
    assert "settled matches only" in nights
    assert "left out" in told


def test_earlier_entered_matches_include_fabricated_and_declined_ones() -> None:
    told = section(markdown(always(OPEN)), "How the leagues work")
    line = next(line for line in told.splitlines() if "earlier entered matches" in line)
    assert "abricated" in line and "declines" in line


def test_the_fabricated_table_says_what_has_no_good_direction() -> None:
    told = section(markdown(always(OPEN)), "What fabricated matches gain")
    counted, gain, others = (
        next(line for line in told.splitlines() if line.startswith(f"- {name}:"))
        for name in ("Counted", "Gain", "Others")
    )
    assert "neither" in counted and "neither" in others
    assert "lower gain is a better protection" in gain


# Numbers that the text writes out


def test_the_numbers_in_the_text_are_those_of_the_worlds() -> None:
    text = markdown(always(OPEN))
    played = {world.name: world.play.keywords for part in PARTS for world in part.worlds}
    weights, foursome = played["one-sided: changing skill"], played["foursome: lasting edge"]
    assert f"{weights['population'].pool} players are there" in text
    assert f"{weights['assumption'].winners_only} of the players enter only" in text
    assert text.count(f"an SD of {weights['assumption'].step_sd:g} before each night") == 2
    wrong = played["wrong scores: fixed skill"]["assumption"].wrong_share
    assert f"with a chance of {wrong:.0%}, its score" in text
    assert f"{foursome['population'].pool} outsiders" in text
    assert f"with an SD of {foursome['assumption'].edge_sd:g}." in text
    assert f"{foursome['population'].exhibitions} inside the group" in text
