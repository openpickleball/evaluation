# SPDX-License-Identifier: AGPL-3.0-or-later
"""No number of a monitoring record leaves the private folder in a whole run.

METHOD.md, section 12, keeps monitoring private. The checkpoints, the dates of the counts
and whether an alarm went off are public with the report.
"""

import re
import subprocess
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from notes_repo import (
    EARLY,
    LAST,
    OFF,
    QUIET,
    QUIET_TOO,
    add_early_count,
    deviations_part,
    monitor,
    monitor_gone,
    note,
)
from open_evaluation import score
from open_evaluation.cli import main
from open_evaluation.monitor_record import MonitoredBin, MonitorRun, read_monitoring
from open_evaluation.score import SubmittersListed, run_score
from open_evaluation.score_sources import ScoreError
from open_evaluation.typed_json import encode
from score_repo import FEW, NOW, SCORE_TAG, ScorePlace, copy_scoring, in_time, no_index
from test_run_log_race import once

# By its name in the record. Every field that is not here has to stay private.
PUBLIC = {"cycle", "count_date", "checkpoints.matches"}
# These give no figure to look for. Whether an alarm went off is public. The report uses
# export_kept, and a test below shows that it does not say why a count was not monitored.
NO_FIGURE = {"export_kept", "metrics.name", "checkpoints.alarm"}
# The edges of the bins are the same in every record.
EDGES = {"reliability.lower", "point_share.lower"}
TOO_SHORT = 19  # a count of a bin, which many other numbers hold
WHY = re.compile(r"export[ _]kept|\b(?:deleted|gone|not kept|no longer kept)\b", re.IGNORECASE)
GONE = date(2027, 3, 9)


def leaves(value: object, name: str = "") -> Iterator[tuple[str, object]]:
    """Every value in a record with the name of its field."""
    if is_dataclass(value):
        for field in fields(value):
            yield from leaves(getattr(value, field.name), f"{name}.{field.name}".strip("."))
    elif isinstance(value, tuple):
        for one in value:
            yield from leaves(one, name)
    else:
        yield name, value


def forms(value: object) -> set[str]:
    """How a text could show this value: in full, or rounded to three decimals or more."""
    if isinstance(value, float):
        size = abs(value)
        shares = {f"{100 * size:.{digits}f}%" for digits in (1, 2)}
        return {f"{size:.{digits}f}" for digits in (3, 4, 5, 6)} | shares
    if isinstance(value, datetime):
        return {f"{value:%H:%M:%S}", f"{value:%Y-%m-%d}", value.isoformat()}
    return {str(value), str(value)[:8], str(value)[:12]}


def private_figures(place: ScorePlace) -> set[str]:
    runs = read_monitoring(place.store, 1)
    first, last = runs[0], runs[-1]
    found = {
        form
        for run in runs
        for name, value in leaves(run)
        if name not in PUBLIC | NO_FIGURE | EDGES
        and value not in (None, TOO_SHORT)
        # The last count set the stop, so its data version is public in the next lock.
        and not (run is last and name in ("data_version", "matches_sha256"))
        for form in forms(value)
    }
    assert {"4177", "4158", "4211", "0.061973", "2027-04-02", first.data_version} <= found
    return found


def objects(folder: Path) -> str:
    """The content of every object of a repository, also of those that no ref reaches."""
    command = ["git", "-C", str(folder), "cat-file", "--batch-all-objects", "--batch"]
    data = subprocess.run(command, capture_output=True, check=True).stdout
    return data.decode(errors="replace")


def shown(text: str, figures: set[str]) -> set[str]:
    """The figures that are in the text, also at the end of a sentence."""
    ends = {one: r"(?!\d)" if one[:5] == "2027-" else r"(?!\w|\.\d)" for one in figures}
    return {
        one for one, end in ends.items() if re.search(rf"(?<![\w.]){re.escape(one)}{end}", text)
    }


@pytest.fixture
def monitored(scoring: ScorePlace) -> ScorePlace:
    """Three counts. The first has a look at every checkpoint, and the second had no export."""
    add_early_count(scoring)
    add_early_count(scoring, GONE, 5)
    monitor(scoring, OFF, QUIET, QUIET_TOO)
    monitor_gone(scoring)
    monitor(scoring, scored=4211)
    return scoring


def test_no_figure_of_monitoring_reaches_the_public_or_the_terminal(
    monitored: ScorePlace, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The report is on a local branch, and origin has the score record alone."""
    place, figures = monitored, private_figures(monitored)
    fixed = {"clock": lambda: NOW, "index": no_index, "resamples": FEW, "lock_times": in_time}
    monkeypatch.setattr(
        score, "run_score", lambda *args, **given: run_score(*args, **given, **fixed)
    )
    folders = ["--repo", place.repo, "--data", place.data, "--records", place.records]
    command = ["score", *map(str, folders), "--cycle", "1"]
    check = ["--submitter-check", "nothing-found"]
    place.assert_local()
    assert main(command) == 0
    assert main([*command, *check]) == 2  # the alarm has no finding
    note(place, "alarm", "It was chance.", checkpoint=100)
    # One run that is refused at the last moment, whose report stays in the private folder.
    with monkeypatch.context() as patch:
        other = once(lambda: note(place, "late-export", "Slow."), score.score_record_bytes)
        patch.setattr(score, "score_record_bytes", other)
        assert main([*command, *check]) == 2
    assert main([*command, *check]) == 0
    assert main([*command, "--deviation", "Again.", *check]) == 0
    assert SCORE_TAG in place.remote()
    out, error = capsys.readouterr()
    assert "alarm of checkpoint 100" in out + error
    assert "was monitored" not in error
    assert shown(out + error, figures) == set()
    assert WHY.search(out + error) is None

    text = deviations_part(place.report("score/cycle-01"))
    assert f"Counts that were monitored: {EARLY}, {LAST}." in text
    assert "What the investigation found: It was chance." in text
    assert f"- Counts that were not monitored: {GONE}\n" in text
    reports = [
        path for path in (place.records / "scores").glob("*/*/report/**/*") if path.is_file()
    ]
    assert len({path.parent for path in reports}) == 3
    for path in reports:
        assert shown(path.read_text(), figures) == set(), path.name
        assert WHY.search(path.read_text()) is None, path.name
    # Words that show that the search of each repository reads what the score made.
    made = {place.origin: '"outcome": "no_candidate"', place.repo: "It was chance."}
    for folder, words in made.items():
        assert words in objects(folder)
        assert shown(objects(folder), figures) == set()


def test_the_messages_of_a_late_record_hold_no_figure(
    scoring: ScorePlace, monkeypatch: pytest.MonkeyPatch
) -> None:
    scoring.look()
    late = once(lambda: monitor(scoring, OFF, QUIET, QUIET_TOO), score.score_record_bytes)
    monkeypatch.setattr(score, "score_record_bytes", late)
    with pytest.raises(ScoreError) as error:
        scoring.score()
    assert not re.search(r"\d\.\d|4177", str(error.value))


def test_the_look_holds_no_record_of_monitoring(monitored: ScorePlace) -> None:
    listed = monitored.score(submitter_check=None)
    assert isinstance(listed, SubmittersListed)
    assert shown(repr(listed), private_figures(monitored)) == set()


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Matches scored: 4177.", {"4177"}),
        ("Brier 0.218, and 21.8%.", {"0.218", "21.8%"}),
        ("At 2027-04-02T05:17:23.654321+00:00", {"2027-04-02"}),
        ("At 05:17:23.", {"05:17:23"}),
        ("14177, 4177.5 and 0.2181", set()),
    ],
)
def test_the_search_finds_a_figure_wherever_it_stands(text: str, found: set[str]) -> None:
    assert shown(text, {"4177", "0.218", "21.8%", "2027-04-02", "05:17:23"}) == found


# Copies that differ in their private records only.


def other_private_values(run: MonitorRun) -> MonitorRun:
    """The record with another value in every field that must stay private, but the hashes.

    Those have to be the ones of the count.
    """

    def scaled(one: object) -> object:
        changed = {
            field.name: 1.01 * value
            for field in fields(one)
            if field.name != "lower" and isinstance(value := getattr(one, field.name), float)
        }
        return replace(one, **changed)

    def table(bins: tuple[MonitoredBin, ...]) -> tuple[MonitoredBin, ...]:
        return tuple(replace(scaled(one), count=one.count + 60 // len(bins)) for one in bins)

    return replace(
        run,
        monitored_at=run.monitored_at + timedelta(days=3, minutes=7),
        scored_matches=run.scored_matches + 60,
        metrics=tuple(map(scaled, run.metrics)),
        reliability=table(run.reliability),
        point_share=table(run.point_share),
        checkpoints=tuple(map(scaled, run.checkpoints)),
    )


def monitoring_files(place: ScorePlace) -> list[Path]:
    return sorted((place.records / "monitoring/cycle-01").glob("*.json"))


def report_files(place: ScorePlace) -> dict[str, bytes]:
    """Every file of the report of a score, and the score record."""
    note(place, "alarm", "It was chance.", checkpoint=100)
    folder = place.score().folder / "report"
    found = {path.name: path.read_bytes() for path in folder.rglob("*") if path.is_file()}
    assert {"report.md", "score.json", "rows.csv"} <= found.keys()
    return found


@pytest.fixture
def pair(scoring_template: ScorePlace, tmp_path: Path, no_flush: None) -> list[ScorePlace]:
    """Two copies with the same two monitored counts."""
    places = [copy_scoring(scoring_template, tmp_path / name) for name in ("one", "other")]
    for place in places:
        add_early_count(place)
        monitor(place, OFF, QUIET, QUIET_TOO)
        monitor(place, scored=4211)
    return places


def test_other_private_values_give_the_same_report_byte_for_byte(pair: list[ScorePlace]) -> None:
    one, other = pair
    same = PUBLIC | NO_FIGURE | EDGES | {"data_version", "matches_sha256"}
    for path, run in zip(monitoring_files(other), read_monitoring(other.store, 1), strict=True):
        changed = other_private_values(run)
        for (name, before), (_, after) in zip(leaves(run), leaves(changed), strict=True):
            assert (before == after) == (name in same), name
        path.write_bytes(encode(changed))
    assert len(read_monitoring(other.store, 1)) == 2
    assert report_files(one) == report_files(other)


def test_a_count_without_its_export_is_told_as_one_that_was_never_monitored(
    pair: list[ScorePlace],
) -> None:
    for place in pair:
        monitoring_files(place)[-1].unlink()
    monitor_gone(pair[0])
    assert report_files(pair[0]) == report_files(pair[1])
