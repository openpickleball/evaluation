# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented cycles with the candidate team-weight and teams as lopsided as a test chooses."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date

import pytest
from open_engine import MatchType, ScoringType

from open_evaluation import lopsided_teams, segment_groups
from open_evaluation.candidate import without_labels
from open_evaluation.cycle_data import CycleData
from open_evaluation.cycle_plan import CyclePlan, FittedValue, InRepositoryCandidate
from open_evaluation.engine_run import Prediction
from score_data import CFG, RELEASE
from segment_data import Played, cycle

W = 0.6
CUTOFF = date(2027, 3, 5)  # the last day of the matches before the window
# Its side-out scale is that of the bins, so a gap in a test is one in the report.
SETTINGS = replace(
    CFG,
    params_version=None,
    scale_by_scoring={**CFG.scale_by_scoring, ScoringType.SIDE_OUT: 2.9},
)
CANDIDATE = InRepositoryCandidate(
    "in_repository", "team-weight", {"w": W}, "0.1", "5" * 64, RELEASE
)
PLANNED = FittedValue("w", W, "a" * 12, CUTOFF)
PLAN = CyclePlan(1, "parameter-set", CANDIDATE, PLANNED, False, None, None)


@dataclass(frozen=True)
class Teams:
    """A match of the window: the gap of each team, and the expected shares of team A.

    None means that this side declined it.
    """

    gap_a: float = 0.4
    gap_b: float = 0.0
    locked: float = 0.55
    candidate: float | None = 0.56
    default: float | None = 0.57
    points: tuple[int, int] = (11, 7)
    kind: MatchType = MatchType.LEAGUE
    club: str | None = None
    day: int | None = None

    @property
    def ratings(self) -> tuple[float, float, float, float]:
        # The means are on both sides of the edge of a rating band at 4.0.
        return 3.5 + self.gap_a, 3.5, 3.5, 3.5 + self.gap_b


def number_of(name: str) -> int:
    """The place of a match of the window among the chosen ones, from its code."""
    return int(name[-4:]) - 1000


def lopsided_cycle(teams: Sequence[Teams]) -> CycleData:
    """A cycle in which exactly these matches are scored, in this order."""
    data = cycle(
        [
            Played(
                one.kind,
                one.club,
                chance=0.7,
                candidate=None if one.candidate is None else 0.6,
                default=None if one.default is None else 0.55,
                submitter=None,
                day=one.day,
            )
            for one in teams
        ]
    )

    def played(match):
        number = number_of(match.match_id)
        return match if number < 0 else replace(match, games=(teams[number].points,))

    records = tuple(replace(one, match=played(one.match)) for one in data.records)
    window = tuple(map(played, data.scored))
    sides = {
        side: {
            name: one
            if number_of(name) < 0
            else Prediction(name, getattr(teams[number_of(name)], side), one.win_probability)
            for name, one in getattr(data, side).items()
        }
        for side in ("locked", "candidate", "default")
    }
    ratings = {form: {} for form in ("doubles", "singles")}
    return replace(
        data,
        cfg=SETTINGS,
        records=records,
        scored=window,
        eligible_window=window,
        plan=PLAN,
        locked_version="1.1.0",
        candidate_settings=without_labels(CFG.to_dict()) | {"w": W},
        locked_ratings=ratings,
        candidate_ratings=ratings,
        **sides,
    )


def rate_teams(
    monkeypatch: pytest.MonkeyPatch, cycles: Iterable[tuple[CycleData, Sequence[Teams]]]
) -> None:
    """Give the players of each match the ratings that the test chose, in place of a replay."""
    chosen = {
        id(data): {
            match.match_id: teams[number_of(match.match_id)].ratings for match in data.scored
        }
        for data, teams in cycles
    }
    for module in (lopsided_teams, segment_groups):
        monkeypatch.setattr(module, "player_ratings_before", lambda data: chosen[id(data)])
