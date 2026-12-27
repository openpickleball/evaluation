# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of the study of the team weight, under results of every kind.

A sentence that is false, or that says more than the intervals show, is a defect here. The numbers
are worked out again from the rows of the leagues.
"""

import csv
import io
import re
from collections.abc import Callable
from dataclasses import replace
from functools import cache
from math import comb

import pytest
from small_team_weight import (
    Case,
    made_up,
    no_fit,
    only_offers,
    small_team_weight,
    with_fit,
)

from open_evaluation.simulations.weight_leagues import TRUE_WEIGHTS, WORLDS, skill_factor
from open_evaluation.simulations.weight_report import (
    BIAS,
    COVERAGE,
    CSV_NAMES,
    FIGURE,
    LEAGUES,
    NO_FIT,
    OFFERS,
    STRETCH,
    csv_files,
    markdown,
)
from open_evaluation.simulations.weight_study import Look, Rate, WeightResults
from open_evaluation.weight_fit import WeightFit

SECTIONS = [
    "The outcome",
    "What this study cannot say",
    "What was run",
    "Summary",
    "False alarms",
    "Repeated looks",
    "Finding a weight that is there",
    "How far the fit is off",
    "How often an interval has the true weight in it",
    "Leagues without a fit",
    "How compressed the ratings are",
    "How to run it",
    "Files",
]
NAMES = [world.name for world in WORLDS]
MATCHES = (400, 800, 1600, 3200, 6400)
HEADERS = ["400", "800", "1,600", "3,200", "6,400"]
HOLDS = "**The bar holds.**"
FAILS = "**The bar fails.**"


def section(text: str, heading: str) -> str:
    """The text under a heading, up to the next one of its level or above."""
    level, start = next(
        (len(found[1]), found.end())
        for found in re.finditer(r"^(#+) (.*)$", text, re.MULTILINE)
        if found[2] == heading
    )
    rest = text[start:]
    end = re.search(rf"^#{{1,{level}}} ", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


def tables(text: str) -> list[list[dict[str, str]]]:
    """Every table, as rows by the name of the column."""
    found = []
    for block in re.findall(r"(?:^\|.*\n)+", text + "\n", re.MULTILINE):
        header, _, *rows = (line.strip("| ").split(" | ") for line in block.splitlines())
        found.append([dict(zip(header, row, strict=True)) for row in rows])
    return found


def shares(rate: Rate) -> str:
    interval = rate.interval
    return f"{rate.share:.1%} [{interval.low:.1%}, {interval.high:.1%}]"


def signed(value: float) -> str:
    """A number that is shown as 0 has no sign."""
    text = f"{value:+.3f}"
    return text if float(text) else "0.000"


@cache
def mixed_results() -> WeightResults:
    return made_up()


@cache
def mixed_text() -> str:
    return markdown(mixed_results())


def looks_of(world: str, weight: str, size: int) -> list[Look]:
    return mixed_results().cells[world, weight, size]


def offered(looks: list[Look], by_date: bool = False) -> Rate:
    values = [look.offered_by_date if by_date else look.found.offered for look in looks]
    return Rate(sum(value is not None for value in values), len(values))


def any_offer(world: str, by_date: bool = False) -> Rate:
    looks = [look for size in MATCHES for look in looks_of(world, "0.50", size)]
    values = {look.league: False for look in looks} | {
        look.league: True
        for look in looks
        if (look.offered_by_date if by_date else look.found.offered) is not None
    }
    return Rate(sum(values.values()), len(values))


# The frame


def test_the_sections_stand_in_the_order_of_the_plan() -> None:
    assert re.findall(r"^## (.*)$", mixed_text(), re.MULTILINE) == SECTIONS


def test_the_top_says_that_no_result_is_a_reason_to_choose() -> None:
    top = section(mixed_text(), SECTIONS[0])
    assert "No simulated result is a reason to choose a candidate or a weight for real play." in top


def test_the_limits() -> None:
    text = section(mixed_text(), SECTIONS[1])
    for words in (
        "leagues that we made up",
        "Seven worlds are not all worlds",
        "one true weight for all teams",
        "120 players",
        "Only `v1`",
        "not separate confirmations",
        "not corrected",
        "105 cells",
        "reads 35 of them",
        "take longer than the 18 months",
        "can lie closer to 0.5 than the true one",
        "no ship verdict",
    ):
        assert words in text, words


def test_what_was_run() -> None:
    text = section(mixed_text(), SECTIONS[2])
    for words in (
        "openpickleball-engine 1.1.0",
        "parameter fingerprint",
        "Seed: 7.",
        "840 leagues",
        "The unrounded ends of the intervals decide every reading.",
        "0.50, 0.58 and 2/3",
        "400, 800, 1,600, 3,200 and 6,400",
        "fixed before the study was run",
    ):
        assert words in text, words
    (worlds,) = tables(text)
    assert [row["World"] for row in worlds] == [f"`{name}`" for name in NAMES]


# The outcome of the bar


def one_cell(case: Case) -> bool:
    if case.weight != "0.50":
        return True
    return case.league < (30 if (case.world, case.size) == ("changing skill", 800) else 10)


def test_the_bar_holds() -> None:
    top = section(
        markdown(only_offers(lambda case: case.weight != "0.50" or case.league < 9)), SECTIONS[0]
    )
    assert HOLDS in top and FAILS not in top
    assert "How often this rule offers a value by mistake has not been measured yet." in top
    # 9 of 200, for one fit and for five looks at the same leagues.
    assert top.count(shares(Rate(9, 200))) == 2
    assert "The warning on look-alikes stays" in top
    assert "found no world and size whose rate is clearly above 5%" in top
    assert "for five looks, each at double the matches of the one before" in top
    for rate, missed in ((8, 57), (10, 21), (12, 5)):
        assert f"{1 - chance(rate / 100):.0%}" == f"{missed}%"
        assert f"{rate}% is missed" in top or f"{rate}% with" in top
        assert f"{missed}%" in top
    assert not tables(top)


def test_the_bar_fails_in_one_cell() -> None:
    top = section(markdown(only_offers(one_cell)), SECTIONS[0])
    assert FAILS in top and HOLDS not in top
    assert "The whole interval of the measured rate is above the bar in:" in top
    assert "with a chance between 16% and 57%" in top
    assert "the maintainer is asked, and the bar is not changed" in top
    assert "Until the maintainer has decided, `fit-team-weight` offers no value for a plan" in top
    ((row,),) = tables(top)
    assert row == {
        "World": "`changing skill`",
        "Matches": "800",
        "Values offered": "30 of 200",
        "Rate": shares(Rate(30, 200)),
    }


def test_the_bar_fails_everywhere() -> None:
    top = section(markdown(only_offers(lambda case: True, leagues=20)), SECTIONS[0])
    (rows,) = tables(top)
    assert [(row["World"], row["Matches"]) for row in rows] == [
        (f"`{name}`", size) for name in NAMES for size in HEADERS
    ]


# The summary


def summary(results: WeightResults) -> dict[str, str]:
    """The first table of the summary."""
    rows = tables(section(markdown(results), "Summary"))[0]
    return {row["Question"]: row["Answer"] for row in rows}


ONE_FIT = "0.50: the highest rate of a false alarm for one fit"
FIVE_LOOKS = "0.50: the highest rate of a false alarm for five looks"


def test_the_summary_has_the_false_alarms_beside_the_findings() -> None:
    def offers(case: Case) -> bool:
        if case.weight == "0.50":
            # Other leagues at each size, so that five looks find more than one.
            first = MATCHES.index(case.size) * 7
            return case.world == "skewed skills" and first <= case.league < first + 7
        return case.size >= (3200 if case.weight == "0.58" else 800)

    found = summary(only_offers(offers))
    assert list(found) == [ONE_FIT, FIVE_LOOKS, "0.58", "2/3"]
    assert found[ONE_FIT] == (
        f"{shares(Rate(7, 200))} in `skewed skills` at 400, `skewed skills` at 800, "
        "`skewed skills` at 1,600, `skewed skills` at 3,200, `skewed skills` at 6,400"
    )
    assert found[FIVE_LOOKS] == f"{shares(Rate(35, 200))} in `skewed skills`"
    assert found["0.58"] == (
        "usually found at 3,200 and 6,400 matches; usually missed at 400, 800 and 1,600 matches"
    )
    assert found["2/3"] == (
        "usually found at 800, 1,600, 3,200 and 6,400 matches; usually missed at 400 matches"
    )


def test_the_summary_when_nothing_is_offered() -> None:
    found = summary(only_offers(lambda case: False))
    none = f"{shares(Rate(0, 200))} in every cell"
    assert (found[ONE_FIT], found[FIVE_LOOKS]) == (none, none.replace("cell", "world"))
    every = "usually missed at 400, 800, 1,600, 3,200 and 6,400 matches"
    assert found["0.58"] == found["2/3"] == every


def test_the_summary_when_no_size_is_settled() -> None:
    found = summary(only_offers(lambda case: case.league % 3 != 0))
    neither = "neither at 400, 800, 1,600, 3,200 and 6,400 matches"
    assert found["0.58"] == found["2/3"] == neither


def off_by(shift: Callable[[Case], float]) -> WeightResults:
    """Every fit is off by this and a little noise, and offered below 1."""

    def find(case: Case):
        fit = case.truth + shift(case) + 0.002 * (case.league % 5 - 2)
        found = with_fit(case, fit, (0.4, 0.9))
        # The offered values are off by twice as much.
        return replace(found, offered=round(fit + shift(case), 2), reason=None)

    return made_up(find, leagues=20)


STILL = "it is still there at 6,400 matches"


def test_a_bias_that_lasts_is_named_in_the_summary() -> None:
    cells = {("skewed skills", "2/3", 6400): 0.04, ("uneven noise", "0.58", 6400): -0.03}
    cells |= {("changing skill", "0.58", 3200): 0.09}
    text = section(
        markdown(off_by(lambda case: cells.get((case.world, case.weight, case.size), 0.0))),
        "Summary",
    )
    rows = tables(text)[1]
    assert [(r["World"], r["True weight"], r["Leagues"], r["Reading"]) for r in rows] == [
        ("`skewed skills`", "2/3", "20", "too high"),
        ("`uneven noise`", "0.58", "20", "too low"),
    ]
    assert rows[0]["Mean"].startswith("+0.040 [+0.0") and rows[1]["Mean"].startswith("-0.030 [-0.0")
    assert STILL in text


def test_a_summary_without_a_lasting_bias_says_so() -> None:
    text = section(markdown(off_by(lambda case: 0.0)), "Summary")
    assert len(tables(text)) == 1 and STILL not in text
    assert "At 6,400 matches the rule calls no mean of the fits too high or too low." in text


@pytest.mark.parametrize("missing", [0, 1, 3])
@pytest.mark.parametrize("unsettled", [0, 1, 18])
def test_a_summary_without_a_bias_says_what_it_does_not_know(unsettled: int, missing: int) -> None:
    order = [(name, weight) for name in NAMES for weight in TRUE_WEIGHTS]

    def find(case: Case) -> WeightFit:
        at = order.index((case.world, case.weight))
        if at < missing:
            return no_fit(case)
        far = 0.1 if at < missing + unsettled else 0.001
        return with_fit(case, case.truth + (far if case.league % 2 else -far), (0.4, 0.9))

    text = section(markdown(made_up(find, leagues=20)), "Summary")
    first = {0: "none is", 1: "1 is", 18: "18 are"}[unsettled]
    second = {
        0: "",
        1: " Another 1 does not exist, because no league had a fit there.",
        3: " Another 3 do not exist, because no league had a fit there.",
    }[missing]
    assert f'Of the 21 means, {first} "not settled".{second}\n' in text
    assert ("no league had a fit" in text) == (missing > 0)


def test_the_offered_values_have_a_mean_only_where_there_are_some() -> None:
    text = section(markdown(only_offers(lambda case: False, leagues=20)), "How far the fit is off")
    assert (
        "So wherever they have a mean there, it is above the truth, also for a perfect fit." in text
    )


# What stands beside the numbers


@pytest.mark.parametrize(
    "heading, words",
    [
        ("What was run", "stand for a weight of about 0.535 where the truth is 0.50"),
        ("What was run", "The size of the factor is our choice"),
        ("Summary", "in at least 5 of the 7 worlds"),
        ("Repeated looks", "exactly five looks, each at double the matches of the one before"),
        ("Repeated looks", "has this rate or a higher one"),
        ("How far the fit is off", "fewer than 20 leagues have a value"),
        ("How far the fit is off", "every offered value is above 0.5 by the rule itself"),
        ("How far the fit is off", "can move a mean toward the middle"),
        ("How far the fit is off", "can lie closer to 0.5 than the true one"),
        ("Leagues without a fit", "can move a mean toward the middle and change the coverage"),
        ("How compressed the ratings are", "a difference of 1 rating point under `v1` is 2.9"),
        ("How compressed the ratings are", "so all ratings start out compressed"),
    ],
)
def test_each_caveat_stands_in_its_section(heading: str, words: str) -> None:
    assert words in section(mixed_text(), heading)


def test_the_weight_that_compressed_ratings_stand_for_follows_from_the_factor() -> None:
    """Two partners 0.68 apart around 3.8, and two opponents at the mean."""
    lower, higher = (1 / skill_factor((skill + 3 * 3.8) / 4) for skill in (3.8 - 0.34, 3.8 + 0.34))
    assert f"{lower / (lower + higher):.3f}" == "0.535"


# The tables of each question


def test_the_false_alarms_of_each_cell() -> None:
    (rows,) = tables(section(mixed_text(), "False alarms"))
    assert [row["World"] for row in rows] == [f"`{name}`" for name in NAMES]
    shown = set()
    for name, row in zip(NAMES, rows, strict=True):
        for size, header in zip(MATCHES, HEADERS, strict=True):
            rate = offered(looks_of(name, "0.50", size))
            fails = " fails" if rate.interval.low > 0.05 else ""
            assert row[header] == shares(rate) + fails
            shown.add(row[header])
    assert len(shown) > 8 and any("fails" in cell for cell in shown)


def test_the_repeated_looks_stand_beside_one_fit_and_the_date_interval() -> None:
    (rows,) = tables(section(mixed_text(), "Repeated looks"))
    for name, row in zip(NAMES, rows, strict=True):
        cells = [
            max((offered(looks_of(name, "0.50", s), date) for s in MATCHES), key=lambda r: r.count)
            for date in (False, True)
        ]
        assert row == {
            "World": f"`{name}`",
            "One fit, highest": shares(cells[0]),
            "Five looks": shares(any_offer(name)),
            "One fit, highest, date interval": shares(cells[1]),
            "Five looks, date interval": shares(any_offer(name, True)),
        }


def test_the_findings_of_each_cell() -> None:
    text = section(mixed_text(), "Finding a weight that is there")
    for weight in ("0.58", "2/3"):
        rows, readings = tables(section(text, f"True weight {weight}"))
        for name, row in zip(NAMES, rows, strict=True):
            assert row == {"World": f"`{name}`"} | {
                header: shares(offered(looks_of(name, weight, size)))
                for size, header in zip(MATCHES, HEADERS, strict=True)
            }
        for size, header, row in zip(MATCHES, HEADERS, readings, strict=True):
            own = [offered(looks_of(name, weight, size)).interval for name in NAMES]
            above, below = sum(i.low > 0.8 for i in own), sum(i.high < 0.5 for i in own)
            reading = "neither"
            if above >= 5:
                reading = "usually found"
            elif below >= 5:
                reading = "usually missed"
            assert row == {
                "Matches": header,
                "Worlds above 80%": f"{above} of 7",
                "Worlds below 50%": f"{below} of 7",
                "Reading": reading,
            }


@pytest.mark.parametrize("weight", list(TRUE_WEIGHTS))
def test_the_bias_of_each_cell(weight: str) -> None:
    text = section(mixed_text(), "How far the fit is off")
    (rows,) = tables(section(text, f"Bias at a true weight of {weight}"))
    files = {
        (row["world"], row["matches"], row["of"]): row
        for row in rows_of(BIAS)
        if row["true_weight"] == weight
    }
    assert len(rows) == 35
    for at, row in enumerate(rows):
        name, size = NAMES[at // 5], MATCHES[at % 5]
        looks = looks_of(name, weight, size)
        fits = [look.found.fit for look in looks if look.found.fit is not None]
        values = [look.found.offered for look in looks if look.found.offered is not None]
        assert (row["World"], row["Matches"]) == (f"`{name}`", HEADERS[at % 5])
        assert (row["Fits"], row["Offered"]) == (str(len(fits)), str(len(values)))
        for kind, found, column in (
            ("all fits", fits, "Mean of the fits"),
            ("offered values", values, "Mean of the offered"),
        ):
            of_file = files[name, str(size), kind]
            assert int(of_file["leagues"]) == len(found)
            if not found:
                assert row[column] == "n/a" and of_file["mean"] == ""
                continue
            mean = sum(found) / len(found) - TRUE_WEIGHTS[weight]
            assert row[column].startswith(f"{signed(mean)} [")
            assert float(of_file["mean"]) == pytest.approx(mean, abs=1e-6)
            if len(found) > 1:
                low, high = float(of_file["low_95"]), float(of_file["high_95"])
                assert row[column].endswith(f"[{signed(low)}, {signed(high)}] {of_file['reading']}")
                assert low < mean < high
            else:
                assert row[column].endswith("[n/a] not settled")
        assert row["SD of the fits"] == f"{float(files[name, str(size), 'all fits']['sd']):.3f}"


@pytest.mark.parametrize("weight", list(TRUE_WEIGHTS))
def test_the_coverage_of_each_cell(weight: str) -> None:
    text = section(mixed_text(), "How often an interval has the true weight in it")
    (rows,) = tables(section(text, f"Coverage at a true weight of {weight}"))
    truth = {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}[weight]
    differ = 0
    assert len(rows) == 35
    for at, row in enumerate(rows):
        name, size = NAMES[at // 5], MATCHES[at % 5]
        assert (row["World"], row["Matches"]) == (f"`{name}`", HEADERS[at % 5])
        found = [look.found for look in looks_of(name, weight, size) if look.found.fit is not None]
        assert row["Intervals"] == str(len(found))
        for column, own in (
            ("Two-way", [one.two_way for one in found]),
            ("Date", [one.by_date for one in found]),
        ):
            rate = Rate(sum(i.low <= truth <= i.high for i in own), len(own))
            reading = "not told apart from 95%"
            if rate.interval.high < 0.95:
                reading = "covers less than 95%"
            elif rate.interval.low > 0.95:
                reading = "covers more than 95%"
            assert row[column] == f"{shares(rate)} {reading}"
        differ += row["Two-way"] != row["Date"]
    assert differ > 20


def test_the_leagues_without_a_fit_have_a_table_of_their_own() -> None:
    (rows,) = tables(section(mixed_text(), "Leagues without a fit"))
    expected = []
    for name in NAMES:
        for weight in TRUE_WEIGHTS:
            for size, header in zip(MATCHES, HEADERS, strict=True):
                reasons = [
                    look.found.reason
                    for look in looks_of(name, weight, size)
                    if look.found.fit is None
                ]
                if reasons:
                    expected.append(
                        {
                            "World": f"`{name}`",
                            "True weight": weight,
                            "Matches": header,
                            "Without a fit": f"{len(reasons)} of 40",
                            "Too few matches": "0",
                            "Losses that point to no weight": str(reasons.count("flat")),
                            "Best weight at an end of the grid": str(reasons.count("grid_end")),
                        }
                    )
    assert rows == expected and len(rows) > 40


def test_no_table_when_every_league_has_a_fit() -> None:
    text = section(markdown(off_by(lambda case: 0.0)), "Leagues without a fit")
    assert tables(text) == []
    assert "Every league had a fit at every size." in text


def test_the_ratings_of_each_cell() -> None:
    (rows,) = tables(section(mixed_text(), "How compressed the ratings are"))
    cells = [(name, weight) for name in NAMES for weight in TRUE_WEIGHTS]
    for (name, weight), row in zip(cells, rows, strict=True):
        expected = {"World": f"`{name}`", "True weight": weight}
        for size, header in zip(MATCHES, HEADERS, strict=True):
            looks = looks_of(name, weight, size)
            weak = sum(look.weaker for look in looks) / 40
            strong = sum(look.stronger for look in looks) / 40
            expected[header] = f"{weak:.2f} / {strong:.2f}"
        assert row == expected


# What the report says of the bar itself


def chance(rate: float) -> float:
    """That 17 or more of 200 leagues have a false alarm."""
    return sum(comb(200, k) * rate**k * (1 - rate) ** (200 - k) for k in range(17, 201))


def test_the_chances_of_the_bar_are_those_of_the_binomial_distribution() -> None:
    text = section(mixed_text(), "False alarms")
    one = chance(0.05)
    for words in (
        f"a chance of {one:.1%}",
        f"between {1 - (1 - one) ** 7:.0%} and {1 - (1 - one) ** 35:.0%}",
        "all 35 cells",
        f"8% fails with a chance of {chance(0.08):.0%}",
        f"10% with {chance(0.10):.0%}",
        f"12% with {chance(0.12):.0%}",
    ):
        assert words in text, words


# The files


def rows_of(name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(mixed_files()[name])))


@cache
def mixed_files() -> dict[str, str]:
    return csv_files(mixed_results())


def test_the_files_have_the_names_that_the_report_lists() -> None:
    assert tuple(mixed_files()) == CSV_NAMES
    listed = re.findall(r"^- `([a-z-]+\.csv)`:", section(mixed_text(), "Files"), re.MULTILINE)
    assert tuple(listed) == CSV_NAMES
    assert re.findall(r"!\[[^\]]+\]\(([^)]+)\)", mixed_text()) == [FIGURE]


def test_every_rate_can_be_worked_out_from_the_file_of_the_leagues() -> None:
    """The simplest reader of the files: text in, counts out."""
    leagues = rows_of(LEAGUES)
    assert len(leagues) == 105 * 40
    column = {"two-way": "offered", "date": "offered_by_date"}
    for row in rows_of(OFFERS):
        own = [
            one
            for one in leagues
            if (one["world"], one["true_weight"]) == (row["world"], row["true_weight"])
            and row["matches"] in (one["matches"], "any")
        ]
        hit = {one["league"] for one in own if one[column[row["interval"]]]}
        assert (int(row["offered"]), int(row["leagues"])) == (len(hit), 40)
        rate = Rate(len(hit), 40)
        assert [float(row[name]) for name in ("rate", "low_95", "high_95")] == pytest.approx(
            [rate.share, rate.interval.low, rate.interval.high], abs=1e-6
        )
    questions = [(row["question"], row["matches"] == "any") for row in rows_of(OFFERS)]
    assert {pair: questions.count(pair) for pair in questions} == {
        ("a", False): 70,
        ("b", True): 14,
        ("c", False): 140,
    }


def test_every_coverage_can_be_worked_out_from_the_file_of_the_leagues() -> None:
    truth = {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}
    ends = {"two-way": ("two_way_low", "two_way_high"), "date": ("date_low", "date_high")}
    leagues = rows_of(LEAGUES)
    found = rows_of(COVERAGE)
    assert len(found) == 210
    for row in found:
        low, high = ends[row["interval"]]
        own = [
            one
            for one in leagues
            if all(one[name] == row[name] for name in ("world", "true_weight", "matches"))
            and one[low]
        ]
        inside = [o for o in own if float(o[low]) <= truth[row["true_weight"]] <= float(o[high])]
        assert (int(row["covered"]), int(row["leagues"])) == (len(inside), len(own))


def test_the_row_of_a_league() -> None:
    results = mixed_results()
    for look, row in zip(results.looks, rows_of(LEAGUES), strict=True):
        found = look.found
        assert (row["world"], row["true_weight"]) == (look.world, look.weight)
        assert (row["league"], row["matches"]) == (str(look.league), str(look.size))
        assert (row["scored"], row["dates"]) == (str(found.matches), str(found.dates))
        assert row["reason"] == (found.reason or "")
        ends = [
            None if interval is None else getattr(interval, end)
            for interval in (found.two_way, found.by_date)
            for end in ("low", "high")
        ]
        values = [found.best, found.fit, *ends, found.offered, look.offered_by_date]
        values += [look.weaker, look.stronger]
        names = ["best", "fit", "two_way_low", "two_way_high", "date_low", "date_high"]
        names += ["offered", "offered_by_date", "weaker_half", "stronger_half"]
        for name, value in zip(names, values, strict=True):
            if value is None:
                assert row[name] == ""
            else:
                assert float(row[name]) == pytest.approx(value, abs=1e-9)


def test_the_files_of_the_leagues_without_a_fit_and_of_the_ratings() -> None:
    for row in rows_of(NO_FIT):
        looks = looks_of(row["world"], row["true_weight"], int(row["matches"]))
        reasons = [look.found.reason for look in looks if look.found.fit is None]
        assert (int(row["leagues"]), int(row["without_fit"])) == (40, len(reasons))
        for reason in ("too_few_matches", "flat", "grid_end"):
            assert int(row[reason]) == reasons.count(reason)
    for row in rows_of(STRETCH):
        looks = looks_of(row["world"], row["true_weight"], int(row["matches"]))
        slopes = [look.weaker if row["half"] == "weaker" else look.stronger for look in looks]
        mean = sum(slopes) / 40
        assert float(row["mean"]) == pytest.approx(mean, abs=1e-6)
        assert float(row["low_95"]) < mean < float(row["high_95"])
    assert (len(rows_of(NO_FIT)), len(rows_of(STRETCH))) == (105, 210)


# Results of every kind


KINDS: dict[str, Callable[[], WeightResults]] = {
    "a tiny run": small_team_weight,
    "something of everything": mixed_results,
    "nothing offered": lambda: only_offers(lambda case: False, leagues=20),
    "everything offered": lambda: only_offers(lambda case: True, leagues=20),
    "one cell fails": lambda: only_offers(one_cell),
    "no fit at all": lambda: made_up(no_fit, leagues=3),
    "every fit too high at the end": lambda: off_by(
        lambda case: 0.05 if case.size == 6400 else 0.0
    ),
    "nothing settled": lambda: made_up(
        lambda case: with_fit(case, case.truth + (0.2 if case.league else -0.2), (0.4, 0.8)),
        leagues=2,
    ),
    "one offer in a cell": lambda: only_offers(lambda case: case.league == 3, leagues=20),
}


@pytest.mark.parametrize("kind", KINDS)
def test_the_report_of_every_kind_of_result(kind: str) -> None:
    text = markdown(KINDS[kind]())
    assert re.findall(r"^## (.*)$", text, re.MULTILINE) == SECTIONS
    assert (HOLDS in text) != (FAILS in text)
    assert "None" not in text and "nan" not in text
    assert text.isascii(), "a dash or another sign that the reports do not use"
    # A minus before a number that is shown as 0 means nothing.
    assert not re.search(r"-0\.0+(?!\d)", text)
    paragraphs = [block for block in text.split("\n\n") if not block.startswith(("|", "-", "#"))]
    assert max(len(block.split()) for block in paragraphs) <= 75


def test_too_high_at_the_end_is_named_for_each_world_and_weight() -> None:
    text = section(markdown(KINDS["every fit too high at the end"]()), "Summary")
    rows = tables(text)[1]
    assert {(row["World"], row["True weight"]) for row in rows} == {
        (f"`{name}`", weight) for name in NAMES for weight in TRUE_WEIGHTS
    }
