# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run every scenario, over several processes if asked."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field
from itertools import batched
from multiprocessing import get_context

from .. import OpenEvalError
from .behavior import (
    BehaviorSizes,
    Convergence,
    Drift,
    Isolation,
    RankingRecovery,
    run_convergence,
    run_drift,
    run_isolation,
    run_recovery,
)
from .gaming import (
    Carrying,
    Farming,
    GamingSizes,
    Lopsided,
    Padding,
    Sandbagging,
    run_carrying,
    run_farming,
    run_lopsided,
    run_padding,
    run_sandbagging,
)

_BEHAVIOR = {
    "recovery": run_recovery,
    "convergence": run_convergence,
    "drift": run_drift,
    "isolation": run_isolation,
}
_GAMING = {
    "carrying": run_carrying,
    "lopsided": run_lopsided,
    "sandbagging": run_sandbagging,
    "farming": run_farming,
    "padding": run_padding,
}
_SCENARIOS = _BEHAVIOR | _GAMING


@dataclass(frozen=True)
class Sizes:
    """The sizes of every scenario. The defaults are the published ones."""

    behavior: BehaviorSizes = field(default_factory=BehaviorSizes)
    gaming: GamingSizes = field(default_factory=GamingSizes)

    def of(self, scenario: str) -> BehaviorSizes | GamingSizes:
        return self.behavior if scenario in _BEHAVIOR else self.gaming


@dataclass(frozen=True)
class Results:
    seed: int
    replicates: int
    sizes: Sizes
    recovery: RankingRecovery
    convergence: Convergence
    drift: Drift
    isolation: Isolation
    carrying: Carrying
    lopsided: Lopsided
    sandbagging: Sandbagging
    farming: Farming
    padding: Padding


type _Task = tuple[str, int, int, Sizes]


def _replicate(task: _Task) -> object:
    """One replicate of one scenario. A process gets the scenario by name."""
    name, seed, number, sizes = task
    scenario = _SCENARIOS[name]
    return scenario.replicate(seed, number, sizes.of(name), scenario.variants)


def _summarize(found: Iterable[object], replicates: int, sizes: Sizes) -> dict[str, object]:
    """The result of each scenario, from the replicates of all of them in order."""
    return {
        name: scenario.summarize(runs, sizes.of(name), scenario.variants)
        for (name, scenario), runs in zip(
            _SCENARIOS.items(), batched(found, replicates), strict=True
        )
    }


def in_processes[Task, Found](
    function: Callable[[Task], Found], tasks: Sequence[Task], jobs: int
) -> Iterator[Found]:
    """The result of each task, in the order of the tasks whatever the number of jobs."""
    if jobs == 1:
        yield from map(function, tasks)
        return
    # Python 3.12 and 3.13 fork by default, which can hang a child when there are threads.
    try:
        with ProcessPoolExecutor(min(jobs, len(tasks)), get_context("spawn")) as pool:
            yield from pool.map(function, tasks)
    except BrokenProcessPool as error:
        raise OpenEvalError(
            "a process of the simulation was stopped before it was done, perhaps for lack "
            "of memory. Try again, or use fewer jobs."
        ) from error


def run(seed: int, replicates: int, jobs: int, sizes: Sizes) -> Results:
    """Every scenario under its published variants. The number of jobs changes no result."""
    tasks = [(name, seed, number, sizes) for name in _SCENARIOS for number in range(replicates)]
    results = _summarize(in_processes(_replicate, tasks, jobs), replicates, sizes)
    return Results(seed, replicates, sizes, **results)
