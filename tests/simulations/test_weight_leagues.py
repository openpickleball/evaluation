# SPDX-License-Identifier: AGPL-3.0-or-later
"""The leagues with a known team weight, against a second and simpler way to play them."""

import random
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from itertools import pairwise

import pytest
from open_engine import Config, Match, MatchType, expected_point_share

from open_evaluation.eligibility import eligible
from open_evaluation.simulations.league import play_game
from open_evaluation.simulations.weight_leagues import (
    PAIR_STAYS,
    TRUE_WEIGHTS,
    WORLDS,
    WeightWorld,
    form_sd,
    grow,
    night_day,
    seed_of,
    skill_factor,
)

V1 = Config.published("v1")
SEED = 7
WORLD = {world.name: world for world in WORLDS}
WIDE = "random partners, wide skills"
CELLS = [(world.name, weight) for world in WORLDS for weight in TRUE_WEIGHTS]
FEW = {"players": 24, "courts": 2}


def test_the_worlds_and_weights_are_those_of_the_plan() -> None:
    assert WORLDS == (
        WeightWorld("random partners, wide skills"),
        WeightWorld("random partners, narrow skills", skill_sd=0.3),
        WeightWorld("mostly fixed partners", pairs=48),
        WeightWorld("skewed skills", skewed=True),
        WeightWorld("changing skill", step_sd=0.03),
        WeightWorld("uneven noise", uneven=True),
        WeightWorld("compressed weak end", compressed=True),
    )
    plain = WeightWorld("x")
    assert (plain.players, plain.courts, plain.skill_sd) == (120, 10, 0.6)
    assert (plain.pairs, plain.skewed, plain.step_sd) == (0, False, 0.0)
    assert (plain.uneven, plain.compressed) == (False, False)
    assert PAIR_STAYS == 0.9
    assert TRUE_WEIGHTS == {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}


def test_every_league_starts_from_a_text_of_its_own() -> None:
    names = [(name, weight, number) for name, weight in CELLS for number in (0, 1)]
    assert len({seed_of(SEED, *one).random() for one in names}) == len(names) == 42


def test_the_nights_are_mondays_and_thursdays() -> None:
    days = [night_day(night) for night in range(170)]
    assert days[:3] == [date(2025, 1, 6), date(2025, 1, 9), date(2025, 1, 13)]
    assert {day.strftime("%A") for day in days} == {"Monday", "Thursday"}
    assert all(later > earlier for earlier, later in pairwise(days))


@pytest.mark.parametrize(
    "skill, sd", [(2.0, 1.2), (3.0, 1.2), (3.4, 1.0), (3.8, 0.8), (4.6, 0.4), (6.0, 0.4)]
)
def test_the_form_of_a_stronger_player_varies_less(skill: float, sd: float) -> None:
    assert form_sd(skill) == pytest.approx(sd)


@pytest.mark.parametrize(
    "level, factor", [(2.0, 0.5), (3.4, 0.5), (3.6, 0.625), (3.8, 0.75), (4.2, 1.0), (6.0, 1.0)]
)
def test_skills_count_for_less_at_a_lower_level(level: float, factor: float) -> None:
    assert skill_factor(level) == pytest.approx(factor)


def by_hand(
    name: str, weight: str, number: int, nights: int
) -> tuple[list[Match], list[dict[str, float]]]:
    """The matches of some nights as (teams, score, day), from the text of the plan alone."""
    start = random.Random(f"{SEED}-team weight, {name}, {weight}-{number}")
    skills, schedule, form, rallies, steps = (random.Random(start.getrandbits(64)) for _ in "12345")
    w = {"0.50": 0.5, "0.58": 0.58, "2/3": 2 / 3}[weight]
    players = [f"P{at:03d}" for at in range(1, 121)]
    if name == "skewed skills":
        drawn = [3.0 + skills.gammavariate(2, 0.4) for _ in players]
    else:
        sd = 0.3 if "narrow" in name else 0.6
        drawn = [skills.gauss(3.8, sd) for _ in players]
    skill = {p: min(6.0, max(2.0, s)) for p, s in zip(players, drawn, strict=True)}
    mixed = schedule.sample(players, 120) if "fixed" in name else []
    pairs = [(mixed[at], mixed[at + 1]) for at in range(0, 96, 2)] if mixed else []
    played, nightly = [], []

    def strength(team: tuple[str, str]) -> float:
        low, high = sorted(skill[p] for p in team)
        return w * low + (1 - w) * high

    for night in range(nights):
        if night and name == "changing skill":
            for p in players:
                skill[p] = min(6.0, max(2.0, skill[p] + steps.gauss(0, 0.03)))
        nightly.append(dict(skill))
        at = 0
        for _ in range(4):
            if pairs:
                stay = [schedule.random() < 0.9 for _ in range(48)]
                together = [pair for pair, one in zip(pairs, stay, strict=True) if one]
                apart = [p for pair, one in zip(pairs, stay, strict=True) if not one for p in pair]
                loose = schedule.sample(mixed[96:] + apart, 24 + len(apart))
                teams = together + [(loose[k], loose[k + 1]) for k in range(0, len(loose), 2)]
                assert len(teams) == 60
                teams = schedule.sample(teams, 20)
            else:
                present = schedule.sample(players, 40)
                schedule.shuffle(present)
                teams = [(present[k], present[k + 1]) for k in range(0, 40, 2)]
            for k in range(0, 20, 2):
                a, b = teams[k], teams[k + 1]
                if name == "uneven noise":
                    one = [
                        form.gauss(0, min(1.2, max(0.4, 1.2 - 0.5 * (skill[p] - 3.0))))
                        for p in a + b
                    ]
                    extra = (one[0] + one[1]) / 2 - (one[2] + one[3]) / 2
                else:
                    extra = form.gauss(0, 0.6)
                gap = strength(a) - strength(b)
                if name == "compressed weak end":
                    level = sum(skill[p] for p in a + b) / 4
                    gap *= min(1.0, max(0.5, 0.5 + (level - 3.4) * 0.5 / 0.8))
                share = expected_point_share(gap + extra, 0.0, 2.9)
                day = date(2025, 1, 6) + timedelta(days=night // 2 * 7 + night % 2 * 3)
                played.append((a, b, play_game(rallies, share), day, at))
                at += 1
    return played, nightly


@pytest.mark.parametrize("name, weight", CELLS)
def test_each_world_is_played_as_the_plan_says(name: str, weight: str) -> None:
    nights = 9
    expected, skills = by_hand(name, weight, 3, nights)
    rng = seed_of(SEED, name, weight, 3)
    # Few matches are eligible before the sixth night, so this ends on a later one.
    (found,) = grow(rng, WORLD[name], TRUE_WEIGHTS[weight], (60,))
    count = len(found.matches)
    assert 40 * 4 < count <= 40 * nights
    assert [
        (one.team_a, one.team_b, one.games[0], one.played_on, one.sequence) for one in found.matches
    ] == expected[:count]
    assert dict(found.skill) == skills[(count - 1) // 40]


def test_a_match_is_a_verified_league_match_with_a_name_of_its_own() -> None:
    (found,) = grow(seed_of(SEED, WIDE, "0.50", 0), WORLD[WIDE], 0.5, (5,))
    assert {one.match_type for one in found.matches} == {MatchType.LEAGUE}
    assert len({one.match_id for one in found.matches}) == len(found.matches)


def small(name: str = WIDE, **changes: object) -> WeightWorld:
    return replace(WORLD[name], **{**FEW, **changes})


def test_a_size_ends_with_the_match_that_is_its_last_eligible_one() -> None:
    sizes = (3, 17, 40)
    world = small("changing skill")
    grown = grow(seed_of(SEED, "x", "0.58", 1), world, 0.58, sizes)
    for size, one in zip(sizes, grown, strict=True):
        assert len(eligible(one.matches, V1)) == size < len(one.matches)
        assert eligible(one.matches, V1)[-1] == one.matches[-1]
        assert one.matches == grown[-1].matches[: len(one.matches)]
    assert grown[0].skill != grown[-1].skill


def test_the_sizes_asked_for_change_no_match() -> None:
    alone, both = (
        grow(seed_of(SEED, "x", "0.58", 1), small(), 0.58, sizes) for sizes in ((40,), (3, 40))
    )
    assert alone[0] == both[1]


def test_most_partners_are_mostly_fixed_and_no_pair_is_always_together() -> None:
    world = WORLD["mostly fixed partners"]
    (found,) = grow(seed_of(SEED, world.name, "0.50", 0), world, 0.5, (1500,))
    partners: dict[str, Counter[str]] = {}
    for one in found.matches:
        for first, second in (one.team_a, one.team_b):
            partners.setdefault(first, Counter())[second] += 1
            partners.setdefault(second, Counter())[first] += 1
    most = {player: met.most_common(1)[0] for player, met in partners.items()}
    shares = {player: count / partners[player].total() for player, (_, count) in most.items()}
    fixed = {player for player, share in shares.items() if share > 0.6}
    assert len(fixed) == 96
    assert all(most[most[player][0]][0] == player for player in fixed)
    assert sum(shares[player] for player in fixed) / 96 == pytest.approx(0.9, abs=0.02)
    assert max(shares[player] for player in partners.keys() - fixed) < 0.3
