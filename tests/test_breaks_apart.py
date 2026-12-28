# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sum of the numbers of several reports gives the errors of 1 to 19 matches (METHOD.md, 11).

Everything is read from the published files of a row of cycles. The matches of each number are
worked out by the definitions of METHOD.md, also those of a batch that joins a total, and the
number has to be the mean over them. Then the test looks for a sum that leaves a few matches. The
code of the totals makes the reports, and it has no part in the reading or in the search.
"""

import random
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace

import pytest
from open_engine import Config, Match, MatchType

import few_matches
from few_matches import Publisher, team_a_won
from open_evaluation import break_totals, breaks, few_batches, segments
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_report import render
from open_evaluation.information import breaks_of
from score_data import RELEASE
from score_repo import FEW, ScorePlace, copy_scoring
from segment_data import Played, club, cycle, many_submitters, rate_as_chosen
from signed_sums import light_sum
from test_segments_apart import Factors, Report, declines, read, rows_of

ROWS = 10  # of cycles
TRIES = 20
# The first day of each group but the first, and the group's name.
STARTS = {
    0: "0 to 7",
    8: "8 to 14",
    15: "15 to 30",
    31: "31 to 60",
    61: "61 to 90",
    91: "91 to 180",
    181: "181 to 365",
    366: "over 365",
}
LEAGUE, TOURNAMENT = MatchType.LEAGUE, MatchType.TOURNAMENT


@dataclass(frozen=True)
class Away(Played):
    """A match of the window with the longest break of its players."""

    days: int = 0


# The cycles.


def of(many: int, days: int, **given: object) -> list[Away]:
    return [Away(days=days, won=n % 3 > 0, chance=0.32 + n % 7 / 10, **given) for n in range(many)]


def random_cycle(rng: random.Random) -> list[Away]:
    """A few groups of any size, cut by types, clubs, bands and dates that follow them or not."""
    first, second, third = rng.sample(sorted(STARTS), 3)
    sizes = (
        rng.choice((35, 50, 70)),
        rng.choice((4, 12, 19, 21, 30)),
        rng.choice((0, 3, 9, 15, 24)),
    )
    groups = zip((first, second, third), sizes, strict=True)
    days = [day for day, size in groups for _ in range(size)]
    follows = rng.choice((0.0, 0.5, 0.9))
    kinds = dict.fromkeys(STARTS, LEAGUE) | {second: TOURNAMENT}
    clubs = dict.fromkeys(STARTS, None) | {first: club(1)}
    dates = rng.choice((None, None, (20, 21, 35), (20, 33)))
    found = []
    for day in days:
        own = day if rng.random() < follows else rng.choice((first, second, third))
        found.append(
            Away(
                days=day,
                kind=kinds[own],
                club=clubs[own],
                rating=rng.choice((3.4, 3.7)) if follows else 3.7,
                chance=round(rng.uniform(0.05, 0.95), 4),
                candidate=round(rng.uniform(0.05, 0.95), 4),
                won=rng.random() < 0.6,
                day=None if dates is None else rng.choice(dates),
            )
        )
    for place in declines(rng, len(found)):
        found[place] = replace(found[place], default=None)
    return found


def random_row(seed: int) -> list[list[Away]]:
    """Some cycles, of which the later ones are often like the first in their groups."""
    rng = random.Random(seed)
    first = random_cycle(rng)
    row = [first]
    for _ in range(rng.choice((2, 3))):
        if rng.random() < 0.6:
            row.append([replace(one, won=rng.random() < 0.6) for one in first])
        else:
            row.append(random_cycle(rng))
    return row


# By a number below zero, beside the random rows.
PLANTED: Mapping[int, list[list[Away]]] = {
    # Five wait, and then thirty of the group are shown.
    -1: [
        [*of(40, 0), *of(5, 10), *of(15, 20)],
        [*of(40, 0), *of(30, 10)],
        [*of(40, 0), *of(15, 10), *of(15, 20)],
    ],
    # Two groups that hide each other: all matches less the large one are the small one.
    -2: [[*of(40, 0), *of(7, 10)] for _ in range(4)],
    # A large group that a match type cuts, so that it is hidden in one cycle and not in the next.
    -3: [
        [*of(30, 0, kind=TOURNAMENT), *of(6, 0), *of(40, 10)],
        [*of(30, 0, kind=TOURNAMENT), *of(20, 0), *of(40, 10)],
        [*of(30, 0, kind=TOURNAMENT), *of(16, 0), *of(40, 10)],
    ],
    # Two groups that wait in the same two cycles. All less the shown one are both of them.
    -4: [[*of(40, 0), *of(12, 10), *of(11, 20)], [*of(40, 0), *of(14, 10), *of(10, 20)]],
    -5: [[*of(40, 0), *of(15, 10), *of(5, 20)], [*of(40, 0), *of(5, 10), *of(15, 20)]],
    # A group on two dates, which the ends of its date interval give, and then a few on one.
    -6: [
        [*of(30, 0, day=20), *of(few, 0, day=21), *of(20, 0, day=22), *of(45, 10)]
        for few in (25, 20, 5)
    ],
}


def built(played: Sequence[Away], seed: int) -> CycleData:
    data = many_submitters(cycle(played, "none" if seed % 3 else "parameter-set"))
    if data.candidate is None:
        return data
    ratings = {form: {} for form in ("doubles", "singles")}
    return replace(
        data,
        locked_version="1.1.0",
        candidate_settings=without_labels(data.cfg.to_dict()),
        locked_ratings=ratings,
        candidate_ratings=ratings,
    )


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("totals")))


def published(publisher: Publisher, row: Sequence[Sequence[Away]], seed: int) -> list[Report]:
    """The reports of these cycles one after the other, with the totals through each."""
    made = [(built(played, seed), played) for played in row]
    records, reports = [], []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(segments, "RESAMPLES", FEW)
        # The report is only written once the totals are there.
        patch.setattr(few_matches, "render", lambda result: {})
        rate_as_chosen(patch, made)
        for number, (data, played) in enumerate(made, start=1):
            chosen = chosen_days(played_days(data, played))
            patch.setattr(breaks, "with_longest_break", chosen)
            found = publisher(data)
            records.append(break_totals.record_of(data, breaks_of(data), number, RELEASE))
            result = replace(found.result, break_totals=break_totals.add_up(records))
            reports.append(Report(data, played, replace(found, files=render(result))))
    return reports


def played_days(data: CycleData, played: Sequence[Away]) -> dict[str, int]:
    return {one.match_id: played[int(one.match_id[-4:]) - 1000].days for one in data.scored}


def chosen_days(days: Mapping[str, int]) -> Callable[..., Iterator[tuple[Match, int | None]]]:
    """In place of a search in the ledger, which test_longest_break.py is about."""

    def found(ledger: Sequence[Match], cfg: Config) -> Iterator[tuple[Match, int | None]]:
        return ((match, days.get(match.match_id)) for match in ledger)

    return found


# What the numbers are about, by the definitions of METHOD.md.


@dataclass
class Sums:
    """The sums of squared errors, by cycle and match. new are those of the breaks."""

    given: list[Factors] = field(default_factory=list)
    new: list[Factors] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    counted: Counter[str] = field(default_factory=Counter)


def group_of(days: int) -> str:
    return STARTS[max(start for start in STARTS if start <= days)]


def read_all(reports: Sequence[Report]) -> Sums:
    found = Sums()
    errors: dict[str, dict[str, float]] = {"brier": {}, "share_mae": {}}
    joined: defaultdict[str, list[str]] = defaultdict(list)
    waiting: defaultdict[str, list[str]] = defaultdict(list)
    for number, report in enumerate(reports, start=1):
        data, played = report.data, report.played

        def named(row: Mapping[str, int], number: int = number) -> Factors:
            return {f"{number} {name}": factor for name, factor in row.items()}

        older = read(report).sums["errors locked"]
        found.given += [named(row) for row in (*older.given, *older.new)]
        groups: defaultdict[str, list[str]] = defaultdict(list)
        day_of, days = {}, played_days(data, played)
        for match in data.scored:
            name = f"{number} {match.match_id}"
            groups[group_of(days[match.match_id])].append(name)
            day_of[name] = match.played_on
            own = data.locked[match.match_id]
            errors["brier"][name] = (own.win_probability - team_a_won(match)) ** 2
            share = sum(a for a, _ in match.games) / sum(a + b for a, b in match.games)
            errors["share_mae"][name] = abs(own.expected - share)
            found.names.append(name)
        lines = {
            (one["table"], one["group"], one["measure"]): one
            for one in report.lines("information.csv")
            if one["table"] in ("break", "break_total")
        }
        for group in STARTS.values():
            own = groups[group]
            shown = _add_group(found, lines, group, own, day_of, errors)
            _add_total(found, lines, group, own, shown, joined, waiting, errors)
    return found


def _add_group(
    found: Sums,
    lines: Mapping[tuple[str, str, str], Mapping[str, str]],
    group: str,
    own: Sequence[str],
    day_of: Mapping[str, object],
    errors: Mapping[str, Mapping[str, float]],
) -> bool:
    """The rows of a group in its cycle's own table, if it is shown."""
    of_group = [lines["break", group, measure] for measure in errors]
    assert {int(line["count"]) for line in of_group} == {len(own)}
    assert len({bool(line["value"]) for line in of_group}) == 1
    if not of_group[0]["value"]:
        assert not any(line[end] for line in of_group for end in ("two_way_low", "by_date_low"))
        found.counted[of_group[0]["hidden"] or "empty"] += 1
        return False
    assert len(own) >= 20
    found.counted["shown"] += 1
    for line in of_group:
        value = errors[line["measure"]]
        assert float(line["value"]) == pytest.approx(sum(value[one] for one in own) / len(own))
    found.new.append(dict.fromkeys(own, 1))
    dates = defaultdict(list)
    for one in own:
        dates[day_of[one]].append(one)
    if 2 <= len(dates) <= 3:
        found.new += [dict.fromkeys(day, 1) for day in dates.values()]
        found.counted["dates"] += len(dates)
    return True


def _add_total(
    found: Sums,
    lines: Mapping[tuple[str, str, str], Mapping[str, str]],
    group: str,
    own: Sequence[str],
    shown: bool,
    joined: Mapping[str, list[str]],
    waiting: Mapping[str, list[str]],
    errors: Mapping[str, Mapping[str, float]],
) -> None:
    """The row of what joined a total since the report before, by the counts of the two."""
    (joined if shown else waiting)[group].extend(own)
    many = {int(lines["break_total", group, measure]["count"]) for measure in errors}
    assert len(many) == 1
    if (grown := many.pop() - len(joined[group])) > 0:
        # The total less that of the report before is the sum of all that waited.
        assert grown == len(waiting[group]) >= 20 and not shown
        found.new.append(dict.fromkeys(waiting[group], 1))
        found.counted["batches"] += 1
        found.counted["of several"] += len({one.split()[0] for one in waiting[group]}) > 1
        joined[group].extend(waiting[group])
        waiting[group].clear()
    assert grown >= 0
    assert int(lines["break_total", group, "waiting"]["count"]) == len(waiting[group])
    found.counted["large and waiting"] += len(waiting[group]) >= 20
    for measure, value in errors.items():
        line = lines["break_total", group, measure]
        assert not line["two_way_low"] and not line["by_date_low"]
        if joined[group]:
            mean = sum(value[one] for one in joined[group]) / len(joined[group])
            assert float(line["value"]) == pytest.approx(mean)
        else:
            assert not line["value"]


# The attack.


def leak(found: Sums) -> int | None:
    """The size of a small group that a sum gives and the older tables alone do not."""
    new, given = rows_of(found.new, found.names), rows_of(found.given, found.names)
    return light_sum(new, given, random.Random(1), tries=TRIES) if new else None


def row_of_cycles(seed: int) -> list[list[Away]]:
    return PLANTED[seed] if seed in PLANTED else random_row(seed)


def attacked(publisher: Publisher, seed: int) -> tuple[Sums, int | None]:
    # The planted rows have no candidate, so nothing else hides their groups.
    kind = 1 if seed in PLANTED else seed
    found = read_all(published(publisher, row_of_cycles(seed), kind))
    return found, leak(found)


def test_no_sum_over_several_reports_gives_a_few_matches(publisher: Publisher) -> None:
    counted: Counter[str] = Counter()
    leaks = {}
    for seed in (*range(ROWS), *PLANTED):
        found, size = attacked(publisher, seed)
        counted += found.counted
        if size is not None:
            leaks[seed] = size
    assert not leaks
    # The reports show and withhold enough for this to mean something.
    assert min(counted["shown"], counted["withheld"], counted["fewer than 20"]) >= 20, counted
    seen = ("batches", "of several", "large and waiting", "dates")
    assert min(counted[one] for one in seen) >= 5, counted


@pytest.mark.parametrize("off", [(breaks,), (few_batches,), (breaks, few_batches)])
def test_the_attack_finds_a_leak_without_the_withholding(
    off: tuple[object, ...], publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each of the two searches is needed, the one of a cycle's table and the one of the totals."""
    for module in off:
        monkeypatch.setattr(module, "gives_a_few", lambda new, given: False)
    found = [attacked(publisher, seed)[1] for seed in (*range(3), *PLANTED)]
    assert sum(size is not None for size in found) >= 3, found


def test_the_attack_finds_each_planted_leak(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a pencil: the seven of the small group, once their large one is in the total."""
    monkeypatch.setattr(few_batches, "gives_a_few", lambda new, given: False)
    assert attacked(publisher, -2)[1] == 7
    assert attacked(publisher, -3)[1] is not None
