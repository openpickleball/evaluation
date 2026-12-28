# SPDX-License-Identifier: AGPL-3.0-or-later
"""The results by match type, club and rating band (METHOD.md, section 10)."""

import csv
import io
import math
from collections.abc import Sequence
from dataclasses import replace

import pytest
from open_engine import MatchType

from few_matches import row_of, two_way
from open_evaluation import segments
from open_evaluation.cycle_data import CycleData
from open_evaluation.published_sets import recorded_sets
from open_evaluation.release import Release
from open_evaluation.report_section import Section
from open_evaluation.segments import build_segments
from score_data import RELEASE
from score_repo import FEW
from segment_data import Played, club, cycle, match_of, rate_as_chosen

type Lines = dict[tuple[str, str, str, str, str], dict[str, str]]
COLUMNS = (
    "kind,segment,from,to,side,measure,matches,value,"
    "two_way_low,two_way_high,by_date_low,by_date_high,hidden"
)


@pytest.fixture(autouse=True)
def few_resamples(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(segments, "RESAMPLES", FEW)


def made(
    monkeypatch: pytest.MonkeyPatch, played: Sequence[Played], **changes: object
) -> tuple[CycleData, Section]:
    data = replace(cycle(played), **changes)
    rate_as_chosen(monkeypatch, [(data, played)])
    return data, build_segments(data)


def lines(section: Section) -> Lines:
    """The rows of the table by kind, segment, first edge, side and measure."""
    text = section.files["segments.csv"]
    assert text.splitlines()[0] == COLUMNS
    found = {}
    for row in csv.DictReader(io.StringIO(text)):
        key = (row["kind"], row["segment"], row["from"], row["side"], row["measure"])
        assert key not in found
        found[key] = row
    return found


# Three sorts of matches: 40 where A is the favourite of both, 30 where B is that of the locked
# release and A that of the candidate, and 30 with an even call. All are of one club, type and band.
BY_HAND = [
    *[Played(chance=0.8, candidate=0.7, won=n < 30) for n in range(40)],
    *[Played(chance=0.4, candidate=0.6, won=n < 10) for n in range(30)],
    *[Played(chance=0.5, candidate=0.9, won=n < 15) for n in range(30)],
]


def test_the_numbers_by_hand(monkeypatch: pytest.MonkeyPatch) -> None:
    _, section = made(monkeypatch, BY_HAND)
    found = lines(section)

    def value(side: str, measure: str, lower: str = "") -> tuple[int, float]:
        row = found["match_type", "league", lower, side, measure]
        assert row["hidden"] == ""
        return int(row["matches"]), float(row["value"])

    # The favourite won 30 of 40 and 20 of 30, and an even call counts half.
    assert value("", "favourite_won") == (100, pytest.approx((30 + 20 + 15) / 100))
    chance = (40 * 0.8 + 30 * 0.6 + 30 * 0.5) / 100
    assert value("locked", "favourite_chance") == (100, pytest.approx(chance))
    # The candidate gives the favourite of the locked release 0.7 and 0.4.
    chance = (40 * 0.7 + 30 * 0.4 + 30 * 0.5) / 100
    assert value("candidate", "favourite_chance") == (100, pytest.approx(chance))
    brier = (30 * 0.04 + 10 * 0.64 + 10 * 0.36 + 20 * 0.16 + 30 * 0.25) / 100
    assert value("locked", "brier") == (100, pytest.approx(brier))
    brier = (30 * 0.09 + 10 * 0.49 + 10 * 0.16 + 20 * 0.36 + 15 * 0.01 + 15 * 0.81) / 100
    assert value("candidate", "brier") == (100, pytest.approx(brier))
    # The bins go by the locked release, for both sides.
    assert value("", "observed", "0.4") == (30, pytest.approx(10 / 30))
    assert value("locked", "predicted", "0.4") == (30, pytest.approx(0.4))
    assert value("candidate", "predicted", "0.4") == (30, pytest.approx(0.6))
    assert value("candidate", "predicted", "0.5") == (30, pytest.approx(0.9))
    assert value("", "observed", "0.8") == (40, pytest.approx(0.75))
    assert found["match_type", "league", "0.8", "", "observed"]["to"] == "0.9"
    lowers = {key[2] for key in found if key[1] == "league"}
    assert lowers == {"", "0.4", "0.5", "0.8"}


def test_the_intervals_are_those_of_section_7(monkeypatch: pytest.MonkeyPatch) -> None:
    data, section = made(monkeypatch, BY_HAND)
    found = lines(section)
    rows = []
    for match in data.scored:
        chance = match_of(BY_HAND, match.match_id).candidate
        rows.append(row_of(match, (chance - match_of(BY_HAND, match.match_id).won) ** 2))
    middle, low, high = two_way(rows)
    row = found["club", "no club", "", "candidate", "brier"]
    assert float(row["value"]) == pytest.approx(middle)
    assert (float(row["two_way_low"]), float(row["two_way_high"])) == pytest.approx((low, high))
    assert row["by_date_low"] and row["by_date_high"]
    # A bin has a date interval for what happened, and a mean prediction has none.
    row = found["club", "no club", "0.8", "", "observed"]
    assert row["by_date_low"] and not row["two_way_low"]
    row = found["club", "no club", "0.8", "locked", "predicted"]
    assert not row["by_date_low"] and not row["two_way_low"]


def test_the_text_has_what_the_table_has(monkeypatch: pytest.MonkeyPatch) -> None:
    _, section = made(monkeypatch, BY_HAND)
    found = lines(section)
    text = section.body
    assert section.title == "Results by match type, club and rating band"
    assert text.count("There is no interval on 3 dates or fewer, because its ends would show") == 1
    for heading in ("### Match types", "### Clubs", "### Rating bands"):
        assert heading in text
    won = found["match_type", "league", "", "", "favourite_won"]
    cells = f"{float(won['value']):.4f} [{float(won['two_way_low']):.4f}, "
    cells += f"{float(won['two_way_high']):.4f}]"
    assert f"| League | 100 | {cells} | 0.6500 | 0.5500 |" in text
    row = found["club", "no club", "0.8", "", "observed"]
    dates = f"[{float(row['by_date_low']):.4f}, {float(row['by_date_high']):.4f}]"
    assert f"| No club | 0.8 to 0.9 | 40 | 0.8000 | 0.7000 | 0.7500 | {dates} |" in text
    assert "| Tournament | 0 | no matches | no matches | no matches |" in text


def test_only_matches_that_both_predicted_are_in_the_tables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    played = [*BY_HAND, *[Played(club=club(1), candidate=None)] * 25]
    data, section = made(monkeypatch, played)
    found = lines(section)
    assert found["match_type", "league", "", "", "favourite_won"]["matches"] == "100"
    assert "on the 100 scored matches that both predicted" in section.body
    with recorded_sets() as sets:
        build_segments(replace_nothing(data, monkeypatch, played))
    assert max(map(len, sets)) == 100


def replace_nothing(
    data: CycleData, monkeypatch: pytest.MonkeyPatch, played: Sequence[Played]
) -> CycleData:
    """The same cycle as another object."""
    other = replace(data)
    rate_as_chosen(monkeypatch, [(other, played)])
    return other


@pytest.mark.parametrize("declined", [5, 90])
def test_a_candidate_with_counts_only_leaves_the_locked_release_alone(
    declined: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    played = [
        replace(one, candidate=None) if n < declined else one for n, one in enumerate(BY_HAND)
    ]
    _, section = made(monkeypatch, played)
    found = lines(section)
    assert {key[3] for key in found} == {"", "locked"}
    assert found["match_type", "league", "", "", "favourite_won"]["matches"] == "100"
    assert "| Candidate" not in section.body
    assert "The candidate gets counts only in this report" in section.body
    assert "on all 100 scored matches" in section.body


HIDDEN = [
    *[Played(club=club(1), chance=0.75)] * 60,
    *[Played(club=club(1), chance=0.65)] * 19,
    *[Played(MatchType.TOURNAMENT, rating=4.2, chance=0.85)] * 19,
    *[Played(club=club(2), chance=0.75)] * 30,
]


def test_what_is_hidden_has_its_count_and_a_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    _, section = made(monkeypatch, HIDDEN)
    found = lines(section)

    def reasons(kind: str, name: str, lower: str = "") -> set[tuple[str, str, str]]:
        return {
            (row["matches"], row["value"], row["hidden"])
            for key, row in found.items()
            if key[:3] == (kind, name, lower)
        }

    assert reasons("match_type", "tournament") == {("19", "", "fewer than 20")}
    assert reasons("match_type", "tournament", "0.8") == {("19", "", "fewer than 20")}
    pool = "fewer than 50 matches or 20 players"
    assert reasons("club", "other clubs") == {("30", "", pool)}
    assert reasons("club", "other clubs", "0.7") == {("30", "", pool)}
    assert reasons("club", "no club") == {("19", "", pool)}
    assert reasons("match_type", "league") == {("109", "", "withheld")}
    assert reasons("match_type", "self_reported") == {("0", "", "")}
    text = section.body
    assert "| Tournament | 19 | too few | too few | too few |" in text
    assert "| Other clubs | 30 | count only | count only | count only |" in text
    assert "| League | 109 | withheld | withheld | withheld |" in text
    assert "| Tournament | 0.8 to 0.9 | 19 | too few | too few | too few | too few |" in text


def test_only_what_is_shown_names_its_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    data = cycle(HIDDEN)
    rate_as_chosen(monkeypatch, [(data, HIDDEN)])
    with recorded_sets() as sets:
        section = build_segments(data)
    shown = {int(row["matches"]) for row in lines(section).values() if row["value"]}
    assert {len(one) for one in sets} == shown
    assert min(shown) >= 20


def test_no_code_of_a_club_is_in_the_part(monkeypatch: pytest.MonkeyPatch) -> None:
    played = [Played(club=club(n % 4)) for n in range(280)]
    _, section = made(monkeypatch, played)
    assert "Club 4" in section.body
    assert section.private == {} and section.caps is None
    for text in (section.title, section.body, *section.files, *section.files.values()):
        assert "TEST" not in text and "C-" not in text


def test_a_deviation_says_which_release_ran(monkeypatch: pytest.MonkeyPatch) -> None:
    _, section = made(monkeypatch, BY_HAND)
    assert "This run scored another release" not in section.body
    other = Release("1.2.3", "5" * 64, "v7", RELEASE.parameter_fingerprint)
    _, section = made(monkeypatch, BY_HAND, runs_instead=other)
    assert "engine 1.2.3 with the settings `v7`" in section.body


def test_every_number_of_the_table_is_finite(monkeypatch: pytest.MonkeyPatch) -> None:
    _, section = made(monkeypatch, HIDDEN)
    for row in lines(section).values():
        if row["value"]:
            assert math.isfinite(float(row["value"])) and row["hidden"] == ""
