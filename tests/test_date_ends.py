# SPDX-License-Identifier: AGPL-3.0-or-later
"""With 2 or 3 dates, the ends of a date interval would be the means of single dates.

An interval resamples whole dates. One resample in 4 draws the same of two dates twice, and one
in 27 the same of three dates three times. Both are more than the 2.5% beyond each end. So there
is no interval on so few dates (METHOD.md, section 7).
"""

import csv
import io
from collections.abc import Sequence

import pytest
from open_engine import MatchType

from open_evaluation import intervals, segments
from open_evaluation.information import build_information
from open_evaluation.play_checks import build_play_checks
from open_evaluation.rows import build_table, by_date
from open_evaluation.segment_groups import Segment, segments_of
from report_data import COUNTS
from score_repo import FEW
from segment_data import Played, club, cycle, many_submitters, rate_as_chosen

DAYS = (12, 20, 26, 33)
WINDOW = range(11, 41)
OTHERS = [Played(chance=0.7, won=n % 3 > 0) for n in range(150)]


def on_days(sizes: Sequence[int], **chosen: object) -> list[Played]:
    """So many matches on each of the first days, of which about two in three were won."""
    return [
        Played(day=day, won=n % 3 > 0, **chosen)
        for day, size in zip(DAYS if len(sizes) <= len(DAYS) else WINDOW, sizes, strict=False)
        for n in range(size)
    ]


def segment(monkeypatch: pytest.MonkeyPatch, played: Sequence[Played], name: str) -> Segment:
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    return next(one for one in segments_of(data).segments if one.name == name)


@pytest.mark.parametrize("sizes", [(60, 3), (40, 20, 3)])
def test_without_the_rule_the_ends_would_be_the_means_of_single_dates(
    sizes: Sequence[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    data = cycle(on_days(sizes))
    won = [float(match.games[0][0] > match.games[0][1]) for match in data.scored]
    dates = {match.played_on for match in data.scored}
    means = [
        [y for match, y in zip(data.scored, won, strict=True) if match.played_on == day]
        for day in dates
    ]
    assert by_date(data.scored, won) is None
    monkeypatch.setattr(intervals, "SINGLE_DATES", 1)
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 1)
    found = by_date(data.scored, won)
    lowest, *_, highest = sorted(sum(one) / len(one) for one in means)
    assert (found.low, found.high) == pytest.approx((lowest, highest))


def published(monkeypatch: pytest.MonkeyPatch, played: Sequence[Played]) -> list[dict[str, str]]:
    """The lines of segments.csv."""
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    monkeypatch.setattr(segments, "RESAMPLES", FEW)
    [text] = segments.build_segments(data).files.values()
    return list(csv.DictReader(io.StringIO(text)))


@pytest.mark.parametrize(
    ("sizes", "dated"),
    [
        ((60, 3), False),
        ((40, 20, 3), False),
        ((40, 23), False),
        ((63,), False),
        ((20, 20, 20, 3), False),
        ((2,) * 29, False),
        ((2,) * 30, True),
    ],
)
def test_a_club_on_few_dates_is_shown_without_an_interval(
    sizes: Sequence[int], dated: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = published(monkeypatch, [*OTHERS, *on_days(sizes, club=club(1))])
    own = [one for one in lines if one["segment"] == "Club 1" and one["measure"] != "predicted"]
    assert len(own) >= 6
    for line in own:
        assert (int(line["matches"]), line["hidden"]) == (sum(sizes), "")
        assert line["value"]
        assert (line["by_date_low"] != "") == dated
        has_two_way = line["measure"] != "observed" and dated
        assert (line["two_way_low"] != "") == has_two_way


def test_even_calls_on_a_date_hide_no_club(monkeypatch: pytest.MonkeyPatch) -> None:
    # The second date has 25 matches, and 5 of them have a favourite.
    own = [*on_days((30,), club=club(1)), *on_days((0, 5), club=club(1))]
    even = on_days((0, 20), club=club(1), chance=0.5)
    # Enough other even calls, so that nothing else hides the club.
    others = [Played(chance=0.5, won=n % 2 > 0) for n in range(60)]
    assert segment(monkeypatch, [*OTHERS, *others, *own, *even], "Club 1").hidden is None


@pytest.mark.parametrize("sizes", [(25, 3), (25, 22)])
def test_a_bin_is_not_withheld_for_a_date_of_a_few_matches(
    sizes: Sequence[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    own = [Played(club=club(1), chance=0.7, won=n % 3 > 0) for n in range(90)]
    others = [Played(chance=0.85, won=n % 3 > 0) for n in range(60)]
    played = [*OTHERS, *others, *own, *on_days(sizes, club=club(1), chance=0.85)]
    found = segment(monkeypatch, played, "Club 1")
    assert found.hidden is None
    assert [(one.index, one.hidden) for one in found.bins] == [(7, None), (8, None)]


@pytest.mark.parametrize("sizes", [(25, 3), (25, 22)])
def test_a_month_on_two_dates_is_shown_without_an_interval(
    sizes: Sequence[int], monkeypatch: pytest.MonkeyPatch
) -> None:
    # April begins on day 31.
    april = [
        Played(day=day, won=n % 3 > 0)
        for day, size in zip((32, 35), sizes, strict=True)
        for n in range(size)
    ]
    march = [Played(day=11 + n % 15, won=n % 3 > 0) for n in range(100)]
    played = [*march, *april]
    data = cycle(played)
    rate_as_chosen(monkeypatch, [(data, played)])
    for limit, dated in ((intervals.LEAST_SHOWN_DATES, set()), (4, {"2027-03"})):
        # March has 15 dates, so only a lower limit shows its intervals.
        monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", limit)
        found = build_information(data, build_table(data, FEW), FEW)
        months = [one for one in found.measures if one.table == "month"]
        assert {one.group for one in months} == {"2027-03", "2027-04"}
        for one in months:
            assert one.estimate.value is not None
            for interval in (one.estimate.two_way, one.estimate.by_date):
                assert (interval is not None) == (one.group in dated)


@pytest.mark.parametrize("submitted", [5, 25])
def test_the_share_does_not_give_way_to_the_dates_of_a_match_type(submitted: int) -> None:
    # Players submitted one of the two dates of the tournament, and a few league matches.
    played = [
        *on_days((20,), kind=MatchType.TOURNAMENT),
        *on_days((0, 40), kind=MatchType.TOURNAMENT, submitter=None),
        *[Played(submitter="A" if n < submitted else None, won=n % 3 > 0) for n in range(150)],
    ]
    data = many_submitters(cycle(played, "none"))
    found = build_play_checks(data, COUNTS).submitting_team
    assert (found.matches, found.withheld) == (20 + submitted, None)
    assert found.share_won is not None
