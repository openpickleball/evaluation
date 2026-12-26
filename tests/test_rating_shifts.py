# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part of a candidate's report that says how far the ratings move."""

import csv
import io
from collections.abc import Mapping
from dataclasses import replace

import pytest

from conftest import player
from few_matches import plan
from no_parts import take_parts_out
from open_evaluation.candidate import IN_REPOSITORY, InRepository
from open_evaluation.candidate_sections import (
    BUILDERS,
    CHANGE_CAPS,
    Section,
    SectionError,
    build_sections,
    missing,
    missing_for,
)
from open_evaluation.cycle_data import CycleData
from open_evaluation.published_sets import recorded_sets
from open_evaluation.rating_shifts import build_rating_shifts
from open_evaluation.release import Release
from open_evaluation.report_blocks import read_blocks
from score_data import cycle_of, plan_with, small_ledger
from test_candidate_ratings import code_predictions, in_repository, register

FEW = "fewer than 20"
MANY = {player(n): 3.0 + n / 100 for n in range(1, 41)}


def moved(ratings: Mapping[str, float], *steps: float) -> dict[str, float]:
    """The ratings with these changes, over and over."""
    return {
        name: rating + steps[place % len(steps)]
        for place, (name, rating) in enumerate(ratings.items())
    }


def data_of(
    locked: Mapping[str, float],
    candidate: Mapping[str, float],
    singles: tuple[Mapping[str, float], Mapping[str, float]] = ({}, {}),
) -> CycleData:
    return replace(
        cycle_of(small_ledger()),
        plan=plan("parameter-set"),
        locked_ratings={"doubles": locked, "singles": singles[0]},
        candidate_ratings={"doubles": candidate, "singles": singles[1]},
    )


def some(count: int) -> dict[str, float]:
    return dict(list(MANY.items())[:count])


def rows(section: Section) -> list[dict[str, str]]:
    assert list(section.files) == ["rating-shifts.csv"]
    return list(csv.DictReader(io.StringIO(section.files["rating-shifts.csv"])))


def row(section: Section, form: str, measure: str) -> dict[str, str]:
    [found] = [one for one in rows(section) if (one["format"], one["measure"]) == (form, measure)]
    return found


def test_the_quartiles_of_the_change_and_of_its_size() -> None:
    found = build_rating_shifts(data_of(MANY, moved(MANY, -0.5, 0.0, 0.25, 0.5)))
    change, size = row(found, "doubles", "change"), row(found, "doubles", "size")
    assert change["players"] == size["players"] == "40"
    assert [float(change[one]) for one in ("q1", "median", "q3")] == pytest.approx(
        [-0.125, 0.125, 0.3125]
    )
    assert [float(size[one]) for one in ("q1", "median", "q3")] == pytest.approx(
        [0.1875, 0.375, 0.5]
    )
    assert "| Doubles | 40 | -0.1250 | +0.1250 | +0.3125 |" in found.body
    assert "| Doubles | 40 | 0.1875 | 0.3750 | 0.5000 |" in found.body
    assert (found.caps, found.moves) == (None, ())
    read_blocks(f"# A title\n\n{found.body}")  # the PDF writer reads it


def test_only_the_median_and_the_quartiles_are_public() -> None:
    changed = moved(MANY, 0.1) | {player(1): 7.1234, player(2): 1.4321}
    found = build_rating_shifts(data_of(MANY, changed))
    for text in (found.body, *found.files.values()):
        for number in (7.1234 - MANY[player(1)], 1.4321 - MANY[player(2)]):
            assert f"{abs(number):.4f}" not in text and repr(abs(number)) not in text
        assert not any(word in text.lower() for word in ("largest", "maximum", "mean", "average"))
    assert set(rows(found)[0]) == {
        "format",
        "measure",
        "players",
        "q1",
        "median",
        "q3",
        "one_side_only",
        "hidden",
    }


@pytest.mark.parametrize("form", ["doubles", "singles"])
def test_19_players_give_no_numbers_and_20_do(form: str) -> None:
    for count in (19, 20):
        small, other = some(count), MANY
        sides = (small, moved(small, 0.1)), (other, moved(other, 0.2))
        doubles, singles = sides if form == "doubles" else reversed(sides)
        found = build_rating_shifts(data_of(*doubles, singles=singles))
        name = form.capitalize()
        lines = [line for line in found.body.splitlines() if line.startswith(f"| {name} |")]
        cells = [row(found, form, measure) for measure in ("change", "size")]
        if count == 20:
            assert lines[0] == f"| {name} | 20 | +0.1000 | +0.1000 | +0.1000 |"
            assert [one["players"] for one in cells] == ["20", "20"]
            continue
        assert lines == [f"| {name} | {FEW} | {FEW} | {FEW} | {FEW} |"] * 2
        assert "19" not in found.body and "19" not in found.files["rating-shifts.csv"]
        for one in cells:
            told = {key: value for key, value in one.items() if value}
            assert told == {"format": form, "measure": one["measure"], "hidden": FEW}


def test_a_group_of_nobody_reads_as_any_small_one() -> None:
    """Else the report would tell that nobody plays singles from that one or two do."""
    none, few = (
        build_rating_shifts(data_of(MANY, moved(MANY, 0.1), singles=(one, moved(one, 0.1))))
        for one in ({}, some(3))
    )
    assert (none.body, none.files) == (few.body, few.files)


def test_doubles_and_singles_are_apart() -> None:
    found = build_rating_shifts(data_of(MANY, moved(MANY, 0.1), singles=(MANY, moved(MANY, 0.3))))
    assert float(row(found, "doubles", "change")["median"]) == pytest.approx(0.1)
    assert float(row(found, "singles", "change")["median"]) == pytest.approx(0.3)


def test_a_rating_in_a_category_is_neither_shown_nor_counted() -> None:
    data = data_of(MANY, moved(MANY, 0.1))
    extra = {"mixed_doubles": some(30)}
    with_category = replace(
        data,
        locked_ratings=dict(data.locked_ratings) | extra,
        candidate_ratings=dict(data.candidate_ratings) | extra,
    )
    assert build_rating_shifts(with_category) == build_rating_shifts(data)
    assert "mixed" not in build_rating_shifts(with_category).body


@pytest.mark.parametrize("side", ["locked", "candidate"])
def test_a_player_whom_only_one_side_rates_is_counted_and_said(side: str) -> None:
    less = {name: rating for name, rating in MANY.items() if name not in list(MANY)[:3]}
    sides = (less, moved(MANY, 0.1)) if side == "locked" else (MANY, moved(less, 0.1))
    found = build_rating_shifts(data_of(*sides))
    change = row(found, "doubles", "change")
    assert (change["players"], change["one_side_only"]) == ("37", "3")
    assert "Doubles: 3 players have a rating on one side only" in found.body
    assert player(1) not in found.body


def test_one_player_and_none_are_said_in_plain_words() -> None:
    less = {name: rating for name, rating in MANY.items() if name != player(1)}
    one = build_rating_shifts(data_of(MANY, moved(less, 0.1)))
    assert "Doubles: 1 player has a rating on one side only" in one.body
    none = build_rating_shifts(data_of(MANY, moved(MANY, 0.1)))
    assert "Doubles: every player with a rating has one on both sides" in none.body
    assert row(none, "doubles", "change")["one_side_only"] == "0"


def test_a_small_group_does_not_tell_how_many_only_one_side_rates() -> None:
    found = build_rating_shifts(data_of(MANY, moved(some(19), 0.1)))
    assert row(found, "doubles", "change")["one_side_only"] == ""
    assert "21" not in found.body and "19" not in found.body
    # That such players are left out is said in general.
    assert "only one side rates" in found.body


def test_without_the_ratings_of_the_candidate_there_is_no_part() -> None:
    data = data_of(MANY, MANY)
    for gone in ({"candidate_ratings": None}, {"locked_ratings": None}):
        with pytest.raises(SectionError, match="the rating-shift summary needs the ratings"):
            build_rating_shifts(replace(data, **gone))


def test_ratings_that_did_not_move_are_exactly_zero() -> None:
    found = build_rating_shifts(data_of(MANY, MANY))
    change = row(found, "doubles", "change")
    assert [change[one] for one in ("q1", "median", "q3")] == ["0.0000"] * 3
    # The private file has every digit.
    private = csv.DictReader(io.StringIO(found.private["rating-movers.csv"].decode()))
    assert {one["change"] for one in private} == {"0.0"}
    assert "| Doubles | 40 | 0.0000 | 0.0000 | 0.0000 |" in found.body


def test_the_words_name_the_release_that_the_shifts_start_from() -> None:
    data = data_of(MANY, moved(MANY, 0.1))
    text = build_rating_shifts(data).body
    assert "the locked release" in text
    assert "another release" not in text
    other = Release("9.0.0", "4" * 64, "v7", "a" * 16)
    text = build_rating_shifts(replace(data, runs_instead=other)).body
    assert "This run scored another release than the one in the lock: engine 9.0.0" in text
    assert "`v7`" in text


# The private file.


def movers(section: Section) -> list[dict[str, str]]:
    assert list(section.private) == ["rating-movers.csv"]
    return list(csv.DictReader(io.StringIO(section.private["rating-movers.csv"].decode())))


def test_the_20_largest_movers_of_each_format_are_private() -> None:
    changed = {name: rating + (-1) ** n * n / 100 for n, (name, rating) in enumerate(MANY.items())}
    singles = some(5), moved(some(5), 0.1)
    found = movers(build_rating_shifts(data_of(MANY, changed, singles=singles)))
    doubles = [one for one in found if one["format"] == "doubles"]
    assert [one["player"] for one in doubles] == list(reversed(MANY))[:20]
    first = doubles[0]
    assert float(first["locked"]) == MANY[player(40)]
    assert float(first["candidate"]) == changed[player(40)]
    assert float(first["change"]) == changed[player(40)] - MANY[player(40)]
    # A small group is private anyway, so all of it is here.
    assert sum(one["format"] == "singles" for one in found) == 5


# The matches behind it.


def test_the_part_names_the_matches_behind_its_numbers() -> None:
    data = data_of(MANY, moved(MANY, 0.1))
    with recorded_sets() as sets:
        build_rating_shifts(data)
    assert sets == {frozenset(match.match_id for match in data.ledger)}
    with recorded_sets() as sets:
        build_rating_shifts(data_of(some(19), some(19)))
    assert sets == set()


# Code that gives no ratings.


@pytest.fixture
def all_parts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(BUILDERS, "rating_shifts", build_rating_shifts)
    monkeypatch.setitem(BUILDERS, "segments", lambda data: Section("Segments", "A.", {}, {}))
    monkeypatch.setitem(BUILDERS, CHANGE_CAPS, lambda data: Section("Caps", "A.", {}, {}, "within"))


@pytest.mark.usefixtures("all_parts")
def test_code_without_ratings_lacks_the_part(monkeypatch: pytest.MonkeyPatch) -> None:
    given = plan_with(in_repository())
    monkeypatch.setitem(IN_REPOSITORY, "test", InRepository(code_predictions, {"start": 3.5}, True))
    assert missing("parameter-set") == ()
    assert missing_for(given) == missing_for(given, tested=False) == ("rating_shifts",)
    data = replace(cycle_of(small_ledger()), plan=given)
    assert "Rating shifts" not in [one.title for one in build_sections(data)]
    register(monkeypatch)
    assert missing_for(given) == ()


def test_the_other_missing_parts_stay_in_their_order(monkeypatch: pytest.MonkeyPatch) -> None:
    take_parts_out(monkeypatch)
    given = plan_with(in_repository())
    assert missing_for(given) == missing("parameter-set")
    assert missing_for(given, tested=False) == missing("parameter-set", tested=False)
    assert missing_for(plan("none")) == ()
    monkeypatch.setitem(BUILDERS, "rating_shifts", build_rating_shifts)
    assert missing_for(given) == ("rating_shifts", "segments", CHANGE_CAPS)
    assert missing_for(plan("feature")) == ("segments",)


def test_the_table_has_the_numbers_of_the_report_and_no_more_digits() -> None:
    """With 21 players each quartile can be the change of one player."""
    small = dict(list(MANY.items())[:21])
    changed = {name: 3.3 + place / 7 for place, name in enumerate(small)}
    found = build_rating_shifts(data_of(small, changed))
    for measure, sign in (("change", "+"), ("size", "")):
        values = [row(found, "doubles", measure)[one] for one in ("q1", "median", "q3")]
        assert all(len(value.partition(".")[2]) == 4 for value in values)
        assert (
            f"| Doubles | 21 | {' | '.join(f'{sign}{value}' for value in values)} |" in found.body
        )
