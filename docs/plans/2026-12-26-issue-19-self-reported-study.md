# Plan: Self-reported weight and repeat limit on simulated leagues (issue #19)

Risk tier: High. The code decides nothing, reads no private data and changes no default. But #16 and #14 will reuse it, it runs over many processes, and a wrong number here would be read as evidence about a setting.

Approval: this run is autonomous. The maintainer approved the new entry in `OPTIONS` (`tests/test_cli.py`). The coordinating session accepted the study design, with changes that are part of the text below. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development`: invoke. `dataviz`: invoke for the figures. Django, Celery, allauth, API, React, Expo, email, web design: not applicable, because this is a command-line Python package.

Commits and pull requests say "Refs #19". The issue stays open: its test on real play needs matches submitted through OPEN.

## Two pull requests

1. This one: the study code, its tests on tiny sizes, the command, and this plan. The study itself is not run, not even in part.
2. The run: a new folder `reports/self-reported-2026-12/`, and the README rows.

**The seeds, the grid, the worlds, the measures and the rule for a finding are fixed when this pull request merges.** If one of them has to change later, the work stops and the coordinating session decides. If a bug in the code is found after any result was seen, the report names it and says what changed, and the numbers of the first run stay available in the pull request with the commit that made them.

## What was measured before the design

No two settings were compared for accuracy. Three scripts ran, with seeds 777, 778 and 779, which the study does not use.

- **Form noise of league play.** `v1` at its present settings only, 20 leagues at each of six noise levels. At 0.6 the fitted win calibration `a` is 0.45, accuracy 65% and the point-share squared error 0.033. The published values on real play are 0.476, 61 to 63% and 0.039. So 0.6 is taken as the noise of league play. A real league may differ.
- **Spread.** Only standard deviations over leagues were printed, no mean and no sign. Weight 0.40 against 0.90: about 0.002 Brier a league. Limit on against off, inside a group of four or of four fixed pairs: about 0.010, and against outsiders 0.004. More exhibition matches hardly lower it.
- **What the present limit declines,** by counting: 69% of the matches of a foursome or of four fixed pairs, 0% of those of eight rotating players (mean weight factor 0.88) or of a pool of 32. The 69% is without joint nights. With every fourth night joint it is about 60% (36 of 60 matches of a foursome, and 72 of 120 of four fixed pairs).

With 200 leagues and the correction below, the half-width of an interval is about 0.0006 in part 1, and about 0.003 inside a small group. So small effects inside a group can stay "not settled".

## The study

### Seeds and leagues

- The study's seed is **20261226**. It stands in the code as a constant, and no option changes it. The tests and the trial runs use other seeds.
- Each part has 250 leagues a world, numbered from 0. Leagues 0 to 49 are the **tuning leagues** and leagues 50 to 249 the **test leagues**. The tuning leagues fit the win calibrations and pick the best setting. Every published accuracy number comes from the test leagues.
- League `n` starts from `seeded(20261226, "self-reported-weights", n)` or `seeded(20261226, "self-reported-repeats", n)`. Its worlds share the true skills, and start each kind of draw (schedule, match types, skill steps, submitters, form, rallies, edges, exhibitions, wrong scores, and who enters only wins or fabricates) from the same seeds of that kind, so that worlds are comparable. The exhibitions have generators of their own for their teams, their form and their rallies, so that they change no other match. All settings rate the same matches.

### Common to every world

- 26 weekly nights with 3 rounds each. Skill is drawn as in the other simulations (mean 3.8, SD 0.5, clipped to 2.5 to 5.5). Everyone starts new, at 3.5.
- A match is one game to 11, win by 2. The team difference is the difference of the teams' mean skills, plus a normal form term drawn for each match. The chance of a point is `expected_point_share` of that sum on the scale 2.9. The form SD is **0.6** for a league match.
- "Changing skill": before each night after the first, each player's skill takes a normal step of SD 0.05, and is clipped to the same range.
- Every self-reported match that is entered is confirmed by all four players.
- The members and the rounds are chosen by us. The report says so.
- Base settings: `v1` (main) and `Config()` (second). A setting changes only the fields named below.
- Matches are rated live, in order of play. Engine 1.1.0.

### Part 1: weights

32 players, everyone in every round, random partners and opponents. Each match is self-reported with chance 0.75, otherwise a league match.

Settings (13):
- `match_weights[self_reported]` 0.10, 0.20, 0.30, **0.40 (present)**, 0.50, 0.60, 0.75, 0.90, 1.00.
- Three controls that keep the ratio of the four weights and multiply all of them by one factor. Each has the same mean match weight as self-reported 0.20, 0.60 or 0.90. The mean is over the types only, `0.75 * w + 0.25 * 0.90`, without repeats, information multipliers or what a world leaves out or adds. So the factors are 0.375/0.525 = 5/7, 0.675/0.525 = 9/7 and 0.900/0.525 = 12/7 in every world. The code works them out from the share and the weights.
- Repeat limit off, with weight 0.40.

Worlds (14): each of these 7 assumptions with fixed and with changing skill.
- `as league`: form SD 0.6 for self-reported matches too.
- `noise x1.5`, `noise x2`, `noise x3`: form SD 0.9, 1.2 and 1.8 for self-reported matches.
- `wrong scores`: each self-reported match has a 10% chance that its score is entered for the wrong teams.
- `one-sided`: 8 of the 32 players enter only their wins. One of the four players, drawn at random, is the submitter of a self-reported match. If that is one of the 8 and their team lost, the match is never entered.
- `fabricated`: four of the players also enter three self-reported matches a week that were never played, one after each other at the end of the night. One of them wins each 11-0, each time with another partner (`collusion_slots`).

### Part 2: the repeat limit

Populations (5): 24 outsiders who play each other in random doubles, and
- `foursome`: 4 players. In the 3 rounds of a night each of them partners each other one once.
- `foursome, no outside play`: the same, and they never meet anybody else.
- `fixed pairs`: 4 pairs. Each pair meets each other pair once a night.
- `eight rotating`: 8 players in random doubles among themselves.
- `mixed pool`: no group. 32 players in random doubles.

On every fourth night (nights 4, 8 and so on) a group with outside play joins the outsiders, and all of them play random doubles together. The matches of a group among itself are all self-reported, also when random doubles on a joint night bring its members together. Every other match is self-reported with chance 0.75.

Assumptions (4): `steady`; `changing skill`; `noisier` (form SD 1.2 for self-reported matches); `lasting edge` (each pair of opposing teams has its own lasting addition to the team difference, normal with SD 0.3, the same whenever they meet). So 20 worlds.

Settings (14), as factor, maximum, window in days, self-reported weight:
- 0.5, 4, 90, 0.40 (present)
- 1, 4, 90, 0.40; 1, 8, 90, 0.40; 0.75, none, 90, 0.40; 0.5, none, 90, 0.40; 0.5, 2, 90, 0.40; 0.5, 4, 30, 0.40
- off (1, none), with weight 0.40, 0.10, 0.20, 0.60 and 0.90
- present limit with weight 0.20 and 0.90

"None" is a maximum of 1,000,000.

Exhibition matches: on every night, before its matches, 12 matches inside the group and 12 of two group members against two outsiders are predicted and played, and never entered. In the group of fixed pairs, the group's teams are its pairs. The mixed pool has 12 among all its players. They are played with a league match's form SD of 0.6, and with the lasting edge of that world.

### Measures

- **Scored matches.** Every match that is really played is predicted before it is rated, whether or not it is entered. A fabricated match is never scored. A match with a wrong score is scored by what was played.
- A match is **settled** when each of its players has at least 5 earlier entered matches, and **early** otherwise. Every entered match counts for this, also a fabricated one and one that a limit declines. This is the same under every setting. A league night's exhibitions follow the same rule.
- **Main measure:** the Brier score on settled matches, each setting with its own win calibration. In part 1 on all matches played. In part 2 on the exhibition matches, inside the group and against outsiders apart (for the mixed pool: among its players).
- **Second measure, "if only this setting changes":** the same with the calibration fitted at the present setting. It asks what happens when `a` stays.
- Differences are present minus setting, paired by league, so a positive one favours the setting. A number is the mean over the test leagues of each league's mean. A league without such a match is left out of a number, and the CSV files say how many leagues had a settled match.
- **Win calibration:** the `a` with the lowest Brier score on the settled played matches of the tuning leagues, pooled, for one world, base and setting. The grid is 0.05 to 3.00 in steps of 0.025, a tie picks the smaller, and an `a` at an end is reported as at its bound.
- For information, with no finding of their own: the main measure for nights 1 to 8 and nights 9 to 26 (everyone starts new, so a faster weight can win early and lose later); early matches; log loss under both calibrations; the Brier score with the published `a` (0.476 for `v1`, 1 for `Config()`); the played matches in part 2; and the rating error at the end. That error is the root mean square of the rating minus true skill, each taken from the pool's mean, on the scale of true skill. In a group it is taken from the group's own mean, and the group's offset is its mean lead over the outsiders minus the true one, in absolute value.
- **How noisy a world's self-reports are:** the mean squared difference between the entered point share and the one that true skill gives, self-reported divided by league, over the test leagues. All entered matches of the test leagues are pooled for it, fabricated ones too.
- **How often the limit applies,** for information and with no finding of its own: at the present setting of `v1`, over the test leagues, the share of the entered self-reported matches that the limit declines, and the share that it counts at a reduced weight. In a world with a group, also the same two shares of the group's own matches. The engine's own results give them. The summary names or counts the worlds where the two shares together are below 5% (of the group's own matches, if there is a group), because a verdict on a setting of the limit says little about the limit there. The 5% is our choice and only changes that sentence.

### What counts as a finding

Number of comparisons: part 1 has 12 settings, 14 worlds, 2 bases and 2 calibrations, 672. Part 2 has 13 settings, 36 pairs of world and place (16 with two places and 4 with one), 2 bases and 2 calibrations, 1,872. Together 2,544. The code counts them.

Each comparison has a 95% t interval over the 200 test leagues, and a corrected one at 1 - 0.05/2,544. The verdict uses the corrected one:
- **better**: it is above 0, and the estimate is at least 0.001.
- **worse**: it is below 0, and the estimate is at most -0.001.
- **no material difference**: it lies wholly within -0.001 to 0.001.
- **not settled**: anything else.

The bounds of -0.001 and 0.001 belong to the last interval, and the first verdict in this order that holds is the one given.

0.001 is about a fifth of the published lead of `v1` over `Config()` (0.0047), and far below the 0.014 that one cycle can resolve. It is a stated assumption. "No material difference" and "not settled" stay apart in every table and sentence, also in the summary.

**Best setting.** For each world, base and place, the setting with the lowest main measure on the tuning leagues, out of all settings of the part with the present one. A tie picks the one that the code lists first, and the present one is listed first. Its difference is the one of the test leagues. The number of settings compared stands beside it wherever it is named.

### Cost side

Every setting of both parts (23 different ones) under both bases rates the self-reported leagues of the existing padding scenario (`collusion_leagues`, seed 0, 20 replicates, 10, 20 and 40 fabricated matches). The table has the share that counted, the target's gain and the change of the others. The present rows must equal those of `reports/behavior-2026-11/padding.csv`, and a test checks it. The league arms and the closed group of that scenario have no self-reported match, so no setting here changes them. It informs and decides nothing.

### The report

`open-eval study --name self-reported --out DIR [--jobs N] [--compare DIR]` writes `self-reported.md`, CSV files with every number for every setting, and figures. All text comes from the code and the numbers, so that `--compare` can check every line of the text files. The report opens with, in this order:
- what it can't say: the best weight follows from the noise somebody assumed; members, rounds and noise were chosen by us; 0.6 was chosen to match published numbers at the present settings only, and a real league may differ; this is no ship verdict, and `METHOD.md` section 9 decides on real matches; the engine's change caps list these settings as "no move", so a candidate would need the maintainer's approval in a cycle plan;
- the engine release, the seed, the numbers of leagues, settings and comparisons;
- a summary for each world: how many settings were better, worse, no material difference and not settled against the present one, the best setting, and where the two measures disagree. These read differently: a world where some setting was better, one where only controls were, one where none was better but an interval that is not settled reaches 0.001, one where no such interval does, and one where every setting was worse or showed no material difference. The controls stand beside their weights with both verdicts, and no pair of verdicts is merged.

It also says that the other three weights have no grid, because in a simulation a match type is only a noise level; that a pool where all play is self-reported is the same as a control; and that nobody joins during the season.

## Acceptance criteria

1. `open-eval study` runs the design above and writes the report, the CSV files and the figures. The number of jobs changes no byte of the text files.
2. The only options are `--name`, `--out`, `--jobs` and `--compare`. `OPTIONS` gets exactly the approved line.
3. `--compare DIR` compares every line of every text file, prints how many numbers it compared and what differs, and exits 1 on a difference.
4. The grid, worlds, seeds, measures and rule in the code are those above, and tests pin them, the 2,544 included.
5. No test or trial of the study uses the seed 20261226. (`tests/test_engine_caps.py` has the number for something unrelated.)
6. `open-eval simulate --compare reports/behavior-2026-11` still compares 16,165 numbers with 0 differences. No existing random stream or test changes, apart from the approved line.
7. The grid of settings, the calibration split, the paired intervals, the verdicts and the process pool know nothing about self-reports, so #16 and #14 can use them.
8. `reports/`, `writeup.md`, `preregistration/`, `release.json` and `METHOD.md` do not change.
9. The new tests add at most about 30 seconds of processor time.

## Files that change

New in `src/open_evaluation/simulations/`:
- `study.py`: the general part. A setting (name, and a function from a base `Config` to a `Config`), the calibration grid, the sums of one league, the fit, the paired t interval, the verdict, and the tuning and test phases over processes.
- `noisy_league.py`: leagues with form noise, changing skill, wrong or missing entries, lasting edges and exhibitions. It has its own random streams and uses the pieces of `league.py`.
- `self_reported.py`: the constants, settings and worlds of this study, and its cost side.
- `study_report.py` and `study_figures.py`: the text files and the figures.
- `study_command.py`: `open-eval study`.

Edited: `cli.py` (registers the command); `suite.py` (its process pool becomes a function that both use); `compare.py` (the comparison of lines becomes a function that both use); `league.py` and `gaming.py` only to make a private helper public; `command.py` where the two commands share a helper; `report.py` only to make its helpers for tables and CSV text public; `tests/test_cli.py` (the approved line).

New tests under `tests/simulations/`, one file per module, and `small_study.py` with the tiny and the made-up results that they share.

The README rows come with the report, in the second pull request.

## Order of work

1. The refactors in `suite.py`, `compare.py`, `command.py`, with the existing tests unchanged and green.
2. `noisy_league.py`, then `study.py`, then `self_reported.py`, each test first.
3. The report, the figures, the command.
4. The gate, a timing run with another seed, and `simulate --compare`.

## Risks

- **A result seen before the design is fixed.** A trial run with another seed at full size would show the answer. So timing runs print only times, and nobody reads a report made at more than a few leagues.
- **Leakage into a prediction.** A prediction has to be made before its match is recorded, and the calibration must not see a test league. Tests check both.
- **A world that doesn't do what it says.** Each assumption has a test on its matches: the noise ratio, the share of wrong scores, who is missing in `one-sided`, the counted share under the limit against the 69% above.
- **A setting that isn't applied.** A test checks each setting's `Config` field by field against the base.
- **Settings scored on different matches.** The scored matches and their number are the same for every setting, and a test checks it.
- **Order of draws.** Results may not depend on `PYTHONHASHSEED` or on the number of jobs.

## Proof

- Criteria 1 and 3: tests of the command at tiny sizes, with 1 and 2 jobs and a changed file.
- Criterion 2: `tests/test_cli.py`.
- Criteria 4 and 5: tests of the constants, and a search of the tests for the seed.
- Criterion 6: the command's output, and `git diff --stat` on `tests/`.
- The t quantile: against printed table values. The verdict: at and on both sides of each bound.
- A planted effect: in a tiny world where the right answer is known (self-reports that are pure noise), a lower weight comes out ahead; and two equal settings give a difference of exactly 0.
- Live drive: the command at tiny sizes and another seed, `--compare` against itself and against a changed copy, a folder that is not empty, and an unknown name.

## Not done

- No candidate for a cycle, no cycle plan, no change of a default, no engine issue.
- No grid for the tournament, league and club weights, no newcomers during the season, no second doubles format.
