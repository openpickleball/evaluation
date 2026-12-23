# Plan: Port the simulation code (issue #8, second pull request)

Risk tier: High. The code decides nothing on its own, reads no private data and changes no existing behavior. The tier rules still add up to High: it spans many files, it runs work in parallel processes, and #16, #18 and #19 will rest on its numbers.

Approval: this run is autonomous. The maintainer has not separately approved this plan. Review stopped after two delta rounds in a row led to fixes. The orchestrating session then decided to fix the case of equal ratings and to put the wording check in the command. The maintainer has not reviewed those decisions.

Domain skills: `superpowers:test-driven-development`: invoke. `dataviz`: not applicable, because the figures reproduce published ones and nothing is redesigned. Django, Celery, allauth, API, React, Expo, email, design: not applicable, because this is a command-line Python package.

Issue #8 is closed by the first pull request (#25). Its scope comment covers this work, so commits and the pull request say "Refs #8".

## Acceptance criteria

1. The package simulates leagues with known skill for ranking recovery, convergence, drift, separate pools (isolation), carrying, lopsided teams, sandbagging, farming, padding and closed groups. The scenario sizes are parameters, and their defaults are the published ones.
2. `open-eval simulate --out DIR` runs every scenario at the published seed (0) and replicates (20) and writes `behavior.md`, the nine simulated CSV files and the seven simulated figures. `--seed`, `--replicates` and `--jobs` change the run. It checks the wording of the report and the CSV files before it writes any of them. The number of jobs never changes a result.
3. `--compare reports/behavior-2026-11` checks the new CSV files and every simulated section of `behavior.md` against the published ones. It prints how many numbers it compared and what differs, and exits 1 on a difference.
4. At the published settings that comparison passes. On small sizes the package matches the original code within 1e-12, and counts and text exactly. That test runs in CI and is skipped, with its reason, when the installed engine is not 1.0.0.
5. A later issue can run any scenario under other engine settings (`win_weight`, `match_weights`, the self-reported repeat limit), or under a changed engine class (such as bridge weighting), without editing a scenario.
6. A later issue can read, after any night of any scenario, each active player's rating, true skill, reliability and matches played.
7. The two parts that need real league data (`real-drift`, `real-lopsided`) are left out, and the generated report says so. Nothing in `reports/`, `preregistration/` or `writeup.md` changes, and the command refuses a folder that is not empty.
8. The gate passes locally and in CI.

## Files that change

New, in the subpackage `src/open_evaluation/simulations/`:

- `__init__.py`: a docstring only.
- `league.py`: true skill, truth models, schedules, playing a match, `League`.
- `rating.py`: `Variant`, `LiveEngine`, `Reading`, unit conversion, relative errors.
- `summary.py`: `Band`, `band`, the "stays within" rule.
- `scenario.py`: `Scenario`, the replicate and the summary of one scenario with its published sizes and variants.
- `behavior.py`: ranking recovery, convergence, drift, isolation.
- `gaming.py`: carrying, lopsided, sandbagging, farming, padding and closed groups.
- `suite.py`: runs the scenarios over processes and collects `Results`.
- `report.py`: the Markdown and the CSV files. `figures.py`: the seven plots.
- `compare.py`: the comparison with published files. `command.py`: `open-eval simulate`.

New tests: one file per module under `tests/simulations/`, plus the parity test there, `test_simulation_parity.py` (pytest cannot hold two files called `test_parity.py`), `small.py` with the small sizes, and `tests/parity/simulations-seed0.csv`.

Edited: `cli.py` (registers `simulate`), `metrics.py` (`spearman`, `kendall_tau`), `baselines.py`, `glicko2.py`, `trueskill.py` (each pool gets `ratings()`), `publish.py` (never replaces a file), `intervals.py` (its percentile becomes public, so that `summary.py` can use it), their tests, and `README.md` (the "Layout" rows, one line with the command, and a sentence under "What is not here", which said that no report can be rerun). The README rewrite belongs to #11.

Not touched: `reports/`, `preregistration/`, `writeup.md`, `METHOD.md`, `checks/`, the workflows, `pyproject.toml`, `uv.lock`.

## Design

### Sizes and equal ratings

`BehaviorSizes` and `GamingSizes` check themselves once, when they are made, and a `ValueError` names the field: every count has a least value (8 for a pool in ranking recovery, because on one court the same four players meet in every round, so the ranking says little), no tuple is empty or repeats a value, and the players fill the courts wherever the report says so. The report's text is written for the published kinds of sizes and variants.

In a pool of any size, all ratings of a system can still be equal after a night, though that is rare. Such ratings say nothing about the order, so their Spearman and Kendall count as 0, in ranking recovery and in isolation, and the report's header says so. `metrics.py` still refuses constant input, and an equal true skill is still an error. No published number has such a tie.

### Leagues, apart from ratings

In every scenario the matches never depend on the ratings. So each scenario has a function that makes its league or leagues from `(seed, replicate, sizes)`, and rating them is a separate step.

`League(nights, skill, active)`: `nights` is a tuple of nights, each a tuple of engine `Match`es; `skill` is every player's true skill; `active` is the players in the pool on each night (it changes in drift, and when the newcomers of convergence and the closed group join). Scenarios with arms return a dict of leagues keyed by the arm: the cross rate for isolation; fraction or fixed pair and truth model for carrying; the mode for sandbagging; and so on. Extra facts that a scenario needs (the newcomers, the colluding group) go in a small dataclass beside it.

All randomness comes from `random.Random(f"{seed}-{scenario}-{replicate}")`, and the order of draws is the original's, call for call. That is what makes the numbers reproducible:

- Behavior scenarios draw skills, then pairings and rallies in turn, from one generator. Isolation replays phase 2 for every cross rate from the same saved generator state.
- Gaming scenarios draw skills, then a schedule seed and a game seed of 64 bits each. Every arm restarts from those two seeds.
- A rally is won by team A with the engine's `expected_point_share(skill_a, skill_b, 2.9)`. Games go to 11, win by 2.

### Variants: the hook for engine settings

`Variant(name: str, cfg: Config, engine: type[LiveEngine] = LiveEngine)`. Every scenario takes variants and never builds a `Config` itself:

- The behavior scenarios take one variant and default to `Config()`, as published. The gaming scenarios take a sequence and default to `v1` and `Config()`, in that order.
- `LiveEngine(cfg)` wraps `RatingEngine` in live mode: `record(match) -> MatchResult`, `rating`, `played`, `state`, `reliability(player, as_of)`, `variety_count`. Reliability comes from the engine's `player_summary`, because only that applies `connectivity_reliability_cap`. A subclass that overrides `record` is how #16 can weight bridge matches. The partner-gap filter arms are the same variant with a changed config, so they keep the subclass.
- Differences are reported in truth units: `difference * (2.9 / side-out scale)`. The factor is exactly 1 for `Config()`. The original's behavior scenarios assumed `Config()` and did not convert. Here they do, so that `v1` can run there too: an absolute rating is converted as its distance from the default rating. With `Config()` nothing changes, which parity shows.

### Reading reliability next to true skill

`Reading(player, rating, true_skill, error, reliability, matches)`, where `error` is relative to the active pool, in truth units. `readings_by_night(league, variant)` yields the readings of the active players after each night, with reliability read on that night's date. It works on any `League`, so #18 needs no change to a scenario. No experiment is built on it here.

### Results, suite and command

- Each scenario is split into `replicate(...)`, which returns plain picklable values, and `summarize(...)`. `run_<scenario>(seed, replicates, ...)` joins them: it is a `Scenario`, which can be called, and whose two steps the suite uses. A gaming replicate holds one entry for each variant, in their order, so two variants with one name stay apart. The result dataclasses keep the original's names and field names, because the goldens are keyed by them. One field is new, `Padding.lowest_variety`: the report says that T's variety factor is 1 throughout only when that holds in every replicate, which a 10th percentile cannot show. The parity test leaves that field out by name.
- `suite.run(seed, replicates, jobs, sizes)` sends one task per scenario and replicate to a `ProcessPoolExecutor` and puts the results back in replicate order. The processes are spawned on every Python version, because a fork beside other threads can hang, so tasks are module-level functions. With one job there is no pool. A process that is killed is an error with exit code 2, since 1 means that a check found a problem.
- `simulate` options: `--out` (required), `--seed` 0, `--replicates` 20 (at least 1), `--jobs` (at least 1, default the CPU count), `--compare DIR`. `--hashes FILE` names another hash list. Check the options, the hash list and both folders before simulating: read the hash list and the `--compare` folder, then create the output folder, refuse it if it is not empty, and write a temporary file in it. An empty folder can stay behind after a failed run. Write only after every scenario has finished, and never replace a file that has appeared meanwhile. Print through `output.py`.
- A figure that has fewer colours than series is refused with an error, so no series is silently left out.
- `behavior.md` keeps the published section headings, tables and text for the simulated sections, taken from the published file rather than the original code where the two differ. The header is new: how to reproduce, the engine version and parameter fingerprints, and that the real-data parts are left out. No private issue number and no private path appears.
- The published introduction of "Doubles and gaming" names config fingerprints of a build from before 1.0.0 and a check on real data, so the report has its own introduction there, and `compare` leaves it out like the header. The paragraphs on units and truth models keep the published text.
- `compare` works line by line. Every line must be equal, and every difference is reported. An earlier version accepted one unit in the last printed place, because rounding can fall either way on another machine. That also accepted a changed label, key column or setting (a carry fraction of 0.6 for 0.5) and a lost sign, and no machine has needed it: the published numbers come out equal on Python 3.12 and 3.14. The header, that introduction, the two real-data sections and the figures are not compared, and the command says so. When a file or section has another number of lines, that is one difference and its lines are not listed.

- The command runs the wording check of `METHOD.md` section 15 itself, because later issues will build new reports on this code. It reads the hash list before simulating, from the checkout of the current folder or from `--hashes`, and a missing or empty list stops it with exit code 2. `publish.write_public_texts` then checks and writes the report and the CSV files, with no input codes, since simulated data has none. A forbidden term gives exit code 1 and no file. The figures are drawn after that. `write_public_texts` used to replace an existing file and had no caller; it now never does. `test_report_wording.py` also checks every sentence that depends on the results, so that a term in one of them is found in CI and not in a later run.

Left out because nothing uses it: the original's general league generator (the stand-in replaced it), `pearson`, the JSON record, the name check (the names are invented) and the "matplotlib is missing" path (it is a dependency).

## Order of work

1. **Goldens, then the parity test, red.** Run the script under "Proof" on the original code and commit its output with `test_simulation_parity.py`, which flattens the port's results the same way. See it fail because the package does not exist. Never edit the goldens.
2. **Shared pieces**: `ratings()`, the correlations, `league.py`, `rating.py`, `summary.py`. Hand-computed tests.
3. **Scenarios**: `behavior.py`, then `gaming.py`. The parity test turns green here.
4. **Suite, report, figures, compare, command.**
5. **Full reproduction** at the published settings with `--compare`, and the README rows.

## Risks

- **A changed order of random draws.** Riskiest part: one extra or missing draw changes everything after it. The parity test shows it at once, on every scenario and arm.
- **A test on a threshold.** "First reaches 0.8" and "stays within 0.1" can flip on a difference in the last bit. If the standard library's correlation does that, use the original's formula.
- **Wrong units under `v1` in the behavior scenarios.** The original never ran them that way, so there is no golden. A hand-computed test covers the conversion.
- **Slow CI.** The parity test uses small sizes (the original takes under a second on them). The full run is by hand.
- **Published figures depend on the matplotlib version**, so the command does not compare them. They are compared by hand once.
- **Wording.** The wording check now has its list, but a list cannot catch a paraphrase. The diff is also read by hand against `METHOD.md` section 15.

Not done here: any grid over engine settings, bridge weighting, connectivity, reliability calibration (#16, #18, #19), a "shock" scenario (#18 names one, and the original has none), and the real-data parts.

## Proof

| Criterion | Test |
| --- | --- |
| 1 | `test_equal_ratings.py`, `test_equal_skill.py`, `test_league.py`, `test_behavior.py`, `test_gaming.py`: schedules (who plays, cross-pool counts, tank window, farming trio, fabricated matches), truth models by hand; parity |
| 2 | `test_command_wording.py`, `test_publish.py`, `test_suite.py` (1 job and 2 jobs give the same results), `test_report.py`, `test_command.py` |
| 3 | `test_compare.py`: a changed number, a changed word, a missing row; `test_compare_exact.py`: one unit in the last place, a changed label, a lost sign |
| 4 | parity; the full run below |
| 5 | `test_gaming.py`: another `win_weight` changes the sandbagging drop, no repeat limit raises the counted share of self-reported fabricated matches, another self-reported weight changes the target's gain. `test_behavior.py`: an engine subclass that ignores cross-pool matches changes the isolation offset |
| 6 | `test_rating.py`, and readings from the drift, closed-group and sandbagging leagues |
| 7 | `test_command.py`, `test_output_folder.py`; `git diff --stat origin/main` over the published folders is empty |
| 8 | the gate and the pull request's CI run |

The live drive runs the command in full with `--compare`, then the failures: a folder that is not empty, zero replicates or jobs, a compare folder that is missing or lacks a file, a compare folder with one changed number or label, output folders that cannot be created or written to, a killed process, a report with a listed term, a missing hash list, and a run outside a checkout.

Measured before the port, with the original code at commit `0a319b3` of its repository, exported to a scratch folder, and engine 1.0.0:

- Its own command, without league data, at seed 0 with 20 replicates: all nine simulated CSV files and all seven simulated figures are byte-identical to the published ones. In `behavior.md` every simulated table is identical. The differences are the header, the real-data sections and small wording edits. The config fingerprints in the header differ because they include the engine's version; the published run used a build from before 1.0.0.
- So the published simulated numbers can be reproduced, and both references agree.

The goldens come from this script, run as `goldens.py ORIGINAL small 0 2 tests/parity/simulations-seed0.csv`. With `full` it writes every number at the published sizes, for the comparison by hand at seeds 0, 1 and 2.

```python
"""Write the simulation goldens from the original code.

Usage: goldens.py ORIGINAL small|full SEED REPLICATES OUT
"""

import csv
import sys
from collections.abc import Iterator
from dataclasses import fields, is_dataclass
from pathlib import Path

original, size, seed, replicates, out = sys.argv[1:]
sys.path.insert(0, original)

from evaluation import behavior, gaming  # noqa: E402

SMALL_BEHAVIOR = {
    "pool_sizes": (16, 32),
    "recovery_nights": 3,
    "established_nights": 3,
    "newcomer_nights": 6,
    "settle_window": 8,
    "drift_nights": 14,
    "isolation_nights": 4,
    "cross_rates": (0, 1, 4),
}
SMALL_GAMING = {
    "carry_nights": 4,
    "lopsided_nights": 5,
    "lopsided_burn_in": 2,
    "sandbag_established": 3,
    "sandbag_tank": 2,
    "sandbag_after": 4,
    "farm_established": 3,
    "farm_nights": 3,
    "collusion_established": 3,
    "collusion_sizes": (4, 8),
    "closed_established": 3,
    "closed_nights": 3,
}


def leaves(value: object, path: str) -> Iterator[tuple[str, object]]:
    if is_dataclass(value):
        for field in fields(value):
            yield from leaves(getattr(value, field.name), f"{path}.{field.name}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}[{index}]")
    else:
        yield path, value


small = size == "small"
grid = behavior.BehaviorGrid(**(SMALL_BEHAVIOR if small else {}))
gaming_grid = gaming.GamingGrid(**(SMALL_GAMING if small else {}))
results = behavior.run_behavior(
    int(seed), int(replicates), None, grid=grid, gaming_grid=gaming_grid
)
parts = {
    name: getattr(results, name) for name in ("recovery", "convergence", "drift", "isolation")
} | {
    name: getattr(results.gaming, name)
    for name in ("carrying", "lopsided", "sandbagging", "farming", "padding")
}
with Path(out).open("w", newline="") as file:
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow(["quantity", "value"])
    for name, part in parts.items():
        for path, value in leaves(part, name):
            writer.writerow([path, "" if value is None else value])
```
