# SPDX-License-Identifier: AGPL-3.0-or-later
"""The table of errors by longest break in the report of one cycle (METHOD.md, section 11)."""

import csv
import io
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import pytest
from open_engine import MatchType

from conftest import engine_match, match_id
from few_matches import Published, Publisher, brier, make_parts, mean, plan, row_of, two_way
from open_evaluation import information, information_report, score
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_run import Prediction
from score_data import cycle_of
from score_repo import ScorePlace, copy_scoring

LEAGUE, TOURNAMENT = MatchType.LEAGUE, MatchType.TOURNAMENT
NAMES = (
    *("0 to 7", "8 to 14", "15 to 30", "31 to 60", "61 to 90"),
    *("91 to 180", "181 to 365", "over 365"),
)
TITLE = "\n### By longest break\n"


@dataclass(frozen=True)
class Back:
    """A scored match of four players who come back after so many days, 11 to 40 after DAY."""

    days: int
    kind: MatchType = LEAGUE
    day: int = 20
    candidate: bool = True


def cycle(played: Sequence[Back], *, candidate: bool = False) -> CycleData:
    """A cycle with exactly these scored matches. Each has four players of its own."""
    ledger, window = [], []
    for number, one in enumerate(played):
        first = 4 * number
        teams = {"a": (first + 1, first + 2), "b": (first + 3, first + 4)}
        before = [engine_match(5 * number + n, one.day - one.days, **teams) for n in range(5)]
        games = (((11, 5),), ((4, 11),), ((11, 9),))[number % 3]
        window.append(
            engine_match(2000 + number, one.day, games=games, match_type=one.kind, **teams)
        )
        ledger += [*before, window[-1]]
    data = cycle_of(ledger)

    def predicted(step: int) -> dict[str, Prediction]:
        return {
            match.match_id: Prediction(
                match.match_id, 0.4 + number % (step + 3) / 50, 0.3 + number % (step + 7) / 20
            )
            for number, match in enumerate(sorted(ledger, key=lambda one: one.match_id))
        }

    chosen = predicted(2)
    for number, one in enumerate(played):
        if not one.candidate:
            del chosen[match_id(2000 + number)]
    data = replace(
        data,
        locked=predicted(0),
        default=predicted(1),
        candidate=chosen if candidate else None,
        plan=plan("parameter-set" if candidate else "none"),
        scored=data.eligible_window,
    )
    assert {match.match_id for match in data.scored} == {match.match_id for match in window}
    return data


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("breaks")))


def lines(found: Published, table: str = "break") -> list[dict[str, str]]:
    rows = csv.DictReader(io.StringIO(found.files["information.csv"]))
    return [one for one in rows if one["table"] == table]


def section(text: str) -> str:
    """The part of the report about breaks."""
    [_, after] = text.split(TITLE)
    return after.split("\n#")[0]


def rows_of(text: str) -> dict[str, list[str]]:
    """The cells of the first table of the part, by its group."""
    table = section(text).split("\n\n|")[1].split("\n\n")[0]
    cells = [line.strip("| ").split(" | ") for line in table.splitlines()[2:]]
    return {first: rest for first, *rest in cells}


def shown(found: Published) -> dict[str, str]:
    """What is there of each group: "shown", or why it has no number."""
    states = {}
    for line in lines(found):
        state = "shown" if line["value"] else line["hidden"] or "empty"
        assert states.setdefault(line["group"], state) == state
        # All matches on one date give no interval.
        assert state == "shown" or not line["two_way_low"] + line["by_date_low"]
    return states


def test_every_group_has_its_count_and_the_two_means(publisher: Publisher) -> None:
    # The first group is on 30 dates, so that it has intervals.
    played = [Back(0, day=11 + n) for n in range(30)]
    played += [Back(day, day=11 + n % 9) for day in (7, 8, 200, 400) for n in range(10)]
    data = cycle(played)
    found = publisher(data)
    assert [line["group"] for line in lines(found)] == [one for one in NAMES for _ in range(2)]
    assert {line["side"] for line in lines(found)} == {"Locked release"}
    counts = {line["group"]: int(line["count"]) for line in lines(found)}
    assert counts == dict(zip(NAMES, (40, 10, 0, 0, 0, 0, 10, 10), strict=True))
    own = [match for match in data.scored if int(match.match_id[-4:]) < 2040]
    share = {match.match_id: match.games[0][0] / sum(match.games[0]) for match in own}
    by_hand = {
        "brier": [
            row_of(match, brier(match, data.locked[match.match_id].win_probability))
            for match in own
        ],
        "share_mae": [
            row_of(match, abs(data.locked[match.match_id].expected - share[match.match_id]))
            for match in own
        ],
    }
    first = {line["measure"]: line for line in lines(found) if line["group"] == "0 to 7"}
    assert first.keys() == by_hand.keys()
    # The match counts of the others add up to 30, so nothing is given away here.
    for name, rows in by_hand.items():
        value, low, high = two_way(rows)
        line = first[name]
        assert float(line["value"]) == pytest.approx(mean(rows)) == pytest.approx(value)
        assert (float(line["two_way_low"]), float(line["two_way_high"])) == pytest.approx(
            (low, high)
        )
        assert float(line["by_date_low"]) <= value <= float(line["by_date_high"])
    cells = rows_of(found.text)
    assert tuple(cells) == NAMES
    assert cells["0 to 7"][0] == "40" and cells["0 to 7"][1].startswith(
        f"{mean(by_hand['share_mae']):.4f} ["
    )
    assert cells["0 to 7"][2].startswith(f"{mean(by_hand['brier']):.4f} [")
    assert cells["8 to 14"] == ["10", *["fewer than 20 matches"] * 2]
    assert cells["15 to 30"] == ["0", *["no matches"] * 2]


def test_a_large_group_that_would_give_a_small_one_is_withheld(publisher: Publisher) -> None:
    """The scored matches less the two largest groups would be the five of the smallest."""
    found = publisher(cycle([Back(1)] * 40 + [Back(10)] * 25 + [Back(20)] * 5))
    states = shown(found)
    assert states["0 to 7"] == "shown"
    assert states["8 to 14"] == "withheld"
    assert states["15 to 30"] == "fewer than 20"
    assert rows_of(found.text)["8 to 14"] == ["25", "withheld", "withheld"]
    assert "Withheld means" in section(found.text)


def test_the_first_of_two_equal_groups_is_shown(publisher: Publisher) -> None:
    states = shown(publisher(cycle([Back(20)] * 25 + [Back(1)] * 25 + [Back(10)] * 5)))
    assert (states["0 to 7"], states["15 to 30"]) == ("shown", "withheld")


def test_nothing_is_withheld_without_a_reason(publisher: Publisher) -> None:
    found = publisher(cycle([Back(1)] * 40 + [Back(10)] * 25 + [Back(20)] * 20))
    assert [state for state in shown(found).values()][:3] == ["shown"] * 3
    assert "Withheld means" not in section(found.text)


@pytest.mark.parametrize("few", [5, 20])
def test_a_match_type_that_cuts_a_group(few: int, publisher: Publisher) -> None:
    """The group is the tournament and so many league matches."""
    played = [
        *[Back(1, TOURNAMENT)] * 30,
        *[Back(1, LEAGUE)] * few,
        *[Back(10, LEAGUE)] * 40,
    ]
    states = shown(publisher(cycle(played)))
    expected = "withheld" if few < 20 else "shown"
    assert (states["0 to 7"], states["8 to 14"]) == (expected, expected)


@pytest.mark.parametrize("few", [5, 20])
def test_a_month_that_cuts_a_group(few: int, publisher: Publisher) -> None:
    """The window goes from 12 March to 10 April. The group is April and a few of March."""
    played = [
        *[Back(1, day=31 + n % 9) for n in range(30)],
        *[Back(1, day=12 + n % 9) for n in range(few)],
        *[Back(10, day=12 + n % 9) for n in range(40)],
    ]
    states = shown(publisher(cycle(played)))
    expected = "withheld" if few < 20 else "shown"
    assert (states["0 to 7"], states["8 to 14"]) == (expected, expected)


@pytest.mark.parametrize("few", [5, 20])
def test_a_group_on_three_dates_is_shown_without_an_interval(
    few: int, publisher: Publisher
) -> None:
    """The ends of one would give single dates, and one of them has few matches."""
    played = [
        *[Back(1, day=20 + n % 2) for n in range(50)],
        *[Back(1, day=22)] * few,
        *[Back(10, day=11 + n % 9) for n in range(40)],
    ]
    found = publisher(cycle(played))
    assert shown(found)["0 to 7"] == "shown"
    lines = [
        line
        for line in csv.DictReader(io.StringIO(found.files["information.csv"]))
        if (line["table"], line["group"]) == ("break", "0 to 7")
    ]
    assert len(lines) == 2
    assert not any(line["two_way_low"] or line["by_date_low"] for line in lines)


def test_a_candidate_that_declined_a_part_of_a_group(publisher: Publisher) -> None:
    """The candidate predicted all but one group and five more matches."""
    played = [
        *[Back(1, candidate=False)] * 30,
        *[Back(10, candidate=False)] * 5,
        *[Back(10)] * 60,
    ]
    states = shown(publisher(cycle(played, candidate=True)))
    assert (states["0 to 7"], states["8 to 14"]) == ("withheld", "withheld")


def test_every_other_word_and_number_of_a_report_stays(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    cycles = [
        cycle([Back(1)] * 40 + [Back(10)] * 25 + [Back(20)] * 5),
        cycle([Back(1, day=11 + n % 28) for n in range(60)] + [Back(90)] * 30, candidate=True),
    ]
    after = [publisher(data) for data in cycles]
    monkeypatch.setattr(information, "_by_longest_break", lambda data, resamples: ())
    monkeypatch.setattr(information_report, "_longest_break", lambda result: [])
    monkeypatch.setattr(score, "_break_totals", lambda run, data: None)
    for data, one in zip(cycles, after, strict=True):
        before = publisher(data)
        files = dict(one.files)
        assert lines(one) and not lines(before)
        files["information.csv"] = "".join(
            line
            for line in files["information.csv"].splitlines(keepends=True)
            if not line.startswith(("locked,break,", "locked,break_total,"))
        )
        own = f"{TITLE}{section(one.text)}"
        assert one.text.index("\n### By month\n") < one.text.index(TITLE)
        files["report.md"] = one.text.replace(own, "")
        assert files == before.files
        assert before.sets <= one.sets


def test_the_part_says_who_is_not_seen(publisher: Publisher) -> None:
    text = section(publisher(cycle([Back(1)] * 40)).text)
    assert "Only players who came back are seen" in text
    assert "does not show how accurate the rating of a player who is still away is" in text
