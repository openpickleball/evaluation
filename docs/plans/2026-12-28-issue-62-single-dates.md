# Plan: Stop date intervals from giving away the result of a single match (issue #62)

Risk tier: High. The change alters which numbers every report publishes, touches more than a few files, and a miss would publish the result of a single match, which cannot be taken back.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:systematic-debugging`: invoke if a test fails for a reason that this plan does not name. `dataviz`: not applicable, because no figure changes its form. Django, React, Expo, email, Sentry and the others: not applicable, because this is a command-line Python package.

Commits are signed off (`git commit -s`). The pull request says "Closes #62".

## The cause and the decision

On 2 or 3 dates, the ends of a date interval are the means of single dates (`SINGLE_DATES` in `intervals.py`). Today the interval is published all the same, and each table has to guard itself by adding a row for each date (`with_dates`). Some tables do, and some do not.

**Only the date interval gives way, and always:** matches on 3 dates or fewer get no date interval, in any table, whatever the size of each date. The mean, its count and its two-way interval stay. So no table can forget the guard, and `with_dates` has nothing left to guard and goes.

Why not the other ways:

- Withholding the whole row is not possible for the scored set itself, because the baseline table is required. It would also hide a sound mean because of an interval that says almost nothing on so few dates.
- Leaving the interval out only when a date has fewer than 20 matches would keep the single dates of the others in every search, and each table would again need its own guard.

**The two-way interval has the same gap in one case.** When the same four players are in every match, the players' part of each resample is zero, and what is left is the date interval. `test_two_dates_by_hand` already shows it. So `two_way_interval` gives none either when the matches are on 3 dates or fewer and every match has the same players. In all other cases it stays as it is.

## Decisions of the maintainer

- 2026-12-28: this plan is approved, with the rule for the date interval and the one for the two-way interval.

## Acceptance criteria

1. The example of the issue gives nothing away: with 1 scored match on 2026-07-01 and 20 on 2026-07-02, no public file has the mean of either date for July.
2. No number of a report has a date interval when its matches are on 3 dates or fewer, with and without a candidate. On 4 dates or more, every interval stays the same to the last digit.
3. That holds for each table with a date interval: baselines and their differences, the candidate's comparison, match types, experience groups, live against frozen, months, longest break, the exact share, no burn-in, the reliability and point-share bins, the segments and their bins, the lopsided teams and the repeated fit.
4. There is no two-way interval when the matches are on 3 dates or fewer and all have the same players. Every other two-way interval stays the same to the last digit.
5. A group, segment, bin or month is no longer withheld because of its single dates alone. What gives 1 to 19 matches away through counts and means is still withheld, exactly as before.
6. A new test attacks the public files of a cycle without a candidate, and of one with a candidate, with months and match types on 2 and 3 dates. It fails on `main`.
7. A report says why a date interval is missing, and `METHOD.md` has the rule.
8. The published reports in `reports/` do not change.

## Files that change

- `src/open_evaluation/intervals.py`: `date_interval` raises `IntervalError` when there are `SINGLE_DATES` dates or fewer, and `two_way_interval` when there are so few and every match has the same players. The messages say why. The order of the draws does not change. The comment at `SINGLE_DATES` says that this is where the rule is kept.
- `src/open_evaluation/rows.py`: no change in code. `_or_none` turns the error into None. The docstring of `Estimate` names the new cause.
- `src/open_evaluation/weight_fit.py`: `_fit` calls the intervals directly, so a missing one has to become None there. A fit without a two-way interval gets no offer. The reason `one_date` covers it, with its text widened to "one date, or too few dates with the same players". The report of a lopsided team says the same, and its CSV file has the short word `too few dates` for it in place of `one date`. The text that the fit command writes for a plan names the case too.
- `src/open_evaluation/segment_groups.py`, `information.py`, `breaks.py`, `lopsided_teams.py`: `with_dates` goes, and each caller has the plain row. Docstrings that explain single dates go or say the new rule.
- `lopsided_teams.py`: the text "alone with its date interval" goes from the reason for "withheld". The text for a repeated fit without a date interval stays.
- `information_report.py`, `cycle_report.py`, `segments.py`: where a report explains its date intervals, one sentence says that there is none on 3 dates or fewer, because it would show the results of single dates. The sentence is a constant in `report_numbers.py`, and `lopsided_teams.py` has it too.
- `METHOD.md`, section 7: the rule, for both intervals, and the limit that stays (4 dates or more, where an end is a mix of several dates).
- `cycles/README.md`: only if it describes a blank date interval. It does, for the lopsided teams.
- `monitor_record.py`: a comment that names one date as the only cause of a missing interval. `monitor.py` uses `rows.estimate` and `rows.by_date`, so weekly monitoring follows the rule without a change, and its records already allow a missing interval.
- Tests: see Proof.

## Order of work

1. The attack test of criterion 6, committed alone and red.
2. `intervals.py` and `weight_fit.py`, with unit tests for 2, 3 and 4 dates and for the same four players. The attack test turns green but for one check: a group by longest break is still withheld for its dates, and the test wants a number in every table.
3. `with_dates` goes, with the tests that expect the old withholding. Now the attack test is green.
4. The texts of the reports and `METHOD.md`.
5. The full gate, then the live drive.

## Risks

- **More is shown than before.** Removing `with_dates` lifts some withholding, so this is the riskiest step. It is sound only if no single-date number is left anywhere. The attack tests (`test_segments_apart`, `test_breaks_apart`, `test_lopsided_apart`) must therefore read from the published result whether there is an interval, and add the single dates when there is one. They must not just drop them. In `test_segments_apart` and `test_lopsided_apart` the single dates of the older tables used to count as known. They count as new now, so an interval that gives a small date fails the test whatever table it is in. Each of the three also runs once with the rule switched off, and has to find a leak then.
- **An interval that reaches a public file by another way.** The implementer lists every caller of both functions and names each in the hand-over.
- **The study `team-weight` uses the same fit.** Its smallest league has 400 matches. The implementer checks that each of its leagues is on more than 3 dates, so that its published numbers stay.
- **A criterion without a two-way interval.** `criteria.py` already takes None as not passed. That can now happen for a cycle whose 20 or more matches are all of the same four players on 3 dates or fewer.
- Not done: an interval on 4 dates or more (out of scope in the issue), and the observed value of small reliability bins, which `METHOD.md` section 10 accepts openly.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 6 | New `tests/test_single_dates_public.py`: builds the cycles, writes the public files with the code of the report, and looks in every numeric cell for the mean of a date with 1 to 19 matches. The chances differ from match to match, so that no such mean turns up by chance. The example of the issue is one case |
| 2, 4 | `tests/test_intervals.py`: 2 and 3 dates give none, 4 dates give the present numbers, and the same four players give no two-way interval. `test_two_dates_by_hand` becomes this test |
| 3 | A case in the new test for each table, and a check that every estimate and bin on 3 dates or fewer has no date interval |
| 5 | `tests/test_date_ends.py`, `tests/test_breaks.py`, `tests/test_lopsided_teams.py`: the cases that were withheld only for their dates are shown now, without a date interval |
| 7 | The report texts, in the existing tests of each part |
| 8 | `git diff --stat origin/main -- reports` is empty |

The live drive: the whole stand-in cycle of the README, and one cycle without a candidate as in the issue's example, reading `information.csv` and the report.

Measured on `main` (e248fb0), on invented matches with a script outside the repository:

- A month with 1 match on one date and 20 on another: accuracy interval 0.0 to 0.8, and Brier score 0.17 to 0.49. The one match was lost by the favourite, and its score is 0.49.
- A match type with 30, 20 and 2 matches on three dates: accuracy interval 0.5 to 0.8. The two matches have 0.5. So the gap in the table by match type is real.
- **A third gap, not in the issue:** a scored set of 31 matches on two dates (30 and 1). The baseline table, the experience groups and the month all give the one match.
- Two-way interval, the same four players, dates of 1 and 20 matches: both ends are the values of single dates to six decimals. The same with 30, 20 and 2. With a pool of eight players, or on four dates, they are not.

Measured on a throwaway copy with both rules and without `with_dates`: of 1,577 tests in the 71 files that touch these parts, 25 fail. They are in `test_date_ends`, `test_segments_apart`, `test_breaks_apart`, `test_lopsided_apart`, `test_lopsided_teams`, `test_breaks`, `test_intervals` and `test_information`, and by their names they are about the old rule. The implementer confirms that for each one before changing it.
