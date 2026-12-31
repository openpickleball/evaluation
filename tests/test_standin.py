# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import random
import statistics
import subprocess
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pytest
from open_engine import GameFormat, Match, MatchType, RatingFormat, ScoringType, ledger_order

from open_evaluation import OpenEvalError
from open_evaluation.cli import main
from open_evaluation.dataset import (
    MATCHES_FILE,
    MatchRecord,
    SubmittedVia,
    data_version,
    matches_csv,
)
from open_evaluation.eligibility import (
    GROUPS,
    RALLY_DOUBLES,
    RALLY_SINGLES,
    SIDE_OUT_DOUBLES,
    SIDE_OUT_SINGLES,
    group_of,
)
from open_evaluation.estimates import ESTIMATES_FILE, parse_estimates
from open_evaluation.paths import PrivatePathError
from open_evaluation.standin import (
    TOURNAMENT_DATES,
    _Season,
    generate,
    generate_estimates,
    rally_game,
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


@pytest.fixture(scope="module")
def every_group() -> list[MatchRecord]:
    return generate(1, every_group=True)


def test_every_group_leaves_the_other_matches_as_they_were(
    records: list[MatchRecord], every_group: list[MatchRecord]
) -> None:
    doubles = [one for one in every_group if group_of(one.match) is SIDE_OUT_DOUBLES]
    assert doubles == records
    assert generate(1, every_group=True) == every_group
    assert generate(2, every_group=True) != every_group


def test_every_group_is_there_and_in_the_order_of_play(every_group: list[MatchRecord]) -> None:
    matches = [one.match for one in every_group]
    assert matches == sorted(matches, key=ledger_order)
    counts = Counter(group_of(match) for match in matches)
    assert counts.keys() == set(GROUPS)
    assert counts[RALLY_SINGLES] < 100 < min(counts[SIDE_OUT_SINGLES], counts[RALLY_DOUBLES])


def test_the_scores_of_every_group_keep_the_rules_of_its_game(
    every_group: list[MatchRecord],
) -> None:
    lengths = set()
    for match in (one.match for one in every_group):
        rules = match.game_format
        lengths.add((rules.scoring, rules.points_to))
        for points in match.games:
            assert max(points) >= rules.points_to and abs(points[0] - points[1]) >= 2
            # A game ends as soon as it is won.
            assert max(points) == rules.points_to or abs(points[0] - points[1]) == 2
    rally = {points for scoring, points in lengths if scoring is ScoringType.RALLY}
    assert (rally, len(lengths)) == ({11, 15, 21}, 4)


def test_every_rally_scores_a_point_in_a_rally_game() -> None:
    assert rally_game(random.Random(1), 1.0, 15) == (15, 0)
    assert rally_game(random.Random(1), 0.0, 11) == (0, 11)


def test_side_out_singles_have_one_server_a_turn() -> None:
    assert {side_out_game(random.Random(n), 1.0, servers=1) for n in range(9)} == {(11, 0)}
    games = [side_out_game(random.Random(n), 0.5, servers=1) for n in range(50)]
    assert games != [side_out_game(random.Random(n), 0.5) for n in range(50)]


def test_the_command_writes_every_group(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert main(["stand-in", "--out", str(out), "--seed", "1", "--every-group"]) == 0
    assert (out / MATCHES_FILE).read_bytes() == matches_csv(generate(1, every_group=True))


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


# The players' own estimates


def test_a_share_of_the_players_gives_an_estimate(records: list[MatchRecord]) -> None:
    estimates = generate_estimates(1)
    players = {player for record in records for player in players_of(record.match)}
    assert estimates.keys() < players
    assert 0.5 < len(estimates) / len(players) < 0.7
    assert all(2 <= one <= 8 for one in estimates.values())
    assert estimates == generate_estimates(1) != generate_estimates(2)


def test_the_estimates_follow_the_skill_at_the_start() -> None:
    season = _Season(1)
    season.play_all()
    estimates = generate_estimates(1)
    first = [season.first_skill[code] for code in estimates]
    assert first != [season.skill[code] for code in estimates]
    assert 0.5 < statistics.correlation(first, list(estimates.values())) < 0.9


def test_the_estimates_change_no_match(tmp_path: Path) -> None:
    write_stand_in(tmp_path / "plain", 1, every_group=True)
    write_stand_in(tmp_path / "more", 1, every_group=True, estimates=True)
    plain, more = (tmp_path / name / MATCHES_FILE for name in ("plain", "more"))
    assert plain.read_bytes() == more.read_bytes()
    assert not plain.with_name(ESTIMATES_FILE).exists()
    data = more.with_name(ESTIMATES_FILE).read_bytes()
    assert parse_estimates(data, generate_estimates(1)) == generate_estimates(1)
    assert validate(tmp_path / "more").estimates == len(generate_estimates(1))


def test_the_command_writes_estimates_when_it_is_asked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["stand-in", "--seed", "1", "--out"]
    assert main([*args, str(tmp_path / "plain")]) == 0
    assert "estimates" not in capsys.readouterr().out
    assert main([*args, str(tmp_path / "more"), "--estimates"]) == 0
    assert f"estimates: {len(generate_estimates(1))}" in capsys.readouterr().out.splitlines()
