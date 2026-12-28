# Plan: Publish no interval on fewer than 30 dates, and still decide on it (issue #63)

Risk tier: High. The change alters which numbers every report publishes and how a cycle's decision is recorded, and a miss would publish the result of a single match, which cannot be taken back.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:systematic-debugging`: invoke if a test fails for a reason that this plan does not name. `dataviz`: not applicable, because no figure changes its form. Django, React, Expo, email, Sentry and the others: not applicable, because this is a command-line Python package.

Commits are signed off (`git commit -s`). The pull request says "Closes #63".

## Decisions of the maintainer

- 2026-12-28: a report gives no end of an interval for matches on fewer than 30 dates. The criteria of a candidate and the private alarm of monitoring still use the interval from 4 dates on. The report then gives the results of the criteria and says that the ends are withheld.
- 2026-12-28: this plan is approved.
- 2026-12-28: the workflow may commit on the branch of this issue, push it and open the pull request. It never merges.
- 2026-12-28: candidates are still judged from 4 dates on, and `METHOD.md` states openly that a published pass or fail can, rarely, settle the result of a single match.

## What was measured

Accuracy, with the public mean, the seed, the line-ups and the dates known to the reader, one match on the last date, and a favourite that wins 65%. For many invented seasons, the script looks for pairs with the same published mean and ends (both intervals, 4 decimals). "Differs" is how often the single match differs between two such seasons, as a share of how often it differs by chance: 0 means that the published numbers settle it, and 1 that they tell nothing about it. It gives the issue's own figures again on the splits with a given mean (8, 8, 8 and 1 matches: 23 of 23 pairs settle it for the date interval; 5, 5, 5, 5 and 1: 60 of 60, and 201 of 203 for the two-way interval).

| Matches on each other date | Line-ups | 10 dates | 15 | 20 | 25 | 30 | 40 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | one foursome per date | 0.05 | 0.13 | 0.44 | 0.63 | 0.79 | 0.90 |
| 8 | one foursome per date | 0.15 | 0.70 | 0.86 | 0.92 | 0.96 | 0.99 |
| 3 | changing within a date | 0.18 | 0.47 | 0.80 | 0.91 | 0.88 | 1.04 |
| 8 | changing within a date | 0.47 | 1.26 | 0.93 | 1.01 | 1.10 | 0.99 |

The error is 0.01 to 0.04 in the first three rows, but for 25 and 40 dates in the third (0.09 and 0.10). In the last row it is 0.05 to 0.22.

- **Larger dates do not close it.** With 20 matches on each other date and one foursome per date: 0.00 at 4 and 6 dates, 0.16 at 8, 0.74 at 12.
- **Rounding does not close it.** With 2 decimals, 6 dates of 20 matches still gave 0.23, and leaving out the date interval as well gave 0.83.
- **Several systems together tell more.** The accuracies of two systems, whose favourites differ in 20% of the matches, settled the match at 12 dates (0.00, against 0.16 for one system). At 20 and 30 dates too few seasons agreed to say.
- **Uneven dates (1 to 24 matches):** 0.00 at 10 dates. At 30 dates there were 30 pairs for one foursome per date, which showed no lean (1.25, error 0.18), and 8 pairs for changing line-ups. Those, and the pairs at 20 and 40 dates, are too few to say.
- **The results of the criteria alone, with no end shown:** the share of invented seasons in which they settled the single match, for a reader who knows the mean, the seed, the line-ups and the chances. It was 3.4% to 4.9% at 4 dates, 0.5% to 1.1% at 6, 0.4% to 1.4% at 8, 0% to 1.0% at 12, at most 0.02% at 20, and none was found at 29. One foursome per date, 3 or 8 matches on each other date (8 only at 4 and 6 dates, 3 only at 29), the same two chances for every match (locked 0.6, candidate 0.65 or 0.7), 60,000 seasons for each case. A season counts as settled only when at least 10 seasons share its public results and all agree on the match, so these are estimates.

So 30 dates is a limit chosen on measurements, and not a proof. `METHOD.md` says so.

Why not the other ways: a minimum of 20 matches on each date does not close it, and it would take most intervals away in play with many small dates. No interval at all below 30 dates would stop a candidate from shipping in a cycle at one club. The scored test of the first evaluation had 285 matches on 11 dates.

## Acceptance criteria

1. No public file (`report.md`, the CSV files, the figures with their descriptions, `score.json`, the PDF, and the later entry of the changelog) has an end of a two-way or a date interval for matches on fewer than 30 dates. The mean and the count stay.
2. On 30 dates or more, every number stays the same to the last digit.
3. The criteria, their sentences and the outcome are the same as before for every cycle, also on 4 to 29 dates. On 3 dates or fewer a criterion that needs an interval still does not pass.
4. When a criterion was decided on an interval that is not shown, the report says so and gives the reason, and `score.json` has `numbers_withheld`. A damaged or inconsistent `score.json` is still refused.
5. The private monitoring, its alarm and its records stay the same.
6. The offer of the team weight stays the same. The report shows the ends of the repeated fit only on 30 dates or more.
7. A new test makes the attack of the issue on the public files, on 4 to 12 dates. With the limit switched back to 4 dates it finds the real result, and with the limit it finds nothing. It fails on `main`.
8. `METHOD.md` has the rule with its reason, the measured numbers and what stays open. `cycles/README.md` agrees with it, and so does every text of a report.
9. The published reports in `reports/` do not change.

## Design

Two limits, with two names, in `intervals.py`:

- `SINGLE_DATES = 3` stays as it is, inside `_in_order`: no interval is worked out at all.
- `LEAST_SHOWN_DATES = 30` is new: on fewer dates an interval may decide, and no public number may come from it.

The safe case is the default. `rows.estimate` and `rows.by_date` give None for an interval on fewer than 30 dates, unless the caller passes the keyword `private=True`. Both refuse another number of values than of matches on any dates. So a table that nobody thought of hides its ends. Only two places ask for the private interval: monitoring, and the deciding intervals of the comparison.

## Files that change

- `src/open_evaluation/intervals.py`: the constant, its comment, and a small function that says whether the matches are on enough dates to show their interval. The two interval functions do not change, so parity stays.
- `src/open_evaluation/rows.py`: `estimate` and `by_date` as above. `Comparison` gets `deciding`, the two-way intervals of the differences in Brier score and log loss as the criteria need them, and a property that says that the ends are hidden: a deciding interval is there and `differences` does not show it. It is a plain field, because the report needs it after `shown()`. `shown()` takes `deciding` out, because a report must never read it. Docstrings.
- `src/open_evaluation/score.py`: `_deciding_intervals` splits. `_decide` reads `comparison.deciding`. `score.json` gets the shown intervals only, and `numbers_withheld` is true when the comparison is withheld or its ends are hidden. The implementer checks where `shown()` is called, so that the decision is made on the full comparison and the report never holds `deciding`. If the report needs the property after `shown()`, it becomes a plain field.
- `src/open_evaluation/score_record.py`: the docstrings of `ScoredCriterion` and `ScoreRecord`. The rule of `numbers_withheld` already allows both results without an interval.
- `src/open_evaluation/monitor.py`, and `bin_rows` in `information.py`: the private interval for monitoring, and the shown one for a report.
- `src/open_evaluation/lopsided_teams.py`: `_two_way` and `_dates` of the repeated fit give None on fewer than 30 dates (`WeightFit.dates`). The fitted value stays. The CSV says why the ends are missing without the word `too few dates`, which stays for "no fit". The module docstring.
- `src/open_evaluation/report_numbers.py`: `FEW_DATES` has the new limit and reason: fewer than 30 dates, because the ends could give away the results of single matches.
- `src/open_evaluation/cycle_report.py`: one function chooses the sentence on the candidate's intervals (shown, hidden, or none worked out on 3 dates or fewer), for the part on the criteria and the part on the candidate's numbers. When the ends are hidden: the criteria were judged on the two-way interval all the same, its ends are withheld, and why. On 3 dates or fewer: no interval was worked out, and a criterion that needs one does not pass. A deviation run has no result sentence, so it says only that the ends are withheld. The text against Elo says that the matches are on too few dates to show an interval, and makes no statement on which predicted better, because that would tell the sign of a hidden end. Figures already take None, and their captions, the text beside them and the changelog announce intervals only when there is one.
- `src/open_evaluation/changelog.py`: the text for `numbers_withheld` has to be true for both causes. The point estimates are public in `differences.csv` when only the ends are hidden, so it must not say that all numbers are withheld in that case.
- `src/open_evaluation/rating_gap.py`: no change in code. No report uses it yet, and it needs 2,500 matches for a verdict. A comment says that a report which shows its interval must follow the limit.
- `METHOD.md`: section 7 (the rule, the reason, the measured numbers in short, what stays open, and that the criteria and the alarm use the hidden interval), section 9 (the sentence on withheld ends), section 12 (the alarm uses the interval from 4 dates on), and "Limitations first" (a reader cannot check a criterion from the report when its ends are hidden, and 30 dates is no proof).
- `cycles/README.md`: `criteria`, `numbers_withheld`, the blank cells of the CSV files and the repeated fit. `RUNBOOK.md` and `README.md` only where they become wrong.
- Tests: see Proof.

## Order of work

1. The attack test of criterion 7, committed alone and red.
2. `intervals.py` and `rows.py` with unit tests at 3, 4, 29 and 30 dates, and the deciding intervals through `score.py` and `score.json`. The attack test turns green for the tables and `score.json`.
3. Monitoring and the repeated fit.
4. The texts: report, changelog, `cycles/README.md`, `METHOD.md`.
5. The full gate, then the live drive.

## Risks

- **An end that reaches a public file by another way.** This is the riskiest part, because the decision still has the numbers. The test plants a cycle on 4 to 29 dates and looks for both deciding ends, unrounded and rounded, in every public file and in the output of `score`.
- **What a result of a criterion tells.** That a criterion passed says on which side of a bar one hidden end is. On few dates this alone can, rarely, settle the result of a single match (the measurements above). The maintainer accepts it, and `METHOD.md` states it openly with the numbers.
- **The decision changes by accident.** If `_decide` read the shown interval, a cycle on few dates would silently fail its candidate. The stand-in cycle is on about 11 dates, so a test has to fix its decision to that of `main`.
- **Existing tests expect ends on few dates.** They are changed only where they are about the old rule. Tests of another matter that need intervals get data on 30 dates or the private call, and keep what they assert. The attack tests that switch the rule off (`SINGLE_DATES` set to 1) have to switch both limits off, and still have to find their leak then. The implementer lists each changed test with the reason.
- **Fewer intervals in practice.** A month has an interval only when matches were scored on 30 of its days, so almost never. A cycle of one club that plays weekly has none in its report.
- Not done: other metrics than accuracy in the measurement, a private seed (nobody could repeat the numbers), and a change of the bootstrap (it is that of the first evaluation).

## Proof

| Criterion | Test |
| --- | --- |
| 1, 7 | New `tests/test_intervals_on_few_dates_public.py`: publishes cycles with 8, 8, 8 and 1 matches, 5, 5, 5, 5 and 1, 7 dates and 12 dates, each with a result of 0 and of 1 for the single match, and makes the attack on every interval of the public files. With the limit switched off it finds the real result on 4 and 5 dates. `tests/test_decision_on_few_dates.py` looks for the deciding ends in every public file and in the changelog |
| 2 | `tests/test_rows.py`: on 30 dates both intervals are those of the interval functions, and on 29 there is none. `tests/test_parity.py` stays as it is. `tests/test_rows_parity.py` switches the limit back to 4 dates, because the scored matches of the stand-in are on 11 dates; its numbers stay |
| 3, 4 | New `tests/test_decision_on_few_dates.py`: the same decision on 4 to 29 dates as from the interval functions, for a pass and for a fail; `numbers_withheld` in `score.json`; none of it on 30 dates. `tests/test_criteria.py` stays as it is |
| 5 | `tests/test_monitor_checkpoints.py` and `tests/test_monitor.py` keep their numbers |
| 6 | `tests/test_weight_fit.py` keeps its numbers. `tests/test_lopsided_teams.py`: the repeated fit on 29 and on 30 dates |
| 8 | The tests of the texts, with one for the hidden ends in a locked run, in a deviation run and in the changelog |
| 9 | `git diff --stat origin/main -- reports` is empty |

The gate, from `.github/workflows/ci.yml`: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest`, `uv run python tests/stand_in_cycle.py --out <folder>`, `uv run open-eval check-cycles --repo . --base origin/main` and `uv run open-eval check-terms --repo . --require-list`. The parts do not depend on each other, so they run at the same time.

The live drive: the stand-in cycle (about 11 dates), reading `report.md`, the CSV files and `score.json` for ends of intervals. Then a cycle with a candidate on 4 to 29 dates that passes and one that fails, and one on 30 dates or more that shows its intervals. The failure path: a `score.json` that has both `numbers_withheld` and an interval is refused.

Measured on `main` (b064753): all 7,187 tests pass, and so do the lint, the wording check and the stand-in cycle.
