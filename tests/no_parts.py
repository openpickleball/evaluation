# SPDX-License-Identifier: AGPL-3.0-or-later
"""The code as it is when it can build no part of a candidate's report."""

from collections.abc import Callable
from functools import wraps

import pytest

from open_evaluation.candidate_sections import BUILDERS


def take_parts_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave no builder in place. A test can then put in those that it needs."""
    for part in [*BUILDERS]:
        monkeypatch.delitem(BUILDERS, part)


def without_parts[**P](test: Callable[P, None]) -> Callable[P, None]:
    """Run a test with no builder in place."""

    @wraps(test)
    def run(*args: P.args, **given: P.kwargs) -> None:
        with pytest.MonkeyPatch.context() as patch:
            take_parts_out(patch)
            test(*args, **given)

    return run
