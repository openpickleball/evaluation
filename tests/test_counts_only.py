# SPDX-License-Identifier: AGPL-3.0-or-later
"""A system that declined a few matches gets counts only (METHOD.md, sections 6, 7 and 9)."""

import csv
import io
import json
import random
from collections.abc import Collection, Iterator
from dataclasses import replace

import pytest
from open_engine import MatchType

from few_matches import (
    KINDS,
    Published,
    Publisher,
    brier,
    few_cycle,
    log_loss,
    make_parts,
    part,
    predicted_by,
    predictions,
    row_of,
    team_a_won,
    two_way,
)
from open_evaluation import intervals, rows, score
from open_evaluation.cycle_data import CycleData
from open_evaluation.score_record import ScoreRecordError, parse_score_record
from score_repo import ScorePlace, copy_scoring
from test_score_candidate import parameters, parameters_template

__all__ = ["parameters", "parameters_template"]  # fixtures

DEFAULTS, CANDIDATE, LOCKED = "Engine defaults", "Candidate", "Locked release"
WITHHELD = "The numbers of the candidate are withheld"
CRITERIA = ("gain", "non_inferiority", "change_caps")


@pytest.fixture(scope="module")
def publisher(
    scoring_template: ScorePlace, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Publisher]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("os.fsync", lambda handle: None)
        yield Publisher(copy_scoring(scoring_template, tmp_path_factory.mktemp("counts")))


@pytest.fixture(autouse=True)
def parts(monkeypatch: pytest.MonkeyPatch) -> None:
    make_parts(monkeypatch)


def lines(found: Published, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(found.files[name])))


def hidden(found: Published) -> set[str]:
    """The systems that have rows and no number in any of them, from the public files."""
    values: dict[str, list[str]] = {DEFAULTS: [], CANDIDATE: []}
    for line in (*lines(found, "rows.csv"), *lines(found, "differences.csv")):
        if line["row"] in values:
            values[line["row"]].append(line["value"])
    return {name for name, cells in values.items() if cells and not any(cells)}


def number(found: Published, name: str, **wanted: str) -> tuple[int, float, float, float]:
    """The one line of a CSV file with these cells: its matches, value and two-way interval."""
    [line] = [
        one for one in lines(found, name) if all(one[key] == text for key, text in wanted.items())
    ]
    return int(line["matches"]), *(
        float(line[key]) for key in ("value", "two_way_low", "two_way_high")
    )


# Which systems.


@pytest.mark.parametrize(
    ("default", "candidate", "expected"),
    [
        ((), (), set()),
        (range(1), (), {DEFAULTS}),
        (range(19), (), {DEFAULTS}),
        (range(20), (), set()),
        (range(21), (), set()),
        ((), range(1), {CANDIDATE}),
        ((), range(19), {CANDIDATE}),
        ((), range(20), set()),
        ((), range(21), set()),
        # Of 100 matches, 20 and 19 are predicted.
        (range(80), (), set()),
        (range(81), (), {DEFAULTS}),
        ((), range(81), {CANDIDATE}),
        ((), range(100), {CANDIDATE}),
        (range(5), range(5), {DEFAULTS, CANDIDATE}),
        # Each declined enough, and the two sets are one match apart.
        (range(20), range(21), {DEFAULTS}),
        (range(30), range(30), set()),
        # The two declined different matches, 100 in all, and then 95.
        (range(50), range(50, 100), set()),
        (range(50), range(45, 95), {DEFAULTS}),
        # The defaults have no numbers of their own, so they are not beside the candidate's.
        (range(5), range(24), {DEFAULTS}),
    ],
)
@pytest.mark.parametrize("deviation", [False, True])
def test_the_systems_with_counts_only(
    default: range, candidate: range, expected: set[str], deviation: bool, publisher: Publisher
) -> None:
    found = publisher(few_cycle(100, default=default, candidate=candidate), deviation=deviation)
    assert hidden(found) == expected


def test_a_system_that_differs_from_a_match_type_by_a_few_has_counts_only(
    publisher: Publisher,
) -> None:
    """It predicted the 50 tournament matches, and one or twenty of the league."""
    league = range(0, 100, 2)
    for predicted, expected in ((1, {CANDIDATE}), (20, set())):
        data = few_cycle(100, candidate=league[predicted:])
        assert data.scored[0].match_type is KINDS[0] is MatchType.LEAGUE
        found = publisher(data)
        assert hidden(found) == expected
        table = [one for one in lines(found, "information.csv") if one["table"] == "no_burn_in"]
        numbers = {bool(one["value"]) for one in table if one["side"]}
        assert numbers == {not expected}


def test_no_month_stands_beside_a_system_with_numbers_on_a_part(publisher: Publisher) -> None:
    for default, candidate, shown in (
        ((), (), True),
        (range(3), range(4), True),  # neither has a number
        (range(20), (), False),
        ((), range(20), False),
    ):
        found = publisher(few_cycle(100, default=default, candidate=candidate))
        months = [one for one in lines(found, "information.csv") if one["table"] == "month"]
        assert len({one["group"] for one in months}) == 2
        assert {bool(one["value"]) for one in months} == {shown}


# The numbers beside a system with counts only.


@pytest.mark.parametrize("declined", [0, 1, 19, 20, 21])
def test_the_rows_beside_the_defaults(declined: int, publisher: Publisher) -> None:
    """The other rows keep the matches that the defaults declined, up to 19 of them."""
    data = few_cycle(60, default=range(declined))
    found = publisher(data)
    apart = 0 < declined < 20
    common = list(data.scored) if apart else predicted_by(data, data.default)
    for metric, value in (("brier", brier), ("log_loss", log_loss)):
        locked = {m.match_id: value(m, data.locked[m.match_id].win_probability) for m in common}
        coin = [row_of(m, value(m, 0.5) - locked[m.match_id]) for m in common]
        expected = {
            ("rows.csv", LOCKED): two_way(row_of(m, locked[m.match_id]) for m in common),
            ("differences.csv", "Coin flip"): two_way(coin),
        }
        if not apart:
            own = {m.match_id: value(m, data.default[m.match_id].win_probability) for m in common}
            expected |= {
                ("rows.csv", DEFAULTS): two_way(row_of(m, own[m.match_id]) for m in common),
                ("differences.csv", DEFAULTS): two_way(
                    row_of(m, own[m.match_id] - locked[m.match_id]) for m in common
                ),
            }
        for (name, row), numbers in expected.items():
            assert number(found, name, row=row, metric=metric) == (
                len(common),
                *map(pytest.approx, numbers),
            )
    if apart:
        rest = [one for one in lines(found, "rows.csv") if one["row"] == DEFAULTS]
        assert {(one["matches"], one["value"]) for one in rest} == {(str(60 - declined), "")}
        assert f"{60 - declined} scored matches predicted and {declined} declined" in found.text


def test_an_elo_row_keeps_the_matches_that_the_defaults_declined(publisher: Publisher) -> None:
    data = few_cycle(60, default=range(7))
    ratings: dict[str, float] = {}
    chances = {}
    for match in sorted(data.ledger, key=lambda one: (one.played_on, one.match_id)):
        a, b = (sum(ratings.get(p, 1500) for p in t) / 2 for t in (match.team_a, match.team_b))
        chances[match.match_id] = chance = 1 / (1 + 10 ** ((b - a) / 400))
        change = 32 * (team_a_won(match) - chance)
        for team, sign in ((match.team_a, 1), (match.team_b, -1)):
            for one in team:
                ratings[one] = ratings.get(one, 1500) + sign * change
    expected = two_way(row_of(m, brier(m, chances[m.match_id])) for m in data.scored)
    found = number(publisher(data), "rows.csv", row="Elo, default", metric="brier")
    assert found == (60, *map(pytest.approx, expected))


# The candidate is still judged.


def tilted(data: CycleData, by: float) -> CycleData:
    """The candidate as the locked release, moved toward every result by so much."""
    moved = {}
    for match in predicted_by(data, data.candidate):
        one = data.locked[match.match_id]
        chance = one.win_probability + (by if team_a_won(match) else -by)
        moved[match.match_id] = replace(one, win_probability=min(max(chance, 0.01), 0.99))
    return replace(data, candidate=data.candidate | moved)


def expected_criteria(data: CycleData) -> tuple[bool, bool, bool]:
    """The verdicts of METHOD.md section 9, from the matches that both sides predicted."""
    found = []
    for value in (brier, log_loss):
        differences = two_way(
            row_of(
                match,
                value(match, data.locked[match.match_id].win_probability)
                - value(match, data.candidate[match.match_id].win_probability),
            )
            for match in predicted_by(data, data.candidate)
        )
        assert differences is not None
        found.append(differences[1])
    return found[0] > 0 or found[1] > 0, found[0] > -0.005, True


def cases() -> list[tuple[int, Collection[int], float]]:
    """Cycles whose candidate predicted or declined 19 to 21 matches, or some more."""
    rng = random.Random(31)
    found = []
    for seed in range(24):
        scored = rng.choice((40, 41, 60))
        choices = (1, 18, 19, 20, 21, scored - 21, scored - 20)
        declined = rng.choice([one for one in choices if scored - one >= 20])
        gone = rng.sample(range(scored), declined)
        found.append((scored, gone, (-0.1, -0.02, 0.0, 0.02, 0.1)[seed % 5]))
    return found


def test_the_verdict_is_the_same_with_and_without_the_numbers(publisher: Publisher) -> None:
    seen = set()
    for seed, (scored, gone, by) in enumerate(cases()):
        data = tilted(few_cycle(scored, candidate=gone, seed=seed), by)
        verdict = expected_criteria(data)
        found = publisher(data, ship=object())
        decision = found.result.decision
        assert tuple((one.name, one.passed) for one in decision.criteria) == tuple(
            zip(CRITERIA, verdict, strict=True)
        )
        assert decision.outcome == ("ships" if all(verdict) else "does_not_ship")
        withheld = CANDIDATE in hidden(found)
        assert withheld or not 0 < len(gone) < 20
        criteria = part(found.text, "Criteria")
        assert all(one.sentence in criteria for one in decision.criteria)
        assert (WITHHELD in criteria) == withheld
        assert ("| --- |" in criteria) == (not withheld)
        seen.add((withheld, decision.outcome))
    assert len(seen) == 4


@pytest.mark.parametrize("deviation", [False, True])
def test_the_report_says_that_the_numbers_are_withheld_and_why(
    deviation: bool, publisher: Publisher
) -> None:
    found = publisher(few_cycle(60, candidate=range(3)), deviation=deviation)
    assert f"{WITHHELD}, because it declined 1 to 19 of the scored matches" in found.text
    section = part(found.text, "The candidate against the locked release")
    assert "Scored matches that both predicted: 57" in section and "| --- |" not in section
    assert "that the candidate declined: 3" in section
    summary = part(found.text, "In plain language")
    assert "Its numbers are below" not in summary
    assert ("still judged" in found.text) == (not deviation)


@pytest.mark.parametrize("deviation", [False, True])
@pytest.mark.parametrize("side", ["default", "candidate"])
def test_a_withheld_system_leaves_no_trace(
    side: str, deviation: bool, publisher: Publisher
) -> None:
    """Other predictions for the same matches change nothing but the verdict on the candidate."""
    data = few_cycle(60, **{"default": (), "candidate": (), side: range(7)})
    sides = [tilted(data, by).candidate for by in (0.1, -0.1)]
    if side == "default":
        kept = [match for match in data.window if match.match_id in data.default]
        sides = [predictions(kept, random.Random(seed)) for seed in (5, 6)]
    first, second = (publisher(replace(data, **{side: one}), deviation=deviation) for one in sides)
    changed = {name for name in first.files if first.files[name] != second.files[name]}
    if side == "default" or deviation:
        assert changed == set()
        return
    assert changed == {"report.md"}
    pairs = zip(first.text.splitlines(), second.text.splitlines(), strict=True)
    different = [line for pair in pairs if pair[0] != pair[1] for line in pair]
    sentences = {
        text
        for one in (first, second)
        for text in (
            *(criterion.sentence for criterion in one.result.decision.criteria),
            one.result.decision.outcome_sentence,
        )
    }
    assert different and all(any(text in line for text in sentences) for line in different)


# The public record.


def without_numbers(place: ScorePlace, declined: int) -> dict[str, object]:
    """The score.json of a cycle whose candidate declined so many of the scored matches."""
    real = score.build_cycle_data

    def fewer(*args: object, **given: object) -> CycleData:
        data = real(*args, **given)
        gone = {match.match_id for match in data.scored[:declined]}
        left = {key: one for key, one in data.candidate.items() if key not in gone}
        return replace(data, candidate=left)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(score, "build_cycle_data", fewer)
        commit = place.score().commit
    return json.loads(place.report(commit, "score.json"))


def test_a_record_says_that_its_numbers_are_withheld(
    parameters: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    # So that only the declined matches withhold them, and not the few dates of this cycle.
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 4)
    fields = without_numbers(parameters, 2)
    assert fields["numbers_withheld"] is True
    assert [one["name"] for one in fields["criteria"]] == list(CRITERIA)
    # The candidate is next to the same as the release, so this passes, and has no number.
    assert [one["passed"] for one in fields["criteria"]] == [False, True, True]
    assert all(one["brier"] is one["log_loss"] is None for one in fields["criteria"])

    def refused(message: str, **changes: object) -> None:
        with pytest.raises(ScoreRecordError, match=message):
            parse_score_record(json.dumps(fields | changes).encode(), 1)

    assert parse_score_record(json.dumps(fields).encode(), 1).numbers_withheld
    refused("numbers_withheld must be left out", numbers_withheld=False)
    unflagged = {key: one for key, one in fields.items() if key != "numbers_withheld"}
    with pytest.raises(ScoreRecordError, match="does not follow from its numbers"):
        parse_score_record(json.dumps(unflagged).encode(), 1)
    bound = {"bar": -0.005, "estimate": 0.0, "low": -0.001, "high": 0.001}
    [gain, not_worse, caps] = fields["criteria"]
    refused(
        "numbers_withheld is true, so no",
        criteria=[gain | {"brier": bound | {"bar": 0.0}}, not_worse | {"brier": bound}, caps],
    )


def test_an_ordinary_record_has_no_such_field(
    parameters: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The matches of this cycle are on fewer than 30 dates, which would hide the ends.
    monkeypatch.setattr(intervals, "LEAST_SHOWN_DATES", 4)
    fields = without_numbers(parameters, 0)
    assert "numbers_withheld" not in fields
    assert fields["criteria"][0]["brier"] is not None


def test_the_table_refuses_a_baseline_that_declined(monkeypatch: pytest.MonkeyPatch) -> None:
    real = rows.probabilities

    def shorter(*args: object) -> dict[str, float]:
        return dict(list(real(*args).items())[:-1])

    monkeypatch.setattr(rows, "probabilities", shorter)
    with pytest.raises(ValueError, match="a baseline declined"):
        rows.build_table(few_cycle(30), 20)
