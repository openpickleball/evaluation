# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sum of the numbers of one report gives the results of 1 to 19 matches (METHOD.md, 7 and 10).

Everything is read from the published files. The test works out the matches of each number by
the definitions of METHOD.md, checks that the number is the mean over them, and then looks for a
sum that leaves a few of them, with an algebra of its own.
"""

import csv
import io
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

import pytest
from open_engine import MatchType

from few_matches import Published, Publisher, team_a_won
from open_evaluation import few_sums, intervals, play_checks, segment_groups, segments
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from score_repo import FEW, ScorePlace, copy_scoring
from segment_data import (
    Played,
    club,
    cycle,
    many_submitters,
    match_of,
    rate_as_chosen,
    with_newer,
)
from set_algebra import rank
from signed_sums import light_sum, odd_ones

CYCLES = 48
NAMES = {"Locked release": "locked", "Candidate": "candidate", "Engine defaults": "default"}
TRIES = 20

type Factors = dict[str, int]


# The cycles.


def declines(rng: random.Random, size: int) -> range:
    """Which places a side declined: none, a few, about twenty, or many."""
    gone = min(rng.choice((0, 0, 0, 0, 5, 20, 24, 45, size // 2)), size)
    first = rng.choice((0, size - gone, rng.randint(0, size - gone)))
    return range(first, first + gone)


def play_days(rng: random.Random, clubs: Sequence[str]) -> Callable[[str | None], int | None]:
    """The day of a match of this club: any of 29, one of a few, or one of a few of the club."""
    # The days after the 30th are in April. Some days have far fewer matches than others.
    few = [rng.sample(range(11, 40), rng.choice((2, 3, 3, 4))) for _ in range(6)]
    weights = rng.choice(([1, 1, 1, 1], [20, 10, 1, 1], [9, 1, 1, 1]))

    def one_of(days: Sequence[int]) -> int:
        return rng.choices(days, weights[: len(days)])[0]

    match rng.choice(("any", "any", "few", "of a club", "of a club")):
        case "any":
            return lambda own: None
        case "few":
            return lambda own: one_of(few[0])
        case _:
            return lambda own: None if own is None else one_of(few[clubs.index(own)])


def random_play(rng: random.Random) -> list[Played]:
    size = rng.choice((70, 120, 180, 240, 300))
    clubs = [club(number) for number in range(rng.choice((0, 1, 1, 2, 3, 5)))]
    # The first clubs have more matches, or all have as many.
    weights = rng.choice(([1] * 5, [5, 4, 3, 1, 1]))[: len(clubs)]
    alone = rng.choice((0.0, 0.1, 0.5)) if clubs else 1.0
    kinds = rng.sample([*MatchType], rng.choice((1, 2, 3, 4)))
    ratings = rng.choice(((3.6,), (2.9, 3.7), (1.9, 2.7, 3.6, 3.6, 3.7, 4.1, 5.1)))
    chances = [round(rng.uniform(0.05, 0.95), 4) for _ in range(rng.choice((3, 8, 400)))]
    if rng.random() < 0.3:
        chances += [0.5] * (1 + len(chances) // 6)
    even = rng.choice((0, 0, 1, 3, 19, 20))
    sent = rng.choice((("A",), (*"A" * 9, "B"), ("A", "B"), ("A", None), ("A", "B", None)))
    gone = [declines(rng, size), declines(rng, size)]
    if rng.random() < 0.2:
        # Both sides declined a few, and most of them are the same.
        first, count = rng.randrange(size - 50), rng.choice((5, 20, 24, 45))
        gone = [range(first, first + count), range(first + 1, first + 1 + count)]
    day_of = play_days(rng, clubs)
    found = []
    for place in range(size):
        own = None if rng.random() < alone else rng.choices(clubs, weights)[0]
        found.append(
            Played(
                kind=rng.choice(kinds),
                club=own,
                rating=rng.choice(ratings),
                chance=0.5 if place < even else rng.choice(chances),
                candidate=None if place in gone[0] else round(rng.uniform(0.05, 0.95), 4),
                default=None if place in gone[1] else round(rng.uniform(0.05, 0.95), 4),
                won=rng.random() < 0.6,
                submitter=rng.choice(sent),
                day=day_of(own),
            )
        )
    return found


def odd_play() -> list[Played]:
    """The club and a band share thirty matches, and the others of the two are the tournament.

    But one of the band is not. So the two less the tournament have that one alone modulo 2.
    """
    league, tournament = MatchType.LEAGUE, MatchType.TOURNAMENT
    return [
        *[Played(league, club(1), 4.2, won=n % 3 > 0, submitter=None) for n in range(30)],
        *[Played(tournament, club(1), 3.7, won=n % 3 > 0, submitter=None) for n in range(30)],
        *[Played(tournament, None, 4.2, won=n % 3 > 0, submitter=None) for n in range(30)],
        Played(league, None, 4.2, submitter=None),
        *[Played(league, None, 3.7, won=n % 3 > 0, submitter=None) for n in range(40)],
    ]


def odd_share_play() -> list[Played]:
    """Players submitted all self-reported matches and one more, half of them for the outsider."""
    return [
        *[
            Played(
                MatchType.SELF_REPORTED,
                chance=0.7 if n % 2 else 0.3,
                submitter="A" if n % 4 < 2 else "B",
                won=n % 3 > 0,
            )
            for n in range(60)
        ],
        Played(),
        *[Played(chance=0.7 if n % 2 else 0.3, won=n % 5 > 1, submitter=None) for n in range(100)],
    ]


def uncounted_play() -> list[Played]:
    """The defaults declined the club, so no table has the locked release on all matches."""
    rest = [
        *[Played(chance=0.5, won=n % 5 > 1) for n in range(3)],
        *[Played(chance=0.55, won=n % 5 > 1) for n in range(80)],
        *[Played(chance=0.3, won=n % 5 > 1) for n in range(60)],
        *[Played(chance=0.3, candidate=None, won=n % 5 > 1) for n in range(30)],
        *[Played(MatchType.REC_VERIFIED, chance=0.3, won=n % 5 > 1) for n in range(16)],
    ]
    own = [Played(club=club(1), chance=0.7 if n % 2 else 0.3, default=None) for n in range(50)]
    return [*own, *rest]


# Beside the random cycles, by a number below zero.
CHOSEN = {-1: odd_play, -2: odd_share_play, -3: uncounted_play}


def built(seed: int) -> tuple[CycleData, list[Played]]:
    rng = random.Random(seed)
    played = CHOSEN[seed]() if seed in CHOSEN else random_play(rng)
    data = cycle(played, "none" if seed % 6 == 0 or seed == -2 else "parameter-set")
    newer = 0 if seed in CHOSEN else rng.choice((0, 0, 25, 40))
    data = many_submitters(with_newer(data, newer, rng.choice((0, newer // 2, newer))))
    if data.candidate is not None:
        # The two other parts are real too, and they are not what this is about.
        ratings = {form: {} for form in ("doubles", "singles")}
        data = replace(
            data,
            locked_version="1.1.0",
            candidate_settings=without_labels(data.cfg.to_dict()),
            locked_ratings=ratings,
            candidate_ratings=ratings,
        )
    return data, played


@dataclass(frozen=True)
class Report:
    data: CycleData
    played: Sequence[Played]
    found: Published

    def lines(self, name: str) -> list[dict[str, str]]:
        return list(csv.DictReader(io.StringIO(self.found.files[name])))


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("apart")))


def published(publisher: Publisher, seeds: Collection[int]) -> list[Report]:
    cycles = [built(seed) for seed in seeds]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(segments, "RESAMPLES", FEW)
        rate_as_chosen(patch, cycles)
        return [Report(data, played, publisher(data)) for data, played in cycles]


@pytest.fixture(scope="module")
def reports(publisher: Publisher) -> list[Report]:
    return published(publisher, [*range(CYCLES), *CHOSEN])


# What the numbers are about, by the definitions of METHOD.md.


@dataclass
class Sums:
    """The factor of every match in the sums of one quantity.

    given are those that every report has at any size, and new the ones that can give way. The
    single dates of an interval are always among the new ones.
    """

    given: list[Factors] = field(default_factory=list)
    new: list[Factors] = field(default_factory=list)


@dataclass
class Read:
    """The numbers of a report as sums, by quantity, and what is only beside the share."""

    sums: dict[str, Sums]
    others: list[Factors]
    share: Factors | None
    counted: Counter[str]


def sign(chance: float) -> int:
    return (chance > 0.5) - (chance < 0.5)


def band_name(rating: float) -> str:
    for edge, name in ((5.0, "5.0 and above"), (4.0, "4.0 to 5.0"), (3.0, "3.0 to 4.0")):
        if rating >= edge:
            return name
    return "2.0 to 3.0" if rating >= 2.0 else "below 2.0"


def bands_of(report: Report) -> int:
    """In how many rating bands the report counts matches. Without a candidate it has no bands."""
    text = report.found.files.get("segments.csv", "")
    rows = csv.DictReader(io.StringIO(text))
    return len(
        {one["segment"] for one in rows if one["kind"] == "rating_band" and one["matches"] != "0"}
    )


def club_names(played: Sequence[Played], players: Mapping[int, Collection[str]]) -> dict[str, str]:
    """The rank of each club that has 50 matches and 20 players, by its code."""
    places = defaultdict(list)
    for place, one in enumerate(played):
        if one.club is not None:
            places[one.club].append(place)
    large = [
        code
        for code, found in places.items()
        if len(found) >= 50 and len(set().union(*(players[place] for place in found))) >= 20
    ]
    ranked = sorted(large, key=lambda code: (-len(places[code]), code))
    return {code: f"Club {rank}" for rank, code in enumerate(ranked, start=1)}


def read(report: Report) -> Read:
    data, played = report.data, report.played
    every = {match.match_id: match for match in data.window}
    won = {name: float(team_a_won(match)) for name, match in every.items()}
    scored = [match.match_id for match in data.scored]
    chance = {
        side: {name: one.win_probability for name, one in (getattr(data, side) or {}).items()}
        for side in NAMES.values()
    }
    both = [name for name in scored if name in chance["candidate"]]
    rows = [one for one in report.lines("rows.csv") if one["value"]]
    systems = {one["row"] for one in rows}
    common = scored
    if "Engine defaults" in systems:
        common = [name for name in scored if name in chance["default"]]
    newer = [name for name in every if name not in scored]
    place_of = {name: int(name[-4:]) - 1000 for name in scored}
    players = {place_of[name]: every[name].team_a + every[name].team_b for name in scored}
    ranks = club_names(played, players)

    def club_of(name: str) -> str:
        own = match_of(played, name).club
        return "no club" if own is None else ranks.get(own, "other clubs")

    group_of: Mapping[str, Callable[[str], str]] = {
        "match_type": lambda name: every[name].match_type.value,
        "month": lambda name: f"{every[name].played_on:%Y-%m}",
        "club": club_of,
        "rating_band": lambda name: band_name(match_of(played, name).rating),
    }
    sums: defaultdict[str, Sums] = defaultdict(Sums)
    others: list[Factors] = []
    counted: Counter[str] = Counter()

    def check(line: Mapping[str, str], names: Sequence[str], values: Sequence[float]) -> None:
        count = line.get("matches") or line["count"]
        assert int(count) == len(names) >= 1, line
        assert float(line["value"]) == pytest.approx(sum(values) / len(values)), line

    def of_dates(
        line: Mapping[str, str], names: Sequence[str], values: Sequence[float], row: Factors
    ) -> list[Factors]:
        """The rows of the single dates, which the ends of either interval give if it is there."""
        dates: defaultdict[date, list[str]] = defaultdict(list)
        for name in names:
            dates[every[name].played_on].append(name)
        if not 2 <= len(dates) <= 3:
            return []
        ends = ("by_date_low", "by_date_high", "two_way_low", "two_way_high")
        if not any(line.get(end) for end in ends):
            counted["on few dates"] += 1
            return []
        counted["dates"] += len(dates)
        rows = [{n: row.get(n, 0) for n in own} for own in dates.values()]
        if not line["by_date_low"]:
            return rows
        value_of = dict(zip(names, values, strict=True))
        means = [sum(value_of[n] for n in own) / len(own) for own in dates.values()]
        # Here only a few resamples are drawn. With all of them the ends are these means.
        low, high = float(line["by_date_low"]), float(line["by_date_high"])
        assert min(means) - 1e-9 <= low <= high <= max(means) + 1e-9, line
        return rows

    def metric(line: Mapping[str, str], side: str, names: Sequence[str], *, new: bool) -> None:
        """A Brier score or an accuracy of one side."""
        found = [chance[side][name] for name in names]
        if (kind := line.get("metric") or line["measure"]) == "brier":
            values = [(p - won[n]) ** 2 for p, n in zip(found, names, strict=True)]
            row, quantity = dict.fromkeys(names, 1), f"errors {side}"
        elif kind == "accuracy":
            values = [0.5 + sign(p) * (won[n] - 0.5) for p, n in zip(found, names, strict=True)]
            row, quantity = {n: sign(p) for p, n in zip(found, names, strict=True)}, "results"
        else:
            return
        check(line, names, values)
        dates = of_dates(line, names, values, row)
        counted[f"{'new' if new else 'given'} {kind} {side}"] += 1
        if quantity == "results" and side != "locked":
            # Two systems together are the exception that section 10 names.
            others.append(row)
        elif side != "default":
            (sums[quantity].new if new else sums[quantity].given).append(row)
        # No table may give a single date, so also those of the older tables have to give way.
        sums[quantity].new.extend(dates)

    for line in rows:
        if line["row"] in NAMES:
            names = common if line["set"] == "common" else both
            metric(line, NAMES[line["row"]], names, new=False)
    share = None
    for line in report.lines("information.csv"):
        if not line["value"]:
            continue
        side, group = NAMES.get(line["side"]), line["group"]
        match line["table"]:
            case "match_type" | "month" as table:
                names = [name for name in scored if group_of[table](name) == group]
                metric(line, side, names, new=table == "month")
            case "experience" if side is not None:
                # The newer players have never played, and the others have five matches or more.
                names = {"5 or more": common, "0": newer}[group]
                metric(line, side, names, new=False)
            case "no_burn_in" if side is not None:
                metric(line, side, [*both, *newer], new=False)
            case "submitting_team":
                share = {
                    one.match.match_id: 1 if one.submitter_team == "A" else -1
                    for one in data.records
                    if one.submitter_team is not None and one.match.match_id in every
                }
                teams = [won[name] if one > 0 else 1 - won[name] for name, one in share.items()]
                check(line, [*share], teams)

    def uneven(names: Sequence[str]) -> Factors:
        """An even chance of the locked release is known, so it gives nothing away."""
        return {n: 1 for n in names if chance["locked"][n] != 0.5}

    def in_bin(names: Sequence[str], lower: str) -> list[str]:
        low = float(lower)
        return [
            n
            for n in names
            if low <= chance["locked"][n] < low + 0.1 - 1e-9
            or (low == 0.9 and chance["locked"][n] >= 0.9)
        ]

    for line in report.lines("reliability.csv"):
        if line["row"] == "Locked release":
            names = in_bin(scored, line["from"])
            wins = [won[n] for n in names]
            check(line | {"value": line["observed"]}, names, wins)
            check(line | {"value": line["predicted"]}, names, [chance["locked"][n] for n in names])
            ones = dict.fromkeys(names, 1)
            sums["results"].given.append(ones)
            sums["results"].new.extend(of_dates(line, names, wins, ones))
            sums["chances locked"].given.append(uneven(names))
    if data.candidate is None:
        assert "segments.csv" not in report.found.files
        return Read(sums, others, share, counted)
    compared = both if "Candidate" in systems else scored
    for line in report.lines("segments.csv"):
        names = [n for n in compared if group_of[line["kind"]](n) == line["segment"]]
        if line["from"]:
            names = in_bin(names, line["from"])
        assert int(line["matches"]) == len(names)
        if not line["value"]:
            assert line["hidden"] or not names
            continue
        side = line["side"]
        assert side != "candidate" or "Candidate" in systems
        assert len(names) >= 20
        counted[f"segments {line['measure']}"] += 1
        signs = {n: sign(chance["locked"][n]) for n in names}
        ones = dict.fromkeys(names, 1)
        match line["measure"]:
            case "favourite_won":
                quantity, row = "results", signs
                values = [0.5 + signs[n] * (won[n] - 0.5) for n in names]
            case "observed":
                quantity, row, values = "results", ones, [won[n] for n in names]
            case "brier":
                quantity, row = f"errors {side}", ones
                values = [(chance[side][n] - won[n]) ** 2 for n in names]
            case "favourite_chance":
                quantity, row = f"chances {side}", signs
                values = [0.5 + signs[n] * (chance[side][n] - 0.5) for n in names]
            case "predicted":
                quantity, row = f"chances {side}", uneven(names) if side == "locked" else ones
                values = [chance[side][n] for n in names]
        check(line, names, values)
        sums[quantity].new.append(row)
        if line["measure"] == "predicted":
            assert not line["by_date_low"]
        else:
            sums[quantity].new.extend(of_dates(line, names, values, row))
    return Read(sums, others, share, counted)


# The search.


def rows_of(sums: Collection[Factors], names: Sequence[str]) -> list[list[int]]:
    return [[one.get(name, 0) for name in names] for one in sums]


def leaks(report: Report, found: Read) -> list[str]:
    """The quantities of which a sum leaves a few matches that no older table leaves alone."""
    names = [match.match_id for match in report.data.window]
    rng, given_away = random.Random(1), []
    results = found.sums["results"]
    if odd_ones(rows_of(results.new, names), rows_of(results.given, names)):
        given_away.append("odd or even")
    for quantity, sums in found.sums.items():
        new = rows_of(sums.new, names)
        if new and light_sum(new, rows_of(sums.given, names), rng, tries=TRIES) is not None:
            given_away.append(quantity)
    if found.share is not None:
        given = rows_of([*results.given, *results.new, *found.others], names)
        share = rows_of([found.share], names)
        if light_sum(share, given, rng, tries=TRIES) is not None:
            given_away.append("share")
        if odd_ones(share, given):
            given_away.append("odd or even share")
    return given_away


def test_no_sum_of_one_report_gives_a_few_matches(reports: list[Report]) -> None:
    counted, shown, found = Counter(), Counter(), {}
    for seed, report in zip([*range(CYCLES), *CHOSEN], reports, strict=True):
        numbers = read(report)
        counted += numbers.counted
        shown[numbers.share is not None] += 1
        if given_away := leaks(report, numbers):
            found[seed] = given_away
    assert not found
    # The reports have enough of every number, and leave enough out.
    assert min(shown[True], shown[False]) >= 6, shown
    for measure in ("favourite_won", "favourite_chance", "brier", "observed", "predicted"):
        assert counted[f"segments {measure}"] >= 60, counted
    assert min(counted["new brier locked"], counted["new accuracy locked"]) >= 10, counted
    assert counted["on few dates"] >= 100 and not counted["dates"], counted
    reasons = Counter(
        line["hidden"]
        for report in reports
        if "segments.csv" in report.found.files
        for line in report.lines("segments.csv")
        if not line["from"]
    )
    assert (
        min(
            reasons[one]
            for one in ("withheld", "fewer than 20", "fewer than 50 matches or 20 players")
        )
        >= 20
    ), reasons


def test_the_search_finds_what_would_be_given_away(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the withholding, the same search finds leaks of every quantity."""
    monkeypatch.setattr(segment_groups, "gives_a_few", lambda new, given, wins=False: False)
    monkeypatch.setattr(play_checks, "gives_a_few", lambda new, given, wins=False: False)
    found = Counter()
    for report in published(publisher, range(CYCLES // 2)):
        found.update(leaks(report, read(report)))
    assert set(found) >= {
        *("errors locked", "errors candidate", "results"),
        *("chances locked", "chances candidate", "share", "odd or even"),
    }, found
    assert found.total() >= 25, found


def test_the_search_finds_the_single_dates_of_an_interval_on_few_dates(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the rule of METHOD.md, section 7, the ends of the intervals give them."""
    monkeypatch.setattr(intervals, "SINGLE_DATES", 1)
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 1)
    found, counted = Counter(), Counter()
    for report in published(publisher, range(CYCLES // 2)):
        numbers = read(report)
        counted += numbers.counted
        found.update(leaks(report, numbers))
    assert counted["dates"] >= 100 and not counted["on few dates"], counted
    assert min(found["errors locked"], found["errors candidate"], found["results"]) >= 2, found


def test_the_search_sees_a_result_that_is_odd_or_even(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(few_sums, "_leaves_an_odd_one", lambda new, given: False)
    segment, share = published(publisher, (-1, -2))
    assert leaks(segment, read(segment)) == ["odd or even"]
    assert leaks(share, read(share)) == ["odd or even share"]


# What a reader can do with a pencil.


def test_no_difference_of_two_numbers_is_of_a_few_matches(reports: list[Report]) -> None:
    pairs = 0
    for report in reports:
        names = [match.match_id for match in report.data.window]
        for sums in read(report).sums.values():
            given = rows_of(sums.given, names)
            every = [*given, *rows_of(sums.new, names)]
            for new in rows_of(sums.new, names):
                for other in every:
                    left = [a - b for a, b in zip(new, other, strict=True)]
                    pairs += 1
                    if 0 < sum(map(bool, left)) < 20:
                        # Only what the older tables give away alone, at any size.
                        assert rank([*given, left]) == rank(given)
    assert pairs > 5000


def test_what_is_hidden_does_not_follow_from_the_total(reports: list[Report]) -> None:
    """The counts are public, so a reader sees how many matches a remainder is of."""
    seen = Counter()
    for report in reports:
        if "segments.csv" not in report.found.files:
            continue
        lines = [one for one in report.lines("segments.csv") if one["side"] == "candidate"]
        if not lines:
            continue
        # The Brier score of the candidate on all of the matches is public.
        for kind in ("match_type", "club", "rating_band"):
            hidden = sum(
                int(one["matches"])
                for one in lines
                if one["kind"] == kind and one["measure"] == "brier" and not one["value"]
            )
            seen["kinds"] += hidden > 0
            assert not 0 < hidden < 20
        # A chance is one minus that of the other team, so the bins add up to the segment.
        if any(one.chance == 0.5 for one in report.played):
            continue
        for whole in (one for one in lines if one["measure"] == "favourite_chance"):
            if not whole["value"]:
                continue
            hidden = sum(
                int(one["matches"])
                for one in lines
                if (one["kind"], one["segment"]) == (whole["kind"], whole["segment"])
                and one["measure"] == "predicted"
                and not one["value"]
            )
            seen["segments"] += hidden > 0
            assert not 0 < hidden < 20
    assert min(seen["kinds"], seen["segments"]) >= 10, seen


def test_no_report_names_a_club(reports: list[Report]) -> None:
    for report in reports:
        for name, text in report.found.files.items():
            assert "C-TEST" not in text and "P-TEST" not in text, name
