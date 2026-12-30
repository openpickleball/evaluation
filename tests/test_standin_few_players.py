# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stand-in on a night with too few players for a match of another group."""

from collections import Counter

from open_evaluation.dataset import data_version, matches_csv
from open_evaluation.eligibility import GROUPS, SIDE_OUT_DOUBLES, group_of
from open_evaluation.standin import generate


def test_a_night_with_too_few_players_has_no_match_of_that_group() -> None:
    records = generate(9, every_group=True)
    counts = Counter(group_of(one.match) for one in records)
    assert counts.keys() == set(GROUPS)
    doubles = [one for one in records if group_of(one.match) is SIDE_OUT_DOUBLES]
    assert doubles == generate(9)


def test_a_seed_that_always_worked_still_gives_the_same_bytes() -> None:
    assert data_version(matches_csv(generate(1, every_group=True))) == "ef89f2d69977"
