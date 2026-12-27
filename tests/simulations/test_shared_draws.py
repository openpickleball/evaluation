# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the worlds of a part share, and what the report's summary says about it."""

import pytest
from small_study import OPEN, made_up
from test_study_report import section

from open_evaluation.simulations.self_reported import PARTS
from open_evaluation.simulations.study import PLAYED, Part, World
from open_evaluation.simulations.study_report import markdown

WEIGHTS, REPEATS = PARTS
SEED = 6


def summary(look: tuple[float, ...] = (0.3, 10.0, 0.1, 5.0, *[0.0] * 6)) -> str:
    return section(markdown(made_up(lambda *_: OPEN, look=look)), "Summary")


def schedule(world: World) -> list[tuple[object, ...]]:
    """Who met whom on 5 nights, of which one is joint."""
    league = world.play(SEED, 1, 5)
    return [(m.night, m.team_a, m.team_b) for m in league.moments if m.place == PLAYED]


@pytest.mark.parametrize("part", PARTS, ids=lambda part: part.name)
def test_players_that_worlds_share_start_with_the_same_skills(part: Part) -> None:
    # Skill changes after the first night at the earliest.
    skills = [world.play(SEED, 1, 1).skill for world in part.worlds]
    for skill in skills:
        for other in skills:
            shared = skill.keys() & other.keys()
            assert len(shared) >= 28
            assert all(skill[player] == other[player] for player in shared)
    assert "the same true skills" in summary()


def test_only_worlds_of_one_population_share_their_schedules() -> None:
    assert all(schedule(world) == schedule(WEIGHTS.worlds[0]) for world in WEIGHTS.worlds)
    by_population: dict[str, list[list[tuple[object, ...]]]] = {}
    for world in REPEATS.worlds:
        by_population.setdefault(world.name.split(":")[0], []).append(schedule(world))
    assert len(by_population) == 5
    firsts = []
    for found in by_population.values():
        assert all(each == found[0] for each in found)
        assert found[0] not in firsts
        firsts.append(found[0])


def test_the_summary_claims_shared_schedules_only_for_one_population() -> None:
    told = summary()
    assert "The worlds of one part share" not in told
    assert (
        "All worlds of part 1 also have the same schedules, and so do the worlds of one "
        "population in part 2"
    ) in told
    assert "not independent confirmations" in told


@pytest.mark.parametrize("declined", [0.0, 50.0])
def test_the_worlds_with_a_seldom_limit_are_introduced_as_a_count(declined: float) -> None:
    told = summary((0.3, 10.0, 0.1, 5.0, 100.0, declined, 0.0, 0.0, 0.0, 0.0))
    assert "These are the worlds" not in told
    assert "In how many worlds the present limit" in told


def test_the_summary_names_the_table_with_the_shares() -> None:
    text = markdown(made_up(lambda *_: OPEN))
    told = section(text, "Summary")
    named = "How often the present repeat limit applied"
    assert f'"{named}"' in told
    for heading in ("Part 1: the weight", "Part 2: the repeat limit"):
        assert f'"{heading}"' in told
        assert f"\n{named}" in section(text, heading)
