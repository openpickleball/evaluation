# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two cycles on invented exports in the backend's exact form, with a deletion between them.

Lock, weekly counts, monitoring, the next lock, the score, the deletion of what is due, and
the score of the second cycle. The matches hold every kind of row that an export can have.
"""

import random
from datetime import date, timedelta

import pytest

from conftest import git, player
from export_rows import APP, USER, Row, counts_json, export_csv, export_row, in_day_order
from lock_repo import FakeClock, Place, at
from open_evaluation.count import run_count
from open_evaluation.export_day import export_time
from open_evaluation.monitor import Monitored, run_monitor
from open_evaluation.retention import read_retention
from open_evaluation.validate import validate
from open_evaluation.window import Stop
from score_repo import FEW, ScorePlace

LOCKS = (date(2027, 3, 1), date(2027, 3, 15), date(2027, 3, 29))
GROUPS = 25
PER_DAY = 34
TEAMS = (((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3)))
SCORES = ("11-8", "8-11", "11-9", "9-11", "11-6", "6-11")
KINDS = ("league", "rec_verified", "tournament", "self_reported")
TEAMS_CONFIRMED = ("A;B", "A", "B", "")


def match(number: int, day: date, draw: random.Random) -> Row:
    """One match. Its place in the list decides what kind of row it is."""
    group = 4 * (number % GROUPS)
    a, b = TEAMS[number // GROUPS % 3]
    kind = KINDS[number // GROUPS % 4]
    row = export_row(
        number,
        played_on=str(day),
        match_type=kind,
        event="E-TEST-0001" if kind == "tournament" else "",
        club=f"C-TEST-000{1 + number % 2}",
        team_a=";".join(player(group + one) for one in a),
        team_b=";".join(player(group + one) for one in b),
        games=draw.choice(SCORES),
        submitter=player(group + a[0]),
    )
    if kind == "self_reported":
        row["confirmed_teams"] = TEAMS_CONFIRMED[number % 4] if number % 5 == 0 else "A;B"
    match number % 17:
        case 1:
            row |= {"rating_format": "singles"}
            row |= {side: player(group + place) for side, place in (("team_a", 1), ("team_b", 2))}
            row["submitter"] = player(group + 1)
        case 2:
            row |= {"scoring": "rally", "points_to": "21", "games": "21-17"}
        case 3:
            row |= {"win_by": "1", "games": "11-10"}
        case 4:
            row |= {"cap": "15", "games": "14-15"}
        case 5:
            row |= {"win_by": "1", "cap": "13", "games": "10-11"}
        case 6:
            row |= {"submitted_via": "app", "submitter": APP, "submitter_team": ""}
        case 7:
            row |= {"submitter": USER, "submitter_team": ""}
        case 8:
            row |= {"best_of": "3", "games": "11-5;9-11;12-10"}
    return row


def season() -> list[Row]:
    """Nine history matches for each group, then the days of the two windows and one more."""
    # With this seed no alarm goes off, which would need a note before the score.
    draw = random.Random(4)
    first, last = LOCKS[0] + timedelta(days=1), LOCKS[2]
    history = [LOCKS[0] - timedelta(days=9 - number // GROUPS) for number in range(9 * GROUPS)]
    days = [first + timedelta(days=one) for one in range((last - first).days + 1)]
    played = [*history, *(day for day in days for _ in range(PER_DAY))]
    return in_day_order(match(number, day, draw) for number, day in enumerate(played, start=1))


SEASON = season()


def export(place: Place, day: date) -> bytes:
    """Write what the backend gives on a day."""
    data = export_csv(*(row for row in SEASON if row["played_on"] <= str(day)))
    place.data.mkdir(exist_ok=True)
    for path in place.data.iterdir():
        path.unlink()
    (place.data / "matches.csv").write_bytes(data)
    return data


def scoring_export(place: Place, cycle: int, stop: Stop) -> FakeClock:
    """Write the export that a cycle is scored on, and give a clock of an hour after it."""
    due = export_time(stop.played_on, LOCKS[cycle])
    data = export(place, LOCKS[2])
    counts = counts_json(
        data,
        (LOCKS[cycle - 1] + timedelta(days=1), stop.played_on),
        due,
        unconfirmed=[("pending", "user", False, 3), ("held_duplicate", "app", True, 1)],
        corrected=2,
        disputed={"dispute_expired": 1},
        withheld={"dispute_expired": 1, "pending": 1},
    )
    (place.data / "window_counts.json").write_bytes(counts)
    assert validate(place.data).matches == len(SEASON)
    return FakeClock(due + timedelta(hours=1))


def merge_report(place: ScorePlace, cycle: int, day: date) -> None:
    place.to_main()
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("GIT_COMMITTER_DATE", f"{day}T18:00:00+00:00")
        git(place.repo, "merge", "-q", "--no-ff", "-m", "Merge", f"score/cycle-{cycle:02d}")
    git(place.repo, "push", "-q", "origin", "main")


def test_the_season_holds_every_kind_of_row() -> None:
    window = [row for row in SEASON if row["played_on"] > str(LOCKS[0])]
    for column, values in {
        "rating_format": {"singles", "doubles"},
        "scoring": {"side_out", "rally"},
        "win_by": {"1", "2"},
        "cap": {"", "13", "15"},
        "submitter": {USER, APP},
    }.items():
        assert values <= {row[column] for row in window}
    reported = {row["confirmed_teams"] for row in window if row["match_type"] == "self_reported"}
    assert reported == set(TEAMS_CONFIRMED)
    assert {row["sequence"] for row in SEASON} >= {"0", "1"}


def test_two_cycles_with_a_deletion_between_their_scores(place: Place, no_flush: None) -> None:
    place = ScorePlace(place.folder)
    export(place, LOCKS[0])
    place.lock(1, FakeClock(at(LOCKS[0])))
    place.merge_lock(1)
    stops = []
    for cycle in (1, 2):
        for week in (1, 2):
            monday = LOCKS[cycle - 1] + timedelta(weeks=week)
            export(place, monday)
            run = run_count(place.data, place.records, FakeClock(at(monday)))
            assert (run.stop is not None) == (week == 2)
        stops.append(run.stop)
        place.lock(cycle + 1, FakeClock(at(LOCKS[cycle], minute=30)))
        place.merge_lock(cycle + 1)
        steps = list(run_monitor(place.records, clock=FakeClock(at(monday, 12)), resamples=FEW))
        assert [type(step) for step in steps] == [Monitored, Monitored]
        assert not any(one.alarm for step in steps for one in step.run.checkpoints)

    clock = scoring_export(place, 1, stops[0])
    place.to_tag(1)
    first = place.score(1, clock=clock)
    text = place.report(first.commit)
    assert "Flag: eligible matches of the window that the locked release declined: " in text
    assert "locked release declined: 0" not in text
    reported = clock.now.date()
    merge_report(place, 1, reported)

    # The 91st day after the report. The second cycle has no report yet.
    today = reported + timedelta(days=91)
    store = place.store
    before = store.exports().keys()
    store, found = read_retention(place.records, place.repo, clock=FakeClock(at(today)))
    # Of cycle 1, the exports of its lock and of the first count, which reached a checkpoint.
    assert [one.rule for one in found.due] == ["after-report", "after-report"]
    # The first count of cycle 2 reached one too.
    assert [one.reason for one in found.kept if "checkpoint" in one.reason] != []
    for deletion in found.due:
        store.delete_export(deletion)
    gone = {one.data_version for one in found.due}
    assert store.exports().keys() == before - gone
    assert read_retention(place.records, place.repo, clock=FakeClock(at(today)))[1].due == ()

    scoring_export(place, 2, stops[1])
    place.to_tag(2)
    second = place.score(2, clock=FakeClock(at(today, 12)))
    text = place.report(second.commit, folder="cycles/02")
    assert "Status: locked result." in text
    assert "was not compared" not in text
