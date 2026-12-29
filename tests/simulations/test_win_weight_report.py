# SPDX-License-Identifier: AGPL-3.0-or-later
"""The report of the study of win_weight and bridges, under results of every kind.

A sentence that is false, or that says more than the intervals show, is a defect here.
"""

import csv
import io
import re
from collections.abc import Callable
from dataclasses import replace

import pytest
from small_win_weight import (
    ABOVE,
    BELOW,
    OPEN,
    WITHIN,
    distinct,
    interval,
    made_up,
    small_win_weight,
)

from open_evaluation.intervals import Interval
from open_evaluation.simulations import win_weight_study as study
from open_evaluation.simulations.pool_leagues import Way
from open_evaluation.simulations.win_weight_report import (
    BRIDGE_COUNTS,
    CLAMPED,
    COMPARISONS,
    CONNECTED,
    CSV_NAMES,
    CURVES,
    FITS,
    ONE_MATCH,
    OUTCOMES,
    SCORES,
    THROWING,
    csv_files,
    markdown,
)
from open_evaluation.simulations.win_weight_study import (
    BRIDGES,
    PRESENT,
    WIN_WEIGHT,
    ContrastRow,
    WinWeightResults,
    measures_of,
)

SECTIONS = [
    "What this study cannot say",
    "What was run",
    "The outcomes",
    "`win_weight`",
    "Bridge weights",
    "The fits",
    "How to run it",
    "Files",
]
LEGEND = "(E): needs an approved exception (`METHOD.md`, section 10)."
MARKED = [own.name for own in (*study.WIN_SETTINGS, *study.BRIDGE_SETTINGS) if own.exception]
KINDS: dict[str, Callable[[ContrastRow], Interval]] = {
    "better": lambda row: ABOVE,
    "worse": lambda row: BELOW,
    "no material difference": lambda row: WITHIN,
    "not settled": lambda row: OPEN,
}
GAP = "gap error between the pools"
BRIER = "Brier score, own a"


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


def plain(cell: str) -> str:
    """The name of a setting or a world without the marks around it."""
    return cell.replace(" (E)", "").strip("`*")


def shown(value: float, digits: int) -> str:
    return f"{value:+.{digits}f}"


DIGITS = {0.001: 5, 0.002: 5, 0.005: 5, 0.01: 4, 0.03: 4, 0.05: 4}


# The frame


def test_the_sections_stand_in_the_order_of_the_plan() -> None:
    text = markdown(made_up())
    assert re.findall(r"^## (.*)$", text, re.MULTILINE) == SECTIONS


def test_the_limits_come_first() -> None:
    text = section(markdown(made_up()), SECTIONS[0]).lower()
    for words in (
        "leagues that we made up",
        "by construction",
        "not one in the real world",
        "share their random draws",
        "no ship verdict",
        "without an approved exception",
        *MARKED,
    ):
        assert words in text, words


def test_what_was_run_comes_from_the_results() -> None:
    text = section(markdown(made_up()), SECTIONS[1])
    for words in (
        "Seed: 7.",
        "Leagues in each world: 500.",
        "Leagues 0 to 99 are the tuning",
        "Leagues 100 to 499 are the test",
        "every other number from the simulation comes from them",
        "The table of one match and `one-match.csv` come from the engine alone",
        "2,128",
        "openpickleball-engine 1.2.0",
        "f9149f3c38a01efc",
        "fixed before the study was run",
    ):
        assert words in text, words
    parts, bars = tables(text)
    assert [list(row.values()) for row in parts] == [
        ["`win_weight`", "8", "9", "1,192"],
        ["`bridges`", "10", "10", "936"],
    ]
    every = {m for part in study.PARTS for w in part.worlds for m in measures_of(w)}
    assert {(row["Measure"], float(row["Bar"]), row["Better when"]) for row in bars} == {
        (m.name, m.bar, "higher" if m.higher else "lower") for m in every
    }


@pytest.mark.parametrize("choose", [*KINDS.values(), distinct()], ids=[*KINDS, "mixed"])
@pytest.mark.parametrize("median", [None, 0.0])
def test_no_result_leaves_a_hole_or_an_odd_character(choose, median: float | None) -> None:
    results = made_up(
        choose,
        median=median,
        never=1.0 if median is None else 0.0,
        score=(lambda row: 0.0) if median is None else None,
        fit=lambda row: replace(row, a_at_bound=True, slope=None, usable=False),
    )
    results = replace(results, links=[replace(row, median=median) for row in results.links])
    text = markdown(results)
    assert not re.search(r"\b(None|nan|inf)\b", text)
    assert text.isascii()
    for line in text.splitlines():
        assert line.count("**") % 2 == 0 and line.count("`") % 2 == 0
    for block in re.findall(r"(?:^\|.*\n)+", text, re.MULTILINE):
        assert len({line.count("|") for line in block.splitlines()}) == 1
    assert ("none (100.0% never)" in text) == (median is None)
    assert ("none got there" in text) == (median is None)
    assert not re.search(r"[+-]0\.0+(?![0-9])", text)
    for content in csv_files(results).values():
        assert not re.search(r"\b(None|nan|inf)\b", content)


def test_every_setting_that_needs_an_exception_is_marked_wherever_it_stands() -> None:
    both = made_up(lambda row: ABOVE if "Brier" in row.measure or row.measure == GAP else WITHIN)
    for results in (both, small_win_weight()):
        text = markdown(results)
        for name in MARKED:
            assert text.count(f"`{name}`") == text.count(f"`{name}` (E)") > 0
        for own in (*study.WIN_SETTINGS, *study.BRIDGE_SETTINGS):
            if not own.exception:
                assert f"`{own.name}` (E)" not in text
        blocks = text.split("\n\n")
        for block, after in zip(blocks, blocks[1:], strict=False):
            if "(E)" in block and block != LEGEND and "it has the mark" not in block:
                assert LEGEND in (block if not block.startswith("|") else after), block[:200]


# The outcomes


def decided(results: WinWeightResults) -> tuple[dict[str, dict[str, str]], str]:
    text = section(markdown(results), "The outcomes")
    first = tables(text)[0]
    return {plain(row["Setting"]): row for row in first}, text


def test_every_setting_of_the_rule_has_its_outcome_in_one_table() -> None:
    def choose(row: ContrastRow) -> Interval:
        if row.setting == "win_weight 0.05" and row.measure == BRIER:
            return ABOVE
        if row.setting == "win_weight 0.50" and row.measure == "log loss, own a":
            return BELOW
        if row.setting == "bridges x2" and row.measure == GAP:
            return ABOVE
        if row.setting == "bridges x3" and row.measure == GAP:
            return OPEN if row.world == "one a night" else ABOVE
        return OPEN if row.setting == "win_weight 1.00" else WITHIN

    rows, text = decided(made_up(choose))
    assert {name: plain(row["Outcome"]) for name, row in rows.items()} == {
        "win_weight 0.05": "points toward a trial",
        "win_weight 0.10": "undecided",
        "win_weight 0.20": "undecided",
        "win_weight 0.30": "undecided",
        "win_weight 0.50": "points away",
        "win_weight 1.00": "undecided",
        "bridges x1.5": "points away",
        "bridges x2": "points toward a trial",
        "bridges x3": "points toward a trial",
    }
    assert rows["win_weight 1.00"]["Verdicts that are not settled"] == "149 of 149"
    assert rows["bridges x3"]["Verdicts that are not settled"] == "2 of 84"
    assert "3 of the 9 settings tried" in text
    assert "`win_weight 0.05`, `bridges x2` (E), `bridges x3` (E)" in text
    _, win, bridge = tables(text)
    by_name = {plain(row["Setting"]): row for row in (*win, *bridge)}
    assert by_name["win_weight 0.05"]["Worlds that count, accuracy route"] == f"{BRIER} in 8 of 8"
    assert by_name["win_weight 0.50"]["Points away"] == "log loss, own a in 8 of 8"
    assert by_name["bridges x3"]["Better than at present"] == f"{GAP} in 7 of 8"
    assert by_name["bridges x1.5"]["Points away"] == (
        f"{GAP}, worse or no material difference in 8 of 8"
    )
    assert "both hold" not in text


def test_too_little_that_is_settled_is_no_evidence_against_a_weight_for_bridges() -> None:
    rows, text = decided(made_up(lambda row: OPEN))
    assert {plain(row["Outcome"]) for row in rows.values()} == {"undecided"}
    assert "counts neither for nor against a setting" in text
    rule = [line for line in text.splitlines() if line.startswith("- **points away**")][1]
    assert "better than at present in no linked world" in rule
    assert "worse or shows no material difference in at least 4" in rule
    assert "or one measure is worse than at present in at least 4" in rule


def test_the_report_says_so_when_a_setting_is_more_accurate_and_throwing_pays_more() -> None:
    def choose(row: ContrastRow) -> Interval:
        if row.setting == "win_weight 0.20" and row.measure == BRIER:
            return ABOVE
        if row.setting == "win_weight 0.20" and row.measure.startswith("lose 9-11: drop"):
            return BELOW
        linked = [world.name for world in BRIDGES.worlds]
        if row.setting == "bridges x2" and row.measure == GAP:
            return ABOVE if linked.index(row.world) < 4 else BELOW
        return WITHIN

    rows, text = decided(made_up(choose))
    assert plain(rows["win_weight 0.20"]["Outcome"]) == "undecided"
    assert plain(rows["bridges x2"]["Outcome"]) == "undecided"
    win, bridge = re.findall(r"^For `.*both hold.*$", text, re.MULTILINE)
    assert win.startswith("For `win_weight 0.20` (E)")
    assert "It is more accurate, but a way to throw matches pays more." in win
    assert f"For a trial: {BRIER} in 8 of 8. Against it: lose 9-11: drop per" in win
    assert bridge.startswith("For `bridges x2` (E)")
    assert f"Against it: {GAP} in 4 of 8." in bridge
    assert "0 of the 9 settings tried" in text


def test_a_route_that_only_k_closes_is_named() -> None:
    def choose(row: ContrastRow) -> Interval:
        own = row.setting in ("win_weight 0.10", "K x1.2") and row.measure == BRIER
        return ABOVE if own else WITHIN

    _, win, _ = tables(decided(made_up(choose))[1])
    column = "A route that only the K controls close"
    both = f"{BRIER}: better in 8 of 8, a K control better too in 8 of those 8"
    assert {plain(row["Setting"]): row[column] for row in win} == {
        name: both if name == "win_weight 0.10" else "nothing" for name in study.WIN_WEIGHTS
    }


def test_the_worlds_in_which_a_k_control_does_the_same_are_counted() -> None:
    names = [world.name for world in WIN_WEIGHT.worlds]

    def choose(row: ContrastRow) -> Interval:
        if row.part != "win_weight" or row.measure != BRIER:
            return WITHIN
        better = {"win_weight 0.10": names[:6], "K x0.8": names[:1], "K x1.2": names[4:]}
        return ABOVE if row.world in better.get(row.setting, []) else WITHIN

    results = made_up(choose)
    rows, text = decided(results)
    assert plain(rows["win_weight 0.10"]["Outcome"]) == "undecided"
    # One of the six by the first control, and two by the second.
    both = f"{BRIER}: better in 6 of 8, a K control better too in 3 of those 6"
    assert both in text
    assert "does the same there" not in text
    row = next(row for row in rows_of(results, OUTCOMES) if row["setting"] == "win_weight 0.10")
    assert row["closed_by_k_controls_only"] == both


def test_a_tanking_route_that_holds_is_not_named_as_closed_by_k() -> None:
    drop = "lose 9-11: drop per thrown match, own stretch"
    after = "lose 0-11: mean gap afterwards, own stretch"
    better = {("win_weight 0.10", drop), ("win_weight 0.10", after), ("K x1.2", after)}
    results = made_up(lambda row: ABOVE if (row.setting, row.measure) in better else WITHIN)
    rows, text = decided(results)
    assert plain(rows["win_weight 0.10"]["Outcome"]) == "points toward a trial"
    _, win, _ = tables(text)
    row = next(row for row in win if plain(row["Setting"]) == "win_weight 0.10")
    assert row["A route that only the K controls close"] == "nothing"
    row = next(row for row in rows_of(results, OUTCOMES) if row["setting"] == "win_weight 0.10")
    assert row["closed_by_k_controls_only"] == ""


def test_a_gap_error_that_is_worse_somewhere_is_named_without_closing_the_way() -> None:
    linked = [world.name for world in BRIDGES.worlds]

    def choose(row: ContrastRow) -> Interval:
        if row.setting != "bridges x2":
            return WITHIN
        if row.measure == "rating error in the group" and row.world == "larger group":
            return BELOW
        if row.measure == GAP:
            return BELOW if linked.index(row.world) < 2 else ABOVE
        return WITHIN

    results = made_up(choose)
    _, _, bridge = tables(decided(results)[1])
    row = next(row for row in bridge if plain(row["Setting"]) == "bridges x2")
    both = f"{GAP} in 2 of 8; rating error in the group in 1 of 8"
    assert row["Worse in any world"] == both
    text = decided(results)[1]
    assert f"A {GAP} that is worse in up to 3 linked worlds does not by itself" in text
    assert "From 4 worlds on it is a reason for" in text
    row = next(row for row in rows_of(results, OUTCOMES) if row["setting"] == "bridges x2")
    assert row["worse_somewhere"] == both


def test_the_fed_player_stands_beside_the_gain_in_the_gap() -> None:
    results = made_up(distinct())
    text = markdown(results)
    fed = {
        (
            row.setting,
            row.measure,
        ): f"{shown(row.corrected.estimate, 4 if 'mean' in row.measure else 5)} {row.verdict}"
        for row in results.contrasts
        if row.world == "fed wins" and row.against == PRESENT
    }
    outcome = tables(section(text, "The outcomes"))[2]
    gains = tables(section(section(text, "Bridge weights"), "Gains and prices together"))[0]
    assert len(outcome) == 3 and len(gains) == 9
    for row in (*outcome, *gains):
        for measure in ("gain per fed match", "mean gain afterwards"):
            assert row[f"`fed wins`: {measure}"] == fed[plain(row["Setting"]), measure]


def test_what_decided_a_win_weight_stands_in_its_own_column() -> None:
    gap = "win only 11-9: mean gap afterwards, own stretch"

    def choose(row: ContrastRow) -> Interval:
        if row.setting != "win_weight 0.30":
            return WITHIN
        at = [world.name for world in WIN_WEIGHT.worlds].index(row.world)
        if row.measure == gap:
            return ABOVE if at < 6 else WITHIN
        if row.measure == "log loss, present a":
            return BELOW if at < 4 else WITHIN
        if row.measure == "rank correlation":
            return BELOW if at == 1 else WITHIN
        return WITHIN

    _, win, _ = tables(decided(made_up(choose))[1])
    row = next(row for row in win if plain(row["Setting"]) == "win_weight 0.30")
    assert row == {
        "Setting": "`win_weight 0.30` (E)",
        "Outcome": "points away",
        "Worlds that count, accuracy route": f"{BRIER} in 0 of 8",
        "Worlds that count, best of the tanking route": f"{gap} in 6 of 8",
        "Worse in any world": "log loss, present a in 4 of 8; rank correlation in 1 of 7",
        "Points away": "log loss, present a in 4 of 8",
        "A route that only the K controls close": "nothing",
    }


# The tables of each world


@pytest.mark.parametrize("part", study.PARTS, ids=lambda part: part.name)
def test_every_comparison_stands_in_its_own_cell(part: study.Part) -> None:
    results = made_up(distinct())
    text = markdown(results)
    whole = section(text, "`win_weight`" if part is WIN_WEIGHT else "Bridge weights")
    scores = {(r.part, r.world, r.setting, r.measure): r.score for r in results.scores}
    cells = {}
    for world in part.worlds:
        for rows in tables(section(whole, f"In `{world.name}`")):
            for row in rows:
                way = f"{row['Way to throw']}: " if "Way to throw" in row else ""
                against = plain(row.get("Compared with", PRESENT))
                for name, cell in row.items():
                    if name not in ("Way to throw", "Setting", "Compared with"):
                        key = (world.name, plain(row["Setting"]), against, way + name)
                        assert key not in cells
                        cells[key] = cell
    bars = {m.name: (m.bar, m.higher) for w in part.worlds for m in measures_of(w)}
    seen = 0
    for row in results.contrasts:
        if row.part == part.name:
            digits = DIGITS[bars[row.measure][0]]
            expected = f"{shown(row.corrected.estimate, digits)} {row.verdict}"
            key = (row.world, row.setting, row.against, row.measure)
            assert cells.pop(key) == expected, key
            seen += 1
    assert seen == study.comparisons_in([part])
    # What is left are the scores of the present setting, and what has no verdict.
    for (world, setting, against, name), cell in cells.items():
        score = scores[part.name, world, setting, name]
        if name.endswith("loss of the partners"):
            assert cell == shown(score, 4)
        elif setting == PRESENT:
            assert cell == f"{score:.{DIGITS[bars[name][0]]}f}", (world, name)
            assert against in (PRESENT, "its own scores")
        else:
            assert world == "closing skill"
            difference = scores[part.name, world, PRESENT, name] - score
            if name == "rank correlation":
                difference = -difference
            assert cell == f"{shown(difference, 4)} (no verdict)"


def four(verdicts: list[str]) -> str:
    """How many are better, worse, without a material difference and not settled."""
    return " / ".join(str(verdicts.count(kind)) for kind in KINDS)


def tally(results: WinWeightResults, setting: str, measure: str, against: str = PRESENT) -> str:
    return four(
        [
            str(row.verdict)
            for row in results.contrasts
            if (row.setting, row.measure, row.against) == (setting, measure, against)
            and row.world != "loose pool"
        ]
    )


def test_the_gains_and_the_prices_are_counted_over_the_worlds() -> None:
    results = made_up(distinct())
    text = markdown(results)
    gains = section(section(text, "`win_weight`"), "Gains and prices together")
    order = "better / worse / no material difference / not settled"
    assert order in gains
    assert "What follows from the formula" in gains  # where a smaller drop is explained
    honest, throwing, one = tables(gains)
    assert len(honest[0]) == 5 and len(throwing[0]) == 7
    for rows in (honest, throwing):
        assert [plain(row["Setting"]) for row in rows] == [name for name, _ in WIN_WEIGHT.contrasts]
        for row in rows:
            for name, cell in row.items():
                if name != "Setting":
                    assert cell == tally(results, plain(row["Setting"]), name)
                    worlds = 7 if name.startswith("ra") else 8
                    assert sum(map(int, cell.split(" / "))) == worlds
    contrasts = {(r.world, r.setting, r.measure): r for r in results.contrasts}
    scores = {(r.world, r.setting, r.measure): r.score for r in results.scores}
    for row in one:
        setting = plain(row.pop("Setting"))
        for name, cell in row.items():
            if name.endswith("partners"):
                assert cell == shown(scores["as league", setting, name], 4)
            elif setting == PRESENT:
                assert cell == "0"
            else:
                own = contrasts["as league", setting, name]
                digits = 4 if "error" in name else 5
                assert cell == f"{shown(own.corrected.estimate, digits)} {own.verdict}"
    gains = section(section(text, "Bridge weights"), "Gains and prices together")
    assert order in gains
    present, control = tables(gains)
    linked = [measure.name for measure in study.LINKED_MEASURES if "present" not in measure.name]
    for row in present:
        setting = plain(row["Setting"])
        for name in linked:
            assert row[name] == tally(results, setting, name)
        found = {
            m.name: str(contrasts_of(results, "loose pool", setting, m.name).verdict)
            for m in study.LOOSE_MEASURES
        }
        worse = "; ".join(name for name, verdict in found.items() if verdict == "worse")
        assert row["Loose pool"] == four(list(found.values())) + (
            f" (worse: {worse})" if worse else ""
        )
    assert any("worse:" in row["Loose pool"] for row in present)
    for row in control:
        setting, against = plain(row["Setting"]), plain(row["Control"])
        assert against == setting.replace("bridges", "elsewhere")
        for name in linked:
            assert row[name] == tally(results, setting, name, against)


def contrasts_of(results: WinWeightResults, world: str, setting: str, measure: str) -> ContrastRow:
    return next(
        row
        for row in results.contrasts
        if (row.world, row.setting, row.measure, row.against) == (world, setting, measure, PRESENT)
    )


# The information


def test_one_match_costs_what_the_plan_says() -> None:
    results = made_up()
    text = section(markdown(results), "What follows from the formula")
    rows, lost = tables(text)
    found = {plain(row["Setting"]): list(row.values())[1:] for row in rows}
    assert found == {
        "present": ["-0.5000", "-0.0500", "+0.0500", "+0.5000"],
        "win_weight 0.05": ["-0.5000", "-0.0725", "+0.0725", "+0.5000"],
        "win_weight 0.10": ["-0.5000", "-0.0950", "+0.0950", "+0.5000"],
        "win_weight 0.20": ["-0.5000", "-0.1400", "+0.1400", "+0.5000"],
        "win_weight 0.30": ["-0.5000", "-0.1850", "+0.1850", "+0.5000"],
        "win_weight 0.50": ["-0.5000", "-0.2750", "+0.2750", "+0.5000"],
        "win_weight 1.00": ["-0.5000", "-0.5000", "+0.5000", "+0.5000"],
    }
    assert "follows from the formula" in text and "no finding of the simulation" in text
    assert "divided by the setting's own stretch" in text
    assert "because the ratings spread out more" in text
    scores = {(r.world, r.setting, r.measure): r.score for r in results.scores}
    fits = {(r.world, r.setting): r for r in results.fits if r.part == "win_weight"}
    assert [plain(row["Setting"]) for row in lost] == [own.name for own in WIN_WEIGHT.settings]
    for row in lost:
        world, setting = "as league", plain(row["Setting"])
        drop = "lose 0-11: drop per thrown match"
        assert list(row.values())[1:] == [
            shown(scores[world, setting, f"{drop} in rating points"], 4),
            f"{fits[world, setting].b:.3f}",
            shown(scores[world, setting, f"{drop}, own stretch"], 4),
            shown(scores[world, setting, f"{drop}, present stretch"], 4),
        ]


def test_the_change_of_one_match_is_the_unrounded_one() -> None:
    # A new player has the largest K, and a league match a weight of 0.9.
    largest = study.BASE.cfg.k_max * 0.9
    rows = rows_of(small_win_weight(), ONE_MATCH)
    assert len(rows) == 28
    for row in rows:
        own, other = map(int, row["score"].split("-"))
        weight = study.WIN_WEIGHTS.get(row["setting"], 0.0)
        surprise = (1 - weight) * own / (own + other) + weight * (own > other) - 0.5
        assert float(row["result_minus_expected"]) == pytest.approx(surprise, abs=6e-7)
        assert float(row["rating_change"]) == pytest.approx(largest * surprise, abs=6e-7)


def test_ratings_at_the_end_of_the_range_are_shown_for_every_world_and_setting() -> None:
    results = made_up()
    text = markdown(results)
    shares = {(row.part, row.world, row.setting): row.share for row in results.clamped}
    for part, heading in ((WIN_WEIGHT, "`win_weight`"), (BRIDGES, "Bridge weights")):
        own = section(section(text, heading), "Ratings held at the end of the range")
        assert "from 2 to 8" in own and "also depend on where that end is" in own
        (rows,) = tables(own)
        assert [plain(row["World"]) for row in rows] == [world.name for world in part.worlds]
        for row in rows:
            world = plain(row.pop("World"))
            assert [plain(name) for name in row] == [setting.name for setting in part.settings]
            for name, cell in row.items():
                assert cell == f"{shares[part.name, world, plain(name)]:.1%}"
    rows = rows_of(results, CLAMPED)
    assert [(r["part"], r["world"], r["setting"]) for r in rows] == list(shares)
    assert [float(r["share_of_leagues"]) for r in rows] == pytest.approx(
        list(shares.values()), abs=6e-7
    )
    assert [r["needs_exception"] == "yes" for r in rows] == [r["setting"] in MARKED for r in rows]


def test_the_adapting_thrower_picks_the_largest_drop() -> None:
    drops = {"lose 0-11": 0.02, "lose 9-11": 0.03, "win only 11-9": 0.01}

    def score(row: study.ScoreRow) -> float:
        way, _, rest = row.measure.partition(": ")
        if rest != "drop per thrown match, own stretch":
            return 9.0
        if (row.world, row.setting) == ("coasting", "K x1.2"):
            return -drops[way]
        if row.setting == "win_weight 1.00":
            return 0.04
        return drops[way]

    results = made_up(score=score)
    text = section(markdown(results), "The way that an adapting thrower would pick")
    (rows,) = tables(text)
    assert [plain(row["World"]) for row in rows] == [world.name for world in WIN_WEIGHT.worlds]
    for row in rows:
        assert row["`present`"] == "lose 9-11 (+0.0300)"
        # Every way of a tie.
        ways = "lose 0-11, lose 9-11, win only 11-9"
        assert row["`win_weight 1.00` (E)"] == f"{ways} (+0.0400)"
        least = row["World"] == "`coasting`"
        assert row["`K x1.2`"] == ("win only 11-9 (-0.0100)" if least else "lose 9-11 (+0.0300)")
    picked = [row for row in rows_of(results, THROWING) if row["largest_drop"] == "yes"]
    assert len(picked) == 8 * 8 + 8 * 3
    assert {row["way"] for row in picked if row["setting"] == "win_weight 0.10"} == {"lose 9-11"}


def test_the_recoveries_the_bias_and_the_points_stand_under_their_setting() -> None:
    results = made_up()
    text = section(markdown(results), "`win_weight`")
    (rows,) = tables(section(text, "Matches to recover"))
    found = {(r.world, str(r.way), r.setting): r for r in results.recovered}
    assert len(rows) == 24
    for row in rows:
        world, way = plain(row.pop("World")), row.pop("Way to throw")
        for name, cell in row.items():
            assert cell == f"{found[world, way, plain(name)].median:g} (12.5% never)"
    bias, points = tables(section(text, "Favourites, and the drop in rating points"))
    scores = {(r.world, r.setting, r.measure): r.score for r in results.scores}
    for row in bias:
        world = plain(row.pop("World"))
        for name, cell in row.items():
            assert cell == shown(scores[world, plain(name), study.BIAS], 4)
    for row in points:
        world, way = plain(row.pop("World")), Way(row.pop("Way to throw"))
        for name, cell in row.items():
            assert cell == shown(scores[world, plain(name), study.points_drop(way)], 4)


def test_the_counts_of_bridges_and_the_extra_weight_stand_in_their_world() -> None:
    results = made_up()
    text = section(section(markdown(results), "Bridge weights"), "How often the rule applies")
    flags, extra = tables(text)
    flagged = {(r.world, str(r.place), r.first): r.flagged for r in results.flagged}
    assert len(flags) == 20
    for row in flags:
        for first in range(1, 41, 5):
            share = flagged[plain(row["World"]), row["Matches"], first] / 1000
            assert row[f"Nights {first} to {first + 4}"] == f"{share:.1%}"
    weights = {(r.world, r.setting): r for r in results.extra}
    assert len(extra) == 30
    for row in extra:
        world, what = plain(row.pop("World")), row.pop("What")
        assert len(row) == 9
        for name, cell in row.items():
            own = weights[world, plain(name)]
            assert (
                cell
                == {
                    "weight across the pools": f"{own.across:.4f}",
                    "weight inside a pool": f"{own.inside:.4f}",
                    "bridges not paid back": f"{own.owed:.4f}" if "elsewhere" in name else "-",
                }[what]
            )
    empty = [replace(row, matches=0, flagged=0) for row in results.flagged]
    text = markdown(replace(results, flagged=empty))
    assert tables(section(text, "How often the rule applies"))[0][0]["Nights 1 to 5"] == "none"


def test_no_match_needed_means_that_the_isolated_group_was_already_connected() -> None:
    results = made_up()
    text = section(markdown(results), "When the engine calls the group connected")
    assert (
        "0 cross-pool matches means that the engine already called the isolated group connected"
        in text
    )
    (rows,) = tables(text)
    assert [list(row.values()) for row in rows[:3]] == [
        ["`three a night`", "0.0%", "0", "0.0%"],
        ["`one a night`", "10.0%", "10", "5.0%"],
        ["`six a night`", "20.0%", "20", "10.0%"],
    ]
    assert len(rows) == 8


STEPS = "takes a random step with an SD of 0.05 before each night after the first."


def test_the_report_says_what_differs_in_every_world() -> None:
    text = markdown(made_up())

    def differs(heading: str) -> dict[str, str]:
        rows = tables(section(section(text, heading), "The leagues"))[-1]
        return {plain(row["World"]): row["What differs"] for row in rows}

    assert differs("`win_weight`") == {
        "as league": "Nothing.",
        "average thrower": "The thrower's true skill is 3.8.",
        "changing skill": f"Every skill, except the thrower's, {STEPS}",
        "less noise": "The form has an SD of 0.3.",
        "more noise": "The form has an SD of 1.2.",
        "wider skills": "The others' true skill has an SD of 0.8.",
        "coasting": "While a team leads by 4 or more points, each side wins the point with a "
        "chance of 0.5.",
        "closing skill": "Each player has a lasting edge, drawn with mean 0 and an SD of 0.5. Once "
        "a team has 9 points, the teams' mean edges are added to their skill.",
    }
    assert differs("Bridge weights") == {
        "three a night": "Nothing.",
        "one a night": "1 cross-pool match a night.",
        "six a night": "6 cross-pool matches a night.",
        "no real gap": "The group's mean skill is 3.8.",
        "noisier links": "The form of a cross-pool match has an SD of 1.2.",
        "same travellers": "Only the first 4 of each pool play the cross-pool matches.",
        "larger group": "The group has 20 players.",
        "changing skill": f"Every skill {STEPS}",
        "loose pool": "One pool of 44 and no group. 12 of them, drawn at random, come each night. "
        "The rule can only misfire.",
        "fed wins": "The pools meet only on the nights of the abuse. In every round the first main "
        "player, with a random partner, plays two of the group, who lose 0-11 on purpose.",
    }


def test_the_numbers_of_the_design_stand_in_the_text() -> None:
    text = " ".join(markdown(made_up()).split())
    for words in (
        "32 players all play random doubles in every round. True skill has a mean of 3.8 and an SD "
        "of 0.5.",
        "has a true skill of 4.4. On nights 21 to 25 the thrower throws all 15 matches. The 45 "
        "matches on the nights after that are normal again.",
        "is the gap after night 25, divided by 15.",
        "is over the 45 matches after that.",
        "A main pool of 32 has a mean true skill of 3.8, and a group of 12 one of 3.2. The SD in "
        "each is 0.4. On nights 1 to 20 each plays random doubles among itself. From night 21 on",
        "there are also 3 cross-pool matches a night",
        "In the linked worlds 12 exhibition matches",
        "at least 5 counted matches",
        "within 365 days",
        "is below 0.5.",
        "It is the mean over the nights from 21 on.",
        "divided by the 15 fed matches.",
        "calls connected after night 20,",
        "The first of the 45 matches after the thrown ones",
        "stays within 0.1 until the end",
    ):
        assert words in text, words
    rule = section(markdown(made_up()), "The outcomes")
    for words in (
        "counts in at least 4 worlds. The tanking route: one measure with own stretch of one way "
        "to throw counts in at least 4 worlds, and no measure of any way to throw is worse in any",
        "is worse in at least half of the worlds where it has a verdict",
        "in at least 4 of the linked worlds, and better than under the control with the same "
        "factor in at least 4.",
    ):
        assert words in rule, words


def test_the_settings_of_the_second_part_with_their_matches_and_weights() -> None:
    (rows,) = tables(section(section(markdown(made_up()), "Bridge weights"), "The settings"))
    flagged = "The matches that the bridge rule flags."
    control = (
        "The control for the rule: the next matches inside a pool that the rule does not flag, one "
        "for each bridge."
    )
    true = "The true cross-pool matches, which no engine could know."
    assert {plain(row["Setting"]): tuple(row.values())[1:] for row in rows} == {
        "present": ("Every match has a weight of 0.90.", "0.90"),
        "cross-pool matches as tournament": (
            "The true cross-pool matches, as if they were played at a tournament.",
            "1.00",
        ),
        "bridges x1.5": (flagged, "1.35"),
        "bridges x2": (flagged, "1.80"),
        "bridges x3": (flagged, "2.70"),
        "elsewhere x1.5": (control, "1.35"),
        "elsewhere x2": (control, "1.80"),
        "elsewhere x3": (control, "2.70"),
        "true cross-pool x2": (true, "1.80"),
        "true cross-pool x3": (true, "2.70"),
    }


def test_the_fits_are_marked_when_they_are_at_a_bound_or_unusable() -> None:
    def fit(row: study.Fit) -> study.Fit:
        if (row.world, row.setting) == ("coasting", "K x0.8"):
            return replace(row, a=3.0, a_at_bound=True)
        if (row.world, row.setting) == ("loose pool", "elsewhere x2"):
            return replace(row, slope=0.05, usable=False)
        return row

    results = made_up(fit=fit)
    win, bridge = tables(section(markdown(results), "The fits"))
    assert len(win) == 8 and len(bridge) == 9
    found = {(r.world, r.setting): r for r in results.fits if r.part == "win_weight"}
    for row in win:
        world = plain(row.pop("World"))
        for name, cell in row.items():
            own = found[world, plain(name)]
            bound = " at its bound" if (world, plain(name)) == ("coasting", "K x0.8") else ""
            assert cell == f"a {own.a:.3f}{bound}, b {own.b:.3f}"
    assert bridge[-1]["`elsewhere x2` (E)"].endswith("b 1.000 unusable")


def test_a_fit_that_is_marked_is_named_at_every_table_that_uses_it() -> None:
    def fit(row: study.Fit) -> study.Fit:
        if (row.world, row.setting) == ("coasting", "K x0.8"):
            return replace(row, a_at_bound=True)
        if (row.world, row.setting) == ("loose pool", "elsewhere x2"):
            return replace(row, slope=0.05, usable=False)
        return row

    text = markdown(made_up(fit=fit))
    blocks = text.split("\n\n")
    uses = ("own a", "own stretch", "rating error in the")
    tested = 0
    for at, block in enumerate(blocks):
        if block.startswith("|") and any(name in block for name in uses):
            if block.startswith("| Measure |"):
                continue
            after = [own for own in blocks[at + 1 : at + 3] if own != LEGEND]
            assert after[0].startswith("Fits: "), block[:200]
            tested += 1
    # One of the outcomes, five of gains, one of the formula, two for each world of part 1 and
    # one for each world of part 2 but `fed wins`.
    assert tested == 1 + 5 + 1 + 2 * 8 + 9

    def notes(*headings: str) -> list[str]:
        own = text
        for heading in headings:
            own = section(own, heading)
        return [block for block in own.split("\n\n") if block.startswith("Fits: ")]

    bound, unusable = "`K x0.8` in `coasting`", "`elsewhere x2` (E) in `loose pool`"
    honest, throwing, alone = notes("`win_weight`", "Gains and prices together")
    (picks,) = notes("`win_weight`", "The way that an adapting thrower would pick")
    (recovery,) = notes("`win_weight`", "Matches to recover")
    for note in (honest, throwing, picks, recovery, *notes("In `coasting`")):
        assert bound in note and "elsewhere" not in note
    (lost,) = notes("What follows from the formula")
    for note in (alone, lost, *notes("In `as league`")):
        assert "K x0.8" not in note and "no `a` is at its bound and no stretch is unusable" in note
    assert unusable in notes("Bridge weights", "In `loose pool`")[0]
    assert "elsewhere" not in notes("Bridge weights", "In `three a night`")[0]
    first, control = notes("Bridge weights", "Gains and prices together")
    assert unusable in first and "elsewhere" not in control
    win, bridge = notes("The outcomes")
    assert bound in win and unusable in bridge
    scales = section(text, "Scales")
    assert "by 1 when that stretch is unusable" in scales and "below 0.1" in scales


def test_the_report_says_what_the_control_can_show() -> None:
    text = markdown(made_up())
    gains = section(section(text, "Bridge weights"), "Gains and prices together")
    for words in (
        "hardly move that pool's mean rating",
        "can hardly change the gap",
        "costs inside the main pool",
        "says little about the group",
        "never given",
    ):
        assert words in gains, words
    outcomes = section(text, "The outcomes")
    assert "In `no real gap` the two pools only differ by chance" in outcomes
    assert "less to gain there than in the other linked worlds" in outcomes
    assert "almost no gap" not in outcomes
    assert "other 7" not in outcomes
    assert "A K control whose verdict is not settled does not stop a world" in outcomes
    counts = section(section(text, "Bridge weights"), "How often the rule applies")
    assert "early matches inside a pool" in counts


def test_no_sentence_says_more_than_the_worlds_do() -> None:
    text = markdown(made_up())
    assert "ceiling" not in text.lower()
    assert "which no engine could know" in text
    assert "some settings can spread the ratings more" in text
    assert "Every match is entered" not in text
    leagues = section(section(text, "Bridge weights"), "The leagues")
    (shows,) = [line for line in leagues.splitlines() if "exhibition matches" in line]
    assert shows.startswith("In the linked worlds")


# The files


def rows_of(results: WinWeightResults, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(csv_files(results)[name])))


def test_every_comparison_is_in_its_file() -> None:
    results = made_up(distinct())
    rows = rows_of(results, COMPARISONS)
    assert len(rows) == 2128 == len({row["difference"] for row in rows})
    for row, own in zip(rows, results.contrasts, strict=True):
        assert (row["world"], row["setting"], row["compared_with"], row["measure"]) == (
            own.world,
            own.setting,
            own.against,
            own.measure,
        )
        numbers = [float(row[key]) for key in ("difference", "low_95", "high_95")]
        assert numbers == pytest.approx(
            [own.interval.estimate, own.interval.low, own.interval.high], abs=1e-6
        )
        assert float(row["low_corrected"]) == pytest.approx(own.corrected.low, abs=1e-6)
        assert float(row["high_corrected"]) == pytest.approx(own.corrected.high, abs=1e-6)
        assert row["verdict"] == own.verdict
        assert row["needs_exception"] == ("yes" if own.setting in MARKED else "no")
        assert row["compared_with_needs_exception"] == ("yes" if own.against in MARKED else "no")


def six(value: float | None) -> str:
    return "" if value is None else f"{value:.6f}"


def yes(value: bool) -> str:
    return "yes" if value else "no"


def test_every_score_and_every_fit_is_in_its_file() -> None:
    def fit(row: study.Fit) -> study.Fit:
        if row.setting == "K x0.8":
            return replace(row, a_at_bound=True)
        if row.setting == "win_weight 1.00":
            return replace(row, slope=None, usable=False)
        if row.setting == "elsewhere x2":
            return replace(row, slope=0.05 * row.slope, usable=False)
        return row

    results = made_up(fit=fit)
    assert tuple(csv_files(results)) == CSV_NAMES
    assert rows_of(results, SCORES) == [
        {
            "part": r.part,
            "world": r.world,
            "setting": r.setting,
            "needs_exception": yes(r.setting in MARKED),
            "measure": r.measure,
            "has_verdict": yes(r.judged),
            "score": six(r.score),
        }
        for r in results.scores
    ]
    assert rows_of(results, FITS) == [
        {
            "part": r.part,
            "world": r.world,
            "setting": r.setting,
            "needs_exception": yes(r.setting in MARKED),
            "a": f"{r.a:.3f}",
            "a_at_bound": yes(r.setting == "K x0.8"),
            "slope": six(r.slope),
            "stretch": six(1.0 if r.setting in ("win_weight 1.00", "elsewhere x2") else r.slope),
            "usable": yes(r.setting not in ("win_weight 1.00", "elsewhere x2")),
        }
        for r in results.fits
    ]


def test_every_number_about_the_thrower_is_in_its_file() -> None:
    results = made_up()
    varied = [
        replace(row, never=at / 1000, median=None if at == 5 else row.median)
        for at, row in enumerate(results.recovered)
    ]
    results = replace(results, recovered=varied)
    scores = {(r.world, r.setting, r.measure): r.score for r in results.scores}
    columns = {
        "drop_own_stretch": "drop per thrown match, own stretch",
        "drop_present_stretch": "drop per thrown match, present stretch",
        "gap_afterwards_own_stretch": "mean gap afterwards, own stretch",
        "gap_afterwards_present_stretch": "mean gap afterwards, present stretch",
        "drop_in_rating_points": "drop per thrown match in rating points",
        "loss_of_the_partners": "loss of the partners",
    }
    rows = rows_of(results, THROWING)
    assert len(rows) == 8 * 9 * 3
    for row, own in zip(rows, varied, strict=True):
        where = (own.world, own.setting)
        drops = {way: scores[*where, f"{way}: {columns['drop_own_stretch']}"] for way in Way}
        assert row == {
            "world": own.world,
            "setting": own.setting,
            "needs_exception": yes(own.setting in MARKED),
            "way": str(own.way),
            **{key: six(scores[*where, f"{own.way}: {name}"]) for key, name in columns.items()},
            "median_matches_to_recover": "" if own.median is None else f"{own.median:g}",
            "share_never_recovered": six(own.never),
            "largest_drop": yes(drops[own.way] == max(drops.values())),
        }


def test_every_number_about_bridges_is_in_its_file() -> None:
    results = made_up()
    empty = dict.fromkeys(rows_of(results, BRIDGE_COUNTS)[0], "")
    assert rows_of(results, BRIDGE_COUNTS) == [
        *(
            empty
            | {
                "world": r.world,
                "what": "flagged",
                "nights": f"{r.first}-{r.last}",
                "place": str(r.place),
                "matches": str(r.matches),
                "flagged": str(r.flagged),
            }
            for r in results.flagged
        ),
        *(
            empty
            | {
                "world": r.world,
                "what": "extra weight",
                "setting": r.setting,
                "needs_exception": yes(r.setting in MARKED),
                "extra_weight": six(r.across + r.inside),
                "extra_weight_across_the_pools": six(r.across),
                "extra_weight_inside_a_pool": six(r.inside),
                "bridges_not_paid_back": six(r.owed),
            }
            for r in results.extra
        ),
    ]
    links = [
        replace(row, median=None if at == 2 else row.median) for at, row in enumerate(results.links)
    ]
    assert rows_of(replace(results, links=links), CONNECTED) == [
        {
            "world": r.world,
            "connected_while_apart": six(r.before),
            "median_cross_pool_matches": "" if r.median is None else f"{r.median:g}",
            "share_never": six(r.never),
        }
        for r in links
    ]


def test_every_outcome_is_in_its_file_with_what_decided_it() -> None:
    names = [world.name for world in WIN_WEIGHT.worlds]
    narrow = "lose 9-11: drop per thrown match, own stretch"

    def choose(row: ContrastRow) -> Interval:
        if row.part == "win_weight" and row.setting == "win_weight 0.20":
            if row.measure == BRIER:
                return OPEN if row.world in names[5:] else ABOVE
            if row.measure == narrow:
                return BELOW if row.world in names[:4] else WITHIN
            if row.measure.startswith("lose 0-11: mean gap") and row.world == "coasting":
                return BELOW
        return WITHIN

    rows = {row["setting"]: row for row in rows_of(made_up(choose), OUTCOMES)}
    assert list(rows) == [*study.WIN_WEIGHTS, *study.BRIDGE_CONTROLS]
    ways = ("lose 0-11", "lose 9-11", "win only 11-9")
    kinds = ("drop per thrown match", "mean gap afterwards")
    routes = [f"{way}: {kind}, own stretch in 0 of 8" for way in ways for kind in kinds]
    assert rows["win_weight 0.20"] == {
        "setting": "win_weight 0.20",
        "needs_exception": "yes",
        "outcome": "undecided",
        "both_held": "yes",
        "routes": "; ".join([f"{BRIER} in 5 of 8", *routes]),
        "toward": f"{BRIER} in 5 of 8",
        "away": f"{narrow} in 4 of 8",
        "worse_somewhere": "; ".join(
            [
                "lose 0-11: mean gap afterwards, own stretch in 1 of 8",
                "lose 0-11: mean gap afterwards, present stretch in 1 of 8",
                f"{narrow} in 4 of 8",
            ]
        ),
        "closed_by_k_controls_only": "",
        "not_settled": "3",
        "verdicts": "149",
    }
    assert rows["bridges x3"] == {
        "setting": "bridges x3",
        "needs_exception": "yes",
        "outcome": "points away",
        "both_held": "no",
        "routes": f"{GAP} in 0 of 8; {GAP}, against the control in 0 of 8",
        "toward": "",
        "away": f"{GAP}, worse or no material difference in 8 of 8",
        "worse_somewhere": "",
        "closed_by_k_controls_only": "",
        "not_settled": "0",
        "verdicts": "84",
    }


def test_the_curves_count_matches_from_the_first_thrown_one_and_nights_from_the_event() -> None:
    rows = rows_of(made_up(), CURVES)
    matches = [row for row in rows if row["step"] == "match"]
    nights = [row for row in rows if row["step"] == "night"]
    assert len(matches) == 8 * 9 * 3 * 60 and len(nights) == 8 * 10 * 20
    assert [int(row["number"]) for row in matches[:60]] == list(range(1, 61))
    assert [int(row["number"]) for row in nights[:20]] == list(range(21, 41))
    assert (matches[60]["way"], float(matches[60]["mean"])) == ("lose 9-11", 1.5)
    assert float(nights[1]["mean"]) == 0.49


def test_a_value_that_rounds_to_zero_has_no_sign() -> None:
    results = made_up(lambda row: interval(-1e-9, 1e-9), score=lambda row: -1e-9)
    text = markdown(results)
    assert "-0.0000 " not in text and "-0.00000 " not in text
    for content in csv_files(results).values():
        assert "-0.000000" not in content


def test_the_report_of_a_tiny_run_is_whole() -> None:
    text = markdown(small_win_weight())
    assert re.findall(r"^## (.*)$", text, re.MULTILINE) == SECTIONS
    assert text.isascii() and "None" not in text


# What was corrected after the first run


def test_the_report_gives_both_reasons_for_an_undecided_setting() -> None:
    text = section(markdown(made_up()), "The outcomes")
    assert "So a setting of which too little is settled" not in text
    assert "A setting can be undecided because too little is settled." in text
    assert "worse at something that closes the way to a trial" in text


def test_the_loss_of_the_partners_is_called_what_is_left() -> None:
    text = section(markdown(made_up()), "What is measured")
    assert "It is what is left by then, not all that the thrown matches cost them" in text
    assert "So a larger K does not have to raise it." in text


def test_the_figure_of_the_thrown_matches_warns_about_the_spread() -> None:
    text = markdown(made_up())
    caption = text.split("(thrown-matches.png)")[1].split("### ")[0]
    assert "a curve can be lower because the ratings spread out more" in caption


def test_the_report_says_what_changed_after_the_first_run() -> None:
    text = section(markdown(made_up()), SECTIONS[1])
    assert "After the first run, three texts were corrected" in text
    assert "No number of the study changed" in text
    assert "commit 12edf0c" in text
