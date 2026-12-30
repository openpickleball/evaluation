# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sum of the numbers in the main tables of a report gives away 1 to 19 matches.

An attack: it reads the public files of random cycles, takes every count of wins, every bias and
every Brier score that is there of the locked release, the engine's defaults and the candidate, and
looks for such a sum. METHOD.md, sections 7, 11 and 13.
"""

import random
from collections import Counter
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import combinations, product

import numpy as np
import pytest
from open_engine import Match, MatchType

from few_matches import Published, Publisher, make_parts
from main_data import (
    CANDIDATE,
    DEFAULTS,
    LOCKED,
    MANY,
    empty_cells,
    lines,
    main_cycle,
    turned_in,
    varied,
    with_new_players,
)
from open_evaluation import information
from open_evaluation.cycle_data import CycleData
from open_evaluation.eligibility import with_fewest_earlier
from open_evaluation.engine_run import Prediction
from open_evaluation.few_sums import gives_a_few
from open_evaluation.play_checks import build_play_checks
from open_evaluation.stand_outs import SAME
from open_evaluation.withheld import favourites_hidden
from report_data import COUNTS
from score_repo import ScorePlace, copy_scoring
from segment_data import many_submitters
from signed_sums import light_sum, odd_ones
from test_experience_few import with_candidate_chances, with_earlier
from test_share_beside_tables import turned

NEWER = 60
GROUP = ("0", "1 to 4")
FIELDS = {LOCKED: "locked", DEFAULTS: "default", CANDIDATE: "candidate"}

type Signs = dict[str, int]
type Factors = dict[str, float]


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("apart")))


# The cycles.


def close_to(rng: random.Random, ours: Sequence[float], *, even: bool = True) -> list[float]:
    """Numbers with another favourite in some, an even call in some, and maybe nearly equal."""
    others, evens = rng.choice((0, 1, 19, 20, 40, 60)), rng.choice((0, 0, 0, 1, 2, 19, 25))
    shift = rng.choice((0, 1e-12, 0.013, 0.013, 0.013, 0.013))
    places = rng.sample(range(len(ours)), len(ours))
    found = [one + shift if one != 0.5 else 0.5 + shift for one in ours]
    for n in places[:others]:
        found[n] = 0.987 - ours[n]
    for n in places[others : others + evens] if even else ():
        found[n] = 0.5
    return found


def random_cycle(rng: random.Random) -> CycleData:
    evens = rng.choice((0, 0, 0, 1, 15, 60, MANY - 19, MANY - 20))
    ours = [0.5 if n < evens else rng.choice((1 - varied(n), varied(n))) for n in range(MANY)]
    shares = [rng.choice((0.4, 0.45, 0.6)) for _ in ours]
    own_shares, own = close_to(rng, shares, even=False), close_to(rng, ours)
    if rng.random() < 0.1:
        most = rng.choice((1, 19, 20))
        own = [one if n < most else 0.5 for n, one in enumerate(own)]
    # Half of the candidates are near the defaults, which can be far from the locked release.
    near = rng.random() < 0.5
    other = close_to(rng, own if near else ours)
    other_shares = close_to(rng, own_shares if near else shares, even=False)
    declined = [rng.sample(range(MANY), rng.choice((0, 0, 0, 20, 40, 101))) for _ in range(2)]
    if rng.random() < 0.3:
        # The favourites of the candidate go by which matches the defaults declined.
        gone = declined[0] = rng.sample(range(MANY), rng.choice((20, 40)))
        kept = [n for n in range(MANY) if n not in declined[0]]
        same = rng.choice((0, 0, 1, 10, 15))
        others = {*gone[same:], *rng.sample(kept, rng.choice((0, 0, 1, 5, 9)))}
        if by_share := rng.random() < 0.5:
            other_shares = [1 - one if n in others else one for n, one in enumerate(shares)]
        turned_too = () if by_share else others
        other = [0.987 - one if n in turned_too else one + 0.017 for n, one in enumerate(ours)]
        declined[1] = []
    elif rng.random() < 0.15:
        # The defaults are near the locked release in one part, and even where the candidate has
        # no prediction.
        gone = declined[1] = rng.sample(range(MANY), 40)
        declined[0] = []
        own = [0.5 if n in gone else one for n, one in enumerate(ours)]
        for n in rng.sample([n for n in range(MANY) if n not in gone], rng.choice((1, 19, 25))):
            own[n] = 0.2 + n / 1000
    default, candidate = (
        [None if n in gone else one for n, one in enumerate(numbers)]
        for numbers, gone in zip((own, other), declined, strict=True)
    )
    data = main_cycle(ours, default, candidate if rng.random() < 0.7 else None)
    # The expected shares go by the number of the match, as the chances and the declined ones do.
    names = sorted(match.match_id for match in data.scored)
    for field, given in (
        ("locked", shares),
        ("default", own_shares),
        ("candidate", other_shares),
    ):
        if (side := getattr(data, field)) is not None:
            expected = dict(zip(names, given, strict=True))
            side = {
                name: replace(one, expected=expected.get(name, one.expected))
                for name, one in side.items()
            }
            data = replace(data, **{field: side})
    newer = [varied(n) if rng.random() < 0.8 else 0.5 for n in range(rng.choice((0, NEWER)))]
    if not newer:
        return data
    own = close_to(rng, newer)
    data = with_new_players(data, newer, own)
    if data.candidate is not None:
        # In each group near the locked release, the defaults or an even call.
        nears = [rng.choice((newer, own, [0.5] * NEWER)) for _ in range(2)]
        apart = rng.sample(range(NEWER), rng.choice((0, 1, 5, 19, 20, 60)))
        chances = [nears[n >= NEWER // 2][n] for n in range(NEWER)]
        for n in apart:
            chances[n] = 0.15 + n / 1000
        data = with_candidate_chances(data, chances)
    return with_earlier(data, range(NEWER // 2, NEWER)) if rng.random() < 0.6 else data


# What a reader has.


@dataclass(frozen=True)
class Shown:
    """The factors of the matches in each number that is there, and the sides of each set."""

    wins: list[Signs]
    biases: list[Signs]
    scores: Mapping[str, Collection[str]]  # the matches of each side with a Brier score
    scored: list[Factors]  # the factor of who won in each Brier score, on the scored matches
    newer: list[Factors]  # the same on the others


def matches_of(data: CycleData, name: str, both: Collection[str]) -> list[Match]:
    """The scored matches that all of these sides predicted."""
    sides = [getattr(data, FIELDS[one]) for one in both if one in FIELDS]
    found = [one for one in data.scored if all(one.match_id in side for side in sides)]
    assert found, name
    return found


def shown(data: CycleData, found: Published) -> Shown:
    """What rows.csv and information.csv have, with the sets that METHOD.md gives them."""
    rows = [one for one in lines(found, "rows.csv") if one["row"] in FIELDS]
    scores = {one["row"] for one in rows if one["metric"] == "brier" and one["value"]}
    # The defaults take no match out of the other rows when they have counts only.
    sets = {
        "common": matches_of(data, "common", [LOCKED, *({DEFAULTS} & scores)]),
        "both predicted": matches_of(data, "both", [LOCKED, CANDIDATE] if data.candidate else []),
    }
    wins, biases, of_scores = [], [], {}
    scored, newer = [brier_factors(data.scored, data.locked)], []
    for line in rows:
        if not line["value"]:
            continue
        side, matches = getattr(data, FIELDS[line["row"]]), sets[line["set"]]
        assert int(line["matches"]) == len(matches)
        if line["metric"] == "accuracy":
            wins.append(win_signs(matches, side))
        elif line["metric"] == "favourite_bias":
            biases.append(share_signs(matches, side))
        elif line["metric"] == "brier":
            of_scores[line["row"]] = [one.match_id for one in matches]
            scored.append(brier_factors(matches, side))
    # Every side predicted every match that is not scored.
    known = {one.match_id for one in data.scored}
    others = [one for one in data.window if one.match_id not in known]
    earlier = {one.match_id: count for one, count in with_fewest_earlier(data.ledger, data.cfg)}
    groups = {
        "0": [one for one in others if earlier[one.match_id] == 0],
        "1 to 4": [one for one in others if earlier[one.match_id] > 0],
        "5 or more": sets["common"],
    }
    for line in lines(found, "information.csv"):
        if not line["value"] or line["side"] not in FIELDS:
            continue
        side = getattr(data, FIELDS[line["side"]])
        if line["table"] == "experience":
            matches = groups[line["group"]]
            assert int(line["count"]) == len(matches)
            if line["measure"] == "accuracy":
                wins.append(win_signs(matches, side))
            elif line["group"] != "5 or more":
                newer.append(brier_factors(matches, side))
        elif line["table"] == "no_burn_in" and line["measure"] == "brier":
            # Less the comparison of the candidate, it is on the other matches.
            assert int(line["count"]) == len(sets["both predicted"]) + len(others)
            newer.append(brier_factors(others, side))
    for line in lines(found, "differences.csv"):
        if line["metric"] == "accuracy" and line["value"] and line["row"] in FIELDS:
            side = getattr(data, FIELDS[line["row"]])
            # With the accuracy of the locked release, the difference gives the other one.
            assert line["row"] != CANDIDATE
            wins.append(win_signs(sets["common"], side))
    wins.append(win_signs(data.scored, data.locked))
    return Shown(wins, biases, of_scores, scored, newer)


def win_signs(matches: Sequence[Match], side: Mapping[str, Prediction]) -> Signs:
    chances = {one.match_id: side[one.match_id].win_probability for one in matches}
    return {name: 1 if chance > 0.5 else -1 for name, chance in chances.items() if chance != 0.5}


def brier_factors(matches: Sequence[Match], side: Mapping[str, Prediction]) -> Factors:
    return {one.match_id: side[one.match_id].win_probability - 0.5 for one in matches}


def few_left(rows: Sequence[Factors]) -> list[int] | None:
    """The factors of a sum of these scores that leaves 1 to 19 matches, or nothing."""
    names = sorted(set().union(*rows))
    table = np.array([[row.get(name, 0.0) for name in names] for row in rows])
    chosen = np.array([*product((-1, 0, 1), repeat=len(rows))], dtype=float)
    left = np.abs(chosen @ table)
    # Adding up makes rounding errors of its own, so the exact limit is a little above zero.
    for limit in (SAME * 5, 1e-14):
        many = (left > limit).sum(axis=1)
        if (found := np.flatnonzero((many > 0) & (many < 20))).size:
            return [int(one) for one in chosen[found[0]]]
    return None


def share_signs(matches: Sequence[Match], side: Mapping[str, Prediction]) -> Signs:
    return {one.match_id: 1 if side[one.match_id].expected >= 0.5 else -1 for one in matches}


def as_rows(signs: Sequence[Signs]) -> list[tuple[int, ...]]:
    names = sorted(set().union(*signs))
    return [tuple(one.get(name, 0) for name in names) for one in signs]


def stands_out(gaps: Sequence[float]) -> bool:
    return any(0 < sum(abs(gap) > limit for gap in gaps) < 20 for limit in (0, SAME))


def test_no_sum_of_the_main_tables_leaves_a_few_matches(publisher: Publisher) -> None:
    rng, seen = random.Random(69), Counter()
    for _ in range(300):
        data = random_cycle(rng)
        found = publisher(data)
        if "rows.csv" not in found.files:
            seen["no result"] += 1
            continue
        there = shown(data, found)
        for signs, wins in ((there.wins, True), (there.biases, False)):
            for place, row in enumerate(signs):
                assert not gives_a_few(row, signs[:place], wins=wins)
        # The same with code that shares nothing with the package.
        table = as_rows(there.wins)
        for place in range(1, len(table)):
            assert light_sum(table[place : place + 1], table[:place], rng, tries=5) is None
            assert odd_ones(table[place : place + 1], table[:place]) == set()
        for rows, kind in ((there.scored, "scored"), (there.newer, "newer")):
            if rows:
                assert few_left(rows) is None, kind
                seen[kind, len(rows)] += 1
        for one, other in combinations(there.scores, 2):
            names = {*there.scores[one], *there.scores[other]}
            sides = [
                {**data.locked, **getattr(data, FIELDS[system])}
                if system != LOCKED
                else data.locked
                for system in (one, other)
            ]
            for number in ("win_probability", "expected"):
                gaps = [
                    getattr(sides[0][name], number) - getattr(sides[1][name], number)
                    for name in names
                ]
                assert not stands_out(gaps)
        for system, names in there.scores.items():
            side = getattr(data, FIELDS[system])
            assert not stands_out([side[name].win_probability - 0.5 for name in names])
            seen[system] += 1
        own = {line["row"] for line in lines(found, "rows.csv") if line["metric"] == "accuracy"}
        hidden = favourites_hidden(data)
        for system in own & {DEFAULTS, CANDIDATE}:
            seen[system, "accuracy hidden"] += system in hidden
            seen[system, "accuracy"] += system in there.scores and system not in hidden
    wanted = ["no result", LOCKED, DEFAULTS, CANDIDATE]
    wanted += [(one, what) for one in wanted[2:] for what in ("accuracy", "accuracy hidden")]
    # The most rows are five on the scored matches, and six on the others.
    wanted += [("scored", 5), ("newer", 6), ("newer", 4)]
    assert min(seen[one] for one in wanted) >= 5, seen


# Live against frozen, beside all of these.


def with_tournaments(rng: random.Random, data: CycleData) -> tuple[CycleData, dict[str, float]]:
    """The cycle with tournaments, and the frozen chances of its matches.

    In each experience group and month the frozen chances are mostly those of one system or even,
    as they are for four new players.
    """
    scored = {match.match_id for match in data.scored}
    league = {*rng.sample(sorted(scored), rng.choice((0, 0, 1, 19, 20, 40)))}
    newer = sorted(match.match_id for match in data.window if match.match_id not in scored)
    league |= {*rng.sample(newer, min(len(newer), rng.choice((0, 0, 1, 10, 25))))}

    def typed(match: Match) -> Match:
        kind = MatchType.LEAGUE if match.match_id in league else MatchType.TOURNAMENT
        return replace(match, match_type=kind)

    data = replace(
        data,
        records=tuple(replace(one, match=typed(one.match)) for one in data.records),
        scored=tuple(map(typed, data.scored)),
        eligible_window=tuple(map(typed, data.eligible_window)),
    )
    sides = [{}, {}, data.locked, data.default, data.candidate or {}]
    one_for_all = rng.random() < 0.3
    nears: dict[tuple[str, int], Mapping[str, Prediction]] = {}
    chances = {}
    earlier = {one.match_id: count for one, count in with_fewest_earlier(data.ledger, data.cfg)}
    for match in data.window:
        name = match.match_id
        group = "scored" if name in scored else str(min(earlier[name], 1))
        month = 0 if one_for_all else match.played_on.month
        near = nears.setdefault((group, month), rng.choice(sides))
        chances[name] = near[name].win_probability if name in near else 0.5
    for names in (sorted(scored), newer[: NEWER // 2], newer[NEWER // 2 :]):
        apart = rng.sample(names, min(len(names), rng.choice((0, 0, 1, 10, 19, 20, 28, 60))))
        chances |= {name: 0.02 + n / 1000 for n, name in enumerate(apart)}
    return data, chances


def nearly_even_tournaments(rng: random.Random, data: CycleData, many: int) -> CycleData:
    """The cycle with 60 scored tournament matches, of which so many live calls are not even."""
    names = rng.sample(sorted(match.match_id for match in data.scored), 60)

    def typed(match: Match) -> Match:
        kind = MatchType.TOURNAMENT if match.match_id in names else MatchType.LEAGUE
        return replace(match, match_type=kind)

    calls = {name: varied(n) if n < many else 0.5 for n, name in enumerate(names)}
    locked = {
        name: replace(one, win_probability=calls.get(name, one.win_probability))
        for name, one in data.locked.items()
    }
    return replace(
        data,
        locked=locked,
        records=tuple(replace(one, match=typed(one.match)) for one in data.records),
        scored=tuple(map(typed, data.scored)),
        eligible_window=tuple(map(typed, data.eligible_window)),
    )


def live_rows(
    data: CycleData, found: Published, chances: Mapping[str, float]
) -> tuple[list[Factors], list[Factors]]:
    """Each number of live against frozen, and the scores by match type and month."""
    known = {one.match_id for one in data.scored}
    earlier = {one.match_id: count for one, count in with_fewest_earlier(data.ledger, data.cfg)}
    live, others = [], []
    for line in lines(found, "information.csv"):
        if line["measure"] != "brier" or not line["value"]:
            continue
        group = line["group"]
        if line["table"] == "live_frozen":
            matches = [
                one
                for one in data.window
                if one.match_type is MatchType.TOURNAMENT
                and group
                in (
                    "all",
                    "5 or more" if one.match_id in known else GROUP[earlier[one.match_id] > 0],
                )
            ]
            row = {
                one.match_id: data.locked[one.match_id].win_probability - chances[one.match_id]
                for one in matches
            }
            live.append(row)
        elif line["table"] in ("match_type", "month"):
            matches = [
                one
                for one in data.scored
                if group in (one.match_type.value, f"{one.played_on:%Y-%m}")
            ]
            others.append(brier_factors(matches, data.locked))
        else:
            continue
        assert int(line["count"]) == len(matches)
    return live, others


def few_with_live(live: Sequence[Factors], blocks: Sequence[Sequence[Factors]]) -> list[int] | None:
    """The factors of the live rows in a sum that leaves 1 to 19 matches, or nothing.

    The live rows are tried alone, and with these others. The blocks share no match. In each one
    the others take the factors that leave the fewest.
    """
    alone = [[dict.fromkeys(set().union(*live), 0.0)]]
    return _few_beside(live, alone) or _few_beside(live, blocks)


def _few_beside(live: Sequence[Factors], blocks: Sequence[Sequence[Factors]]) -> list[int] | None:
    chosen = np.array([*product((-1, 0, 1), repeat=len(live))], dtype=float)[: 3 ** len(live) // 2]
    left = np.zeros((2, len(chosen)), dtype=int)
    for rows in blocks:
        names = sorted(set().union(*rows))
        own, given = (
            np.array([[row.get(name, 0.0) for name in names] for row in some])
            for some in (live, rows)
        )
        free = np.array([*product((-1, 0, 1), repeat=len(rows))], dtype=float) @ given
        new, place = np.unique((chosen @ own).round(12), axis=0, return_inverse=True)
        for n, limit in enumerate((SAME * 5, 1e-11)):
            fewest = [(np.abs(free + one) > limit).sum(axis=1).min() for one in new]
            left[n] += np.array(fewest)[place.reshape(-1)]
    hits = np.flatnonzero(((left > 0) & (left < 20)).any(axis=0))
    return [int(one) for one in chosen[hits[0]]] if hits.size else None


def attacked(
    publisher: Publisher, data: CycleData, chances: Mapping[str, float]
) -> tuple[list[Factors], list[Factors], Shown] | None:
    """The live rows, those of a split and the others, after the attack, or None without results."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(information, "frozen_chances", lambda *_: chances)
        found, other = publisher(data), publisher(turned(data))
    assert empty_cells(found) == empty_cells(other)
    if "rows.csv" not in found.files:
        return None
    live, split = live_rows(data, found, chances)
    there = shown(data, found)
    if live:
        # The same row twice only makes the search longer.
        scored = [*{str(sorted(row.items())): row for row in (*there.scored, *split)}.values()]
        blocks = [scored, *([there.newer] if there.newer else [])]
        known = set().union(*map(set, blocks[0]), *map(set, there.newer))
        blocks += [[{name: 0.0 for name in {*chances} - known}]]
        assert few_with_live(live, blocks) is None
    return live, split, there


def test_no_sum_with_live_against_frozen_leaves_a_few_when_a_match_type_is_nearly_all_even(
    publisher: Publisher,
) -> None:
    rng, seen = random.Random(72), Counter()
    for turn in range(40):
        many = (1, 10, 19, 20)[turn % 4]
        data = nearly_even_tournaments(rng, random_cycle(rng), many)
        found = attacked(publisher, data, dict.fromkeys(data.locked, 0.5))
        if found is not None:
            seen[many, len(found[0])] += 1
    # The group and the total are there with 20, and neither with fewer.
    assert {many for many, live in seen if live} == {20}, seen
    assert min(seen[20, 2], seen[1, 0], seen[10, 0], seen[19, 0]) >= 3, seen


def test_no_sum_with_live_against_frozen_leaves_a_few_matches(publisher: Publisher) -> None:
    rng, seen = random.Random(71), Counter()
    for _ in range(100):
        found = attacked(publisher, *with_tournaments(rng, random_cycle(rng)))
        if found is None:
            continue
        live, split, there = found
        seen[len(live)] += 1
        seen["split"] += bool(live) and len(split) > 1
        seen["newer"] += len(live) > 1 and bool(there.newer)
    assert min(seen[one] for one in (0, 1, 2, 3, 4, "split", "newer")) >= 5, seen


def test_who_won_decides_nothing(publisher: Publisher) -> None:
    rng, seen = random.Random(70), Counter()
    for _ in range(80):
        data = random_cycle(rng)
        first, second = publisher(data), publisher(turned(data))
        assert first.files.keys() == second.files.keys()
        assert empty_cells(first) == empty_cells(second)
        assert first.text != second.text or "rows.csv" not in first.files
        seen["rows.csv" in first.files] += 1
    assert min(seen.values()) >= 3 and len(seen) == 2, seen


# The share of the submitting team.


@pytest.mark.parametrize(
    ("others", "expected"),
    [
        # The share is 17 matches apart from the defaults in both cases. In the first, their
        # accuracy is not there to subtract, and the locked release is 20 apart.
        (3, None),
        (23, "few_together"),
    ],
)
def test_the_share_goes_by_the_accuracies_that_are_there(others: int, expected: str | None) -> None:
    ours = [varied(n) for n in range(MANY)]
    data = main_cycle(ours, turned_in(ours, others))
    assert (DEFAULTS in favourites_hidden(data)) is (others == 3)
    # The chances go by the numbers of the matches, and the scored matches by their dates.
    names = sorted(match.match_id for match in data.scored)
    # The 17 are spread over the window, so that no month has more of them than of the rest.
    apart = {*names[:others], *names[others::5][:17]}
    data = replace(
        data,
        records=tuple(
            replace(one, submitter_team="B" if one.match.match_id in apart else "A")
            for one in data.records
        ),
    )
    found = build_play_checks(many_submitters(data), COUNTS).submitting_team
    assert (found.matches, found.withheld) == (MANY, expected)
    assert (found.share_won is None) is (expected is not None)
