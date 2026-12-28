# Plan: what evidence would change the meaning of a rating gap (issue #47)

Risk tier: High. The code reads no private data and changes no rating. But it holds a decision rule that can reopen openpickleball/engine#249, and a wrong number would be read as leave to trust the rule, or not to.

Domain skills: `superpowers:test-driven-development`: invoke. `dataviz`: invoke for the figure. Django, React, Expo, email, Sentry and the others: not applicable, because this is a command-line Python package.

Commits are signed off (`git commit -s`). Commits and pull requests say "Refs #47".

## Two pull requests

1. This one: the calculation, the rule, the study's code, its tests at tiny sizes, and this plan. The study is not run with its seed, not even in part.
2. The run: a new folder `reports/rating-gap-2026-12/`, the README rows and, if the condition below holds, the rule in `METHOD.md` section 11 and the estimate's file in section 2.

The seed, sizes, worlds, bars and reading rules are fixed when this pull request merges. If one has to change later, the work stops and the maintainer decides.

## Decisions of the maintainer

- 2026-12-26: the values of the rule in the issue.
- 2026-12-27: a cross-check is added. There is no verdict when a second calculation differs from the main one by more than a limit that this plan fixes. Every other value stays.
- 2026-12-27: this plan is approved.
- 2026-12-27: 800 players in place of 600, because 600 at 60% never reaches 400 estimates.
- 2026-12-27: the check works only if it was tried. At least half of the leagues of cell 13 (courts by own estimates in all rounds) have to be ready for a verdict without it at 7,500 matches.
- 2026-12-27: at 2,500 matches only the reading "does not recover" blocks the condition of the issue. "Not settled" does not.

The issue says that a miss stays unseen up to a share of about 85% at the widest interval. That is corrected to about 86%: the interval is symmetric in log-odds and not in share, so the one from 0.79 to 0.91 belongs to 0.860. The 63% stays, because the one from 0.57 to 0.69 belongs to 0.632.

## What was known before the design

Throwaway pilots ran with their own seeds (leagues 1 to 40, and 5000 to 5035, under the text seed `pilot-...`). They had 600 players, 60% with an estimate, guesses off by an SD of 0.6 points and true levels with an SD of 0.6 points, where a point is the true one-point gap. 120 players came each night and played 3 rounds. About 360 of the 600 gave an estimate, so these pilots did not apply the line of 400 players.

Errors are medians in points of share, against true results of 11-3, 11-4 and 11-5. At about 2,250 usable matches, 40 leagues a cell:

| Courts | Main calculation | Median width of its interval | Check (mean error) |
| --- | --- | --- | --- |
| Mixed | -0.8 to -0.6 | 0.079 to 0.093 | +0.9 to +1.3 |
| Three groups by true level | -1.7 to +0.1 | 0.177 to 0.192 | +1.3 to +1.4 |
| Three groups by current rating | -1.5 to -0.1 | 0.148 to 0.164 | +4.3 to +6.7 |
| Strict: sorted by level, four by four | -1.4 to +1.0 | 0.349 to 0.495 | +1.3 to +1.8 |
| Three groups by players' own estimates (11-4 only) | +22.2 | 0.178, holds the truth in 3% | +1.3 |

- **Points and not matches have to count equally.** When each match counted the same, the main calculation read up to 4 points higher. A game ends when somebody has 11 points, so the share of a single game leans toward its winner. The sum over points does not.
- At about 6,700 usable matches the median width with three groups was 0.095 to 0.121, and the median error at most 0.3 points.
- **The limit of the check.** At that size the main calculation minus the check lay between -0.078 and +0.046 in all 180 leagues with three groups by level or rating. With courts by own estimates it was +0.184 to +0.243. With courts by own estimates in half of the rounds the main calculation read 8 points high, and the difference was +0.035 to +0.102.
- A limit of 0.08 blocked none of the 180 sound leagues and all of those with courts by own estimates. A limit of 0.06 blocked 11% of the sound leagues in one cell. **So the limit is 0.08.** It was chosen from these pilots, and the study tests it on other leagues.
- **At 800 players** (30 leagues a cell, own seeds 9000 to 9029, medians in share), at least 440 players in every league had an estimate and 10 matches:

  | Usable | True result | Courts | Error | Width | Leagues at 0.12 or narrower |
  | --- | --- | --- | --- | --- | --- |
  | about 7,800 | 11-3 | three groups by rating | +0.012 | 0.114 | 60% |
  | about 7,800 | 11-5 | three groups by level | -0.004 | 0.088 | 93% |
  | about 7,800 | 11-4 | three groups by own estimate | +0.227 | 0.094 | 97% |
  | about 2,450 | 11-4 | mixed | -0.006 | 0.081 | 100% |
  | about 2,450 | 11-4 | three groups by level | -0.021 | 0.154 | 0% |

  With courts by own estimates the main calculation minus the check was +0.188 to +0.242, and a limit of 0.08 blocked all of them. In the four sound cells it was -0.067 to +0.014, and none was blocked.
- A third calculation, one joint model of scores and estimates, was tried and dropped. It read 2 to 10 points low when courts followed the true level.

## The calculation: `src/open_evaluation/rating_gap.py`

Pure functions, with no reading of files. No real estimate is read in either pull request.

**Usable matches.** The burn-in-eligible matches (`eligibility.eligible`) with at least one estimate on each team. The estimate of a team is the mean of the estimates it has. The caller gives the estimates by player and each match's four ratings just before it. A match that the engine declined has no such ratings and is not usable.

**Main calculation.** For each usable match: `E`, the estimate gap; `g`, the gap of the mean pre-match ratings; `a` and `b`, the points of the two teams over all games of the match, with `N = a + b`.

1. `slope = sum(E * g) / sum(g * g)`.
2. `B` solves `sum(g * (a - N * s(B * g))) = 0`, where `s(x) = 1 / (1 + exp(-x))`. Newton's method from 0, until a step is below 1e-12.
3. `theta = B / slope`, and the share at a one-point gap is `s(theta)`.
4. The interval is `intervals.two_way_interval` of the values `theta + n * psi`, where `n` is the number of usable matches, `m = s(B * g)` and `psi = theta * (g * (a - N * m) / (H * B) - g * (E - slope * g) / (G * slope))`, with `H = sum(N * g * g * m * (1 - m))` and `G = sum(g * g)`. Both ends go through `s`.

There is no result when `slope` or `B` is not above 0, when Newton's method does not settle in 50 steps, or when the interval cannot be made. The rule then says "not enough data".

**Check.** It uses every eligible-format match (side-out doubles that count, burn-in included) and no rating.

1. The match dates in order are split into odd and even ones.
2. In each half, each player has a strength in log-odds. The strength of a team is the mean of its two, and the chance of a point is `s` of the difference. The strengths have the largest likelihood of the points, minus `0.0005 * strength^2` for each, which keeps a player who won every point finite.
3. Over the players with an estimate, at least 10 counted matches, and at least 4 matches in each half: center the estimates `e` and the strengths `t1` and `t2`. Then `L = sum(t1 * t2) / sum(e * (t1 + t2) / 2)`, and the share is `s(L)`.

The solver is Newton's method with conjugate gradients in plain Python, so there is no new dependency and no difference between linear algebra libraries. There is no result when either sum is not above 0. The rule then gives no verdict.

**The rule.** `read_rule` returns the first that applies:

| Outcome | When |
| --- | --- |
| not enough data | fewer than 400 players with an estimate and 10 counted matches, fewer than 2,500 usable matches, no main result, or an interval wider than 0.12 |
| the calculations disagree | no check result, or the two shares differ by more than 0.08 |
| above the range | the low end is above 0.79 |
| below the range | the high end is below 0.69 |
| no large miss found | otherwise |

`reopens(earlier, latest)` is true only when both are "above" or both are "below". Unrounded numbers decide. An end exactly on 0.69 or 0.79 is not outside, a width of exactly 0.12 is narrow enough, and a difference of exactly 0.08 agrees.

## The study: `open-eval study --name rating-gap`

- Seed **20261230**, a constant that no option changes. **200 leagues** in each of 20 cells. League `n` of a cell starts from `seeded(20261230, "rating gap, <cell>", n)`, with one generator for each kind of draw, as in `weight_leagues.py`.
- Engine 1.1.0 with `v1`. The ratio does not depend on the engine's scale, so `v2` would change little except where `v1` cuts ratings off at 2.0. The report says that this was not tested.
- 800 players. True level normal with mean 3.8 and SD 0.6 points. 60% give an estimate: the true level plus a normal error with SD 0.6, kept within 2.00 to 8.00 and rounded to two decimals. Each night 120 random players play 3 rounds on 30 courts, one game to 11, win by 2, one night a week.
- As in the pilots, the error with which a level is seen is drawn again in each round, and so is the guess that places a player without an estimate. Courts by rating follow the ratings at the start of the round. Partners are drawn at random inside a group, and inside each four in the strict cells.
- A league is read at two nested sizes: up to its 2,500th and its 7,500th usable match.

| Cells | Courts | True result |
| --- | --- | --- |
| 1 to 3 | mixed | 11-3, 11-4, 11-5 |
| 4 to 6 | three groups of 40 by level (true level plus a normal error with SD 0.3), random inside a group | the same |
| 7 to 9 | three groups of 40 by current rating | the same |
| 10 to 12 | strict: sorted by the same noisy level, four by four | the same |
| 13, 14 | three groups by own estimate, in all rounds, and in each round with a chance of one half (mixed otherwise). A player without an estimate is placed by a guess with the same error | 11-4 |
| 15, 16 | mixed, and three groups by level. Everybody understates the distance from the average by 20% | 11-4 |
| 17, 18 | the same two. A form term with SD 0.5 in log-odds in each match | 11-4 |
| 19, 20 | the same two. True level changes by a normal step with SD 0.02 a night after the estimate was given | 11-4 |

The true share is 11/14, 11/15 and 11/16. In cells 17 and 18 it is the mean chance of a point over the form term at a true gap of one point, by numerical integration.

### Reading rules

- **Precise:** a cell at a size is precise when at least half of its leagues have an interval no wider than 0.12.
- **Recovers:** in a precise cell, the median error of the main calculation over all its leagues has its 95% interval (by order statistics) wholly within -0.02 to 0.02. "Does not recover" when it lies wholly outside, "not settled" otherwise. A cell that is not precise gets no such word, because the rule would give no verdict there. Its median error is shown.
- **The condition of the issue holds** when all of cells 1 to 9 are precise and recover at 7,500 matches, and none of cells 1 to 12 that is precise at 2,500 fails to recover there. At 2,500 only "does not recover" counts against it, and "not settled" does not. At 7,500 "not settled" does, for cells 1 to 9.
- **The check works** when no cell of 13 and 14 has a rate of "above" or "below" whose 95% Wilson interval lies wholly above 5%, at either size, and when the check blocks no more than 5% (the same reading) of the leagues in cells 1 to 9 that are otherwise ready for a verdict. It also has to have been tried: at 7,500 matches at least half of the leagues of cell 13, and at least one league in cells 1 to 9, are otherwise ready. If not, the report says that the check was not shown to work, and why, and `METHOD.md` gets no rule.
- How these rules are read where they left room, settled while the code was written and before any result: "above" and "below" count together as one rate. The leagues in cells 1 to 9 are read together, at each size, and each cell is also shown alone. "Otherwise ready" means that nothing but the check stopped a verdict. A league without a main result counts as not narrow, is left out of the median error, and is counted in the report.
- Cells 10 to 12 and 15 to 20 set no bar at 7,500 matches. The report names each precise one that does not recover. Cells 15 and 16 are expected to fail: the issue says that a shared habit can't be corrected.
- For information, for each cell and size: every outcome of the rule as a rate, the coverage and median width of the interval, the direct comparison of estimates with scores, and the version in which each match counts equally.

### What follows

- **Both hold:** pull request 2 adds the rule, with the check, to `METHOD.md`.
- **Either fails:** the report says so at the top, `METHOD.md` gets no rule, and the maintainer revises it first.

The report opens with the outcome, then what the study can't say: made-up players, the engine's own model of points, one format, and courts that we chose. It says that only large misses are found, and that three groups needed about three times the least data in the pilots. Files: `rating-gap.md`, `cells.csv`, `leagues.csv` (8,000 rows) and one figure.

## For pull request 2: the estimate's file

A file of its own, `estimates.csv`, because an estimate belongs to a player and not to a match: `player` (the player's code, unique) and `estimated_rating` (2.00 to 8.00, two decimals). Only players who gave one have a row. It is private, has the retention of the export it came with, and only totals are published. The code that reads it is not part of this issue.

## Acceptance criteria

1. With the calculation in this repository, on synthetic data only, `open-eval study --name rating-gap` runs the design above and writes its files. `--jobs` and `PYTHONHASHSEED` change no byte of the text files, and `--compare` finds 0 differences in a rerun and finds a changed file.
2. The rule has the approved values (400, 10, 2,500, 0.12, 0.69 to 0.79, twice on the same side) and the limit of 0.08, and tests pin them and every edge.
3. "Not enough data" and "the calculations disagree" can never reopen the decision.
4. The report shows whether the method recovers 11-3, 11-4 and 11-5 within 2 points of share with mixed and with grouped courts, and says what follows.
5. The seed, sizes, cells and bars in the code are those above, tests pin them, and no test or trial uses the seed 20261230.
6. No merged module changes apart from `simulations/study_command.py`. `METHOD.md`, `README.md`, `RUNBOOK.md`, `reports/`, `release.json`, `pyproject.toml` and `uv.lock` do not change in this pull request.
7. No test on main changes. The new tests take at most about 60 seconds of processor time.
8. The run should take under an hour on 24 cores. If a timing with another seed says more than 2 hours, the maintainer hears of it before anything shrinks.

## Files that change

New: `src/open_evaluation/rating_gap.py`; in `src/open_evaluation/simulations/`: `gap_leagues.py`, `gap_study.py`, `gap_report.py`, `gap_figures.py`; in `tests/`: `test_rating_gap.py`; in `tests/simulations/`: `small_gap.py` and one test file for each module and for the command. Edited: `simulations/study_command.py`. If a list of study names in a test on main has to grow, that is a change of this plan.

## Order of work

1. `rating_gap.py`: usable matches, main calculation, interval, check, rule. 2. `gap_leagues.py`. 3. `gap_study.py`: running, rates, reading rules. 4. `gap_report.py` and `gap_figures.py`. 5. The command. 6. Timing with another seed, printing times only.

## Risks

- **Riskiest: a wrong formula that looks right.** Tests work out the main share by bisection and the interval's variance by leaving out one match at a time, and the check's strengths by a direct solve on a small league.
- **Reading one's own bars generously.** A cell that is not precise is not counted as a success. The report lists it as "not precise".
- **Results seen before the merge.** Trials with other seeds print times only, and no mean or rate of these cells is worked out.
- **Planted faults,** each in a copy outside the checkout, and a test has to fail: matches weighted equally; the estimate of a missing partner taken as 0; ratings after the match; the interval on the wrong scale; the two halves not independent; the check left out of the rule; the range or a comparison turned around; a cell given another cell's courts; the median replaced by the mean.
- **Not done on purpose:** no reader for real estimates, no part in the cycle report, no rally games, no change to the approved values.

## Proof

Criteria 1, 3 and 5: tests at tiny sizes with 1 and 2 jobs, made-up results for every outcome, and a search of the tests for the seed. Criterion 2: a table of edges. Criterion 4: the report built from made-up results in which the condition holds, fails, and is not settled. Criteria 6 and 7: `git diff --stat origin/main`. Live drive: the command at tiny sizes and another seed, `--compare` against itself and against a changed copy, and a folder that is not empty.

No test here asserts that two inputs behave alike on the default branch, or that a phrase is absent from its output.
