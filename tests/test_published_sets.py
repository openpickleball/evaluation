# SPDX-License-Identifier: AGPL-3.0-or-later
"""The matches behind each published result are recorded where the result is computed."""

from dataclasses import replace
from pathlib import Path

import pytest
from open_engine import Match, MatchType

from conftest import engine_match
from open_evaluation.compared_reports import SETS_FILE, compare_with_earlier, read_sets, sets_file
from open_evaluation.information import build_information
from open_evaluation.play_checks import build_play_checks
from open_evaluation.published_sets import Compared, publishes, recorded_sets
from open_evaluation.records import Records
from open_evaluation.rows import build_table, compare_candidate
from score_data import cycle_of
from test_information import foursome
from test_play_checks import COUNTS

FEW = 20  # resamples


def ledger() -> list[Match]:
    """Two known foursomes with a history, and 30 matches of newcomers, in two types."""
    history = [
        engine_match(10 * f + n, day=n, a=foursome(f)[0], b=foursome(f)[1])
        for f in (0, 1)
        for n in range(5)
    ]
    kinds = (MatchType.LEAGUE, MatchType.TOURNAMENT)
    known = [
        engine_match(
            100 + n,
            day=11 + n % 28,
            a=foursome(n % 2)[0],
            b=foursome(n % 2)[1],
            match_type=kinds[n < 25],
        )
        for n in range(50)
    ]
    new = [
        engine_match(200 + n, day=12 + n % 9, a=foursome(n + 2)[0], b=foursome(n + 2)[1])
        for n in range(30)
    ]
    return [*history, *known, *new]


def test_every_result_has_its_matches_among_the_recorded_sets() -> None:
    data = cycle_of(ledger())
    # Twenty, because a candidate that declined fewer gets counts only.
    declined = {match.match_id for match in data.scored[:20]}
    part = {key: one for key, one in data.default.items() if key not in declined}
    plan = replace(data.plan, rule="parameter-set")
    data = replace(data, candidate=part, plan=plan)
    with recorded_sets() as sets:
        table = build_table(data, FEW)
        comparison = compare_candidate(data, FEW)
        information = build_information(data, table, FEW)
        checks = build_play_checks(data, COUNTS)

    def ids(matches: object) -> frozenset[str]:
        return frozenset(match.match_id for match in matches)

    tournament = [one for one in data.window if one.match_type is MatchType.TOURNAMENT]
    for expected in (
        data.scored,
        table.common,
        comparison.common,
        [one for one in data.window if one.match_id in part],
        data.window,  # every match has a submitting team
        tournament,
        [one for one in data.scored if one.match_type is MatchType.LEAGUE],
    ):
        assert ids(expected) in sets
    sizes = {len(one) for one in sets}
    shown = [one.estimate for one in information.measures if one.estimate.value is not None]
    assert {one.matches for one in shown} <= sizes
    assert {row.bin.count for one in information.reliability for row in one.bins} <= sizes
    assert checks.submitting_team.share_won is not None
    names = {one.table for one in information.measures}
    assert names == {
        "match_type",
        "experience",
        "live_frozen",
        "month",
        "exact_share",
        "no_burn_in",
        "break",
    }


def test_nothing_is_recorded_outside_and_an_empty_result_has_no_set() -> None:
    publishes([engine_match(1)])
    with recorded_sets() as sets:
        publishes([])
    publishes([engine_match(2)])
    assert sets == set()


ONE, TWO = frozenset({"a", "b"}), frozenset({"c"})


@pytest.mark.parametrize(
    ("kept", "expected"),
    [
        (sets_file({TWO, ONE}, Compared()), Compared()),
        (sets_file({ONE}, Compared()), Compared(differs=True)),
        (sets_file({ONE, TWO, frozenset({"a"})}, Compared()), Compared(differs=True)),
        (sets_file({ONE, TWO}, Compared()).replace(b'"format": 1', b'"format": 2'), None),
        (b"{}", None),
        (b"\xff", None),
    ],
)
def test_a_report_is_compared_with_what_an_earlier_one_kept(
    kept: bytes, expected: Compared | None, tmp_path: Path
) -> None:
    store = Records(tmp_path / "records")
    for data in (b"with a report", b"with none"):
        store.add_run(1, data)
    store.write_run_file(1, 1, "report/report.md", b"public")
    log = dict.fromkeys(store.runs(1))
    # A report without its sets, as of an older version, cannot be compared.
    unknown = Compared(unknown=True)
    assert compare_with_earlier(store, 1, log, {ONE, TWO}, "report/report.md") == unknown
    store.write_run_file(1, 1, SETS_FILE, kept)
    found = compare_with_earlier(store, 1, log, {ONE, TWO}, "report/report.md")
    assert found == (expected or unknown)


def test_the_sets_are_read_back_with_how_they_compared(tmp_path: Path) -> None:
    store = Records(tmp_path / "records")
    store.add_run(1, b"run")
    store.write_run_file(1, 1, SETS_FILE, sets_file({TWO, ONE}, Compared(differs=True)))
    assert read_sets(store, 1, 1).sets == (("a", "b"), ("c",))
    assert read_sets(store, 1, 1).compared == Compared(differs=True)
