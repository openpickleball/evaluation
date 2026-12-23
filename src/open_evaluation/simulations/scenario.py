# SPDX-License-Identifier: AGPL-3.0-or-later
"""What every scenario has in common: replicates that stand alone, and their summary."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario[Sizes, Variants, Run, Result]:
    """Calling a scenario runs it in this process.

    The two steps are kept apart so that the replicates can also run in other
    processes. Their order is the order of the replicate numbers.
    """

    replicate: Callable[[int, int, Sizes, Variants], Run]  # from a seed and a replicate number
    summarize: Callable[[Sequence[Run], Sizes, Variants], Result]
    sizes: Sizes  # the published ones
    variants: Variants

    def __call__(
        self,
        seed: int,
        replicates: int,
        sizes: Sizes | None = None,
        variants: Variants | None = None,
    ) -> Result:
        sizes = self.sizes if sizes is None else sizes
        variants = self.variants if variants is None else variants
        runs = [self.replicate(seed, number, sizes, variants) for number in range(replicates)]
        return self.summarize(runs, sizes, variants)
