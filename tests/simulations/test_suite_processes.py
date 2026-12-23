# SPDX-License-Identifier: AGPL-3.0-or-later
import warnings
from collections.abc import Iterator
from threading import Event, Thread

import pytest
from small import SMALL_SIZES

from open_evaluation.simulations.suite import run


@pytest.fixture
def second_thread() -> Iterator[None]:
    """Another thread that lives as long as the test."""
    done = Event()
    thread = Thread(target=done.wait)
    thread.start()
    yield
    done.set()
    thread.join()


@pytest.mark.usefixtures("second_thread")
def test_the_processes_are_not_forked_from_a_process_with_threads() -> None:
    # A fork copies the locks that other threads hold, so the child can hang. Python warns.
    # The warning does not become an error, because the child is already there by then.
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert run(0, 1, 2, SMALL_SIZES) == run(0, 1, 1, SMALL_SIZES)
    assert [str(warning.message) for warning in caught] == []
