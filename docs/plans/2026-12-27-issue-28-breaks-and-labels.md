# Plan: prediction error after a break, and a rule for label-only changes (issue #28)

Risk tier: High. It publishes numbers from real matches, and a wrong one could give away the results of a few. It also changes the release rules, and it keeps a private file for longer than the exports.

Domain skills: `superpowers:test-driven-development`: invoke. Django, API, frontend, payments, email and database skills: not applicable, because this is a Python command line package without any of these.

## Who decided what

The maintainer, on 2026-12-27:

- Running totals add up what each cycle measured with the release that it locked. New matches join in batches of at least 20. Waiting sums stay in the private records folder without codes. The totals have no interval.
- A label-only change ships in an engine-release pull request without a cycle, with a stated reason and a recorded check of exact equality. It cannot merge while a locked cycle with a candidate has no result.
- This pull request has the rules in `METHOD.md` and the code of the break table with its totals. The command that checks a label-only change, and the change of `check-cycles` that lets it merge, stay an open task on the issue.
- Signed-off commits on this branch, a push and a pull request. No merge.

Everything else is a reading of the session that wrote this.

## Acceptance criteria

1. `METHOD.md` changes only by the texts under "The words of `METHOD.md`", word for word.
2. The break of a match is the longest among its four players: the days from the date of a player's last earlier counted match in the match's rating format to the date of the match. Same day is 0. "Earlier" is the order of play and the counting of `with_fewest_earlier`, so rally matches of the format count, singles do not count for doubles, and a category match counts for its parent when `category_feeds_parent` says so.
3. The eight groups have the edges 7, 14, 30, 60, 90, 180 and 365, each upper edge inclusive. Every scored match is in exactly one group.
4. For each group the report gives the match count, and the mean absolute point-share error and Brier score of the locked release with the two-way interval. `information.csv` has the same with the date interval.
5. A group with 1 to 19 matches, or one whose numbers with the report's other numbers give away 1 to 19 matches, has its count only, and the text says which of the two it is. No other number of any report changes or gives way.
6. The totals follow the rules below. A sum of any numbers of the official reports of several cycles never leaves 1 to 19 matches, and a test that attacks the public files alone shows it. With the withholding switched off the same attack finds a leak.
7. A total already published changes only by whole batches and shown groups, in whatever order the cycles are scored and whatever later code changes in the search.
8. The private file holds no code, date or name of a club, and it survives `delete-exports --delete`. The other files of the run go as before.
9. A missing or damaged private file of another cycle, or an error in the totals, never stops a score. The report then gives no totals and the reason, and names the cycle where there is one. Nor does it give totals while another cycle has a finished run that is not published.
10. A deviation gives its own cycle's table and no totals, and adds nothing. Neither does a cycle that was declared ended or that had fewer than 20 scored matches.
11. The report says that only players who came back are seen, and which release each cycle in the totals was predicted with.
12. No existing assertion changes, but for four that the maintainer approved on 2026-12-28: `"break-totals.json"` joins the set in `test_the_run_folder_holds_the_private_files` (`tests/test_score.py`), `"break"` joins the set in `test_every_result_has_its_matches_among_the_recorded_sets` (`tests/test_published_sets.py`), `"break-totals.json"` joins the names that are left after the deletion in `test_the_largest_movers_go_with_the_export` (`tests/test_rating_shifts_private.py`), and `test_no_match_after_the_stop_changes_a_number` (`tests/test_score.py`) leaves the lines `locked,break_total,` out of the locked run's text before it compares. If another one has to, the implementer stops and returns `BLOCKED` with it.
13. The issue names the open task for the label check.

## The words of `METHOD.md`

The maintainer approved the words for the running totals, for section 14 and for the introduction in their present form on 2026-12-28, after the first review round.

**The introduction, directly after "Each of these tests gets its own sentence in the report.":**

> One kind of release needs no cycle: one that changes only a label shown beside a rating, such as reliability. It ships after a check that every rating, its uncertainty and every prediction stay exactly the same.

**Section 9, a new part after "Parameter set" and before "Which rule a candidate uses":**

> ### A change of a label only
>
> Reliability and `established` are labels: they are shown beside a rating, and no rating or prediction is made from them. An engine release with a published parameter set that changes only labels ships without a cycle, because every prediction stays the same and a cycle would have no difference to test. This also holds when it changes a parameter value or adds a parameter, and the parameter-set rule then does not apply.
>
> It ships through a pull request that moves the pin and `release.json` to it. The pull request states the reason for the change and holds the record of a check. The check compares the new release with the current one, and all of these must be exactly equal, with no tolerance:
>
> - the rating and the RD of every player after every match;
> - which matches are predicted and which are declined;
> - the expected share and the win probability of every predicted match.
>
> The check runs on made-up matches that anyone can make again from this repository, among them players who come back after long breaks, and on the newest export that is still held, if there is one. Its record says how many matches and players were compared and that all were equal, and it gives no result of a match. A release with any difference, however small, is a normal candidate under the other rules.
>
> The pull request may merge only when no decided ship waits for its pin, and when every locked cycle with a candidate has its official result or is declared ended without one. Otherwise it would replace the release that this candidate is tested against. Once merged, it is the current release, and the next lock takes it up. A candidate reported as evidence against the release before it can then no longer ship by pull request, and is retested.
>
> The next cycle report names the change as a change of a label, with its reason. No report describes it as a gain in accuracy, because it changes no prediction. Until this repository has the command that makes the check, no such change ships.

**Section 9, "Which rule a candidate uses", the second sentence** "A candidate that makes one, alone or together with code, must pass the parameter-set rule: ..." starts with: "Unless it changes only a label (above), a candidate that makes one, ...".

**Section 9, "Ship guarantees", the second bullet:** "whichever came last of a ship decided at a score run and a merged engine-release pull request" becomes "whichever came last of a ship decided at a score run, a merged engine-release pull request and a merged change of a label only".

**Section 11, two new bullets after "Experience groups":**

> - Error by longest break: the mean absolute point-share error and the Brier score of the locked release on the scored matches, by the longest break among the four players of a match. A player's break is the number of days from the player's last earlier counted match in the match's rating format to the match, and earlier matches are counted as in section 3. The groups are 0 to 7, 8 to 14, 15 to 30, 31 to 60, 61 to 90, 91 to 180, 181 to 365 and over 365 days. A group is shown as a count only when it has fewer than 20 matches, or when its numbers, together with the report's other numbers, would give the results of 1 to 19 matches. It gives way before any other table. Only players who came back are seen, and they may differ from those who did not. So the table does not show how accurate the rating of a player who is still away is.
> - The same groups over all cycles, as running totals. They have every cycle with an official result, also one with a higher number that was scored first. Each cycle's matches count as the release that it locked predicted them, and nothing is predicted again with a later release. So a total can mix releases, and the report names the release of each cycle. A group that is shown in its cycle's report joins the total at once, or with the next totals when that report has none. Otherwise its matches wait. The waiting matches of a group join together, once they are at least 20 and their sum, together with the other numbers of the cycles' official reports, gives no results of 1 to 19 matches. Matches that have joined stay in every later total. The report gives the number of matches in each total, the number that wait, and the two means. The totals have no interval, because the matches of earlier cycles are not kept. A deviation, a cycle that ended without a result and a cycle with fewer than 20 scored matches add nothing. When the private record of another cycle that counts is missing or damaged, when another cycle has a finished run whose result is not published yet, or when the totals cannot be worked out, the report gives no totals and says so.

**Section 14, "Retention", at the end of the paragraph that starts "So a report on a deviation alone":**

> The private record behind the running totals of section 11 is kept without a limit. It holds counts and sums by group, which waiting matches joined the totals in that report, by group and cycle, and how many matches the report's tables have in common, and no code. The sum of a group with one match is the error of that match, without anything that says which match it is.

The issue asks that category matches count toward overall doubles. Nothing has to be said about it: the export gives every doubles match as `doubles` (section 2).

## Files that change

- `src/open_evaluation/eligibility.py`: `with_longest_break`, beside `with_fewest_earlier`. It gives `None` when a player has no earlier match, which no scored match has.
- New `src/open_evaluation/breaks.py`: the groups, and which of them are shown.
- New `src/open_evaluation/break_totals.py`: the private record of a cycle with the batches that joined in its report, its reading, and the totals of a report from the records of all cycles with a result.
- New `src/open_evaluation/few_batches.py`: the search for a batch. One search over all rows of ten cycles took minutes, so this one does most of the work in each cycle alone. Its answer is the same.
- `src/open_evaluation/few_sums.py`: `is_a_sum`, beside `gives_a_few`, whose answers stay.
- `src/open_evaluation/information.py`: the table `break` among the measures. It is worked out last. The function that joins the rows of the months to the search is here too, because the months are, and `breaks.py` cannot import this file.
- `src/open_evaluation/cycle_result.py`, `score.py`: the totals in the result, the private file of a locked run, the reading of those of all other cycles, and the look for finished runs of other cycles at the start and before the push.
- `src/open_evaluation/information_report.py`, `report_csv.py`: the part "By longest break" after "By month", and the lines `break` and `break_total` of `information.csv`. Its columns stay.
- `src/open_evaluation/records.py`: the name of the private file is not among those that a deletion takes (`_DERIVED`), and `retention.py` accepts it if it looks at names.
- `METHOD.md`; `cycles/README.md` (what a deletion leaves, what later code must keep); `RUNBOOK.md` where it lists what stays after a deletion.
- Tests, new files only: `tests/test_longest_break.py`, `tests/test_breaks.py`, `tests/test_break_totals.py`, `tests/test_few_batches.py` (the search for a batch against one search over everything), `tests/test_breaks_apart.py` (the attack), `tests/test_breaks_scored.py` (score runs), `tests/test_fixed_breaks.py` (the exact text of the private file). From the first review round: `tests/test_cut_off_search.py`, `tests/test_breaks_out_of_order.py`, `tests/test_breaks_later_code.py` and `tests/test_breaks_damaged.py`, one for each defect, and `tests/break_places.py`, which they share.

## The table of one cycle

The quantity "squared errors of the locked release" already has rows: `segment_groups.published_rows(data).locked_errors`, or those of `segments_of(data)` with a candidate, and one row for each month that is shown, with its single dates (`with_dates`). The new rows are searched with `few_sums.gives_a_few` against all of these. The largest group comes first, and the first of equal ones. A small group is never tried.

The absolute point-share errors have fewer rows than the squared ones: the common set, and what both sides predicted. Each of these is also a row of the squared errors. So a group that gives nothing away there gives nothing away here, and one search covers both. The code says so. The sign of a point-share error depends on the result, so an absolute error is no sum of actual shares (`lopsided_teams.py` has the same reason).

The two limits that every report has stay: on 4 dates or more an end of a date interval can rest on fewer than 20 matches, and Brier scores of several systems together are not covered.

## The totals

The maintainer approved this design on 2026-12-28, after the first review round. Before, each report worked every earlier batch out again in the order of the cycle numbers. That gave away matches when a cycle got its result after a later one, and it let later code change a total that was public.

**The private record of a cycle** is `break-totals.json` in the folder of its locked run: `format` (1), `cycle`, `run`, the locked release's engine version and parameter set, and for each group its matches, whether the cycle's report shows it, and the two sums. It also has the cells: scored matches that are in the same published rows with the same factors are one cell, with its size, its group and those factors. A cell has no code and no date, and a row has no name. Then come the batches that joined in the cycle's own report, each a group and the cycles whose waiting matches are in it, and a sha256 over the rest.

**The rule** is a pure function of the records of all other cycles with a result and of the cycle itself. The order of the results does not matter:

1. In the total are every group that its cycle's report shows, also when that report had no totals, and every stored batch. All other matches wait.
2. Then every group with 20 or more waiting is tried, also one that this cycle shows or has no match in, the largest first, and the first of equal ones. It joins with all that waits when `leaves_a_few` of `few_batches.py` finds nothing. Its given rows are those of every cycle and those of every batch so far. The matches of the search are made up from the cells. The search answers yes when it gets too long, and then the group waits.
3. The record of this cycle stores only the batches that join in its own report. So no later code decides again what a published total has.

**Which records count:** every other cycle with a score tag, also one with a higher number, leaving out those with fewer than 20 scored matches in their `score.json`. Each is read from the run that `find_public_run` names, and has to have its number. The release of each cycle comes from its public `score.json`. A private record that disagrees with that file, with itself or with its sha256 counts as damaged. The 20 here is a constant of its own, which stays when the smallest table of a report changes.

**No totals**, with the reason and the cycle where there is one, and no batch in this cycle's own record, when:

- a record is missing or damaged;
- the stored batches disagree: a group and cycle in two of them, or shown, or of a cycle without a record, or fewer than 20 matches in one;
- another cycle has a finished locked run on this machine whose result is not on `origin`, because somebody can have read its report;
- the totals or the record cannot be worked out.

The score goes on, and the locked run writes its own record all the same. Before the push it looks for finished runs of other cycles again. When there is a new one, it pushes nothing and says to run `score` again.

**In the report:** a table with the group, matches in the total, both means, and the matches that wait. Below it: the release of each cycle, that releases can be mixed, that there is no interval and why, and why matches wait.

A deviation shows the cycle's table, and one sentence that the totals are in the official report.

## Order of work

1. This plan.
2. `METHOD.md`, word for word.
3. `with_longest_break` and the groups, with tests by hand on the edges.
4. The table of one cycle, its withholding, its text and its CSV lines.
5. The record of a cycle and the totals as pure functions, with the attack over several cycles.
6. The score run, the reading of older records, the deletion and the fixed form.
7. `cycles/README.md` and `RUNBOOK.md`.

## Risks

- **A few matches worked out across cycles.** This is the riskiest step. The attack reads public files only, works out the matches by the definitions of `METHOD.md`, and does not use the code of the totals. It has planted cases: 5 waiting and then a shown group of 30, two groups that hide each other, a group that is hidden although it is large, and batches of two groups that share two cycles.
- **A score that stops.** The table decides nothing, so no error of a total may end a locked run.
- **The time of the search** grows with the cycles. It is measured with 10 cycles of 400 matches, and has to stay under a minute.
- **Deviations.** A deviation on another export can show the same group on slightly different matches. The report already warns of that (`compared_reports.py`), and nothing here removes the limit.
- **A record that is lost for good.** Then no later report has totals. A guess at what had joined could give away a few matches, so there is no way around it but the backup.
- **Not done on purpose:** no interval for the totals, no trend or test over the groups, no choice of a fade rate, no command for the label check, and no change to `check-cycles`.

## Proof

| Criterion | Test |
| --- | --- |
| 1 | The diff of `METHOD.md` against this file |
| 2, 3 | `test_longest_break.py`: same day, each edge and one day past it, another format, rally, a category, a player whose last match is the latest and one whose is the oldest |
| 4, 5 | `test_breaks.py`: means by hand, a small group, a large one that hides a small one, a month and a match type that cut a group. Reports before and after differ only by the new part and lines |
| 6, 7 | `test_break_totals.py`, `test_breaks_apart.py`, `test_cut_off_search.py`, `test_breaks_out_of_order.py`, `test_breaks_later_code.py` |
| 8 | `test_breaks_scored.py`: a deletion between two scores. `test_fixed_breaks.py` |
| 9, 10, 11 | `test_breaks_scored.py`, `test_breaks_damaged.py`, and the text of the report |

The live drive, on invented matches: the stand-in cycle of `README.md`, then two scored cycles with a deletion between them, one with a damaged record, and one deviation. The report and `information.csv` of each are read.

The new tests take under about 30 seconds of processor time.

Measured on the default branch: no planned test says that two inputs behave alike or that a phrase is absent there. The whole suite passed on `d4580e7` (6942 tests). On the stand-in with seed 1, the 1048 eligible matches fall into the groups as 821, 11, 78, 77, 44, 17, 0 and 0, so small and hidden groups come up without being planted.
