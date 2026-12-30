# Plan: run the rating gap study and add its rule to the method (issue #47)

Risk tier: Medium. The work is one run of merged code, its published files, a test and texts. It touches several files, and a wrong sentence in `METHOD.md` would become a rule that a lock fixes. The calculation, the rule and the design were reviewed as High in #60 and do not change here.

Domain skills: `superpowers:test-driven-development`: invoke for the test of the published files. `superpowers:verification-before-completion`: invoke. `dataviz`: not applicable, because the figure's code is merged and does not change; the figure is only looked at. Django, React, Expo, email, authentication and the others: not applicable, because this is a command-line Python package and texts.

Commits are signed off (`git commit -s`). Commits and the pull request say "Refs #47", without a closing word.

This is the second pull request of `docs/plans/2026-12-27-issue-47-rating-gap-evidence.md` ("the plan of the study" below). The seed, sizes, cells, bars and reading rules were fixed there and merged in #60. **The study has not been run with its seed.** This plan is written before the run and says what follows from each outcome.

## One change to the plan of the study

It names engine 1.1.0 with `v1`. Since #67 the repository installs 1.2.0. The study runs on **1.2.0 with `v1`**. Reasons, both measured before the run and without the study's seed:

- #67 compared the syntax trees of the two releases: the code that rates and predicts is the same.
- All 20 cells with 48 players, 3 leagues each, at 60 and 300 usable matches, seed 424242: `leagues.csv` has the same sha256 on 1.1.0 and on 1.2.0 (`b7695b041fcd...`).

Nothing else of the design changes. The report names the engine from the installed version.

## Acceptance criteria

1. `reports/rating-gap-2026-12/` holds the output of `open-eval study --name rating-gap` with its fixed seed: `rating-gap.md`, `cells.csv`, `leagues.csv` (8,000 rows) and `errors.png`. The first output is saved, and committed when commits are allowed, before anybody reads it. It stays untouched in commit a602af0. The CSV files and the figure are still those files. `rating-gap.md` was built again from the same `leagues.csv` to correct one text, and says so.
2. A second run with another number of processes and `--compare` finds 0 differences.
3. A test works out `cells.csv` and `rating-gap.md` again from `leagues.csv` and compares them exactly, without simulating a league.
4. `README.md` tells the outcome, both what held and what did not, says that every number comes from made-up leagues, and has the layout row and the command with the measured time.
5. Only when the report says "Both conditions hold": `METHOD.md` has the rule in section 11 and the file `estimates.csv` in section 2, with the values that `rating_gap.py` has. A test pins the values in the text to the constants of the code.
6. When a condition fails: `METHOD.md` does not change, the README says so, and the work goes back to the maintainer.
7. In `src/` only two texts of `simulations/gap_report.py` change, as the maintainer decided after the run: the sentence on `v2`, and a line that says what was corrected. No calculation, cell, bar or rule changes, no test on main changes, and no real estimate is read. Any other fault in a text of the report stops the work and goes to the maintainer, because the report's code was fixed before the run.

## Files that change

- New: `reports/rating-gap-2026-12/` (4 files), `tests/simulations/test_published_rating_gap.py`, this plan.
- Edited: `README.md`, and the two texts of `src/open_evaluation/simulations/gap_report.py` that criterion 7 names. When both conditions hold, also `METHOD.md`, and a new `tests/test_method_rating_gap.py`.

## Order of work

1. From a clean tree at this plan's commit: `uv run open-eval study --name rating-gap --out <scratch>/first --jobs 16`, timed. Copy the four files unread to `reports/rating-gap-2026-12/` and commit them alone ("Publish the first output of the rating gap study"). Only then read them.
2. Second run: `--jobs 7 --compare reports/rating-gap-2026-12`, into another folder. All four files are compared by sha256 too.
3. `test_published_rating_gap.py`, after the pattern of `test_published_team_weight.py`: read `leagues.csv` into `Look` and `GapReading`, build `GapResults` with the constants of the study, and compare `csv_files(...)` and `markdown(...)` with the published bytes. Each stored outcome has to be what `read_rule` gives for the row's own numbers. Plant faults in copies outside the checkout (a changed error, a removed row, a swapped reading) and see the test fail.
4. `README.md`: a section "What a rating gap means, on simulated leagues" after the one on the team weight; the layout row after `team-weight-2026-12`; the command after the one of `team-weight`. Numbers come from `cells.csv` by script.
5. When both conditions hold, first the test of the values in `METHOD.md` (red), then the text below.
6. The full gate.

## The text for `METHOD.md`, only when both conditions hold

Section 2, after "The file `matches.csv`":

> ### The file `estimates.csv`
>
> A player can give an estimate of their own rating when they sign up ([openpickleball/backend#862](https://github.com/openpickleball/backend/issues/862)). It changes no rating and no prediction. It is used only for the comparison in section 11.
>
> The file comes with each scoring export, the one that a cycle is scored on ("When a match is final" below). The weekly exports never have it. The estimates are in a file of their own beside `matches.csv`, because an estimate belongs to a player and not to a match. So `matches.csv` and its data version stay as they are. The file has a header row and is in UTF-8.
>
> | Column | What it holds | Allowed values |
> | --- | --- | --- |
> | `player` | The player's code | A player code of `matches.csv` in the same export, unique in the file |
> | `estimated_rating` | The estimate | 2.00 to 8.00, always with two decimals |
>
> Only players who gave an estimate, have not removed it, and play in at least one match of that `matches.csv` have a row. A player without an estimate has no row, and never an empty value. The time when it was given is not exported: a player can give it only at sign-up or when the player profile is created, and can't change it. When no player has an estimate, the file has only its header row.
>
> An estimate that is removed is missing from every later scoring export. The copies in earlier scoring exports are not changed, and are deleted with their export (section 14). The file is private in full. Only totals are published, never the estimate of a player.

Section 2, "Dependency", after its first sentence:

> With a scoring export it also writes `estimates.csv` (openpickleball/backend#862).

Section 11, after the list and before "Any analysis not named here":

> ### What would reopen the meaning of a rating gap
>
> A gap of one point between two teams is taken to mean a side-out game of about 11-4, which is 73% of the points. That is a declared starting value ([openpickleball/engine#249](https://github.com/openpickleball/engine/issues/249)). The maintainer approved this rule on 2026-12-26, its cross-check on 2026-12-27 and its last details on 2026-12-29, before any estimate was read by this evaluation ([issue #47](https://github.com/openpickleball/evaluation/issues/47)).
>
> The comparison asks: when the players' own estimates of two teams differ by one point, what share of the points does the stronger team win? It uses every match of the scoring export through the cycle's stopping date, and the locked release's ratings just before each match. The calculation and its check are in `src/open_evaluation/rating_gap.py`.
>
> Here a counted match is side-out doubles in a game format of section 3 that the locked release rated and did not decline, burn-in included. Rally and singles matches do not count toward the 10. A usable match is a counted match in which every player has at least 5 earlier matches, counted as in section 3 in the match's rating format, with at least one estimate on each team.
>
> The first line that applies is the result:
>
> | Result | When |
> | --- | --- |
> | Not enough data | Fewer than 400 players with an estimate and at least 10 counted matches, fewer than 2,500 usable matches, no result of the calculation, or a 95% interval wider than 0.12 |
> | The calculations disagree | The check, which uses no rating, has no result or differs by more than 0.08 |
> | Above the range | The whole interval is above 79% of the points (about 11-3) |
> | Below the range | The whole interval is below 69% of the points (about 11-5) |
> | No large miss found | Otherwise |
>
> **The decision is reopened only when two cycle reports in a row are above the range, or two in a row are below it.** Nothing changes by itself. Only official reports count, not the report of a deviation. The two have to be consecutive: any other result in between, also "not enough data" or a report without this comparison, starts the count again. A cycle that is declared ended without a result has no official report and is skipped.
>
> - It finds only large misses. At the widest interval, the measured share has to be below about 63% or above about 86%. Every report with a result says so.
> - Two reports in a row share most of their matches, so the second is not an independent confirmation.
> - It cannot correct a habit that players share, such as understating how far they are from the average. Players choose whether to answer, and may give a number that they know from elsewhere. When courts follow the players' own estimates, the calculation reads too high. In the study the check stopped every league that was made this way in every round and had enough data for a verdict. When half of the rounds were, the calculation read 8 points too high at 7,500 usable matches, and the check stopped only 28% of the leagues.
> - It says nothing about whether the engine predicts better, and is never a criterion.
> - When at least 400 players have an estimate and at least 10 counted matches, the report gives the average estimate of these players beside the average of their doubles ratings under the locked release at the cycle's stopping date, for information only, each rounded to one decimal. With fewer it gives neither, so that no two reports show the estimate of a single player. The averages cannot show that the start of 3.0 is wrong, because players may misjudge themselves as a group.
> - With not enough data the report gives the two counts and no share.
> - Rally games are left out.
>
> On made-up leagues with 7,500 usable matches, the typical error (the median) was within 2 points of share for each of the nine kinds of league with mixed courts, or with three groups by level or by current rating, where nothing else was unusual, with true results of 11-3, 11-4 and 11-5 ([the study](reports/rating-gap-2026-12/rating-gap.md)). At 2,500 it was so with mixed courts, while with three groups the interval was mostly too wide for a verdict. At 2,500 the check also blocked 44 of the 63 leagues with groups by rating that were ready for a verdict, and at 7,500 none of 491. The study used `v1`. `v2` is `v1` in other rating units, which cancel in the calculation except where a rating is cut off at an end of the scale, but the study was not run with `v2`.
>
> No code in this repository reads `estimates.csv` yet, and no report has this result until it does.

## Risks

- **Riskiest: reading the outcome generously.** The report's own words decide, and the README repeats its reading of each condition. Cells without a bar that fail are named too.
- **Values in `METHOD.md` drift from the code.** The test of criterion 5.
- **The run is repeated until it pleases.** The seed is a constant, and the first output is saved unread.
- **Left out on purpose:** the code that reads estimates, the part of the cycle report, steps in `RUNBOOK.md` (there is no file to handle yet), and any change of the backend.

## Proof

| Criterion | Proof |
| --- | --- |
| 1, 2 | The output of both runs, with times and sha256 |
| 3 | `test_published_rating_gap.py` and its planted faults |
| 4 | README numbers printed by script from `cells.csv` |
| 5, 6 | `test_method_rating_gap.py`, or no diff in `METHOD.md` |
| 7 | `git diff --stat origin/main` |

Gate, as in CI: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest -n 16`, `uv run python tests/stand_in_cycle.py --out <new folder>`, `uv run open-eval check-cycles --repo . --base origin/main`, `uv run open-eval check-terms --repo . --require-list`.

Live drive: the second run with `--compare`, a comparison against a copy with one changed line that has to be found, and a look at the figure and at the rendered tables.

Baseline before any change, at 487e6dc: 7,615 tests passed. No planned test asserts that two inputs behave alike on the default branch, or that a phrase is absent from its output.

## Decisions of the maintainer

- 2026-12-29: this plan is approved at tier Medium, with engine 1.2.0, with all matches through the stopping date in each comparison, and with `estimates.csv` holding only players of the same export's `matches.csv`.
- 2026-12-29: when an estimate is removed, its copies in earlier exports stay until those exports are deleted.
- 2026-12-29: the report gives the average estimate and the average rating only for at least 400 players with an estimate and 10 counted matches, each rounded to one decimal, so that no report and no two reports show the estimate of a single player.
- 2026-12-29: two reports in a row are two consecutive official reports. Any other result in between starts the count again. The report of a deviation does not count, and a cycle that is declared ended without a result is skipped.
- 2026-12-29: only scoring exports have `estimates.csv`, and the weekly exports never do.
- 2026-12-29: one sentence of the published report is corrected. It said that `v2` should change little except where `v1` cuts ratings off at 2, but `v2` cuts ratings off at both ends of the scale, and sooner than `v1`. The report says what was corrected and where the first output is.

## After the first output (a602af0)

Both conditions hold, so `METHOD.md` gets the text above. Two of its sentences were made more exact with numbers of the study. After a review it also got the three later decisions on that text, its own meaning of a counted match, the limits of what the study found, and the settings that the study used. The text above is the final one. The README has to name these weak spots beside the outcome:

- The second condition held narrowly at 2,500 usable matches: the check blocked 45 of 681 sound leagues that were ready (6.6%), with an interval from 4.97% to 8.7% against a bar of 5%. With 46 blocked leagues the condition would have failed. The README says this too. Nearly all were in the cells with three groups by rating.
- With courts by own estimates in half of the rounds, the calculation read 8 points too high at 7,500, and 71.5% of the leagues ended in "no large miss found".
- The cells that did not recover, were not settled or were not precise, as the report names them.
