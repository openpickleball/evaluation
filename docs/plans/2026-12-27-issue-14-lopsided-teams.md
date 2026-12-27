# Plan: lopsided teams in the report on `team-weight` (issue #14, third of five pull requests)

Risk tier: High. It publishes numbers from real matches, and a wrong one could give away the results of a few.

Approval: this run is autonomous. The maintainer has not separately approved this plan. Commits and pull requests say "Refs #14". Domain skills: `superpowers:test-driven-development`: invoke. Nothing else applies.

**Goal:** the report of a cycle with the candidate `team-weight` shows how lopsided teams did against both predictions, by how lopsided they were, and the fit of `w` repeated on the scoring export, next to the value of the plan.

## Who decided what

- **The maintainer, on 2026-12-27:** the new bullet in section 11 of `METHOD.md`, word for word. No other text there changes.
- **The coordinating session:** the privacy rule holds together with every other number of the report and reuses the search of the segments; planted small groups attack it; the plan's value and the repeated one stand side by side and the plan's is never replaced; the text says why they can differ, that the interval is no criterion, and has the two warnings of the private result; the part appears for `team-weight` only and says when it cannot be made; every other report stays byte for byte the same.
- Everything else here is a reading of the session that wrote this.

## The bins

- **Matches:** the scored ones that both sides predicted.
- **Gap of a team:** the difference between its partners' ratings, as the locked release has them just before the match in the match's format, unrounded. A new player has the default rating. **Lopsided:** the team with the larger gap. Two gaps within 1e-9 are equal, because the same change to both partners can move their difference in the last digit.
- **Bin:** the larger gap less the smaller one, times 2.9 and divided by the release's side-out scale: below 0.5, 0.5 to below 1.0, 1.0 and above.
- **Residual:** the lopsided team's actual share of the points minus its expected share. For each bin and side: the mean, with the two-way and the date interval of section 7. The bin is the same for both sides.
- With counts only for the candidate (section 7), or too few matches that both predicted, the bins have counts only and the text says why.

## What the bins can give away

The rules are those of the segments (`segment_groups.py`, `few_sums.gives_a_few`, `with_dates`). They need one more quantity, because no segment has a result in points: **the share of the points that team A won**. A reader is taken to know every expected share. That is stricter than needed, and it makes every published mean of a point-share bias a sum of actual shares with factors 1 and -1. The rows that are already there:

- the favourite-side bias of the locked release, the defaults and the candidate, each on its matches in the table of the baselines and in the comparison
- the same bias by match type, for the types that are shown
- the bias against the exact share of a game
- every bin of the point-share table, whatever its size
- each of these for single dates, where the ends of a date interval on 2 or 3 dates give them

The implementer lists every use of a point share in what is published and says in the code why any is left out. Added during the work, every published number of a report and whether it has an actual share of the points. `lopsided_teams._share_rows` makes the rows.

| Where | Number | Made by | Row |
| --- | --- | --- | --- |
| `rows.csv`, the baselines and "Favourite-side bias" | Bias of the locked release and of the defaults on the matches in common, or of the locked release alone on all scored ones when the defaults get counts only | `rows.build_table` | Yes |
| `rows.csv`, the comparison | Bias of the locked release and of the candidate on what both predicted | `rows.compare_candidate` | Yes. With counts only there is no such number, and no bin either |
| `information.csv`, by match type | Bias of the locked release, for the types that are shown | `information._match_types` | Yes |
| `information.csv`, the exact share | Bias against the exact share, on all scored matches | `information._exact_share` | Yes. It is also a sum of the bins below, so leaving it out would change no answer |
| `point-share.csv` | Mean actual share of each bin, at any size | `information._reliability`, `bin_rows` | Yes |
| All of these | The ends of the date intervals on 2 or 3 dates | `intervals.date_interval` | Yes, one for each date |
| `rows.csv` | Mean absolute error of the share | `rows.engine_values` | No. The factor of a match is 1 or -1 by whether team A did better than expected, and only who knows the result knows it |
| `rows.csv` | Mean squared error of the share | `rows.engine_values` | No. It has the square of each share. The difference of two sides loses that, and then the factor of a match is twice the difference of its two expected shares. See the limits below |
| `lopsided-teams.csv` | The repeated fit and its intervals | `weight_fit.fit_weight` | No. It is a quotient of sums in which each match has another factor, and on 3 dates or fewer it has no date interval |
| `point-share.csv` | Mean expected share of each bin | `information._reliability` | No actual share. A reader is taken to know it |
| `rows.csv`, `differences.csv`, `information.csv`, `segments.csv`, `reliability.csv`, both figures, `score.json` with its criteria | Brier score, log loss, accuracy, chances and shares of wins | `rows`, `information`, `segments`, `play_checks`, `cycle_figures`, `score_record` | No. They are made from who won. No month, experience group, club, band or comparison with no burn-in has a share of the points |
| `rating-shifts.csv`, settling, stability, `change-caps.csv` | Ratings and settings | `rating_shifts`, `stability`, `candidate_caps` | No |
| `chains.csv`, the plain counts, the monitoring part | Counts, dates and whether an alarm went off | `play_checks`, `monitoring_report` | No |

The counts need nothing of their own. The matches that only one side predicted, those with equal gaps and those of a hidden bin are in the rows of the older numbers and not in the rows of the bins. So when they are 1 to 19 together, the search finds them as what is left. The expected shares need no rows either: each published one has the factor of the actual share of its match, so a sum that leaves those of a few leaves their actual ones too.

Match type, club, band, month and win numbers are in other quantities: errors, wins and chances. Differences of squared share errors have no row, as the Brier scores of two sides have none for the segments.

Limits, stated after the review and without a guard in the code:

- **Differences of squared share errors.** The reason to leave them out holds only while the two predictions differ by different amounts from match to match. When they differ by one same amount toward the lopsided team, or away from it, in every match of a shown bin, and in no other match but a few, the bin cancels and the sum gives those few. When they differ in no match but a few, the difference gives those few without the bins too.
- **Four dates or more.** As everywhere in the reports, single dates are searched on up to 3 dates (`SINGLE_DATES`). On 4 or more an end of a date interval is a mix of dates that can rest on fewer than 20 matches. The search does not cover this.

Within these limits, a bin is shown only when its rows give nothing away of 1 to 19 matches, alone or together with the rows above and those of the bins already shown. The largest bin comes first, and the first of equal ones. The bins are the last to be shown, so no other number of the report changes or gives way. Who won never decides it. The equal gaps are a count and nothing else. When a bin is left out, no total or mean over all bins is given.

## The repeated fit

- `weight_fit.py` gets a way to fit without the other K values. The fit is on the matches of the scoring export dated on or before the plan's `cutoff`, with the settings of the release that runs, by the same rule.
- The table shows the plan's value and the repeated fit side by side: for the plan its value, its cutoff and data version; for the repeat its fit, both intervals and the number of matches. The plan does not publish its interval or its number of matches, and the score cannot read the private result, so the report says that they are not published.
- The text says that the two can differ because matches are added, corrected or voided after the fit, and when the value was fitted with another release than the one of the report. Changed after the review: this has no condition, because `built_on` can be brought up to date without a new fit, so the code cannot know the release of the fit. `plan.md` names it. The report's candidate always has the plan's value.
- It does not say whether the repeat would offer a value. It says that neither interval is a criterion and that this decides nothing about the ship. It has the look-alike warning and the one on the rate of mistakes, from one place that the private result uses too.
- Without a fit (fewer than 400 matches, losses that point to no weight, the best weight at an end of the grid, one date) it says which, with no interval. An error of the fit is shown as "could not be repeated", and the report goes on.
- Added after the review: a cutoff on or after the first day of the window gives no fit, and the part says so. The validation of a plan does not check this.
- On at most 3 dates a date interval can show the value of one date, so it is left out there.

## Where it stands

`src/open_evaluation/lopsided_teams.py` builds a `Section` with the title "Lopsided teams" and the file `lopsided-teams.csv`. `candidate_sections.py` gets a separate mapping from the name of an in-repository candidate to its own part, which comes after the parts of the rule. `BUILDERS` and `DESCRIPTIONS` stay as they are. The numbers name their matches with `publishes`.

The text explains the residual first: above zero, the lopsided team did better than predicted. It says that a residual of the locked release that is below zero and falls from bin to bin is what a heavier weaker player would look like, and that other causes can look the same. It states this as a reading aid for any result, not as a finding.

## Acceptance criteria

1. `METHOD.md` changes by the approved bullet only, word for word.
2. The numbers agree with a calculation by hand: gaps, the lopsided team in place A and in place B, the edges 0.5 and 1.0 (each lower edge inclusive), equal gaps, new players, both sides, another side-out scale than 1.
3. Swapping the sides, the sign, the teams, the release that gives the ratings, or ratings after the match fails a test.
4. An attack on the published files alone, with planted small groups by match type, date, share bin, favourite and declined matches, finds no sum of the rows above over 1 to 19 matches. It takes single dates on up to 3 dates, and no differences of squared errors, as the limits say. With the withholding switched off the same attack finds them. The attack reads the files by the definitions in `METHOD.md` and does not use the code of the part.
5. The equal gaps, the hidden bins and the total give no result by subtraction of the rows above.
6. The repeated fit equals the fit of the command on the same matches. With a corrected match before the cutoff it differs, the plan's value stays, and both are shown. Matches after the cutoff change nothing.
7. Every way in which a part cannot be made has a test: counts only, too few in a bin, withheld, each reason for no fit, an error of the fit.
8. A cycle with `team-weight` goes through check, lock and score in a temporary repository with this part. Every report without this candidate is byte for byte the same as before.
9. No code of a player, match or club is in the part, the file or an error.
10. No assertion or test case on main changes.
11. The new tests take under about 30 seconds of processor time.

## Files that change

New: `src/open_evaluation/lopsided_teams.py`, tests for it. Added during the work: `tests/lopsided_data.py` and three files of tests. Changed: `candidate_sections.py`, `segment_groups.py` (the ratings of each player before a match, from which the mean of the bands is made as before), `weight_fit.py`, `fit_command.py` (the shared warnings), `METHOD.md`, `cycles/README.md` (the files and parts of a report), `RUNBOOK.md` and `README.md` where they list the parts.

## Proof

Tests as above. Planted faults on copies beside an unchanged control: each swap of criterion 3, a missing row for each kind of published share, the smallest bin first, a strict edge in place of an inclusive one, the cutoff not applied, the plan's value replaced, the part shown for another candidate. A comparison of the reports of the existing test cycles made by main and by this branch, byte for byte.

After the review one line of a frozen test was deleted: `assert "another release" not in section.body` in `test_the_plan_and_the_repeated_fit_stand_side_by_side`. The maintainer approved this on 2026-12-27. The line tested the old rule, that another release is named as a cause only when one runs. The part now always names it, because the code cannot know the release of the fit, so the line and the new sentence cannot both hold. `test_every_cause_of_a_difference_is_named_whatever_release_runs` tests the new sentence. The edited test file with the production code of `d8a5097`, from before the fix, fails there (cut):

```text
E       assert "The two can differ, because matches can be added, corrected or voided after the plan's fit. They can also differ when the value was fitted with another release than the one of this report. `plan.md` names the release of the fit." in 'This part shows how lopsided teams did against both predictions. ...'
FAILED tests/test_lopsided_teams.py::test_every_cause_of_a_difference_is_named_whatever_release_runs
4 failed, 60 passed
```

The other three are the tests of the cutoff in the window (two cases) and of the wording, which that code fails too.
