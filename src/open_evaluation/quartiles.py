# SPDX-License-Identifier: AGPL-3.0-or-later
"""The only percentile summary a report may publish: METHOD.md section 13."""

from collections.abc import Iterable
from dataclasses import dataclass

from .intervals import percentile

MIN_MEMBERS = 20


@dataclass(frozen=True)
class Quartiles:
    """The median and the quartiles. Any other percentile can point to one person."""

    members: int
    q1: float
    median: float
    q3: float


def quartiles(values: Iterable[float], members: int | None = None) -> Quartiles | None:
    """The summary of a group, or None when it has fewer than 20 members.

    members is the number of distinct people, when one person can give several
    values. Without it every value is a member of its own.
    """
    ordered = sorted(values)
    count = len(ordered) if members is None else members
    if count > len(ordered):
        raise ValueError("there are more members than values")
    if count < MIN_MEMBERS:
        return None
    q1, median, q3 = (percentile(ordered, share) for share in (0.25, 0.5, 0.75))
    return Quartiles(count, q1, median, q3)
