# SPDX-License-Identifier: AGPL-3.0-or-later
"""The scored matches by the longest break among their players (METHOD.md, section 11)."""

from bisect import bisect_left

_EDGES = (7, 14, 30, 60, 90, 180, 365)  # days, and each is inside the group that it ends
GROUPS = (
    *("0 to 7", "8 to 14", "15 to 30", "31 to 60", "61 to 90"),
    *("91 to 180", "181 to 365", "over 365"),
)


def group_of(days: int) -> str:
    """The group of a match by its longest break."""
    return GROUPS[bisect_left(_EDGES, days)]
