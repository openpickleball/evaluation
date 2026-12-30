# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import random
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest
from open_engine import GameFormat, Match, MatchType, RatingFormat

from open_evaluation import OpenEvalError
from open_evaluation.cli import main
from open_evaluation.dataset import (
    MATCHES_FILE,
    MatchRecord,
    SubmittedVia,
    data_version,
    matches_csv,
)
from open_evaluation.paths import PrivatePathError
from open_evaluation.standin import (
    TOURNAMENT_DATES,
    _Season,
    generate,
    side_out_game,
    write_stand_in,
)
from open_evaluation.validate import validate


@pytest.fixture(scope="module")
def records() -> list[MatchRecord]:
    return generate(1)


def players_of(match: Match) -> tuple[str, ...]:
    return match.team_a + match.team_b


def of_type(records: list[MatchRecord], kind: MatchType) -> list[MatchRecord]:
    return [record for record in records if record.match.match_type is kind]


def medal_groups(matches: list[Match]) -> list[set[tuple[str, ...]]]:
    """The groups of teams linked by their matches, without the pools that won no semifinal place.

    There is one for each division, because the divisions never meet.
    """
    groups = [{team} for team in {team for m in matches for team in (m.team_a, m.team_b)}]
    for match in matches:
        met = [group for group in groups if group & {match.team_a, match.team_b}]
        groups = [group for group in groups if group not in met] + [set().union(*met)]
    finalists = {match.team_a for match in matches if match.best_of == 3}
    return [group for group in groups if group & finalists]


def test_the_size_follows_the_first_evaluation(records: list[MatchRecord]) -> None:
    days = {record.match.played_on for record in records}
    players = {player for record in records for player in players_of(record.match)}
    assert len(days) == 52
    assert sum(day <= date(2026, 8, 23) for day in days) == 41
    assert (min(days), max(days)) == (date(2025, 8, 3), date(2026, 11, 20))
    assert 1400 < len(records) < 1800
    assert 180 <= len(players) <= 189


def test_every_match_is_side_out_doubles_without_a_cap(records: list[MatchRecord]) -> None:
    assert {record.match.game_format for record in records} == {GameFormat()}
    assert {record.match.rating_format for record in records} == {RatingFormat.DOUBLES}


def test_codes_say_nothing_about_the_player(records: list[MatchRecord]) -> None:
    ids = [record.match.match_id for record in records]
    assert ids == [f"M-TEST-0000-{number:04d}" for number in range(1, len(records) + 1)]
    players = {player for record in records for player in players_of(record.match)}
    numbers = {int(player.removeprefix("P-TEST-")) for player in players}
    assert len(numbers) == len(players)
    assert max(numbers) > 9000
    for record in records:
        match = record.match
        assert min(players_of(match)) == match.team_a[0]
        assert match.team_b[0] < match.team_b[1]


def test_a_league_night_has_four_rounds_of_single_games(records: list[MatchRecord]) -> None:
    nights = defaultdict(list)
    for record in of_type(records, MatchType.LEAGUE):
        assert record.event is None
        assert record.submitted_via is SubmittedVia.APP
        assert record.match.best_of == 1
        nights[record.match.played_on].append(record.match)
    assert len(nights) == 46
    for matches in nights.values():
        courts, left = divmod(len(matches), 4)
        assert left == 0
        rounds = [matches[start : start + courts] for start in range(0, len(matches), courts)]
        playing = {player for match in matches for player in players_of(match)}
        for matches_of_round in rounds:
            on_court = [player for match in matches_of_round for player in players_of(match)]
            assert sorted(on_court) == sorted(playing)
        teams = {match.team_a for match in matches} | {match.team_b for match in matches}
        assert len(teams) > len(playing) // 2


def test_a_tournament_has_pools_and_medal_matches_in_two_divisions(
    records: list[MatchRecord],
) -> None:
    tournaments = defaultdict(list)
    for record in of_type(records, MatchType.TOURNAMENT):
        assert record.submitted_via is SubmittedVia.USER
        tournaments[record.event].append(record.match)
    assert len(tournaments) == 6
    for matches in tournaments.values():
        assert len({match.played_on for match in matches}) == 1
        assert sum(match.best_of == 3 for match in matches) == 4
        teams = {team for match in matches for team in (match.team_a, match.team_b)}
        # Each pool of four teams plays 6 matches, and each division 4 medal matches.
        assert len(matches) == len(teams) // 4 * 6 + 8
        assert len({player for team in teams for player in team}) == 2 * len(teams)
        assert len(medal_groups(matches)) == 2


def test_the_divisions_split_the_entrants_by_true_skill() -> None:
    season = _Season(1)
    # The last tournament is the last day, so the skills are still those of that day.
    last = [r.match for r in season.play_all() if r.match.played_on == TOURNAMENT_DATES[-1]]
    lower, upper = sorted(
        [season.skill[player] for team in group for player in team] for group in medal_groups(last)
    )
    assert max(lower) < min(upper)


def test_no_row_names_a_confirming_player_or_a_time(records: list[MatchRecord]) -> None:
    for record in records:
        assert record.match.confirmed_by == frozenset()
        assert record.match.played_at is None
        assert record.submitter_team is None
        assert record.club == "C-TEST-0001"


def test_true_skill_shows_in_the_results(records: list[MatchRecord]) -> None:
    wins: dict[str, list[bool]] = defaultdict(list)
    for record in of_type(records, MatchType.LEAGUE):
        [(points_a, points_b)] = record.match.games
        for team, won in (
            (record.match.team_a, points_a > points_b),
            (record.match.team_b, points_b > points_a),
        ):
            for player in team:
                wins[player].append(won)
    regulars = [won for won in wins.values() if len(won) >= 40]
    # Players who win their even matches more often also win their odd ones more often.
    regulars.sort(key=lambda won: sum(won[::2]) / len(won[::2]))
    half = len(regulars) // 2

    def odd_share(group: list[list[bool]]) -> float:
        return sum(sum(won[1::2]) / len(won[1::2]) for won in group) / len(group)

    assert odd_share(regulars[-half:]) > odd_share(regulars[:half]) + 0.05


def test_only_the_serving_team_scores() -> None:
    # A team that wins every rally loses at most its opponent's first service turn.
    rng = random.Random(1)
    assert {side_out_game(rng, 1.0) for _ in range(20)} == {(11, 0)}
    assert {side_out_game(rng, 0.0) for _ in range(20)} == {(0, 11)}
    for a, b in (side_out_game(rng, 0.5) for _ in range(200)):
        assert max(a, b) >= 11
        assert abs(a - b) == 2 if max(a, b) > 11 else abs(a - b) >= 2


@pytest.mark.parametrize(("seed", "version"), [(1, "5c9cc59ea2ae"), (7, "b8c50841b7e3")])
def test_a_seed_gives_the_same_bytes_as_ever(seed: int, version: str) -> None:
    assert data_version(matches_csv(generate(seed))) == version


def test_the_seed_decides_the_file(tmp_path: Path) -> None:
    versions = []
    for name, seed, hash_seed in (("a", "1", "0"), ("b", "1", "1"), ("c", "2", "0")):
        subprocess.run(
            ["open-eval", "stand-in", "--out", str(tmp_path / name), "--seed", seed],
            env=os.environ | {"PYTHONHASHSEED": hash_seed},
            capture_output=True,
            check=True,
        )
        versions.append(data_version((tmp_path / name / MATCHES_FILE).read_bytes()))
    assert versions[0] == versions[1] != versions[2]


def test_the_command_writes_a_folder_that_validate_accepts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "new" / "stand-in"
    assert main(["stand-in", "--out", str(out), "--seed", "1"]) == 0
    summary = validate(out)
    assert [path.name for path in out.iterdir()] == [MATCHES_FILE]
    assert capsys.readouterr().out == (
        f"matches: {summary.matches}\ndata_version: {summary.data_version}\n"
    )


@pytest.mark.parametrize("missing", ["--out", "--seed"])
def test_the_command_needs_both_options(missing: str, tmp_path: Path) -> None:
    options = {"--out": str(tmp_path / "out"), "--seed": "1"}
    del options[missing]
    with pytest.raises(SystemExit) as stop:
        main(["stand-in", *(part for option in options.items() for part in option)])
    assert stop.value.code == 2


def test_a_folder_that_is_not_empty_is_refused(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("keep")
    with pytest.raises(OpenEvalError, match="is not empty"):
        write_stand_in(tmp_path, 1)
    assert [path.name for path in tmp_path.iterdir()] == ["notes.txt"]


def test_a_folder_inside_a_checkout_is_refused(repo: Path) -> None:
    with pytest.raises(PrivatePathError):
        write_stand_in(repo / "stand-in", 1)
    assert not (repo / "stand-in").exists()
