# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invented exports for the tests of a score."""

from collections.abc import Iterable

from open_engine import Match

from open_evaluation.dataset import MatchRecord, SubmittedVia


def records_of(matches: Iterable[Match]) -> list[MatchRecord]:
    """The matches as rows of matches.csv, each submitted by its first player."""
    return [
        MatchRecord(
            match=match,
            event=None,
            club=None,
            submitted_via=SubmittedVia.USER,
            submitter=match.team_a[0],
            submitter_team="A",
        )
        for match in matches
    ]
