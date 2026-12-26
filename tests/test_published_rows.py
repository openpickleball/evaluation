# SPDX-License-Identifier: AGPL-3.0-or-later
"""The rows that every report has are those of its tables, and no others.

With fewer common matches than scored ones, no table has a number of the locked release on all
scored matches, but for its bins.
"""

import pytest
from open_engine import MatchType

from open_evaluation.information import build_information, published_results
from open_evaluation.rows import build_table, compare_candidate
from open_evaluation.segment_groups import published_rows, segments_of
from score_repo import FEW
from segment_data import Played, club, cycle, rate_as_chosen

LEAGUE, TOURNAMENT = MatchType.LEAGUE, MatchType.TOURNAMENT


def test_a_club_gives_way_without_the_accuracy_on_all_scored_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The defaults declined the club, and the candidate some of the league. No table of types is
    # shown, so the bins, the common matches and the club give the three even calls.
    def won(n: int) -> bool:
        return n % 5 > 1

    played = [
        *[Played(club=club(1), chance=0.7 if n % 2 else 0.3, default=None) for n in range(50)],
        *[Played(chance=0.5, won=won(n)) for n in range(3)],
        *[Played(chance=0.55, won=won(n)) for n in range(80)],
        *[Played(chance=0.3, won=won(n)) for n in range(60)],
        *[Played(chance=0.3, candidate=None, won=won(n)) for n in range(30)],
        *[Played(MatchType.REC_VERIFIED, chance=0.3, won=won(n)) for n in range(16)],
    ]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    [first] = [one for one in segments_of(data).segments if one.name == "Club 1"]
    assert (len(first.matches), first.hidden) == (50, "withheld")


@pytest.mark.parametrize(
    ("default", "candidate"), [(0, 0), (40, 0), (0, 40), (40, 40), (5, 0), (0, 5), (5, 5)]
)
def test_the_rows_are_those_of_the_tables(default: int, candidate: int) -> None:
    """The first matches are declined by the defaults, and the last ones by the candidate."""
    played = [
        Played(
            kind=LEAGUE if n % 2 else TOURNAMENT,
            chance=0.7,
            default=None if n < default else 0.6,
            candidate=None if n >= 200 - candidate else 0.6,
        )
        for n in range(200)
    ]
    data = cycle(played)
    table = build_table(data, FEW)
    compared = compare_candidate(data, FEW).shown()
    information = build_information(data, table, FEW)
    sizes = {table.rows[0].metrics["accuracy"].matches}
    if compared.locked["accuracy"].value is not None:
        sizes.add(compared.locked["accuracy"].matches)
    sizes |= {
        one.estimate.matches
        for one in information.measures
        if one.table == "match_type" and one.estimate.value is not None
    }
    # Every match is in bin 7 of the locked release, which is always there.
    assert {len(row) for row in published_rows(data).locked_errors} == sizes
    assert {len(row) for row in published_rows(data).results} == sizes | {200}
    plain = cycle(played, "none")
    expected = {build_table(plain, FEW).rows[0].metrics["accuracy"].matches}
    assert {len(row) for row in published_rows(plain).locked_errors} == expected | {
        one.estimate.matches
        for one in information.measures
        if one.table == "match_type" and one.estimate.value is not None
    }
    assert published_results(plain)
