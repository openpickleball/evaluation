# SPDX-License-Identifier: AGPL-3.0-or-later
"""A candidate is judged on an interval that the public files do not have (METHOD.md, section 7).

On 4 to 29 dates the criteria use the two-way interval, and no public file gives its ends.
"""

import json
import random
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import pytest

import few_matches
from conftest import git
from open_evaluation import score, segments
from open_evaluation.candidate import without_labels
from open_evaluation.criteria import NO_GAIN, NOT_SHOWN_NOT_WORSE, NOT_WORSE
from open_evaluation.cycle_data import CycleData
from open_evaluation.intervals import Interval, two_way_interval
from open_evaluation.score_record import ScoreRecord, ScoreRecordError, parse_score_record
from score_repo import FEW, ScorePlace, copy_scoring
from segment_data import Played, cycle, many_submitters
from shift_cycles import changelog, to_report
from test_score_candidate import parameters_template

__all__ = ["parameters_template"]  # a fixture

SAYS = "The criteria were judged on the two-way interval all the same."


def candidate_cycle(dates: int, *, better: bool, matches: int = 60) -> CycleData:
    """A candidate that is nearer to every result than the locked release, or further away."""
    rng, played = random.Random(dates), []
    for n in range(matches):
        won, step = rng.random() < 0.6, rng.uniform(0.02, 0.2)
        chance = rng.uniform(0.35, 0.65)
        toward = step if won == better else -step
        played.append(Played(day=11 + n % dates, won=won, chance=chance, candidate=chance + toward))
    ratings = {form: {} for form in ("doubles", "singles")}
    data = many_submitters(cycle(played))
    assert len({match.played_on for match in data.scored}) == dates
    return replace(
        data,
        locked_version="1.1.0",
        candidate_settings=without_labels(data.cfg.to_dict()),
        locked_ratings=ratings,
        candidate_ratings=ratings,
    )


@dataclass(frozen=True)
class Scored:
    place: ScorePlace
    record: ScoreRecord
    files: Mapping[str, str]


type Publish = Callable[..., Scored]


@pytest.fixture
def publish(
    parameters_template: ScorePlace,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_flush: None,
) -> Publish:
    monkeypatch.setattr(segments, "RESAMPLES", FEW)

    def published(data: CycleData) -> Scored:
        place = copy_scoring(parameters_template, tmp_path)
        monkeypatch.setattr(
            score, "build_cycle_data", lambda *args, **given: replace(data, plan=given["plan"])
        )
        commit = place.score().commit
        names = git(place.repo, "ls-tree", "--name-only", commit, "cycles/01/").splitlines()
        files = {Path(name).name: git(place.repo, "show", f"{commit}:{name}") for name in names}
        return Scored(place, place.public_record(), files)

    return published


@dataclass(frozen=True)
class _Played:
    match_id: str
    played_on: date
    players: tuple[str, ...]


def deciding(data: CycleData) -> tuple[Interval, Interval]:
    """The intervals of the Brier score and the log loss, from the interval function alone."""
    played = [_Played(m.match_id, m.played_on, m.team_a + m.team_b) for m in data.scored]
    found = []
    for metric in (few_matches.brier, few_matches.log_loss):
        values = [
            metric(m, data.locked[m.match_id].win_probability)
            - metric(m, data.candidate[m.match_id].win_probability)
            for m in data.scored
        ]
        found.append(two_way_interval(played, values, FEW))
    return found[0], found[1]


def places_of(value: float, files: Mapping[str, str]) -> set[str]:
    """The files with this number, at any rounding to 4 decimals or more. The sign is left out."""
    return {
        name
        for name, text in files.items()
        for whole, decimals in re.findall(r"(?<![\d.])(\d+)\.(\d{4,})", text)
        if f"{abs(value):.{len(decimals)}f}" == f"{whole}.{decimals}"
    }


@pytest.mark.parametrize("better", [True, False])
@pytest.mark.parametrize("dates", [4, 11, 29])
def test_the_hidden_interval_decides_and_no_public_file_has_its_ends(
    dates: int, better: bool, publish: Publish, capsys: pytest.CaptureFixture[str]
) -> None:
    data = candidate_cycle(dates, better=better)
    brier, log_loss = deciding(data)
    assert (brier.low > 0) is better
    scored = publish(data)
    gain, worse, caps = scored.record.criteria
    assert gain.passed is (brier.low > 0 or log_loss.low > 0)
    assert worse.passed is (brier.low > -0.005)
    assert caps.passed
    assert scored.record.outcome == ("evidence" if better else "does_not_ship")
    assert scored.record.numbers_withheld
    assert {gain.brier, gain.log_loss, worse.brier} == {None}
    report = scored.files["report.md"]
    assert (NOT_WORSE if better else NOT_SHOWN_NOT_WORSE) in report
    assert (NO_GAIN in report) is not better
    assert SAYS in report

    to_report(scored.place)
    assert changelog(scored.place) == 0
    out, _ = capsys.readouterr()
    public = {**scored.files, "changelog": out}
    for end in (brier.low, brier.high, log_loss.low, log_loss.high):
        assert places_of(end, public) == set()


def test_on_30_dates_the_record_and_the_report_have_the_interval(publish: Publish) -> None:
    data = candidate_cycle(30, better=True)
    brier, log_loss = deciding(data)
    scored = publish(data)
    gain, worse, _ = scored.record.criteria
    assert (gain.brier.low, gain.brier.high) == (brier.low, brier.high)
    assert (gain.log_loss.low, gain.log_loss.high) == (log_loss.low, log_loss.high)
    assert (worse.brier.low, worse.brier.high) == (brier.low, brier.high)
    assert "numbers_withheld" not in json.loads(scored.files["score.json"])
    assert SAYS not in scored.files["report.md"]
    # So the search in the other test finds an end where there is one.
    assert places_of(brier.low, scored.files) >= {"report.md", "differences.csv", "score.json"}


def test_on_3_dates_there_is_nothing_to_hide(publish: Publish) -> None:
    scored = publish(candidate_cycle(3, better=True))
    gain, worse, _ = scored.record.criteria
    assert (gain.passed, worse.passed) == (False, False)
    assert not scored.record.numbers_withheld
    assert SAYS not in scored.files["report.md"]


def test_a_record_with_a_hidden_interval_is_refused(publish: Publish) -> None:
    fields = json.loads(publish(candidate_cycle(11, better=True)).files["score.json"])
    assert parse_score_record(json.dumps(fields).encode(), 1).numbers_withheld
    bound = {"bar": -0.005, "estimate": 0.1, "low": 0.05, "high": 0.2}
    fields["criteria"][1]["brier"] = bound
    fields["criteria"][0]["brier"] = bound | {"bar": 0.0}
    with pytest.raises(ScoreRecordError, match="numbers_withheld is true, so no"):
        parse_score_record(json.dumps(fields).encode(), 1)


def test_a_deviation_says_only_that_the_ends_are_withheld(
    parameters_template: ScorePlace, tmp_path: Path, no_flush: None
) -> None:
    publisher = few_matches.Publisher(copy_scoring(parameters_template, tmp_path))
    for dates, hidden in ((11, True), (30, False)):
        text = publisher(candidate_cycle(dates, better=True), deviation=True).text
        criteria = few_matches.part(text, "Criteria")
        assert ("the ends of the two-way interval are withheld" in criteria) is hidden
        assert ("It gives the numbers that the criteria use" in criteria) is not hidden
        assert ("| no interval | 0 |" in criteria) is hidden
        assert "judged" not in criteria
        assert "Result of the change-cap check: within." in criteria
