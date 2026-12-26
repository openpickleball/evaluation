# SPDX-License-Identifier: AGPL-3.0-or-later
"""The share won by the submitting team, and the months, give way to the other tables.

METHOD.md, sections 10 and 13. Who won never decides what is left out.
"""

import random
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import replace
from itertools import count

import pytest
from open_engine import Match, MatchType

from conftest import engine_match
from few_matches import Publisher, make_parts
from open_evaluation.cycle_data import CycleData
from open_evaluation.engine_run import Prediction
from open_evaluation.information import build_information
from open_evaluation.play_checks import SubmittingTeam, build_play_checks
from open_evaluation.rows import build_table
from open_evaluation.segment_groups import segments_of
from report_data import COUNTS
from score_data import records_of
from score_repo import FEW, ScorePlace, copy_scoring
from segment_data import Played, club, cycle, match_of, rate_as_chosen
from test_words_for_few import share_of, with_submissions


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        make_parts(patch)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("share")))


@pytest.mark.parametrize(("declined", "count"), [(20, 20), (20, 40), (19, 21)])
def test_the_share_gives_way_to_the_bins(declined: int, count: int, publisher: Publisher) -> None:
    found = publisher(with_submissions(declined, count))
    assert share_of(found) == (count, False)
    assert (
        "the share and the tables above could together give away who won a few matches"
        in found.text
    )


def team(data: CycleData) -> SubmittingTeam:
    return build_play_checks(data, COUNTS).submitting_team


def many_submitters(data: CycleData) -> CycleData:
    """The same submitting teams, with twenty players who submitted for them."""
    turn = count()
    records = [
        one if one.submitter_team is None else replace(one, submitter=f"S-test{next(turn) % 20}")
        for one in data.records
    ]
    return replace(data, records=tuple(records))


def test_the_share_gives_way_to_a_club(monkeypatch: pytest.MonkeyPatch) -> None:
    # Players submitted the matches of the club and seven others.
    played = [
        *[Played(club=club(1))] * 60,
        *[Played()] * 7,
        *[Played(submitter=None)] * 70,
    ]
    alone, both = (many_submitters(cycle(played, rule)) for rule in ("none", "parameter-set"))
    rate_as_chosen(monkeypatch, [(alone, played), (both, played)])
    assert team(alone) == SubmittingTeam(67, 1.0)
    assert team(both) == SubmittingTeam(67, None, "few_together")


@pytest.mark.parametrize(("submitted", "reason"), [(30, "few_together"), (20, None), (40, None)])
def test_the_share_gives_way_to_an_experience_group(submitted: int, reason: str | None) -> None:
    # Forty matches of new players are in no scored set, and their accuracy is public.
    data = cycle([Played()] * 60, "none")
    newer = [
        engine_match(
            5000 + n, day=12 + n % 20, a=(100 + 4 * n, 101 + 4 * n), b=(102 + 4 * n, 103 + 4 * n)
        )
        for n in range(40)
    ]
    more = [
        one if number < submitted else replace(one, submitter="S-test", submitter_team=None)
        for number, one in enumerate(records_of(newer))
    ]
    sides = {
        side: {
            **getattr(data, side),
            **{m.match_id: Prediction(m.match_id, 0.6, 0.7) for m in newer},
        }
        for side in ("locked", "default")
    }
    data = replace(data, records=(*data.records, *more), **sides)
    found = team(many_submitters(data))
    assert (found.matches, found.withheld) == (60 + submitted, reason)


# The months.


def months(data: CycleData) -> dict[str, bool]:
    """Whether each month has numbers, in a report on this cycle."""
    found = build_information(data, build_table(data, FEW), FEW)
    return {
        one.group: one.estimate.value is not None for one in found.measures if one.table == "month"
    }


def test_a_month_gives_way_to_a_club(monkeypatch: pytest.MonkeyPatch) -> None:
    # April is the club and five more matches. The day of a match follows its number.
    def in_april(number: int) -> bool:
        return 11 + number % 29 > 30

    places = [n for n in range(290) if in_april(n)]
    club_places = {*places[:-5]}
    played = [Played(club=club(1) if n in club_places else None) for n in range(290)]
    alone, both = cycle(played, "none"), cycle(played)
    rate_as_chosen(monkeypatch, [(alone, played), (both, played)])
    [first] = [one for one in segments_of(both).segments if one.name == "Club 1"]
    assert (len(first.matches), first.hidden) == (len(places) - 5, None)
    assert months(alone) == {"2027-03": True, "2027-04": True}
    assert months(both) == {"2027-03": False, "2027-04": False}


# Who won.


def random_play(rng: random.Random) -> list[Played]:
    clubs = [None, *(club(n) for n in range(rng.randint(1, 4)))]
    kinds = list(MatchType)[: rng.randint(1, 3)]
    chances = [0.5, *(round(rng.uniform(0.1, 0.9), 3) for _ in range(rng.choice((2, 5, 60))))]
    sent = rng.choice((("A",), ("A", "A", "A", "B"), ("A", None), ("A", "B", None)))
    return [
        Played(
            kind=rng.choice(kinds),
            club=rng.choice(clubs),
            rating=rng.choice((2.9, 3.2, 3.6, 3.6, 4.1)),
            chance=rng.choice(chances),
            candidate=round(rng.uniform(0.1, 0.9), 3),
            default=round(rng.uniform(0.1, 0.9), 3),
            won=rng.random() < 0.6,
            submitter=rng.choice(sent),
        )
        for _ in range(rng.choice((60, 120, 200, 300)))
    ]


def turned(data: CycleData) -> CycleData:
    """The cycle in which the other team won each match, with the same groups and predictions."""

    def other(match: Match) -> Match:
        return replace(match, games=tuple((b, a) for a, b in match.games))

    return replace(
        data,
        records=tuple(replace(one, match=other(one.match)) for one in data.records),
        scored=tuple(map(other, data.scored)),
        eligible_window=tuple(map(other, data.eligible_window)),
    )


def decided(data: CycleData, *, with_months: bool) -> tuple[object, ...]:
    segments = [
        (one.name, one.hidden, [(each.index, each.hidden) for each in one.bins])
        for one in (segments_of(data).segments if data.candidate is not None else ())
    ]
    return segments, team(data).withheld, months(data) if with_months else None


def test_who_won_decides_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    rng, seen = random.Random(5), Counter()
    for number in range(60):
        played: Sequence[Played] = random_play(rng)
        data = many_submitters(cycle(played, rng.choice(("none", "parameter-set"))))
        rate_as_chosen(monkeypatch, [(data, played)])
        first = decided(data, with_months=number % 6 == 0)
        other = turned(data)
        assert [m.games for m in other.scored] != [m.games for m in data.scored]
        assert match_of(played, data.scored[0].match_id) is played[0]
        rate_as_chosen(monkeypatch, [(other, played)])
        assert decided(other, with_months=number % 6 == 0) == first
        seen[first[1]] += 1
        seen["withheld"] += any(hidden == "withheld" for _, hidden, _ in first[0])
        seen["bins"] += any(one == "withheld" for *_, bins in first[0] for _, one in bins)
    assert min(seen[None], seen["few_together"], seen["withheld"], seen["bins"]) >= 5, seen
