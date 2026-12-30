# SPDX-License-Identifier: AGPL-3.0-or-later
"""The experience groups and the result with no burn-in, when a few matches stand out.

METHOD.md, sections 7 and 11.
"""

from collections.abc import Iterator, Sequence
from dataclasses import replace

import pytest

from few_matches import Publisher, make_parts, part
from main_data import (
    CANDIDATE,
    CASES,
    DEFAULTS,
    MANY,
    calls,
    lines,
    main_cycle,
    near_to,
    turned_in,
    varied,
    with_new_players,
    withheld_in_group,
)
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_run import Prediction
from open_evaluation.information import published_results
from open_evaluation.stand_outs import favourites
from open_evaluation.withheld import favourites_hidden
from score_repo import ScorePlace, copy_scoring

OURS = [varied(n) for n in range(MANY)]
APART = [one + 0.02 for one in OURS]
THIRD = [one + 0.01 for one in OURS]
NEW = [varied(n) for n in range(60)]
NEW_APART = [one + 0.02 for one in NEW]


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("experience")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def experience(publisher: Publisher, data: CycleData) -> str:
    text = part(publisher(data).text, "For information only")
    return text.split("\n### By experience\n")[1].split("\n### ")[0]


# Words.


def test_the_report_says_why_an_accuracy_of_a_group_is_withheld(publisher: Publisher) -> None:
    group = with_new_players(main_cycle(OURS, APART), NEW, turned_in(NEW, 3))
    text = experience(publisher, group)
    said = "the accuracy of the engine's defaults is withheld, because beside the other accuracies"
    assert f'In the group "0", {said}' in text
    both = with_new_players(main_cycle(OURS, turned_in(OURS, 3)), NEW, turned_in(NEW, 3))
    assert f'In the groups "0" and "5 or more", {said}' in experience(publisher, both)
    plain = experience(publisher, with_new_players(main_cycle(OURS, APART), NEW, NEW_APART))
    assert "withheld" not in plain


def test_the_report_says_why_a_whole_side_is_withheld(publisher: Publisher) -> None:
    even = with_new_players(main_cycle(OURS, APART), calls(3, 0)[:60], [0.8] * 60)
    text = experience(publisher, even)
    assert 'In the group "0", every number is withheld, because the locked release called' in text
    close = with_new_players(main_cycle(OURS, APART), NEW, near_to(NEW, 3, 0))
    text = experience(publisher, close)
    assert 'In the group "0", the numbers of the engine\'s defaults are withheld' in text
    main = with_new_players(main_cycle(OURS, near_to(OURS, 3, 0)), NEW, NEW_APART)
    text = experience(publisher, main)
    assert "The engine's defaults have counts only here, as in the tables of the baselines." in text
    assert "In the group" not in text


def test_a_group_with_few_matches_says_only_that(publisher: Publisher) -> None:
    small = with_new_players(main_cycle(OURS, APART), NEW[:10], turned_in(NEW[:10], 3))
    found = publisher(small)
    hidden = {
        line["hidden"]
        for line in lines(found, "information.csv")
        if (line["table"], line["group"]) == ("experience", "0")
    }
    assert hidden == {"fewer than 20"}
    assert "In the group" not in experience(publisher, small)


# The numbers that the share of the submitting team is tested beside.


def wins(data: CycleData, matches: Sequence[object], side: str) -> dict[str, int]:
    return dict(favourites(matches, getattr(data, side)))


def test_no_withheld_accuracy_is_among_the_published_sums() -> None:
    """The share of the submitting team goes by what the report shows."""
    shown = main_cycle(OURS, turned_in(OURS, 20), turned_in(OURS, 45))
    hidden = main_cycle(OURS, turned_in(OURS, 3), [one + 0.005 for one in turned_in(OURS, 5)])
    assert (favourites_hidden(shown), favourites_hidden(hidden)) == (set(), {DEFAULTS, CANDIDATE})
    for data, there in ((shown, True), (hidden, False)):
        given = [dict(one) for one in published_results(data)]
        for side in ("default", "candidate"):
            assert (wins(data, data.scored, side) in given) is there


@pytest.mark.parametrize(
    ("locked", "default", "expected"),
    [
        (NEW, turned_in(NEW, 20), (True, True)),
        (NEW, turned_in(NEW, 3), (True, False)),
        # The same chance in all but three, which have another favourite.
        (NEW, [*(0.99 - one for one in NEW[:3]), *NEW[3:]], (True, False)),
        (calls(3, 0)[:60], [0.8] * 60, (False, False)),
    ],
)
def test_the_sums_of_an_experience_group_are_those_that_it_shows(
    locked: Sequence[float], default: Sequence[float], expected: tuple[bool, bool]
) -> None:
    data = with_new_players(main_cycle(OURS, APART), locked, default)
    scored = {match.match_id for match in data.scored}
    newer = [match for match in data.window if match.match_id not in scored]
    given = [dict(one) for one in published_results(data)]
    found = tuple(wins(data, newer, side) in given for side in ("locked", "default"))
    assert found == expected


# The result with no burn-in.


def with_candidate_chances(data: CycleData, chances: Sequence[float]) -> CycleData:
    """The cycle whose candidate has these chances for the matches that are not scored."""
    scored = {match.match_id for match in data.scored}
    newer = [match for match in data.window if match.match_id not in scored]
    own = {
        match.match_id: Prediction(match.match_id, 0.57, chance)
        for match, chance in zip(newer, chances, strict=True)
    }
    return replace(data, candidate=data.candidate | own)


@pytest.mark.parametrize("what", ["locked", "candidate", "both"])
@pytest.mark.parametrize(("many", "shown"), CASES)
def test_the_result_with_no_burn_in_gives_way(
    many: int, shown: bool, what: str, publisher: Publisher
) -> None:
    main = main_cycle(OURS, APART, THIRD)
    locked = calls(many, 0)[:60] if what == "locked" else NEW
    data = with_new_players(main, locked, [0.8] * 60)
    theirs = {
        "locked": [0.8] * 60,
        "candidate": calls(many, 0)[:60],
        "both": near_to(NEW, many, 0),
    }[what]
    found = publisher(with_candidate_chances(data, theirs))
    values = {
        (bool(line["value"]), line["hidden"])
        for line in lines(found, "information.csv")
        if line["table"] == "no_burn_in" and line["side"]
    }
    assert values == ({(True, "")} if shown else {(False, "withheld")})


def test_the_result_with_no_burn_in_gives_way_to_one_group(publisher: Publisher) -> None:
    """Less the shown group, it would leave the other, in which few calls are not even."""
    main = main_cycle(OURS, APART, THIRD)
    data = with_new_players(main, [*NEW[:30], *calls(3, 0)[:30]], [0.8] * 60)
    data = with_candidate_chances(data, [0.8] * 60)
    # The first thirty have a player with earlier matches and three without. The other thirty have
    # one match each before this one, against the same players.
    data = with_earlier(data, range(30, 60))
    found = publisher(data)
    assert withheld_in_group(found, "0") == set()
    assert {side for side, _ in withheld_in_group(found, "1 to 4")} >= {"Locked release", DEFAULTS}
    [hidden] = {
        line["hidden"]
        for line in lines(found, "information.csv")
        if line["table"] == "no_burn_in" and line["side"]
    }
    assert hidden == "withheld"


def with_earlier(data: CycleData, numbers: Sequence[int]) -> CycleData:
    """The cycle in which the players of these new matches met once before the window."""
    records = {one.match.match_id: one for one in data.records}
    scored = {match.match_id for match in data.scored}
    newer = [match for match in data.window if match.match_id not in scored]
    more = []
    for number in numbers:
        match = newer[number]
        code = f"{match.match_id[:-4]}{9000 + number}"
        earlier = replace(match, match_id=code, played_on=data.lock_date)
        more.append(replace(records[match.match_id], match=earlier))
    return replace(data, records=(*more, *data.records))
