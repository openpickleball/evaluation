# SPDX-License-Identifier: AGPL-3.0-or-later
"""The part on lopsided teams: its bins, its residuals and the fit of the weight again."""

import csv
import io
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import timedelta

import pytest
from open_engine import Match, MatchType, ScoringType, expected_point_share

import few_matches
from few_matches import mean, row_of, two_way
from lopsided_data import (
    CANDIDATE,
    CUTOFF,
    PLAN,
    PLANNED,
    Teams,
    W,
    lopsided_cycle,
    number_of,
    rate_teams,
)
from made_up_leagues import league
from open_evaluation import OpenEvalError, candidate_sections, lopsided_teams, weight_fit
from open_evaluation.candidate_sections import SectionError, build_sections
from open_evaluation.cycle_data import CycleData
from open_evaluation.intervals import Interval
from open_evaluation.lopsided_teams import (
    BINS,
    COUNTS_ONLY,
    Lopsided,
    build_lopsided_teams,
    lopsided_of,
)
from open_evaluation.predict import predict
from open_evaluation.published_sets import recorded_sets
from open_evaluation.report_section import Section
from open_evaluation.segment_groups import FEW, WITHHELD, player_ratings_before, ratings_before
from open_evaluation.weight_fit import WeightFit, fit_team_weight, fit_weight
from score_data import CFG, RELEASE, cycle_of, plan_with, wide_ledger
from score_repo import FEW as FEW_RESAMPLES

FOUND = WeightFit(
    matches=432,
    dates=30,
    losses=(0.004,) * 11,
    best=0.7,
    fit=0.7312,
    two_way=Interval(0.7312, 0.61, 0.85),
    by_date=Interval(0.7312, 0.67, 0.79),
    other_k=None,
    offered=0.73,
    reason=None,
)
type Rated = Callable[[Sequence[Teams]], CycleData]


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lopsided_teams, "RESAMPLES", FEW_RESAMPLES)


@pytest.fixture
def rated(monkeypatch: pytest.MonkeyPatch) -> Rated:
    def make(teams: Sequence[Teams]) -> CycleData:
        data = lopsided_cycle(teams)
        rate_teams(monkeypatch, [(data, teams)])
        return data

    return make


@pytest.fixture
def canned(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[list[Match]]]:
    """Put a found fit in place of a real one. Returns the ledgers that it was asked for."""
    asked = []

    def put(found: WeightFit = FOUND) -> list[list[Match]]:
        def fit(ledger: list[Match], cfg: object) -> WeightFit:
            asked.append(ledger)
            return found

        monkeypatch.setattr(lopsided_teams, "fit_weight", fit)
        return asked

    return put


def lines(section: Section) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(section.files["lopsided-teams.csv"])))


def sizes(found: Lopsided) -> tuple[int, ...]:
    return tuple(len(one.matches) for one in found.bins)


def in_order(data: CycleData) -> list[Match]:
    """The scored matches in the order in which they were chosen."""
    return sorted(data.scored, key=lambda match: number_of(match.match_id))


def mixed(count: int, gap: float, start: int = 0) -> list[Teams]:
    """Matches whose lopsided team is A or B, the favourite or not, in every combination."""
    points = ((11, 3), (8, 11), (11, 9), (5, 11), (11, 7))
    return [
        Teams(
            gap_a=gap if n % 2 else 0.1,
            gap_b=0.1 if n % 2 else gap,
            locked=(0.61, 0.62, 0.38, 0.37)[n // 2 % 4],
            candidate=(0.60, 0.57, 0.36, 0.41)[n // 2 % 4],
            points=points[n % 5],
        )
        for n in range(start, start + count)
    ]


# The bins and the numbers.


def test_the_numbers_are_the_means_of_the_lopsided_teams(rated: Rated) -> None:
    teams = [
        replace(one, day=11 + n % 30)
        for own in (mixed(48, 0.5), mixed(40, 0.8), mixed(32, 1.6))
        for n, one in enumerate(own)
    ]
    data = rated(teams)
    found = lines(build_lopsided_teams(data))
    ends = {0: 48, 48: 88, 88: 120}
    for place, (first, last) in enumerate(ends.items()):
        for side in ("locked", "candidate"):
            rows = []
            for match in in_order(data)[first:last]:
                one = teams[number_of(match.match_id)]
                won, lost = one.points
                expected = getattr(one, side)
                if one.gap_a > one.gap_b:
                    rows.append(row_of(match, won / (won + lost) - expected))
                else:
                    rows.append(row_of(match, lost / (won + lost) - (1 - expected)))
            [line] = [
                one
                for one in found
                if (one["from"], one["side"]) == (("0.0", "0.5", "1.0")[place], side)
            ]
            assert (int(line["matches"]), line["hidden"]) == (last - first, "")
            assert float(line["value"]) == pytest.approx(mean(rows))
            _, low, high = two_way(rows)
            assert float(line["two_way_low"]) == pytest.approx(low)
            assert float(line["two_way_high"]) == pytest.approx(high)
            assert float(line["by_date_low"]) <= mean(rows) <= float(line["by_date_high"])


@pytest.mark.parametrize(
    ("gaps", "scale", "place"),
    [
        ((0.4999, 0.0), 2.9, 0),
        ((0.5, 0.0), 2.9, 1),
        ((0.0, 0.5), 2.9, 1),
        ((1.5, 1.0), 2.9, 1),
        ((0.9999, 0.0), 2.9, 1),
        ((1.0, 0.0), 2.9, 2),
        ((0.0, 1.0), 2.9, 2),
        ((1.0, 0.0), 5.8, 1),
        ((0.9999, 0.0), 5.8, 0),
        ((0.25, 0.0), 1.45, 1),
        ((0.7, 0.7), 2.9, None),
        ((0.7, 0.7 + 1e-12), 2.9, None),
        ((0.7, 0.7 + 1e-6), 2.9, 0),
    ],
)
def test_the_bin_is_by_how_much_larger_the_gap_is(
    gaps: tuple[float, float], scale: float, place: int | None, rated: Rated
) -> None:
    data = rated([Teams(*gaps)] * 20)
    scales = {**data.cfg.scale_by_scoring, ScoringType.SIDE_OUT: scale}
    cfg = replace(data.cfg, params_version=None, scale_by_scoring=scales)
    data = replace(data, cfg=cfg)
    with pytest.MonkeyPatch.context() as patch:
        rate_teams(patch, [(data, [Teams(*gaps)] * 20)])
        found = lopsided_of(data)
    assert sizes(found) == tuple(20 if place == one else 0 for one in range(3))
    assert found.equal == (20 if place is None else 0)
    if place is not None:
        assert {*found.bins[place].lopsided.values()} == {1 if gaps[0] > gaps[1] else -1}


def test_the_ratings_are_those_that_the_release_predicts_from() -> None:
    """Its expected share follows from them, so they are its own and from before the match."""
    data = cycle_of(league(0.75, 6))
    ratings = player_ratings_before(data)
    predicted = {one.match_id: one.expected for one in predict(data.ledger, data.cfg)}
    assert len(predicted) > 100 and len({*ratings.values()}) > 50
    scale = CFG.scale_by_scoring[ScoringType.SIDE_OUT]
    for name, expected in predicted.items():
        a1, a2, b1, b2 = ratings[name]
        assert expected_point_share((a1 + a2) / 2, (b1 + b2) / 2, scale) == expected
        assert ratings_before(data)[name] == sum(ratings[name]) / 4
    assert ratings[data.ledger[0].match_id] == (CFG.default_rating,) * 4


def test_only_matches_that_both_sides_predicted_are_in_the_bins(rated: Rated) -> None:
    teams = [*mixed(60, 0.5), *[replace(one, candidate=None) for one in mixed(30, 1.6)]]
    assert sizes(lopsided_of(rated(teams))) == (60, 0, 0)


def test_equal_gaps_are_only_counted(rated: Rated) -> None:
    section = build_lopsided_teams(rated([*mixed(60, 0.5), *[Teams(0.3, 0.3)] * 25]))
    assert "25 matches have two equal gaps" in section.body
    [line] = [one for one in lines(section) if one["kind"] == "equal_gaps"]
    assert {name: value for name, value in line.items() if value} == {
        "kind": "equal_gaps",
        "matches": "25",
    }


# What is left out.


def test_a_small_bin_is_a_count_only(rated: Rated) -> None:
    section = build_lopsided_teams(rated([*mixed(60, 0.5), *mixed(19, 0.8)]))
    assert "| 0.5 to below 1.0 | 19 | too few | too few | too few | too few |" in section.body
    assert "| 1.0 and above | 0 | no matches |" in section.body
    assert "- Too few:" in section.body and "Withheld:" not in section.body
    assert [(one["value"], one["hidden"]) for one in lines(section)[2:4]] == [("", FEW)] * 2


FIRST, SECOND = Teams(0.4, 0.0), Teams(0.8, 0.0)


@pytest.mark.parametrize(
    ("rest", "expected"),
    [
        ([Teams(1.6, 0.0)] * 10, (None, WITHHELD, FEW)),  # a small bin
        ([Teams(1.6, 0.0)] * 19, (None, WITHHELD, FEW)),
        ([Teams(1.6, 0.0)] * 20, (None, None, None)),
        ([Teams(0.7, 0.7)] * 10, (None, WITHHELD, None)),  # equal gaps
        ([Teams(0.7, 0.7)] * 20, (None, None, None)),
        ([Teams(0.4, 0.0, candidate=None)] * 25, (None, None, None)),
        # Team B is the lopsided team and team A the favourite.
        ([Teams(0.0, 1.6)] * 10, (None, WITHHELD, FEW)),
        # The point-share table has these ten alone already, so the bin tells nothing new.
        ([Teams(0.0, 1.6, locked=0.45)] * 10, (None, None, FEW)),
        ([], (None, None, None)),
    ],
)
def test_what_is_left_of_the_bias_over_all_matches_hides_a_bin(
    rest: list[Teams], expected: tuple[str | None, ...], rated: Rated
) -> None:
    """The largest bin is shown, and the next one would give the few that are left."""
    found = lopsided_of(rated([*[FIRST] * 40, *[SECOND] * 30, *rest]))
    assert tuple(one.hidden for one in found.bins) == expected


@pytest.mark.parametrize(
    ("own", "others", "every_second"),
    [
        ({"kind": MatchType.TOURNAMENT}, {}, {}),
        ({"locked": 0.65}, {}, {}),  # another bin of the point-share table
        ({"locked": 0.45}, {}, {}),
        ({"candidate": 0.45}, {}, {}),
        ({"default": 0.45}, {}, {}),
        # Here the favourites of that side say nothing, but those of the release do.
        ({}, {"candidate": None}, {"candidate": 0.45}),
        ({}, {"default": None}, {"default": 0.45}),
    ],
)
def test_each_published_share_can_hide_a_bin(
    own: dict[str, object],
    others: dict[str, object],
    every_second: dict[str, object],
    rated: Rated,
) -> None:
    """Seventy matches have a number of their own, and all but five of them are in the bin."""
    lopsided, equal = Teams(0.4, 0.0), Teams(0.7, 0.7)
    seventy = [*[lopsided] * 65, *[equal] * 5]

    def hidden(own: dict[str, object], others: dict[str, object]) -> str | None:
        teams = [
            *[
                replace(one, **(own | (every_second if n % 2 else {})))
                for n, one in enumerate(seventy)
            ],
            *[replace(equal, **others)] * 45,
        ]
        return lopsided_of(rated(teams)).bins[0].hidden

    assert hidden(own, others) == WITHHELD
    assert hidden({}, {}) is None


@pytest.mark.parametrize(("dates", "dated"), [(3, False), (4, False), (29, False), (30, True)])
def test_a_bin_on_few_dates_is_shown_without_an_interval(
    dates: int, dated: bool, rated: Rated
) -> None:
    """On fewer than 30 dates the ends of an interval could give single matches."""
    teams = [replace(one, day=11 + n % dates) for n, one in enumerate(mixed(48, 0.5))]
    data = rated(teams)
    assert lopsided_of(data).bins[0].hidden is None
    section = build_lopsided_teams(data)
    own = [one for one in lines(section) if one["kind"] == "bin" and one["from"] == "0.0"]
    assert len(own) == 2
    for line in own:
        assert line["value"]
        assert (line["two_way_low"] != "", line["by_date_low"] != "") == (dated, dated)


@pytest.mark.parametrize(
    ("own", "others"),
    [
        ({"kind": MatchType.TOURNAMENT}, {}),
        ({"locked": 0.65}, {}),
        ({}, {"candidate": None}),
        ({}, {"default": None}),
    ],
)
def test_the_single_dates_of_an_older_number_hide_no_bin(
    own: dict[str, object], others: dict[str, object], rated: Rated
) -> None:
    """A number on three dates gives none of them, although the bin is most of the first one."""
    lopsided, equal = Teams(0.4, 0.0), Teams(0.7, 0.7)
    first = [*[replace(lopsided, day=20)] * 40, *[replace(equal, day=20)] * 5]
    rest = [*[replace(equal, day=21)] * 30, *[replace(equal, day=22)] * 30]

    teams = [replace(one, **own) for one in (*first, *rest)]
    data = rated([*teams, *[replace(equal, **others)] * 45])
    assert lopsided_of(data).bins[0].hidden is None


def test_who_won_never_decides_what_is_shown(rated: Rated) -> None:
    teams = [*[FIRST] * 40, *[SECOND] * 30, *[Teams(1.6, 0.0)] * 10]
    other = [replace(one, points=(3, 11)) for one in teams]
    assert [one.hidden for one in lopsided_of(rated(teams)).bins] == [
        one.hidden for one in lopsided_of(rated(other)).bins
    ]


@pytest.mark.parametrize(
    ("declined", "why"),
    [(10, "the candidate gets counts only"), (65, "both sides predicted fewer than 20")],
)
def test_counts_only_for_the_candidate_leaves_counts(declined: int, why: str, rated: Rated) -> None:
    teams = [
        replace(one, candidate=None) if n < declined else one
        for n, one in enumerate(mixed(80, 0.5))
    ]
    section = build_lopsided_teams(rated(teams))
    count = 80 - declined
    assert f"| Below 0.5 | {count} | count only | count only | count only |" in section.body
    assert f"- Count only: {why}" in section.body
    bins = [one for one in lines(section) if one["kind"] == "bin"]
    assert not any(one["value"] or one["two_way_low"] or one["by_date_low"] for one in bins)
    assert {one["hidden"] for one in bins if int(one["matches"])} == {COUNTS_ONLY}


def test_the_part_names_its_matches_and_no_code(rated: Rated) -> None:
    data = rated([*mixed(60, 0.5), *mixed(19, 0.8)])
    with recorded_sets() as sets:
        section = build_lopsided_teams(data)
    assert sets == {frozenset(match.match_id for match in in_order(data)[:60])}
    assert "TEST" not in section.body + section.files["lopsided-teams.csv"]
    assert section.private == {}


# The fit.


def fit_lines(section: Section) -> tuple[dict[str, str], dict[str, str]]:
    planned, repeated = (one for one in lines(section) if one["kind"] == "fit")
    return planned, repeated


def test_the_plan_and_the_repeated_fit_stand_side_by_side(rated: Rated, canned: Callable) -> None:
    asked = canned()
    data = rated(mixed(60, 0.5))
    with recorded_sets() as sets:
        section = build_lopsided_teams(data)
    assert (
        "| In the plan | 0.60 | 2027-03-05 | `aaaaaaaaaaaa` | not published | not published | "
        "not published |\n"
        "| Repeated | 0.73 | 2027-03-05 | of this report | 432 | [0.61, 0.85] | [0.67, 0.79] |"
    ) in section.body
    planned, repeated = fit_lines(section)
    assert (planned["side"], planned["value"], planned["matches"]) == ("plan", "0.6", "")
    assert (repeated["value"], repeated["matches"], repeated["hidden"]) == ("0.7312", "432", "")
    assert (repeated["two_way_low"], repeated["by_date_high"]) == ("0.61", "0.79")
    # The matches after the cutoff are not in the fit, and those of the cutoff are.
    [ledger] = asked
    assert ledger == [match for match in data.ledger if match.played_on <= CUTOFF]
    assert max(match.played_on for match in ledger) == CUTOFF < data.stop
    assert frozenset(match.match_id for match in ledger) in sets
    assert "Neither interval is a criterion" in section.body
    assert all(warning in section.body for warning in weight_fit.WARNINGS)
    # It does not say whether the rule would offer a value.
    assert "offered" not in section.body and "candidate:" not in section.body


def test_the_repeated_fit_on_fewer_than_30_dates_has_no_ends(
    rated: Rated, canned: Callable
) -> None:
    canned(replace(FOUND, dates=29))
    section = build_lopsided_teams(rated(mixed(60, 0.5)))
    assert "| Repeated | 0.73 | 2027-03-05 | of this report | 432 | none | none |" in section.body
    repeated = fit_lines(section)[1]
    assert (repeated["value"], repeated["matches"]) == ("0.7312", "432")
    ends = ("two_way_low", "two_way_high", "by_date_low", "by_date_high")
    assert [repeated[end] for end in ends] == [""] * 4
    assert repeated["hidden"] == "fewer than 30 dates"
    assert (
        "The matches of the repeated fit are on fewer than 30 dates, so the ends of its intervals "
        "are withheld: they could give away the results of single matches."
    ) in section.body
    assert "Neither interval" not in section.body
    assert "this fit decides nothing about whether the candidate ships." in section.body
    for end in ("0.61", "0.85", "0.67", "0.79"):
        assert end not in section.body.split("### The fitted weight")[1].split("The two can")[0]


@pytest.mark.parametrize("reason", ["not_above", "rounded"])
def test_a_fit_that_would_offer_nothing_is_shown_without_a_word_on_it(
    reason: weight_fit.Reason, rated: Rated, canned: Callable
) -> None:
    data = rated(mixed(60, 0.5))
    canned()
    offered = build_lopsided_teams(data)
    canned(replace(FOUND, offered=None, reason=reason))
    assert build_lopsided_teams(data) == offered


@pytest.mark.parametrize(
    ("found", "says", "hidden"),
    [
        (
            replace(FOUND, matches=399, reason="too_few_matches", offered=None),
            "it has fewer than 400 matches",
            "fewer than 400 matches",
        ),
        (
            replace(FOUND, best=None, fit=None, two_way=None, by_date=None, reason="flat"),
            "the losses point to no weight",
            "no weight",
        ),
        (
            replace(FOUND, best=1.0, fit=None, two_way=None, by_date=None, reason="grid_end"),
            "the best weight is at an end of the grid",
            "end of the grid",
        ),
        (
            replace(FOUND, dates=3, two_way=None, by_date=None, reason="one_date"),
            "its matches are on 3 dates or fewer",
            "too few dates",
        ),
    ],
)
def test_without_a_fit_the_part_says_why(
    found: WeightFit, says: str, hidden: str, rated: Rated, canned: Callable
) -> None:
    canned(found)
    section = build_lopsided_teams(rated(mixed(60, 0.5)))
    assert f"There is no repeated fit, because {says}." in section.body
    count = found.matches
    assert f"| Repeated | none | 2027-03-05 | of this report | {count} | none | none |" in (
        section.body
    )
    repeated = fit_lines(section)[1]
    assert (repeated["value"], repeated["two_way_low"], repeated["by_date_low"]) == ("", "", "")
    assert repeated["hidden"] == hidden
    assert "| In the plan | 0.60 |" in section.body


@pytest.mark.parametrize("error", [OpenEvalError, ValueError, ZeroDivisionError])
def test_an_error_of_the_fit_does_not_stop_the_report(
    error: type[Exception], rated: Rated, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(ledger: object, cfg: object) -> WeightFit:
        raise error("match M-TEST-0001 is wrong")

    monkeypatch.setattr(lopsided_teams, "fit_weight", fails)
    section = build_lopsided_teams(rated(mixed(60, 0.5)))
    assert "| Repeated | could not be repeated |" in section.body
    assert "The fit could not be repeated, by an error." in section.body
    assert fit_lines(section)[1]["hidden"] == "could not be repeated"
    assert "TEST" not in section.body
    assert "| Below 0.5 | 60 | " in section.body and "count only" not in section.body


def test_every_cause_of_a_difference_is_named_whatever_release_runs(
    rated: Rated, canned: Callable
) -> None:
    """Nobody here knows the release of the fit, because built_on can be of a later one."""
    canned()
    teams = mixed(60, 0.5)
    said = (
        "The two can differ, because matches can be added, corrected or voided after the plan's "
        "fit. They can also differ when the value was fitted with another release than the one of "
        "this report. `plan.md` names the release of the fit."
    )
    data = rated(teams)
    assert said in build_lopsided_teams(data).body
    other = replace(data, runs_instead=replace(RELEASE, engine_version="9.0.0"))
    with pytest.MonkeyPatch.context() as patch:
        rate_teams(patch, [(other, teams)])
        body = build_lopsided_teams(other).body
    assert said in body
    assert "This run scored another release than the one in the lock" in body


@pytest.mark.parametrize(("days", "fitted"), [(-1, True), (0, False), (30, False)])
def test_no_fit_is_made_on_matches_of_the_window(
    days: int, fitted: bool, rated: Rated, canned: Callable
) -> None:
    """The cutoff is so many days after the first day of the window."""
    asked = canned()
    teams = mixed(60, 0.5)
    data = rated(teams)
    cutoff = data.window_start + timedelta(days=days)
    late = replace(data, plan=replace(PLAN, fitted_value=replace(PLANNED, cutoff=cutoff)))
    with pytest.MonkeyPatch.context() as patch:
        rate_teams(patch, [(late, teams)])
        section = build_lopsided_teams(late)
    says = (
        "There is no repeated fit, because the plan's cutoff is not before the window of this "
        "cycle."
    )
    assert (says in section.body) != fitted
    assert len(asked) == fitted
    repeated = fit_lines(section)[1]
    assert repeated["hidden"] == ("" if fitted else "cutoff in the window")
    if not fitted:
        assert f"| Repeated | none | {cutoff} | of this report | none | none | none |" in (
            section.body
        )
        assert (repeated["matches"], repeated["value"], repeated["two_way_low"]) == ("", "", "")


def test_the_text_says_whose_ratings_make_the_bins_and_what_a_date_interval_can_give(
    rated: Rated,
) -> None:
    """The bias of all matches less the two larger bins would be that of the ten others."""
    teams = [*[Teams(0.4, 0.0)] * 40, *[Teams(0.8, 0.0)] * 30, *[Teams(0.7, 0.7)] * 10]
    body = build_lopsided_teams(rated(teams)).body
    assert "| 0.5 to below 1.0 | 30 | withheld |" in body
    assert (
        "- Withheld: together with other numbers of this report, the result would give those of "
        "fewer than 20 matches."
    ) in body
    assert (
        "The date intervals are too narrow, because players recur across dates. This report "
        "shows no interval on fewer than 30 dates, because its ends could give away the results of "
        "single matches."
    ) in body
    assert (
        "The gaps and the bins of both sides are made from the ratings of the locked release just "
        "before the match. The candidate predicts from ratings of its own."
    ) in body


def test_the_fit_is_that_of_the_command_and_follows_a_correction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(weight_fit, "K_FACTORS", (1.0,))
    matches = league(0.75, 26)
    one = fit_team_weight(matches, CFG, 1)
    found = fit_weight(matches, CFG)
    assert one.other_k is not None and found == replace(one, other_k=None)
    assert found.reason is None
    # A match from before the cutoff gets another result, and the plan's value stays.
    changed = [
        replace(match, games=((0, 11),)) if n == 200 else match for n, match in enumerate(matches)
    ]
    cutoff = max(match.played_on for match in matches) - timedelta(days=7)
    planned = replace(PLANNED, cutoff=cutoff)
    base = cycle_of(wide_ledger(), replace(PLAN, fitted_value=planned))
    values = []
    for ledger in (matches, changed):
        records = [replace(base.records[0], match=match) for match in ledger]
        fit = lopsided_teams._repeat(
            replace(base, records=tuple(records), window_start=cutoff + timedelta(days=1)), planned
        )
        kept = [match for match in ledger if match.played_on <= cutoff]
        assert fit.found == fit_weight(kept, CFG)
        assert fit.planned.value == W
        values.append(fit.found.fit)
    assert values[0] != values[1]


# Where the part stands.


@pytest.fixture
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    few_matches.make_parts(monkeypatch)


def test_the_part_comes_last_and_only_for_team_weight(rated: Rated, parts: None) -> None:
    data = rated(mixed(60, 0.5))
    titles = [one.title for one in build_sections(data)]
    assert titles == [
        *("Invented rating_shifts", "Invented segments", "Invented change_caps"),
        "Lopsided teams",
    ]
    other = replace(CANDIDATE, name="another", setting={"x": 1})
    for plan in (plan_with(other), few_matches.plan("parameter-set")):
        found = build_sections(replace(data, plan=plan))
        assert "Lopsided teams" not in [one.title for one in found]


def test_the_part_can_say_nothing_on_the_caps(
    rated: Rated, parts: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    section = Section("Own", "Text.", {}, {}, caps="within")
    monkeypatch.setitem(candidate_sections.OWN_BUILDERS, "team-weight", lambda data: section)
    with pytest.raises(SectionError, match="the part Own gave a result of the change caps"):
        build_sections(rated(mixed(60, 0.5)))


def test_the_part_needs_its_candidate_and_its_value(rated: Rated) -> None:
    data = rated(mixed(60, 0.5))
    with pytest.raises(SectionError, match="the candidate that it is about"):
        build_lopsided_teams(replace(data, candidate=None))
    with pytest.raises(SectionError, match="the fitted value of the plan"):
        build_lopsided_teams(replace(data, plan=replace(PLAN, fitted_value=None)))


def test_the_names_of_the_bins_are_their_edges() -> None:
    assert BINS == ("Below 0.5", "0.5 to below 1.0", "1.0 and above")
