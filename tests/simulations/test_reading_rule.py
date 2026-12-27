# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reading rule, on tables of verdicts made by hand."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from open_evaluation.intervals import Interval
from open_evaluation.simulations import win_weight_study as study
from open_evaluation.simulations.reading_rule import (
    Answer,
    Count,
    Outcome,
    read_outcomes,
)
from open_evaluation.simulations.study import Verdict
from open_evaluation.simulations.win_weight_study import (
    BRIDGES,
    PRESENT,
    WIN_WEIGHT,
    ContrastRow,
    measures_of,
)

B, W, N, S = Verdict.BETTER, Verdict.WORSE, Verdict.NO_MATERIAL_DIFFERENCE, Verdict.NOT_SETTLED
NOTHING = Interval(0.0, 0.0, 0.0)
OURS = "win_weight 0.10"
BRIDGE = "bridges x2"
BRIER = "Brier score, own a"
GAP = "gap error between the pools"
DROP = "lose 9-11: drop per thrown match, own stretch"

type Table = dict[tuple[str, str, str], list[Verdict]]  # by setting, reference and measure


def outcomes(table: Table, rest: Verdict = N) -> dict[str, Outcome]:
    """What the rule says when these verdicts stand in the first worlds, and the rest elsewhere."""
    rows = []
    for part in (WIN_WEIGHT, BRIDGES):
        for setting, against in part.contrasts:
            for at, world in enumerate(part.worlds):
                for measure in measures_of(world):
                    own = table.get((setting, against, measure.name), [])
                    rows.append(
                        ContrastRow(
                            part.name,
                            world.name,
                            setting,
                            against,
                            measure.name,
                            400,
                            NOTHING,
                            NOTHING,
                            own[at] if at < len(own) else rest,
                        )
                    )
    return {found.setting: found for found in read_outcomes(rows, (WIN_WEIGHT, BRIDGES))}


def win(measures: dict[str, list[Verdict]], k: dict[str, list[Verdict]] | None = None) -> Outcome:
    table: Table = {(OURS, PRESENT, name): own for name, own in measures.items()}
    table |= {("K x1.2", PRESENT, name): own for name, own in (k or {}).items()}
    return outcomes(table)[OURS]


def bridge(measures: dict[str, list[Verdict]], control: list[Verdict] | None = None) -> Outcome:
    table: Table = {(BRIDGE, PRESENT, name): own for name, own in measures.items()}
    if control is not None:
        table[BRIDGE, "elsewhere x2", GAP] = control
    return outcomes(table)[BRIDGE]


def test_every_value_and_every_bridge_weight_gets_an_outcome_and_nothing_else() -> None:
    assert list(outcomes({})) == [
        "win_weight 0.05",
        "win_weight 0.10",
        "win_weight 0.20",
        "win_weight 0.30",
        "win_weight 0.50",
        "win_weight 1.00",
        "bridges x1.5",
        "bridges x2",
        "bridges x3",
    ]


@pytest.mark.parametrize(("rest", "answer"), [(N, Answer.AWAY), (S, Answer.UNDECIDED)])
def test_without_a_better_measure_no_setting_points_toward(rest: Verdict, answer: Answer) -> None:
    found = outcomes({}, rest)
    assert found[OURS].answer is Answer.UNDECIDED
    # A gap error without a gain points away, and one that nobody can tell does not.
    assert found[BRIDGE].answer is answer


# win_weight


@pytest.mark.parametrize(
    ("count", "answer"), [(3, Answer.UNDECIDED), (4, Answer.TOWARD), (8, Answer.TOWARD)]
)
def test_the_accuracy_route_needs_four_worlds(count: int, answer: Answer) -> None:
    found = win({BRIER: [B] * count})
    assert found.answer is answer
    assert found.held == ((Count(BRIER, count, 8),) if count >= 4 else ())


def test_not_settled_never_counts_as_better_and_never_blocks() -> None:
    assert win({BRIER: [B, B, B, S, S, S, S, S]}).answer is Answer.UNDECIDED
    assert win({BRIER: [B] * 4, "log loss, own a": [S] * 8, DROP: [S] * 8}).answer is Answer.TOWARD


@pytest.mark.parametrize(
    "name", ["Brier score, present a", "log loss, own a", "rating error, own stretch"]
)
def test_only_the_brier_score_with_own_a_opens_the_accuracy_route(name: str) -> None:
    assert win({name: [B] * 8}).answer is Answer.UNDECIDED


@pytest.mark.parametrize("name", [measure.name for measure in study.HONEST_MEASURES])
def test_one_honest_measure_that_is_worse_in_one_world_blocks_both_routes(name: str) -> None:
    worse = [N, N, N, N, N, W]
    brier = [B] * 4 if name != BRIER else [B, B, B, B, N, W]
    found = win({BRIER: brier, DROP: [B] * 4, name: brier if name == BRIER else worse})
    assert found.answer is Answer.UNDECIDED
    assert found.blocked == (Count(name, 1, 8 if "a" == name[-1] else 7),)


@pytest.mark.parametrize("which", ["drop per thrown match", "mean gap afterwards"])
@pytest.mark.parametrize("way", ["lose 0-11", "lose 9-11", "win only 11-9"])
def test_the_tanking_route_takes_one_way_and_one_measure(way: str, which: str) -> None:
    own = f"{way}: {which}, own stretch"
    assert win({own: [B] * 4}).answer is Answer.TOWARD
    assert win({own: [B] * 3}).answer is Answer.UNDECIDED
    assert win({f"{way}: {which}, present stretch": [B] * 8}).answer is Answer.UNDECIDED
    # Two halves of different measures are no route.
    other = "win only 11-9" if way != "win only 11-9" else "lose 0-11"
    halves = {own: [B] * 3, f"{other}: {which}, own stretch": [N] * 3 + [B] * 3}
    assert win(halves).answer is Answer.UNDECIDED


def test_a_worse_way_to_throw_in_one_world_blocks_the_tanking_route_only() -> None:
    worse = "win only 11-9: mean gap afterwards, present stretch"
    found = win({DROP: [B] * 8, worse: [W]})
    assert found.answer is Answer.UNDECIDED
    assert found.blocked == (Count(worse, 1, 8),)
    assert win({BRIER: [B] * 4, worse: [W] * 3}).answer is Answer.TOWARD


@pytest.mark.parametrize("name", [BRIER, DROP])
def test_a_world_counts_only_when_no_k_control_is_better_there(name: str) -> None:
    found = win({name: [B] * 5}, k={name: [B]})
    assert found.answer is Answer.TOWARD and found.same_by_k == ()
    assert found.held == (Count(name, 4, 8),)
    found = win({name: [B] * 5}, k={name: [B, B]})
    assert found.answer is Answer.UNDECIDED
    assert found.same_by_k == (Count(name, 5, 8),)
    # Another measure, or another world, does not matter.
    assert win({name: [B] * 4}, k={"rank correlation": [B] * 7}).answer is Answer.TOWARD
    assert win({name: [B] * 4}, k={name: [N] * 4 + [B] * 4}).answer is Answer.TOWARD


def test_the_other_k_control_counts_too() -> None:
    table: Table = {(OURS, PRESENT, BRIER): [B] * 4, ("K x0.8", PRESENT, BRIER): [B]}
    assert outcomes(table)[OURS].same_by_k == (Count(BRIER, 4, 8),)


def test_k_does_not_close_a_tanking_route_that_another_measure_holds() -> None:
    after = "lose 0-11: mean gap afterwards, own stretch"
    other = "win only 11-9: drop per thrown match, own stretch"
    found = win({DROP: [B] * 8, after: [B] * 8}, k={after: [B] * 8})
    assert found.answer is Answer.TOWARD and found.held == (Count(DROP, 8, 8),)
    assert found.same_by_k == ()
    # The order of the measures does not matter: here the closed one comes last.
    found = win({DROP: [B] * 8, other: [B] * 8}, k={other: [B] * 8})
    assert found.held == (Count(DROP, 8, 8),) and found.same_by_k == ()
    # With no measure left the route is closed, and both are named.
    found = win({DROP: [B] * 8, after: [B] * 7}, k={DROP: [B] * 8, after: [B] * 7})
    assert found.answer is Answer.UNDECIDED
    assert set(found.same_by_k) == {Count(DROP, 8, 8), Count(after, 7, 8)}


def test_each_route_is_judged_by_itself_when_k_closes_the_other() -> None:
    found = win({BRIER: [B] * 8, DROP: [B] * 8}, k={BRIER: [B] * 8})
    assert found.held == (Count(DROP, 8, 8),)
    assert found.same_by_k == (Count(BRIER, 8, 8),)
    found = win({BRIER: [B] * 8, DROP: [B] * 8}, k={DROP: [B] * 8})
    assert found.held == (Count(BRIER, 8, 8),)
    assert found.same_by_k == (Count(DROP, 8, 8),)


def test_k_is_not_blamed_when_a_route_fails_for_another_reason() -> None:
    found = win({BRIER: [B] * 4, "log loss, own a": [W]}, k={BRIER: [B] * 4})
    assert found.answer is Answer.UNDECIDED and found.same_by_k == ()


@pytest.mark.parametrize(
    ("name", "least"),
    [
        (BRIER, 4),
        ("log loss, present a", 4),
        ("rating error, own stretch", 4),
        ("rank correlation", 4),
        (DROP, 4),
        ("lose 0-11: mean gap afterwards, present stretch", 4),
    ],
)
def test_worse_in_half_of_the_worlds_with_a_verdict_points_away(name: str, least: int) -> None:
    found = win({name: [W] * least})
    assert found.answer is Answer.AWAY
    worlds = 7 if name.startswith("ra") else 8
    assert found.against == (Count(name, least, worlds),)
    assert win({name: [W] * (least - 1)}).answer is Answer.UNDECIDED


def test_two_measures_that_are_worse_in_other_worlds_do_not_add_up() -> None:
    found = win({"log loss, own a": [W, W], BRIER: [N, N, W, W]})
    assert found.answer is Answer.UNDECIDED and len(found.blocked) == 2


def test_more_accurate_while_a_way_to_throw_pays_more_is_undecided() -> None:
    found = win({BRIER: [B] * 4, DROP: [W] * 4})
    assert found.answer is Answer.UNDECIDED
    assert found.both
    assert found.held == (Count(BRIER, 4, 8),)
    assert found.against == (Count(DROP, 4, 8),)
    assert not win({BRIER: [B] * 4, DROP: [W] * 3}).both
    assert not win({BRIER: [B] * 3, DROP: [W] * 4}).both


# Bridge weights


@pytest.mark.parametrize(
    ("present", "control", "answer"),
    [
        (4, 4, Answer.TOWARD),
        (3, 8, Answer.UNDECIDED),
        (8, 3, Answer.UNDECIDED),
        (1, 0, Answer.UNDECIDED),
        (0, 8, Answer.AWAY),
    ],
)
def test_the_gap_error_must_beat_the_present_and_the_control(
    present: int, control: int, answer: Answer
) -> None:
    assert bridge({GAP: [B] * present}, [B] * control).answer is answer


@pytest.mark.parametrize("known", [[N, N, N, N], [W, N, W, N], [N, N, N, W]])
def test_a_gap_error_without_a_gain_points_away_when_four_worlds_say_so(
    known: list[Verdict],
) -> None:
    no_gain = f"{GAP}, worse or no material difference"

    def found(gap: list[Verdict]) -> Outcome:
        return bridge({GAP: gap + [S] * (8 - len(gap))}, [S] * 8)

    assert found([]).answer is Answer.UNDECIDED and found([]).against == ()
    assert found(known[:3]).answer is Answer.UNDECIDED and found(known[:3]).against == ()
    assert found(known).answer is Answer.AWAY
    assert found(known).against == (Count(no_gain, 4, 8),)
    # One world with a gain is enough against it.
    assert found([B, *known]).answer is Answer.UNDECIDED


def test_the_control_of_another_factor_does_not_count() -> None:
    table: Table = {
        (BRIDGE, PRESENT, GAP): [B] * 8,
        ("bridges x3", "elsewhere x3", GAP): [B] * 8,
        ("elsewhere x2", PRESENT, GAP): [W] * 8,
    }
    assert outcomes(table)[BRIDGE].answer is Answer.UNDECIDED


@pytest.mark.parametrize("at", range(8))
@pytest.mark.parametrize("name", [measure.name for measure in study.LINKED_MEASURES[1:]])
def test_one_worse_score_in_a_linked_world_blocks(name: str, at: int) -> None:
    found = bridge({GAP: [B] * 8, name: [N] * at + [W]}, [B] * 8)
    assert found.answer is Answer.UNDECIDED
    assert found.blocked == (Count(name, 1, 8),)


@pytest.mark.parametrize("name", [measure.name for measure in study.LOOSE_MEASURES])
def test_one_worse_score_in_the_loose_pool_blocks(name: str) -> None:
    found = bridge({GAP: [B] * 8, name: [N] * 8 + [W]}, [B] * 8)
    assert found.answer is Answer.UNDECIDED
    assert found.blocked == (Count(f"{name} (loose pool)", 1, 1),)


def test_a_worse_gap_or_a_fed_player_does_not_block() -> None:
    fed = {"gain per fed match": [N] * 9 + [W], "mean gain afterwards": [N] * 9 + [W]}
    assert bridge({GAP: [B] * 4 + [W], **fed}, [B] * 4).answer is Answer.TOWARD


def test_worse_against_the_control_does_not_block() -> None:
    table: Table = {(BRIDGE, PRESENT, GAP): [B] * 8, (BRIDGE, "elsewhere x2", GAP): [B] * 8}
    table[BRIDGE, "elsewhere x2", "rating error in the group"] = [W] * 8
    assert outcomes(table)[BRIDGE].answer is Answer.TOWARD


@pytest.mark.parametrize("name", [measure.name for measure in study.LINKED_MEASURES])
def test_a_measure_that_is_worse_in_four_linked_worlds_points_away(name: str) -> None:
    better = [N] * 7 + [B]
    own = [W] * 4 + better[4:]
    table = {GAP: better} | {name: own}
    assert bridge(table, [N] * 8).answer is Answer.AWAY
    assert bridge(table, [N] * 8).against == (Count(name, 4, 8),)
    table[name] = [N] + own[1:]
    assert bridge(table, [N] * 8).answer is Answer.UNDECIDED


def test_a_gap_error_that_is_better_and_worse_in_four_worlds_each_is_undecided() -> None:
    found = bridge({GAP: [B] * 4 + [W] * 4}, [B] * 4)
    assert found.answer is Answer.UNDECIDED and found.both
    assert found.held == (Count(GAP, 4, 8), Count(f"{GAP}, against the control", 4, 8))
    assert found.against == (Count(GAP, 4, 8),)
    assert not bridge({GAP: [B] * 4 + [W] * 3}, [B] * 4).both


# The count of what is open


def test_the_verdicts_that_are_not_settled_are_counted_among_those_that_the_rule_reads() -> None:
    found = outcomes({}, S)
    assert (found[OURS].not_settled, found[OURS].verdicts) == (149, 149)
    # 8 worlds with 9 measures, the loose pool with 4, and the gap against the control in 8.
    assert (found[BRIDGE].not_settled, found[BRIDGE].verdicts) == (84, 84)
    assert win({BRIER: [S, S]}).not_settled == 2


def test_the_rule_reads_the_verdict_and_not_the_numbers() -> None:
    def rows(change: Callable[[ContrastRow], ContrastRow]) -> list[ContrastRow]:
        row = ContrastRow("win_weight", "as league", OURS, PRESENT, BRIER, 400, NOTHING, NOTHING, N)
        return [
            change(replace(row, world=world.name, setting=setting, measure=measure.name))
            for world in WIN_WEIGHT.worlds
            for setting, _ in WIN_WEIGHT.contrasts
            for measure in measures_of(world)
        ]

    huge = Interval(9.0, 8.0, 10.0)
    found = read_outcomes(rows(lambda r: replace(r, interval=huge, corrected=huge)), (WIN_WEIGHT,))
    assert {one.answer for one in found} == {Answer.UNDECIDED}


def test_a_missing_world_is_an_error() -> None:
    with pytest.raises(KeyError):
        read_outcomes([], (WIN_WEIGHT,))
