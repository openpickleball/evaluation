# SPDX-License-Identifier: AGPL-3.0-or-later
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import timedelta

import pytest
from open_engine import GameFormat, Match, MatchType, Player, RatingFormat, ScoringType, replay

from conftest import DAY, engine_match, match_id
from open_evaluation.baselines import DEFAULT_ELO, FittedBaseline
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_run import Prediction
from open_evaluation.game_share import expected_match_share
from open_evaluation.information import (
    MIN_MATCHES,
    Information,
    WindowPlay,
    bin_rows,
    build_information,
    frozen_chances,
)
from open_evaluation.rows import Estimate, Table, TunedBaseline, estimate
from score_data import CFG, NO_CANDIDATE, cycle_of, records_of, small_ledger

FEW = 20  # resamples
SYSTEMS = ("Elo", "Glicko-2", "TrueSkill")
type Foursome = tuple[tuple[int, int], tuple[int, int]]


def foursome(number: int) -> Foursome:
    """Two teams of players that no other foursome has."""
    first = 4 * number + 1
    return (first, first + 1), (first + 2, first + 3)


def flat(ledger: Sequence[Match], share: float, chance: float) -> dict[str, Prediction]:
    """The same prediction for every match."""
    return {one.match_id: Prediction(one.match_id, share, chance) for one in ledger}


def cycle_with(ledger: Sequence[Match], **changes: object) -> CycleData:
    """A cycle where the locked release gives team A 0.8 and the defaults give it 0.7."""
    fields = {"locked": flat(ledger, 0.6, 0.8), "default": flat(ledger, 0.6, 0.7)} | changes
    data = cycle_of(ledger)
    scored = tuple(match for match in data.eligible_window if match.match_id in fields["locked"])
    return replace(data, **({"scored": scored} | fields))


def without(predictions: Mapping[str, Prediction], left_out: str) -> dict[str, Prediction]:
    return {key: one for key, one in predictions.items() if key != left_out}


def table_of(data: CycleData, chance: float = 0.6) -> Table:
    """A table where every tuned and calibrated baseline gives team A this chance."""
    calibrated = {match.match_id: chance for match in data.ledger}
    unused = {match.match_id: 0.01 for match in data.ledger}
    fitted = FittedBaseline(DEFAULT_ELO, a=1.0, tuned=False)
    one = TunedBaseline(fitted, unused, calibrated)
    return Table(data.scored, (), dict.fromkeys(SYSTEMS, one))


def informed(data: CycleData) -> Information:
    return build_information(data, table_of(data), FEW)


def values(found: Information, table: str) -> dict[tuple[str, str, str], tuple[int, float | None]]:
    """The counts and values of a table by group, side and measure."""
    return {
        (one.group, one.side, one.measure): (one.estimate.matches, one.estimate.value)
        for one in found.measures
        if one.table == table
    }


def close(count: int, value: float) -> tuple[int, object]:
    return count, pytest.approx(value)


def test_the_match_types_by_hand() -> None:
    # Team A loses 4 of the 20 league matches and none of the 20 tournament matches.
    ledger = [
        engine_match(number, day=11 + number % 5, games=((5, 11),) if number < 4 else ((11, 5),))
        for number in range(20)
    ] + [engine_match(20 + n, day=30, match_type=MatchType.TOURNAMENT) for n in range(20)]
    data = cycle_with(ledger, scored=tuple(ledger))
    found = informed(data)
    side = "Locked release"
    table = values(found, "match_type")
    assert table["league", side, "brier"] == close(20, (16 * 0.04 + 4 * 0.64) / 20)
    assert table["league", side, "accuracy"] == close(20, 0.8)
    # The favourite is expected to get 0.6 and gets 0.6875 or 0.3125.
    assert table["league", side, "favourite_bias"] == close(20, (16 * 0.0875 - 4 * 0.2875) / 20)
    assert {measure for _, _, measure in table} == {
        "brier",
        "log_loss",
        "accuracy",
        "favourite_bias",
    }
    assert table["tournament", side, "brier"] == close(20, 0.04)
    assert table["self_reported", side, "accuracy"] == (0, None)
    assert {group for group, _, _ in table} == {kind.value for kind in MatchType}


def test_a_group_of_fewer_than_20_matches_has_a_count_and_nothing_else() -> None:
    assert MIN_MATCHES == 20
    ledger = [engine_match(number, day=11 + number) for number in range(20)]
    for count in (19, 20):
        data = cycle_with(ledger, scored=tuple(ledger[:count]))
        league = [
            one.estimate
            for one in informed(data).measures
            if (one.table, one.group) == ("match_type", "league")
        ]
        assert len(league) == 4
        for one in league:
            if count == 19:
                assert one == Estimate(19, None, None, None)
            else:
                assert one.value is not None
                # So few matches are never on 30 dates.
                assert (one.two_way, one.by_date) == (None, None)


def test_the_matches_of_the_window_are_counted_by_kind() -> None:
    singles = {"a": (1,), "b": (3,), "rating_format": RatingFormat.SINGLES}
    rally = {"game_format": GameFormat(scoring=ScoringType.RALLY)}
    tournament = {"match_type": MatchType.TOURNAMENT}
    ledger = [
        engine_match(1, day=10, **singles),
        engine_match(2, day=10, **rally),
        engine_match(3, day=10, **tournament),
        engine_match(4, day=11, **singles),
        engine_match(5, day=11, **singles),
        engine_match(6, day=12, **rally),
        *(engine_match(number, day=13, **tournament) for number in (7, 8, 9)),
        engine_match(10, day=14),
    ]
    events = {3: "E-TEST-0001", 7: "E-TEST-0002", 8: "E-TEST-0002", 9: "E-TEST-0003"}
    events[10] = "E-TEST-0004"  # an event of a league
    records = [
        replace(record, event=events.get(number))
        for number, record in enumerate(records_of(ledger), start=1)
    ]
    found = informed(replace(cycle_of(ledger), records=tuple(records)))
    assert found.window == WindowPlay(singles=2, rally=1, tournaments=2, tournament_matches=3)


def experience_ledger() -> list[Match]:
    """Twenty foursomes that each play six times in the window, on six days."""
    return [
        engine_match(6 * number + turn, day=11 + turn, a=foursome(number)[0], b=foursome(number)[1])
        for number in range(20)
        for turn in range(6)
    ]


def test_the_experience_groups_by_hand() -> None:
    data = cycle_with(experience_ledger())
    table = values(informed(data), "experience")
    for group, count in (("0", 20), ("1 to 4", 80), ("5 or more", 20)):
        for side, measure, value in (
            ("Locked release", "brier", 0.04),
            ("Engine defaults", "brier", 0.09),
            ("Elo, tuned and calibrated", "brier", 0.16),
            ("Locked release", "accuracy", 1),
            ("Engine defaults", "accuracy", 1),
            ("Elo, tuned and calibrated", "accuracy", 1),
            # Row minus locked release, as in the table of the baselines.
            ("Engine defaults minus locked release", "brier", 0.05),
            ("Elo, tuned and calibrated minus locked release", "brier", 0.12),
        ):
            assert table[group, side, measure] == close(count, value)
    assert len(table) == 3 * 8


def test_the_experience_groups_have_only_matches_that_all_three_predict() -> None:
    ledger = experience_ledger()
    last = ledger[5].match_id  # the sixth match of the first foursome
    for left_out in ("locked", "default"):
        data = cycle_with(ledger, **{left_out: without(flat(ledger, 0.6, 0.8), last)})
        table = values(informed(data), "experience")
        group = {key[1]: found for key, found in table.items() if key[0] == "5 or more"}
        assert group["Engine defaults"] == (19, None)
        # The defaults get counts only, so they take no match out of the others' group.
        others = {count for side, (count, _) in group.items() if not side.startswith("Engine")}
        assert others == ({19} if left_out == "locked" else {20})
        assert table["1 to 4", "Locked release", "brier"] == close(80, 0.04)


def test_history_counts_as_experience_and_is_not_in_a_group() -> None:
    ledger = experience_ledger()
    before = [
        engine_match(200 + number, day=1, a=foursome(number)[0], b=foursome(number)[1])
        for number in range(20)
    ]
    table = values(informed(cycle_with([*before, *ledger])), "experience")
    counts = [table[group, "Locked release", "brier"][0] for group in ("0", "1 to 4", "5 or more")]
    assert counts == [0, 80, 40]


def tournament_ledger() -> list[Match]:
    """Six matches of history, a tournament day of 20 and one of 2, by the same teams."""
    history = [engine_match(number, day=number) for number in range(6)]
    first = [
        engine_match(10 + n, day=20, sequence=n, match_type=MatchType.TOURNAMENT) for n in range(20)
    ]
    second = [
        engine_match(40 + n, day=30, sequence=n, match_type=MatchType.TOURNAMENT) for n in range(2)
    ]
    return [*history, *first, engine_match(50, day=25), *second]


def test_live_against_frozen_by_hand() -> None:
    ledger = tournament_ledger()
    data = cycle_of(ledger)
    found = informed(data)

    def frozen(day: int) -> float:
        date = DAY + timedelta(days=day)
        before = [match for match in ledger if match.played_on < date]
        engine = replay(before, cfg=CFG, as_of=date - timedelta(days=1))
        match = ledger[6]
        return engine.predict_win_probability(
            match.team_a, match.team_b, match.rating_format, match.game_format, match.best_of
        )

    # Team A wins every match, and the frozen release gives it the same chance all day.
    chances = {20: frozen(20), 30: frozen(30)}
    tournament = [match for match in ledger if match.match_type is MatchType.TOURNAMENT]
    differences = [
        (1 - data.locked[match.match_id].win_probability) ** 2
        - (1 - chances[(match.played_on - DAY).days]) ** 2
        for match in tournament
    ]
    table = values(found, "live_frozen")
    side = "Live minus frozen"
    assert table["all", side, "brier"] == close(22, sum(differences) / 22)
    assert table["5 or more", side, "brier"] == close(22, sum(differences) / 22)
    assert table["0", side, "brier"] == (0, None)
    assert found.tournament_days == 2
    # Learning from the same teams' wins within the day helps here.
    assert sum(differences) < 0


def test_a_new_player_can_be_predicted_from_frozen_ratings() -> None:
    match = engine_match(1, day=20)
    known = [engine_match(number, day=number, b=(5, 6)) for number in range(2, 9)]
    assert frozen_chances([match], [match], CFG) == {match_id(1): 0.5}
    # Players 3 and 4 have not played before, and players 1 and 2 have won seven times.
    engine = replay(known, cfg=CFG, as_of=DAY + timedelta(days=19))
    for name in match.team_b:
        engine.add_player(Player(id=name))
    chance = engine.predict_win_probability(
        match.team_a, match.team_b, match.rating_format, match.game_format
    )
    assert frozen_chances([*known, match], [match], CFG) == {match_id(1): chance}
    assert chance > 0.5


def test_a_match_of_the_same_day_does_not_change_the_frozen_ratings() -> None:
    ledger = tournament_ledger()
    day = [match for match in ledger if match.played_on == DAY + timedelta(days=20)]
    turned = [replace(match, games=((5, 11),)) if match in day else match for match in ledger]
    assert frozen_chances(ledger, day, CFG) == frozen_chances(turned, day, CFG)


def test_the_months_by_hand() -> None:
    # The lock date is 11 March, and the window starts on the 12th.
    ledger = [engine_match(number, day=-28 + number // 5) for number in range(30)]
    ledger += [engine_match(30 + number, day=10 + number // 20) for number in range(40)]
    ledger += [engine_match(70 + number, day=35) for number in range(20)]
    ledger[10] = replace(ledger[10], games=((5, 11),))
    found = informed(cycle_with(ledger))
    table = values(found, "month")
    side = "Locked release"
    assert table["2027-03", side, "brier"] == close(20, 0.04)
    assert table["2027-04", side, "brier"] == close(20, 0.04)
    assert len(table) == 4


def test_a_month_leaves_out_what_the_locked_release_declined() -> None:
    ledger = [engine_match(number, day=11 + number % 3) for number in range(30)]
    data = cycle_with(ledger, locked=without(flat(ledger, 0.6, 0.8), match_id(29)))
    table = values(informed(data), "month")
    assert table["2027-03", "Locked release", "brier"][0] == 24


@pytest.fixture
def uneven() -> CycleData:
    """Four scored matches that team A wins 11-5, but for the third."""
    ledger = [engine_match(number, day=10 + number) for number in range(1, 5)]
    ledger[2] = replace(ledger[2], games=((5, 11),))
    chosen = {1: (0.55, 0.62), 2: (0.58, 0.66), 3: (0.52, 0.68), 4: (0.41, 0.31)}
    locked = {match_id(n): Prediction(match_id(n), *one) for n, one in chosen.items()}
    return cycle_with(ledger, scored=tuple(ledger), locked=locked)


def test_the_reliability_tables_by_hand(uneven: CycleData) -> None:
    tables = {(one.side, one.predicts): one for one in informed(uneven).reliability}
    wins = tables["Locked release", "win_probability"]
    assert wins.matches == 4
    low, high = wins.bins
    assert (low.bin.lower, low.bin.count, low.bin.predicted, low.bin.observed) == (0.3, 1, 0.31, 1)
    assert low.interval is None  # one date
    assert (high.bin.lower, high.bin.count) == (0.6, 3)
    assert high.bin.predicted == pytest.approx((0.62 + 0.66 + 0.68) / 3)
    assert high.bin.observed == pytest.approx(2 / 3)
    assert high.interval is None  # three dates, so its ends would be those of single dates

    shares = tables["Locked release", "point_share"]
    assert [(one.bin.lower, one.bin.count) for one in shares.bins] == [(0.4, 1), (0.5, 3)]
    assert shares.bins[1].bin.predicted == pytest.approx(0.55)
    assert shares.bins[1].bin.observed == pytest.approx((0.6875 * 2 + 0.3125) / 3)


@pytest.mark.parametrize("dates", [4, 29, 30])
def test_a_bin_has_the_date_interval_of_its_observed_mean(dates: int) -> None:
    matches = [engine_match(number, day=number % dates) for number in range(2 * dates)]
    won = [float(number % 3 > 0) for number in range(2 * dates)]
    chances = [0.65] * len(matches)
    [private] = bin_rows(matches, chances, won, FEW, private=True)
    assert private.interval is not None
    assert private.interval == estimate(matches, won, FEW, private=True).by_date
    [shown] = bin_rows(matches, chances, won, FEW)
    assert shown == (private if dates == 30 else replace(private, interval=None))


def test_each_tuned_baseline_has_its_calibrated_reliability_on_the_common_set(
    uneven: CycleData,
) -> None:
    table = replace(table_of(uneven), common=uneven.scored[:3])
    tables = build_information(uneven, table, FEW).reliability
    assert [(one.side, one.predicts) for one in tables] == [
        ("Locked release", "win_probability"),
        ("Locked release", "point_share"),
        *((f"{name}, tuned and calibrated", "win_probability") for name in SYSTEMS),
    ]
    for one in tables[2:]:
        assert one.matches == 3
        assert [(found.bin.lower, found.bin.predicted) for found in one.bins] == [
            (0.6, pytest.approx(0.6))
        ]


def test_the_bias_against_the_exact_share_by_hand(uneven: CycleData) -> None:
    exact = {p: expected_match_share(p, uneven.scored[0]) for p in (0.55, 0.58, 0.52, 0.41)}
    # The favourite is team A in the first three matches and team B in the last.
    bias = (
        (0.6875 - exact[0.55])
        + (0.6875 - exact[0.58])
        + (0.3125 - exact[0.52])
        + (exact[0.41] - 0.6875)
    ) / 4
    assert values(informed(uneven), "exact_share") == {
        ("all", "Locked release", "favourite_bias"): close(4, bias)
    }


def test_an_even_share_makes_team_a_the_favourite(uneven: CycleData) -> None:
    even = flat(uneven.ledger, 0.5, 0.5)
    table = values(informed(replace(uneven, locked=even)), "exact_share")
    assert table["all", "Locked release", "favourite_bias"] == close(4, (3 * 0.1875 - 0.1875) / 4)


@pytest.mark.parametrize("rule", ["parameter-set", "feature"])
def test_a_parameter_set_is_also_compared_with_no_burn_in(rule: str) -> None:
    # The burn-in is before the window, which has twenty matches.
    ledger = [engine_match(number, day=6 + number) for number in range(25)]
    data = cycle_with(
        ledger,
        plan=replace(NO_CANDIDATE, rule=rule),
        candidate=flat(ledger, 0.6, 0.9),
    )
    table = values(informed(data), "no_burn_in")
    if rule == "feature":
        assert table == {}
        return
    assert table["all", "Locked release", "brier"] == close(20, 0.04)
    assert table["all", "Candidate", "brier"] == close(20, 0.01)
    # Positive favours the candidate, as in the criteria.
    assert table["all", "Locked release minus candidate", "brier"] == close(20, 0.03)
    assert table["all", "Locked release minus candidate", "log_loss"][1] > 0
    assert len(table) == 6


def test_a_cycle_without_a_candidate_has_no_result_without_burn_in() -> None:
    assert values(informed(cycle_with(experience_ledger())), "no_burn_in") == {}


def test_the_settling_and_stability_of_a_few_players_are_not_given() -> None:
    found = informed(cycle_of(small_ledger()))
    assert found.settling is None
    assert (found.stability.weekly_change, found.stability.rank_correlation) == (None, None)


def test_a_cycle_with_no_match_at_all_has_every_part() -> None:
    found = informed(cycle_of([]))
    assert found.window == WindowPlay(0, 0, 0, 0)
    assert values(found, "month") == {}
    assert found.tournament_days == 0
    assert all(one.bins == () and one.matches == 0 for one in found.reliability)
    assert {one.estimate for one in found.measures} == {Estimate(0, None, None, None)}


def codes_in(value: object) -> list[str]:
    return re.findall(r"\b[A-Z]-[A-Za-z0-9-]+", repr(value))


def test_no_code_is_in_the_result() -> None:
    data = cycle_with(experience_ledger())
    records = tuple(
        replace(one, event="E-TEST-0001", club="C-TEST-0001", submitter="S-testdesk")
        for one in data.records
    )
    data = replace(data, records=records, scored=data.ledger)
    assert len(codes_in(records[0])) > 5
    assert codes_in(informed(data)) == []
