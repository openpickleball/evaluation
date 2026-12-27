# Plan: Reliability against rating error on simulated leagues (issue #18, part 1)

Risk tier: High. The code decides nothing, reads no private data and changes no default. But it runs over many processes, later work may reuse it, and a wrong number here would be read as evidence about how accurate a rating is.

Approval: this run is autonomous. The coordinating session accepted the study design, with nine changes that are part of the text below. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development`: invoke. `dataviz`: invoke for the figures. Django, Celery, allauth, API, React, Expo, email, web design: not applicable, because this is a command-line Python package.

Commits and pull requests say "Refs #18". The issue stays open. Its parts 2 and 3 (calibration on real matches) and part 4 (the check in every cycle) are not touched.

## Two pull requests

1. This one: the study code, its tests on tiny sizes, the command, and this plan. The study itself is not run, not even in part.
2. The run: a new folder `reports/reliability-2026-12/`, the README rows, and a comment on #18.

**The seed, sizes, worlds, formulas, strengths, measures, tolerances and the rule for a finding are fixed when this pull request merges.** If one of them has to change later, the work stops and the coordinating session decides. If a bug in the code is found after any result was seen, the report names it and says what changed, and the numbers of the first run stay available in the pull request with the commit that made them. No test or trial uses the study's seed, not even for one league.

## What was measured before the design

A throwaway pilot ran with seed 881: 40 leagues in each of 7 rough worlds (steady, newcomers, closed group, shock, breaks, tanking, fixed pairs), with first versions of most candidates. It printed three things:

- **How the readings spread over the seven bins of the present label.** Regulars: 0.07, 0.12, 0.16, 0.23, 0.16, 0.19 and 0.07 of the readings, from the lowest bin to the highest, and every bin in all 40 leagues. For special players some bins were rare or empty: for example no closed-group reading at exactly 100, and few readings below 40 after a shock, a break or tanking.
- **The mean loss of the present label, under a mapping fitted on the same leagues.** Regulars: 0.044 to 0.050 in every world. Special players: newcomers 0.093, closed group 0.306, shock 0.074, breaks 0.041, tanking 0.666, fixed pairs 0.067.
- **The standard deviation over leagues of the paired differences between the present label and each other one.** At most 0.0015 for regulars, and 0.0001 to 0.037 for special players. No mean and no sign of a difference between two labels was printed.

It took 0.26 seconds of processor time a league. The strengths and the constants below come from reasoning, and not from the output of the pilot.

## The study

### Seed and leagues

- The study's seed is **20261227**. It stands in the code as a constant, and no option changes it.
- Each world has 500 leagues, numbered from 0. Leagues 0 to 99 are the **tuning leagues** and leagues 100 to 499 the **test leagues**. The tuning leagues fit every mapping and pick the strengths. Every other published number comes from the test leagues.
- League `n` starts from `seeded(20261227, "reliability", n)`. Every world starts each kind of draw (skills of the pool, skills of the others, attendance rates, attendance, schedule, match types, skill steps, form, rallies) from the same seed of that kind, so that worlds are comparable. A new kind goes last.
- Engine 1.1.0, base settings `v1` only. Matches are rated live, in order of play.

### Common to every world

- 26 weekly nights with 3 rounds each. The nights count from 1 here.
- A **pool** of 28 players. True skill is drawn as in the other simulations (mean 3.8, SD 0.5, clipped to 2.5 to 5.5). A change of skill is clipped to the same range. Everybody starts new, at 3.5.
- Every player has an attendance rate, uniform from 0.4 to 1, and is present on a night with that chance. In each round the present players are drawn into random doubles. Whoever finds no seat sits out. With fewer than 4 players there is no match.
- A match is one game to 11, win by 2. The team difference is the difference of the teams' mean skills plus a normal form term of SD 0.6 drawn for each match. The chance of a point is `expected_point_share` of that sum on the scale 2.9.
- A match is self-reported with chance 0.75, otherwise a league match. All four players confirm a self-reported one.

### Worlds (16)

Eleven **scenarios**. They make up the pooled mapping, with equal weight.

| World | Special players | What happens | The event starts on night |
| --- | --- | --- | --- |
| `steady` | none | nothing | |
| `drift` | none | everybody's skill takes a normal step of SD 0.05 before each night after the first | |
| `shock` | 4 of the pool | their skill drops by 0.6 before night 14 and stays there | 14 |
| `improvers` | 4 of the pool | their skill rises by 0.04 before each night from night 9 on | 9 |
| `newcomers` | 4 more players | true skills 2.5, 3.0, 4.6 and 5.1. They join on night 10 | 10 |
| `closed group` | 8 more players | mean skill 3.0 instead of 3.8. They only ever play each other | 1 |
| `fixed pairs` | 8 more players, 4 pairs | a pair comes and plays together, always, against anybody. Its first player's attendance counts for both | 1 |
| `tanking` | 2 of the pool | they lose every match 0-11 on nights 14 to 18, and then play normally. Their true skill does not change. If they meet as opponents, the match is played normally | 14 |
| `fabricated` | 4 of the pool | after each night they enter three self-reported matches that were never played. One of them wins each 11-0, each time with another partner (`collusion_slots`) | 1 |
| `breaks` | 4 of the pool | they are absent on nights 11 to 20, and their skill takes a normal step of SD 0.05 before each of these nights | 11 |
| `self-reporters` | 8 of the pool | every match with one of them is self-reported and every other one is a league match. Self-reported matches have a form SD of 1.2 | 1 |

Five **other assumptions**. They are not in the pooled mapping.

| World | What differs from `steady` |
| --- | --- |
| `less noise` | form SD 0.3 |
| `more noise` | form SD 1.2 |
| `fast drift` | as `drift`, with SD 0.10 |
| `wider skill` | true skill has an SD of 0.8 |
| `closed group, same level` | as `closed group`, but with the pool's mean skill of 3.8 |

In `fixed pairs` the present pool players are shuffled into teams of two in every round, and those teams and the present pairs are shuffled and matched in their order. An odd player or a team left over sits out.

The matches of a closed group are 75% self-reported, like all others, so that its players can become established.

### Readings

- A **reading** is one player after one night, as of that night's date. A player who has at least one counted match has a reading after every night, also after a night on which they were absent.
- A special player's readings count from the night on which the event starts, as the special kind. Their earlier readings count nowhere. All other readings are of the kind "regulars". So a **cell** is a world and a kind: 16 with regulars and 10 with special players, 26 in all.
- **The regulars** are the players who are special at no time in that world. The set is the same all season, whether or not a player has played yet.

### Rating error

- **Main:** the rating on the scale of true skill, minus true skill on that night, minus the regulars' mean of that same difference on that night. It is an absolute value wherever a mean, a mapping or a loss uses it. So the offset of a closed group counts as error. The special players are not part of the reference, but their matches change the ratings of the regulars, and so can shift it.
- **For information:** the absolute value of the rating minus true skill. It holds the pool's own offset, because everybody starts at 3.5 and the true mean is 3.8, and no match inside a pool can correct that.

### Labels

All are worked out here from what the engine reports. None is given back to the engine, so no rating and no prediction can change. A value lies from 0 to 100.

**The present label** is the engine's own `reliability()`: RD with partner and opponent variety, without the limit for fewer than 3 verified matches. That limit holds the shown value at 59.9 and would mix players.

| Label | Formula | Strengths, in this order | In engine 1.1.0? |
| --- | --- | --- | --- |
| `connectivity cap` | at most C while the engine says `connected` is false | C = 55, 40, 20 | yes, opt-in (`connectivity_reliability_cap`), off by default |
| `partner concentration` | present x (1 - r x max(0, (s - 0.25) / 0.75)), where s is the share of the player's counted matches with their most frequent partner. No change below 5 counted matches | r = 0.25, 0.50, 0.75 | no. The engine keeps no match count per partner |
| `self-reported share` | present x (1 - r x s), where s is the share of the player's counted matches that are self-reported | r = 0.25, 0.50, 0.75 | no, but the engine has the counts |
| `faster inactivity` | the present formula, with the RD as of the night taken as sqrt(RD^2 + d^2 x days since the player's last counted match), at most `rd_max`. The engine has d = 0.012 | d = 0.02, 0.04, 0.08 | no. openpickleball/engine#196 describes it, closed as not planned |
| `leaning misses` | present x (1 - r x min(1, max(0, (z - 1) / 2))), where z is the absolute sum of the player's last 20 misses divided by the root of their sum of squares. No change below 5 misses, or when all are 0 | r = 0.25, 0.50, 0.75 | no, but each miss is in the match result |
| `change-point flag` | at most C while flagged. Two sums start at 0. After each counted match, with x = miss / 0.18, up = max(0, up + x - 0.25) and down = max(0, down - x - 0.25). When one is above 6, both go back to 0 and the player is flagged until 10 more matches have counted | C = 55, 40, 20 | no |
| `all together` | the inactivity label x the three factors, then the lower of the caps that apply, each at its middle strength | one | no |
| `RD alone` | 100 x (`rd_max` - RD) / (`rd_max` - `rd_min`), with the RD as of the night's date | reference | the engine has the RD |
| `matches` | counted matches, at most 100 | reference | the engine has the count |

A **miss** is the actual point share of the player's team minus the one that the engine expected before it recorded the match. Only counted matches have one. At d = 0.04 a player at the RD floor falls to a certainty of 60 after 84 days.

Every value is rounded to 6 places. Without that, a value that is whole on paper can miss its own knot, bin or level by the last bit of a float: `RD alone` at the RD floor came out as 99.99999999999999.

So there are 22 labels: the present one, 18 of six candidates at three strengths, `all together`, and two references.

### Mappings from a label to an expected error

- A label is rounded down to a whole number, so there are 101 knots, 0 to 100.
- Every reading of a league weighs the same, and every league weighs the same: a league's sums are divided by its number of readings. So a player with more readings weighs more, every world in a pool weighs the same, and all kinds of players are in it as they come.
- The value of a knot is the weighted mean of the absolute main error, made non-increasing by pooling neighbours that violate it (pool adjacent violators, weighted). Equal neighbours stay as they are.
- A knot without a reading gets the value of the next lower knot that has one. Below the lowest such knot, the lowest one's value holds. So nothing is extrapolated.
- **The steady mapping** of the present label is fitted on the tuning leagues of `steady`. **The pooled mapping** of each label is fitted on the tuning leagues of the 11 scenarios. Each world's **own mapping** of the present label is for information.

### Measures

The seven **bins** of a label: 0 to below 20, 20 to below 40, 40 to below 60, 60 to below 80, 80 to below 90, 90 to below 100, and exactly 100.

In every measure, a league gives one number: the mean over its readings in the cell (and bin). Repeated readings of a player are not independent, so they never count as separate observations. The intervals are paired t intervals over the test leagues that have such a reading. **They leave out the uncertainty of the fitted mapping and of the picked strength**, which come from 100 tuning leagues a world. A comparison with fewer than 50 leagues is "too few leagues". It has no interval and still counts for the correction.

**(a) Does the error fall steadily?** For the present label, in each cell and for each of the 6 pairs of neighbouring bins: the mean error in the lower bin minus that in the higher one, in leagues that have both. The bar is **0.02**. Verdicts: falls, rises, no material difference, not settled, too few leagues.

**(b) Does a mapping hold elsewhere?** For the present label, the steady and the pooled mapping, each cell and each bin: the observed error minus the stated one. The tolerance is **0.05**. Verdicts: holds (the whole interval lies within the tolerance), stated error too small, stated error too large, not settled, too few leagues.

**(c) What does an input add?** The **loss** of a label is the mean of (absolute error - its own pooled mapping)^2. In each cell, and over all scenarios:
- each of the 21 other labels against the present one, and
- each of the 19 candidates against `RD alone` and against `matches`.

"Over all scenarios" pairs by league number: the mean over the 11 scenarios of the loss over all readings of league `n`. A difference is the loss of the present label (or the reference) minus that of the other label, so a positive one favours the other label. The bar is **0.002**, about 5% of the present label's loss for steady regulars in the pilot. Verdicts: better, worse, no material difference, not settled, too few leagues. A label that is lower for everybody by one rule gains nothing, because every label has a mapping of its own.

**The picked strength** of a candidate has the lowest mean loss over the tuning leagues of the 11 scenarios (every league the same weight). A tie picks the one listed first. The report says "picked from 3" beside it, publishes the verdicts of all strengths, and counts all of them.

A candidate **adds something** in a cell only if its picked strength is better there than the present label, than `RD alone` and than `matches`.

### What counts as a finding

156 comparisons in (a), 364 in (b), and in (c) 27 x (21 + 38) = 1,593. Together **2,113**. The code counts them and a test pins the number. Each has a 95% t interval and a corrected one at 1 - 0.05/2,113. With the bar B, the verdict uses the corrected one:
- above 0 with an estimate of at least B: falls, stated error too small, better;
- below 0 with an estimate of at most -B: rises, stated error too large, worse;
- wholly within -B to B: no material difference, holds;
- anything else: not settled.

The first that fits, in this order, is the one given. The order matters most in (b): a difference that is above 0 with an estimate of at least 0.05 is never "holds".

### For information, without a verdict

- Per cell and bin of the present label: readings, leagues, mean error, share of readings within 0.25, and the mean error against absolute true skill. The mean over leagues of each league's mean. Every mean and share in this list is one, unless it says otherwise.
- The own mapping of each world at the labels 20, 40, 60, 80, 90 and 100. It shows how far the numbers move with our assumptions.
- **The label that players see.** Per cell: the share of readings that the 3-match limit holds at 59.9 although the present label is higher, with their mean error, and the mean error of the other readings, and of the other readings with a present label of 60 or more.
- **Cost.** For each label but `matches`, over the regulars of the test leagues in each world: the median number of counted matches at the first night with a label of at least 60, at least 90, and `established` (at least 60 with at least 3 verified matches), with the share of players who got there. A player who never did counts as later than everybody who did; if that is the median, it is "not reached". The median and the share are over the players of all test leagues together. Then, per cell: the share of readings that are established, and the share of readings with an error of at least 0.4 that are established. The report shows them for the present label, and a CSV file for every label.
- **The direction of a lean.** Per cell, of the readings with z of at least 2: how many, and in which share the lean points to the error (results better than predicted and a rating that is too low, or the reverse). As in the formula, a player with fewer than 5 misses has no lean.
- **Moving one's own label.** The test leagues of `tanking` and `fabricated` are also played honestly: the same draws, with the thrown matches played normally and nothing made up. For each label: the special players' mean label minus that in the honest twin, with a plain 95% interval over the leagues. A special player without a counted match has a label of 0 there, which is what every formula gives at the starting RD. For `tanking` after nights 18 and 26, for `fabricated` after nights 5, 10 and 26.

### The report

`open-eval study --name reliability --out DIR [--jobs N] [--compare DIR]` writes `reliability.md`, CSV files with every number, and figures. All text comes from the code and the numbers. Paragraphs are short, and tables hold the lists. Every sentence has to hold for every possible result. In this order:

1. **What this study cannot say.** Every number describes leagues that we made up, and none is a promise to a player. The pooled mapping depends on our choice of 11 scenarios with equal weight. What an input adds follows from the scenarios: the closed group was made 0.8 lower, and the drift during a break is ours, so the study can't say how fast reliability should fade. A result covers these formulas and strengths, not the idea behind them. The known weaknesses of the connectivity measure (openpickleball/engine#86) are not attacked here. Only `v1`. It is no ship verdict and proposes no text for players.
2. What was run: engine, fingerprint, seed, leagues, comparisons, the reference for the error, who has a reading.
3. (a), (b) and (c), each with a short summary of counts of verdicts, by scenario and by kind of player. No pair of verdicts is merged.
4. **The candidates' table,** the only place that names a gain. One row for each of the 7 candidates, with "picked from 3" where it applies: the cells in which it adds something; in how many of the 26 cells it was better, worse, no material difference and not settled (and too few leagues) against the present label; its verdict over all scenarios; its verdicts for the regulars of `steady`, the regulars of `improvers` and the improvers themselves; and the median matches to `established` for the regulars of `steady`, beside those of the present label. A note under it says that the gain for a closed group follows from the offset that we chose, and a small table shows the connectivity cap in both closed-group worlds, group and regulars, with the difference, interval and verdict.
5. The information above.
6. How to run it, and a list of the files.

It also says which labels exist in the engine and which were only worked out here, and that a player who enters made-up matches with the expected score can erase a lean, which follows from the formula and was not simulated.

## Acceptance criteria

1. `open-eval study --name reliability` runs the design above and writes the report, the CSV files and the figures. The number of jobs changes no byte of the text files.
2. The options stay `--name`, `--out`, `--jobs` and `--compare`. No line of `tests/test_cli.py` and no other test that is on main changes.
3. `--compare DIR` works as for the first study.
4. The worlds, seed, sizes, formulas, strengths, measures and bars in the code are those above, and tests pin them, the 2,113 included.
5. No test or trial of the study uses the seed 20261227.
6. `open-eval study --name self-reported --compare reports/self-reported-2026-12` still gives 71,183 numbers and 0 differences, and `open-eval simulate --compare reports/behavior-2026-11` 16,165 and 0. No existing random stream moves.
7. The connectivity cap equals what the engine shows with `connectivity_reliability_cap` set to the same value, for players with at least 3 verified matches. Ratings, RD and predictions are the same with that option on and off.
8. `reports/`, `writeup.md`, `preregistration/`, `release.json` and `METHOD.md` do not change.
9. The new tests add at most about 40 seconds of processor time.

## Files that change

New in `src/open_evaluation/simulations/`:
- `label_leagues.py`: the leagues of the 16 worlds, with the special players, the night their event starts, true skill after each night, and the honest twin. Its own random streams.
- `labels.py`: a player's history (misses, partners, flags) and the 22 labels.
- `reliability_study.py`: constants, worlds, readings, sums per league, mappings, the three measures, the information, and the run over processes.
- `reliability_report.py` and `reliability_figures.py`: the text files and the figures.

Edited:
- `study_command.py`: a second name. `SEED`, `SIZES` and `run_self_reported` stay names of this module, because tests on main replace them.
- `study.py`: `verdict` takes the bar as an argument with the present value as its default.
- `noisy_league.py`: only to make a private helper public, if it is needed.

New tests under `tests/simulations/`, one file per module, and a helper with tiny and made-up results.

## How it runs

A process plays one league, rates it once, and returns only sums: per kind, label and knot, the number of readings, the sum of the absolute errors and the sum of their squares. All three measures, the mappings and the picks follow from these. The tuning leagues of all worlds come first, then the mappings and the picks, then the test leagues world by world, so that few are in memory.

## Order of work

1. `label_leagues.py`, `labels.py`, `reliability_study.py`, each test first.
2. The report, the figures, the command.
3. The gate, a timing run with another seed, both `--compare` runs.

## Risks

- **A result seen before the design is fixed.** Timing runs print only times. Nobody reads a report made at more than a few leagues.
- **A world that doesn't do what it says.** Each world has a test on its matches and skills.
- **A fault that no test catches.** Planted faults got past the first tests of #19. Each of these has a test that fails with the fault planted, and the pull request says that this was tried:
  1. the verdict taken from the plain interval;
  2. a candidate scored with the present label's mapping;
  3. a mapping fitted on test leagues;
  4. the steady and the pooled mapping swapped;
  5. the signed error in place of the absolute one;
  6. a special player counted before the event starts;
  7. a special player in the reference;
  8. a miss that sees the match before its own prediction;
  9. an honest twin with other draws;
  10. the bars 0.05, 0.02 and 0.002 swapped;
  11. a strength picked on test leagues;
  12. a scenario's noise not applied, or applied to the wrong matches.
- **Order of draws.** Results may not depend on `PYTHONHASHSEED` or on the number of jobs.

## Proof

- Criteria 1 and 3: tests of the command at tiny sizes with 1 and 2 jobs, and a changed file.
- Criterion 2: `git diff --stat origin/main -- tests/` shows only new files.
- Criteria 4 and 5: tests of the constants, and a search of the tests for the seed.
- Criterion 6: the output of the two commands.
- Criterion 7: a test on a league with a closed group.
- The mapping: against small cases worked out by hand, with a violation, a tie, an empty knot and the ends.
- The three measures: against results made up by hand, at and on both sides of each bar.
- Live drive: the command at tiny sizes and another seed, `--compare` against itself and a changed copy, a folder that is not empty, an unknown name.

## Not done

- No calibration on real matches, no change to `METHOD.md`, no cycle plan, no engine issue, no change of a default, no text for players.
- No `Config()`, no attack on the connectivity measure, no second doubles format.
