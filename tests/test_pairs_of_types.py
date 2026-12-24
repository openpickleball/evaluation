# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two match types together can be a month but for a few matches, when neither is alone."""

from open_engine import MatchType

from conftest import engine_match
from set_algebra import few_apart
from test_hidden_groups import of_table, shown_groups
from test_information import cycle_with, informed

MARCH, APRIL = 11, 31  # the first days of the two months that are in the window
GRID = {
    (MARCH, MatchType.TOURNAMENT): 40,
    (MARCH, MatchType.LEAGUE): 40,
    (MARCH, MatchType.SELF_REPORTED): 5,
    (APRIL, MatchType.REC_VERIFIED): 45,
    (APRIL, MatchType.SELF_REPORTED): 45,
}


def test_a_month_that_is_two_types_and_a_few_matches_is_withheld() -> None:
    ledger = [engine_match(number, day=-50 + number) for number in range(5)]
    ledger += [
        engine_match(100 * place + number, day=first + number % 8, match_type=kind)
        for place, ((first, kind), count) in enumerate(GRID.items(), start=1)
        for number in range(count)
    ]
    data = cycle_with(ledger)
    assert len(data.scored) == sum(GRID.values())
    sets = {
        kind.value: frozenset(m.match_id for m in data.scored if m.match_type is kind)
        for kind in MatchType
    }
    months = {
        month: frozenset(m.match_id for m in data.scored if f"{m.played_on:%Y-%m}" == month)
        for month in ("2027-03", "2027-04")
    }
    # March less the tournaments and the leagues is five matches, and no single type is near.
    assert few_apart([*sets.values(), *months.values()]) == 5
    for kind in sets.values():
        assert all(len(kind ^ month) >= 20 for month in months.values())

    found = informed(data)
    assert shown_groups(of_table(found, "match_type")) == {one for one in sets if sets[one]}
    measures = of_table(found, "month")
    assert shown_groups(measures) == set()
    assert {one.group for one in measures if one.withheld} == set(months)
