# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sum of the numbers of one report gives the points of 1 to 19 matches (METHOD.md, 7 and 11).

As in test_segments_apart, everything is read from the published files. The matches of each number
are worked out by the definitions of METHOD.md, and the number has to be the mean over them. Every
cycle has a small group planted beside a bin of lopsided teams.
"""

import random
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import pytest
from open_engine import MatchType

from few_matches import Publisher
from lopsided_data import Teams, lopsided_cycle, number_of, rate_teams
from open_evaluation import candidate_sections, intervals, lopsided_teams, segments
from open_evaluation.cycle_data import CycleData
from score_repo import FEW, ScorePlace, copy_scoring
from segment_data import club
from signed_sums import light_sum
from test_segments_apart import NAMES, Factors, Report, bands_of, rows_of

CYCLES = 30
TITLE = "Lopsided teams"
GAPS = {0: (0.1, 0.4), 1: (0.5, 0.9), 2: (1.0, 1.7)}

type Fields = dict[str, object]


# The cycles.


def planted(rng: random.Random) -> list[Teams]:
    """A bin, and a group that a published number is about. They differ in a few matches."""
    core, few = rng.randint(20, 90), rng.choice((1, 5, 12, 19, 19, 25))
    rest = rng.choice((0, 25, 45, 70))
    bin_of = [rng.choice((0, 1, 2))] * core
    # The few are in the group and not in the bin, or in both bins and groups the other way.
    bin_of += [rng.choice((None, 0, 1, 2))] * few
    bin_of += [rng.choice((None, 0, 1, 2)) for _ in range(rest)]
    inside = [n < core + few for n in range(len(bin_of))]
    if rng.random() < 0.3:
        gone = rng.choice((3, 12, 19))
        inside[:gone] = [False] * gone
    days = rng.choice((None, None, rng.sample(range(11, 40), rng.choice((2, 3, 4)))))
    # In some cycles team A is always the lopsided one, in others the favourite is, or neither.
    lopsided = rng.choice(("team A", "team A", "favourite", "any"))
    # What a field is in the group, and what it is outside.
    fields: dict[str, tuple[str, object, object]] = {
        "type": ("kind", MatchType.TOURNAMENT, MatchType.LEAGUE),
        "date": ("day", 20, 21),
        "share bin": ("locked", 0.65, 0.55),
        "favourite": ("locked", 0.45, 0.55),
        "favourite of the candidate": ("candidate", 0.45, 0.55),
        "declined by the candidate": ("candidate", 0.55, None),
        "declined by the defaults": ("default", 0.55, None),
        "club": ("club", club(1), None),
    }
    chosen = [fields[name] for name in rng.sample([*fields], rng.choice((1, 1, 2, 3)))]
    noise = rng.random() < 0.3
    found = []
    for place, own in zip(bin_of, inside, strict=True):
        given: Fields = {
            "candidate": round(rng.uniform(0.3, 0.7), 4) if noise else 0.56,
            "default": round(rng.uniform(0.3, 0.7), 4) if noise else 0.57,
            "locked": 0.55,
            "points": rng.choice(((11, 2), (11, 8), (7, 11), (9, 11), (11, 5))),
            "day": None if days is None else rng.choice(days),
        }
        for name, within, outside in chosen:
            given[name] = within if own else outside
        first = {
            "team A": True,
            "favourite": given["locked"] >= 0.5,
            "any": rng.random() < 0.5,
        }[lopsided]
        gap = 0.0 if place is None else round(rng.uniform(*GAPS[place]), 3)
        base = rng.choice((0.0, 0.25))
        gaps = (base + gap, base) if first else (base, base + gap)
        found.append(Teams(*gaps, **given))
    rng.shuffle(found)
    return found


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("lopsided")))


def published(publisher: Publisher, cycles: Iterable[Sequence[Teams]]) -> list[Report]:
    made = [(lopsided_cycle(teams), teams) for teams in cycles]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(segments, "RESAMPLES", FEW)
        patch.setattr(lopsided_teams, "RESAMPLES", FEW)
        rate_teams(patch, made)
        return [Report(data, teams, publisher(data)) for data, teams in made]


@pytest.fixture(scope="module")
def reports(publisher: Publisher) -> list[Report]:
    return published(publisher, [planted(random.Random(seed)) for seed in range(CYCLES)])


# What the numbers are about, by the definitions of METHOD.md.


@dataclass(frozen=True)
class Shares:
    """The factors of team A's share of the points in the older numbers and in those of the bins."""

    given: list[Factors]
    new: list[Factors]
    hidden: Counter[str]
    counted: Counter[str]


def bin_of(teams: Teams) -> int | None:
    larger = abs(teams.gap_a - teams.gap_b)
    if larger < 1e-9:
        return None
    return 0 if larger < 0.5 else 1 if larger < 1 else 2


def read(report: Report) -> Shares:
    data: CycleData = report.data
    teams = {match.match_id: report.played[number_of(match.match_id)] for match in data.scored}
    every = {match.match_id: match for match in data.scored}
    share = {name: one.points[0] / sum(one.points) for name, one in teams.items()}
    predicted = {
        side: {name: getattr(one, side) for name, one in teams.items()} for side in NAMES.values()
    }
    given, new, hidden, counted = [], [], Counter(), Counter()

    def add(
        rows: list[Factors],
        line: Mapping[str, str],
        names: Sequence[str],
        signs: Mapping[str, int],
        expected: Mapping[str, float] | None,
    ) -> None:
        """The row of a mean, once the number is that mean, and those that its interval gives."""
        value = {
            name: signs[name] * (share[name] - (expected[name] if expected else 0))
            for name in names
        }
        assert int(line.get("matches") or line["count"]) == len(names) > 0
        if expected is not None or signs == dict.fromkeys(names, 1):
            assert float(line["value"]) == pytest.approx(sum(value.values()) / len(names)), line
        rows.append({name: signs[name] for name in names})
        add_dates(line, names, signs, value if expected is not None else None)

    def add_dates(
        line: Mapping[str, str],
        names: Sequence[str],
        signs: Mapping[str, int],
        value: Mapping[str, float] | None,
    ) -> None:
        """The rows of the single dates, if there is either interval.

        No number may give them, so also those of the older numbers are among the new ones.
        Without the values of the matches nothing is compared.
        """
        dates: defaultdict[date, list[str]] = defaultdict(list)
        for name in names:
            dates[every[name].played_on].append(name)
        if not 2 <= len(dates) <= 3:
            return
        counted["on few dates"] += 1
        counted[f"on few dates {line.get('table', '')}"] += 1
        if line["by_date_low"] or line.get("two_way_low"):
            if value is not None and line["by_date_low"]:
                means = [sum(value[name] for name in own) / len(own) for own in dates.values()]
                assert min(means) - 1e-9 <= float(line["by_date_low"])
                assert float(line["by_date_high"]) <= max(means) + 1e-9
            new.extend({name: signs[name] for name in own} for own in dates.values())
            counted["dates"] += len(dates)

    def favourites(side: str, names: Sequence[str]) -> dict[str, int]:
        return {name: 1 if predicted[side][name] >= 0.5 else -1 for name in names}

    rows = [one for one in report.lines("rows.csv") if one["value"]]
    systems = {one["row"] for one in rows}
    common = [n for n in teams if "Engine defaults" not in systems or predicted["default"][n]]
    both = [name for name in teams if predicted["candidate"][name]]
    for line in rows:
        if line["metric"] == "favourite_bias":
            side, names = NAMES[line["row"]], common if line["set"] == "common" else both
            add(given, line, names, favourites(side, names), predicted[side])
            counted[f"bias {side}"] += 1
    for line in report.lines("information.csv"):
        if line["measure"] != "favourite_bias" or not line["value"]:
            continue
        names = [
            name
            for name in teams
            if line["table"] == "exact_share" or every[name].match_type.value == line["group"]
        ]
        signs = favourites("locked", names)
        if line["table"] == "exact_share":
            # It is against another expected share, so only its factors are worked out here.
            given.append(signs)
            add_dates(line, names, signs, None)
        else:
            add(given, line, names, signs, predicted["locked"])
        counted[line["table"]] += 1
    for line in report.lines("point-share.csv"):
        low = float(line["from"])
        names = [name for name in teams if low <= predicted["locked"][name] < low + 0.1 - 1e-9]
        add(given, line | {"value": line["observed"]}, names, dict.fromkeys(names, 1), None)
        counted["share bins"] += 1
    if "lopsided-teams.csv" not in report.found.files:
        return Shares(given, new, hidden, counted)
    for line in report.lines("lopsided-teams.csv"):
        if line["kind"] == "equal_gaps":
            assert int(line["matches"]) == sum(bin_of(teams[name]) is None for name in both)
        if line["kind"] != "bin":
            continue
        place = ("0.0", "0.5", "1.0").index(line["from"])
        names = [name for name in both if bin_of(teams[name]) == place]
        assert int(line["matches"]) == len(names)
        if not line["value"]:
            assert not line["two_way_low"] and not line["by_date_low"]
            hidden[line["hidden"] or "empty"] += line["side"] == "locked"
            continue
        assert len(names) >= 20
        signs = {name: 1 if teams[name].gap_a > teams[name].gap_b else -1 for name in names}
        add(new, line, names, signs, predicted[line["side"]])
        hidden["shown"] += line["side"] == "locked"
    return Shares(given, new, hidden, counted)


def leak(report: Report, found: Shares, tries: int = 20) -> int | None:
    """The size of a small group whose points a sum gives and no older number does."""
    names = [match.match_id for match in report.data.scored]
    new, given = rows_of(found.new, names), rows_of(found.given, names)
    return light_sum(new, given, random.Random(1), tries=tries) if new else None


# The attack.


def test_no_sum_gives_the_points_of_a_few_matches(reports: list[Report]) -> None:
    hidden, counted, found = Counter(), Counter(), {}
    for seed, report in enumerate(reports):
        shares = read(report)
        hidden += shares.hidden
        counted += shares.counted
        if size := leak(report, shares):
            found[seed] = size
    assert not found
    # The reports show and withhold enough for this to mean something.
    assert min(hidden["shown"], hidden["withheld"], hidden["fewer than 20"]) >= 10, hidden
    assert min(counted[f"bias {side}"] for side in NAMES.values()) >= 10, counted
    assert min(counted["match_type"], counted["on few dates"], counted["share bins"]) >= 10, counted
    several = sum(bands_of(report) > 1 for report in reports)
    assert several >= 10, several
    few = (counted["on few dates exact_share"], counted["on few dates match_type"])
    assert min(few) >= 5 and not counted["dates"], counted


def test_the_attack_finds_them_without_the_withholding(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lopsided_teams, "gives_a_few", lambda new, given: False)
    cycles = [planted(random.Random(seed)) for seed in range(CYCLES // 2)]
    found = [leak(report, read(report)) for report in published(publisher, cycles)]
    assert sum(size is not None for size in found) >= 5, found


def test_the_attack_finds_the_single_dates_of_an_interval_on_few_dates(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the rule of METHOD.md, section 7, the ends of the intervals give them."""
    monkeypatch.setattr(intervals, "SINGLE_DATES", 1)
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 1)
    cycles = [planted(random.Random(seed)) for seed in range(CYCLES)]
    found = {}
    for seed, report in enumerate(published(publisher, cycles)):
        shares = read(report)
        if shares.counted["dates"] and (size := leak(report, shares)):
            found[seed] = size
    assert len(found) >= 3, found


def test_hidden_bins_and_equal_gaps_do_not_follow_from_the_bias(publisher: Publisher) -> None:
    """With a pencil: the bias over all matches less the two shown bins would be ten matches."""
    first, second = [Teams(0.4, 0.0)] * 40, [Teams(0.8, 0.0)] * 30
    for few in (Teams(1.6, 0.0), Teams(0.0, 1.6), Teams(0.7, 0.7)):
        [report] = published(publisher, [[*first, *second, *[few] * 10]])
        values = [
            one["value"] for one in report.lines("lopsided-teams.csv") if one["side"] == "locked"
        ]
        assert values[0] and not values[1] and not values[2]
        assert "| 0.5 to below 1.0 | 30 | withheld |" in report.found.text
        assert "0.5 to below 1.0 | 30 | withheld" in report.found.files["report.md"]


def test_nothing_else_in_the_report_gives_way(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch, reports: Collection[Report]
) -> None:
    """Without the part, every other file and every other word of the report is the same."""
    with_part = reports[:6]
    monkeypatch.setattr(candidate_sections, "OWN_BUILDERS", {})
    without = published(publisher, [one.played for one in with_part])
    for one, other in zip(with_part, without, strict=True):
        files = dict(one.found.files)
        del files["lopsided-teams.csv"]
        before, after = files["report.md"].split(f"\n## {TITLE}\n")
        files["report.md"] = before + "\n## " + after.split("\n## ", 1)[1]
        assert files == other.found.files
