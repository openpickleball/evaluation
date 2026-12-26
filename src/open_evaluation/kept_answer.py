# SPDX-License-Identifier: AGPL-3.0-or-later
"""An answer about a cycle that several parts of one report need."""

from collections.abc import Callable
from functools import wraps

from .cycle_data import CycleData


def kept[T](work: Callable[[CycleData], T]) -> Callable[[CycleData], T]:
    """Keep the last answer of a function of the cycle, for as long as it is asked of that one.

    The answer has to be one that nobody changes. It goes by the object, because the data of a
    cycle never change and comparing them would take long.
    """
    last: list[tuple[CycleData, T]] = []

    @wraps(work)
    def answer(data: CycleData) -> T:
        if not last or last[0][0] is not data:
            last[:] = [(data, work(data))]
        return last[0][1]

    return answer
