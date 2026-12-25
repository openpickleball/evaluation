# SPDX-License-Identifier: AGPL-3.0-or-later
"""No sum of what one report publishes lives on fewer than 20 matches (METHOD.md, section 6).

Every number is read from the public files. The test works out its matches by METHOD.md's
definitions and searches the sums of all of them together, as if each number were of one
quantity. That is stricter than what a reader has.
"""

import csv
import io
import random
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace

import pytest
from open_engine import MatchType

from few_matches import Published, Publisher, few_cycle, make_parts, predictions
from open_evaluation.cycle_data import CycleData
from open_evaluation.dataset import MatchRecord, SubmittedVia
from score_repo import ScorePlace, copy_scoring
from set_algebra import few_apart

NAMES = {"default": "Engine defaults", "candidate": "Candidate"}
FOUR_KINDS = tuple(MatchType)


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("sums")))


@pytest.fixture(scope="module")
def reports(publisher: Publisher) -> list[tuple[CycleData, Published]]:
    """Cycles in which each side declined a few, many or no matches, and their reports."""
    with pytest.MonkeyPatch.context() as patch:
        make_parts(patch)
        return [(data, publisher(data)) for data in map(random_cycle, range(60))]


def submitted(data: CycleData, others: int) -> tuple[MatchRecord, ...]:
    """The records when an app submitted the first others, and one player each of the rest."""
    app = set(sorted(match.match_id for match in data.scored)[:others])
    return tuple(
        replace(one, submitted_via=SubmittedVia.APP, submitter="a" * 32, submitter_team=None)
        if one.match.match_id in app
        else replace(one, submitter=f"{number:032x}")
        for number, one in enumerate(data.records)
    )


def random_cycle(seed: int) -> CycleData:
    rng = random.Random(seed)
    scored = rng.choice((20, 21, 40, 41, 60, 80, 100, 130))

    def declined() -> range:
        count = min(rng.choice((0, 0, 1, 10, 19, 20, 21, 30, 50, scored - 20, scored)), scored)
        first = rng.choice((0, scored - count, rng.randint(0, scored - count)))
        return range(first, first + count)

    kinds = [rng.choice(FOUR_KINDS[: rng.randint(1, 4)]) for _ in range(rng.choice((3, 7, scored)))]
    gone = declined(), declined()
    data = few_cycle(scored, default=gone[0], candidate=gone[1], kinds=kinds, seed=seed)
    others = scored - rng.choice((0, 1, 19, 20, scored))
    return replace(data, records=submitted(data, others))


def lines(found: Published, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(found.files[name])))


def sets_of(data: CycleData, found: Published) -> set[frozenset[str]]:
    """The matches of every number about a prediction, each checked against its public count."""
    by_id = {match.match_id: match for match in data.scored}
    scored = frozenset(by_id)
    own = {name: scored.intersection(getattr(data, side)) for side, name in NAMES.items()}
    # The common set has every scored match that the systems with numbers predicted.
    shown = {
        line["row"]
        for name in ("rows.csv", "differences.csv")
        for line in lines(found, name)
        if line["value"]
    }
    common = own["Engine defaults"] if "Engine defaults" in shown else scored
    sets = {scored}  # the number of every match type and of all is public

    def add(line: dict[str, str], count: str, wanted: frozenset[str]) -> None:
        if line["value"]:
            assert int(line[count]) == len(wanted), line
            sets.add(wanted)

    for line in lines(found, "rows.csv"):
        add(line, "matches", common if line["set"] == "common" else own["Candidate"])
    for line in lines(found, "differences.csv"):
        add(line, "matches", own["Candidate"] if "andidate" in line["row"] else common)
    seen = Counter()
    for line in lines(found, "information.csv"):
        group = line["group"]
        match line["table"]:
            case "match_type":
                wanted = [key for key, one in by_id.items() if one.match_type.value == group]
            case "month":
                wanted = [key for key, one in by_id.items() if f"{one.played_on:%Y-%m}" == group]
            case "experience":  # every player here has at least five earlier matches
                wanted = common if group == "5 or more" else ()
            case "no_burn_in":
                wanted = own["Candidate"]
            case "exact_share":
                wanted = scored
            case _:
                continue
        seen[line["table"]] += 1
        add(line, "count", frozenset(wanted))
    assert set(seen) == {"match_type", "month", "experience", "no_burn_in", "exact_share"}
    return sets


def test_no_sum_of_one_report_lives_on_a_few_matches(
    reports: list[tuple[CycleData, Published]],
) -> None:
    hidden, leaks = Counter(), []
    for seed, (data, found) in enumerate(reports):
        apart = few_apart(sets_of(data, found))
        if apart is not None:
            leaks.append((seed, apart))
        table = {one["row"] for one in lines(found, "differences.csv") if one["value"]}
        hidden["Engine defaults" in table] += 1
    assert min(hidden.values()) >= 10
    assert not leaks


def test_the_bins_of_a_system_are_of_its_published_matches(
    reports: list[tuple[CycleData, Published]],
) -> None:
    """A bin can have a few matches, and a system with counts only has none."""
    seen = Counter()
    for data, found in reports:
        shown = {line["row"] for line in lines(found, "rows.csv") if line["value"]}
        sizes = {len(one) for one in sets_of(data, found)}
        for name in ("reliability.csv", "point-share.csv"):
            bins = Counter()
            for line in lines(found, name):
                bins[line["row"]] += int(line["matches"])
            assert bins.keys() <= shown
            assert "Locked release" in bins
            for system, count in bins.items():
                seen[system] += 1
                assert count in sizes
    assert seen["Locked release"] == 2 * len(reports)


def test_live_against_frozen_has_no_few_matches(
    reports: list[tuple[CycleData, Published]],
) -> None:
    shown = 0
    for _, found in reports:
        table = lines(found, "information.csv")
        counts = {
            one["group"]: int(one["count"])
            for one in table
            if one["table"] == "live_frozen" and one["value"]
        }
        shown += bool(counts)
        assert all(count >= 20 for count in counts.values())
        rest = counts.pop("all", 0) - sum(counts.values())
        assert not counts or not 0 < rest < 20
    assert shown >= 5


def test_the_share_of_the_submitting_team_is_not_a_few_from_another_set(
    reports: list[tuple[CycleData, Published]],
) -> None:
    seen = Counter()
    for data, found in reports:
        [line] = [
            one for one in lines(found, "information.csv") if one["table"] == "submitting_team"
        ]
        told = {one.match.match_id for one in data.records if one.submitter_team is not None}
        told &= {match.match_id for match in data.window}
        assert int(line["count"]) == len(told)
        # Only the scored matches and those of a system stand beside a share of wins, in the
        # bins. The tables by match type and by month give no such share.
        systems = {line["row"] for line in lines(found, "rows.csv") if line["value"]}
        scored = {match.match_id for match in data.scored}
        others = [
            scored.intersection(getattr(data, side)) for side in NAMES if NAMES[side] in systems
        ]
        apart = min((len(told ^ one) for one in (scored, *others) if told != one), default=20)
        seen[bool(line["value"])] += 1
        if line["value"]:
            assert len(told) >= 20 and apart >= 20
    assert min(seen[True], seen[False]) >= 5


@pytest.mark.parametrize("side", list(NAMES))
@pytest.mark.parametrize(("declined", "shown"), [(20, False), (0, True), (45, True)])
def test_the_submitting_team_beside_the_matches_of_one_system(
    declined: int, shown: bool, side: str, publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It submitted all but 25 scored matches, 5 fewer than a side that declined 20 predicted."""
    make_parts(monkeypatch)
    data = few_cycle(100, **{"candidate": (), side: range(declined)})
    data = replace(data, records=submitted(data, 25))
    [line] = [
        one
        for one in lines(publisher(data), "information.csv")
        if one["table"] == "submitting_team"
    ]
    assert (int(line["count"]), bool(line["value"])) == (75, shown)


def test_a_figure_has_no_number_of_a_system_with_counts_only(
    publisher: Publisher, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_parts(monkeypatch)
    for declined, marked in (((), 0), (range(3), 1)):
        data = few_cycle(60, default=declined, candidate=())
        figure = publisher(data).files["differences.svg"]
        assert "Engine defaults" in figure and figure.count(">withheld</text>") == marked
        # Nor does the drawing follow its predictions.
        others = predictions(data.window, random.Random(8), declined)
        other = publisher(replace(data, default=others)).files["differences.svg"]
        assert (other == figure) == bool(marked)
