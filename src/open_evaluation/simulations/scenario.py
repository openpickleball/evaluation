# SPDX-License-Identifier: AGPL-3.0-or-later
"""What every scenario has in common: sizes that are checked, replicates, and their summary."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields


def require(holds: bool, field: str, rule: str) -> None:
    if not holds:
        raise ValueError(f"{field} must {rule}")


def check_sizes(sizes: object, least: Mapping[str, int]) -> None:
    """Refuse a field below its least value, which is 1 unless given, and an empty tuple.

    A tuple cannot repeat a value either, because the results are kept by its values.
    """
    for field in fields(sizes):
        value = getattr(sizes, field.name)
        values = value if isinstance(value, tuple) else (value,)
        low = least.get(field.name, 1)
        require(len(values) > 0, field.name, "hold at least one value")
        require(len(set(values)) == len(values), field.name, "not repeat a value")
        require(min(values) >= low, field.name, f"be at least {low}")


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
