# Plan: Stop date intervals from giving away the result of a single match (issue #62)

Risk tier: High. The change alters which numbers every report publishes, touches more than a few files, and a miss would publish the result of a single match, which cannot be taken back.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:systematic-debugging`: invoke if a test fails for a reason that this plan does not name. `dataviz`: not applicable, because no figure changes its form. Django, React, Expo, email, Sentry and the others: not applicable, because this is a command-line Python package.

Commits are signed off (`git commit -s`). The pull request says "Closes #62".

## The cause and the decision

On 2 or 3 dates, the ends of a date interval are the means of single dates (`SINGLE_DATES` in `intervals.py`). Today the interval is published all the same, and each table has to guard itself by adding a row for each date (`with_dates`). Some tables do, and some do not.

**Both intervals give way, and always:** matches on 3 dates or fewer get no interval, in any table, whoever played and whatever the size of each date. The mean and its count stay. So no table can forget the guard, and `with_dates` has nothing left to guard and goes.

Why not the other ways:

- Withholding the whole row is not possible for the scored set itself, because the baseline table is required. It would also hide a sound mean because of an interval that says almost nothing on so few dates.
- Leaving the interval out only when a date has fewer than 20 matches would keep the single dates of the others in every search, and each table would again need its own guard.

**The two-way interval has the same gap.** The seed is public and the line-ups are known, so a reader can draw the resamples again. On 2 or 3 dates few sums are left to solve, and the ends give them.

**The first version of this rule was wrong.** It refused a two-way interval only when the same four players were in every match, and called that the one case. The five finders of the first review round all found the hole: with a fixed foursome for each date, or one substitute, the players' part no longer cancels, but it is still known. On 2 dates the ends are the mean and a known factor times the sum of the small date. On 3 dates (30, 20 and 1 matches), trying every split of the wins against the two ends gave the result of the one match back 6 of 6 times. It was a step back from `main` as well, because `main` withholds such a month, band, bin or group in a cycle with a candidate, and that version showed it.

## Decisions of the maintainer

- 2026-12-28: this plan is approved, with the rule for the date interval and the one for the two-way interval.
- 2026-12-28, after the first review round: matches on 3 dates or fewer get neither interval, whoever played. This replaces the special case for the same four players.
- 2026-12-28: one assertion of the frozen test `tests/test_single_dates_public.py` may be rewritten, and its test renamed to `test_the_lopsided_teams_have_no_interval_on_three_dates`. The last line of that test wanted a two-way interval on 3 dates, as the first version of the rule did. It now says that no bin has one. The rest of the file stays, and it is frozen again from there on.
- 2026-12-28, after the review of the fixes: the limit on 4 dates or more is stated openly in `METHOD.md`, section 7, and decided in [issue #63](https://github.com/openpickleball/evaluation/issues/63). Small invented sets of 4 to 6 dates nearly always gave the result of a date with one match.

## Acceptance criteria

1. The example of the issue gives nothing away: with 1 scored match on 2026-07-01 and 20 on 2026-07-02, no public file has the mean of either date for July.
2. No number of a report has an interval of either kind when its matches are on 3 dates or fewer, with and without a candidate. On 4 dates or more, every interval stays the same to the last digit.
3. That holds for each table with intervals: baselines and their differences, the candidate's comparison, match types, experience groups, live against frozen, months, longest break, the exact share, no burn-in, the reliability and point-share bins, the segments and their bins, the lopsided teams and the repeated fit.
4. From the public files, `report.md` and `score.json`, nobody can work out the result of a small date, for a fixed foursome on each date, for a substitute on the small date and for a substitute in one match. A criterion that needs an interval does not pass on 3 dates or fewer.
5. A group, segment, bin or month is no longer withheld because of its single dates alone, because neither interval is there to give them. What gives 1 to 19 matches away through counts and means is still withheld, exactly as before.
6. A new test attacks the public files of a cycle without a candidate, and of one with a candidate, with months and match types on 2 and 3 dates. It fails on `main`.
7. A report says why an interval is missing, near each table that can lack one, and gives too few dates as the reason and not too few matches. And `METHOD.md` has the rule.
8. The published reports in `reports/` do not change.

## Files that change

- `src/open_evaluation/intervals.py`: `_in_order`, through which both functions go, raises `IntervalError` when there are `SINGLE_DATES` dates or fewer. The message says why. The order of the draws does not change. The comment at `SINGLE_DATES` says that this is where the rule is kept.
- `src/open_evaluation/rows.py`: no change in code. `_or_none` turns the error into None. The docstring of `Estimate` names the new cause.
- `src/open_evaluation/weight_fit.py`: `_fit` calls the intervals directly, so it makes none on `SINGLE_DATES` dates or fewer. It looks at the number of dates and catches nothing, so another error still shows. Such a fit gets no offer. The reason `one_date` covers it, and its text says "on 3 dates or fewer". The report of a lopsided team says the same, and its CSV file has the short word `too few dates` for it in place of `one date`. The text that the fit command writes for a plan names the case too.
- `src/open_evaluation/segment_groups.py`, `information.py`, `breaks.py`, `lopsided_teams.py`: `with_dates` goes, and each caller has the plain row. Docstrings that explain single dates go or say the new rule.
- `lopsided_teams.py`: the text "alone with its date interval" goes from the reason for "withheld". The property and the text for a repeated fit that lacks only its date interval go, because that can no longer happen.
- `information_report.py`, `cycle_report.py`, `segments.py`: where a report explains its intervals, one sentence says that there is none on 3 dates or fewer, because its ends would show the results of single dates. The parts on the criteria and on the favourite-side bias have it too. The sentence is a constant in `report_numbers.py`, and `lopsided_teams.py` has it too.
- `METHOD.md`, section 7: the rule, for both intervals, and the limit that stays (4 dates or more, where an end is a mix of several dates).
- `cycles/README.md`: only if it describes a blank date interval. It does, for the lopsided teams. Its row on `criteria` in `score.json` says when an interval is `null`: when the matches that both sides predicted are on 3 dates or fewer.
- `cycle_report.py`, the comparison with Elo in plain language: too few dates, and not too few matches. When some scored matches were declined, it speaks of the matches compared and not of the scored ones.
- `changelog.py`: the reason beside a criterion without an interval. It names the matches that both sides predicted, because the scored ones can be on more dates when the candidate declined some. `criteria.py`: a docstring.
- `rating_gap.py`: no change. It calls `two_way_interval` too, and already takes an `IntervalError` as no interval.
- `monitor_record.py`: a comment that names one date as the only cause of a missing interval. `monitor.py` uses `rows.estimate` and `rows.by_date`, so weekly monitoring follows the rule without a change, and its records already allow a missing interval.
- Tests: see Proof.

## Order of work

1. The attack test of criterion 6, committed alone and red.
2. `intervals.py` and `weight_fit.py`, with unit tests for 2, 3 and 4 dates. The attack test turns green but for one check: a group by longest break is still withheld for its dates, and the test wants a number in every table.
3. `with_dates` goes, with the tests that expect the old withholding. Now the attack test is green.
4. The texts of the reports and `METHOD.md`.
5. The full gate, then the live drive.
6. After the first review round: the rewritten assertion, `tests/test_two_way_single_dates.py` and `tests/test_too_few_dates_said.py`, each alone and red, and then the code and the texts.

## Risks

- **More is shown than before.** Removing `with_dates` lifts some withholding, so this is the riskiest step. It is sound only if no single-date number is left anywhere. The attack tests (`test_segments_apart`, `test_breaks_apart`, `test_lopsided_apart`) must therefore read from the published result whether there is an interval, and add the single dates when there is one. They must not just drop them. Either interval counts. In `test_segments_apart` and `test_lopsided_apart` the single dates of the older tables used to count as known. They count as new now, so an interval that gives a small date fails the test whatever table it is in. Each of the three also runs once with the rule switched off, and has to find a leak then.
- **An interval that reaches a public file by another way.** The implementer lists every caller of both functions and names each in the hand-over.
- **The study `team-weight` uses the same fit.** Its smallest league has 400 matches. The implementer checks that each of its leagues is on more than 3 dates, so that its published numbers stay.
- **A criterion without a two-way interval.** `criteria.py` already takes None as not passed. That now happens for every cycle whose matches are on 3 dates or fewer, and its candidate does not ship. The alarm of monitoring does not go off on such matches either. `METHOD.md` says both.
- Not done: an interval on 4 dates or more, which can still give the result of a date with one match (out of scope in the issue, and left to [issue #63](https://github.com/openpickleball/evaluation/issues/63)), and the observed value of small reliability bins, which `METHOD.md` section 10 accepts openly.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 6 | New `tests/test_single_dates_public.py`: builds the cycles, writes the public files with the code of the report, and looks in every numeric cell for the mean of a date with 1 to 19 matches. The chances differ from match to match, so that no such mean turns up by chance. The example of the issue is one case |
| 2, 4 | `tests/test_intervals.py`: 1, 2 and 3 dates give none, whoever played, and 4 dates give the present numbers |
| 4 | New `tests/test_two_way_single_dates.py`: takes each result that the matches of the small date can have, works out the ends that fit the public mean, and compares them with every interval in the CSV files, `report.md` and the criteria of `score.json`. It does so for months, match types, rating bands and the scored set, on 2 and 3 dates. With the rule switched off it finds the real result |
| 3 | With all matches on 3 dates and a candidate: `tests/test_single_dates_public.py` checks that no line of any table has a date interval, and that the bins of the lopsided teams have neither kind. New `tests/test_no_interval_in_any_table.py` checks that no line of any table has a two-way interval, and that with the rule switched off each table that can have one has one. Two parts of `information.csv`, `break_total` and `submitting_team`, have no interval even with the rule off. The repeated fit is in `tests/test_weight_fit.py` and `tests/test_lopsided_teams.py`, for both kinds |
| 5 | `tests/test_date_ends.py`, `tests/test_breaks.py`, `tests/test_lopsided_teams.py`: the cases that were withheld only for their dates are shown now, without an interval |
| 7 | The report texts, in the existing tests of each part, `tests/test_too_few_dates_said.py`, and `tests/test_too_few_dates_compared.py` for a cycle with declined matches |
| 8 | `git diff --stat origin/main -- reports` is empty |

The live drive: the whole stand-in cycle of the README, and one cycle without a candidate as in the issue's example, reading `information.csv` and the report.

Measured on `main` (e248fb0), on invented matches with a script outside the repository:

- A month with 1 match on one date and 20 on another: accuracy interval 0.0 to 0.8, and Brier score 0.17 to 0.49. The one match was lost by the favourite, and its score is 0.49.
- A match type with 30, 20 and 2 matches on three dates: accuracy interval 0.5 to 0.8. The two matches have 0.5. So the gap in the table by match type is real.
- **A third gap, not in the issue:** a scored set of 31 matches on two dates (30 and 1). The baseline table, the experience groups and the month all give the one match.
- Two-way interval, the same four players, dates of 1 and 20 matches: both ends are the values of single dates to six decimals. The same with 30, 20 and 2. With a pool of eight players, or on four dates, they are not. This was read as safe, and it is not: see "The first version of this rule was wrong".

The rewritten `tests/test_single_dates_public.py` still catches the defect of `main`. In a `git archive` of the merge base e248fb0 with only that file added:

```
$ PYTHONPATH=$PWD/src python -m pytest -q -n 8 tests/test_single_dates_public.py
first extra item: "information.csv by_date_high ['month', '2027-04', 'Locked release', 'brier']: 2027-04, 2027-04-05, locked brier, mean"
FAILED ...::test_the_lopsided_teams_have_no_interval_on_three_dates
13 failed, 1 passed in 8.64s
```

The one that passes is the month with a candidate, which `main` withholds.

Measured on a throwaway copy with both rules and without `with_dates`: of 1,577 tests in the 71 files that touch these parts, 25 fail. They are in `test_date_ends`, `test_segments_apart`, `test_breaks_apart`, `test_lopsided_apart`, `test_lopsided_teams`, `test_breaks`, `test_intervals` and `test_information`, and by their names they are about the old rule. The implementer confirms that for each one before changing it.
