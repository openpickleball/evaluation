# Reports with few matches: plan for #31, third pull request

Refs #31. The fourth pull request, for approved moves past a change cap, closes the issue.

**Goal:** no report gives the results of 1 to 19 matches, and no candidate is judged on so few. The run is autonomous, so nobody approved this plan separately. The owner approved the text of `METHOD.md` (changes 14, 15, 16 and 19) and the two texts on a candidate with few predictions, and which tests on main change.

## Rules

1. **Fewer than 20 scored matches.** The report has their number and no result: no metric, table, figure or criterion. It keeps what was locked, the deviations, the count of the window, the chain counts and whether the look at the submitters found anything. A deviation run follows the same rule. What a report leaves out is not computed, but for what a check needs. With a candidate the outcome is `too_few_matches`, without one `no_candidate`. `score.json` has no criteria then, and `files` names `report.md` only.
2. **Counts only for a system** (`counts_only` in `withheld.py`). The systems are the candidate and `Config()`. One gets counts only when it declined 1 to 19 of the scored matches, when it predicted fewer than 20 of them, or when a sum of the published tables and its own leaves 1 to 19 matches. When only the two together give a few matches away, `Config()` gives way.
   - A system with counts only takes no match out of the common set.
   - It has no number in any table, figure or CSV file, in the experience groups, the differences, the reliability bins and the comparison without burn-in. For the candidate that includes the locked release's numbers on the matches that both predicted.
   - All tables by month are left out when a system has numbers on only a part of the scored matches. This also happens when it declined 20 or more, where main shows them.
   - The submitting team's share is left out when its matches are 1 to 19 away from the scored matches, from those of a system that has numbers, or from the scored matches that `Config()` declined when it has numbers.
3. **A candidate with counts only is judged** on all matches that both sides predicted, with the same criteria as before. The report gives the sentences and says that their numbers are withheld, and why. `score.json` has `numbers_withheld: true`, and only then may a criterion with a verdict have no numbers.
4. **Fewer than 20 matches that both sides predicted:** the candidate is not tested. There is no criterion sentence and no result of the change caps, the outcome is `too_few_matches`, and nothing can ship or count as evidence. The rest of the report stays. The matches of either side alone do not matter.
5. **An ordinary cycle keeps its files byte for byte.** `numbers_withheld` is written only when it is true, and a file with `false` is refused.

## Not in this change

- Approved moves past a cap (changes 17, 18 and 20): the next pull request.
- **Two reports of one cycle** on slightly different matches: as on main, a warning. The owner decided this on 2026-12-25.
- **Reliability bins with few matches** of a system that has numbers: as on main, by the same decision. Issue #15 looks at this again for the tables by club.

## Readings of `METHOD.md`

The session that coordinates this run confirmed them, not the owner.

- "Another table" also covers sums and differences of several tables.
- Tables by month give way as described in rule 2.
- Deviation reports follow the same limits.
- The sentences with pass or fail are published when their numbers are withheld. They say a little about those matches.

## Tests

New tests come first, are committed red and are then frozen. Expected numbers are worked out in the tests, without the functions of the package.

- 0, 19, 20 and 21 scored matches; 19, 20 and 21 predicted by both sides, also when each side alone predicted more, and 2 of 40 by the candidate beside 40 of 40 by the locked release; 0, 1, 19, 20 and 21 declined.
- Common set, paired differences and intervals beside a row with counts only, against a separate calculation.
- The same criteria and outcome with and without withholding, on random cases around 19, 20 and 21.
- A search for sums over 1 to 19 matches in everything that one report publishes: `rows.csv`, `differences.csv`, `information.csv`, the reliability and point-share bins, live against frozen ratings, the submitting team's share, `score.json` and the figures.
- A withheld system leaves no trace: other predictions of it change no byte but the sentences that depend on its verdict.
- `not tested` has no sentence of a criterion, does not ship and is no evidence. `score.json` refuses the contradiction, and so do the checks of an engine release.
- A cycle with few matches that comes after a cycle declared ended, and one after a late lock. A small cycle followed by an ordinary one.
- Ordinary cycles: the same files as with main's code, `lock.md` included, apart from hashes and commit ids.

## Changed tests on main

Tests on main count as frozen. The owner approved these ten on 2026-12-25. The coordinating session relayed the approval of the last one.

| Test | Before | After |
| --- | --- | --- |
| `test_criteria::test_no_sentence_says_that_anything_passed` | 14 sentences | 16. The next pull request adds the 17th, for approved moves. The owner approved 17 |
| `test_cycle_report::test_a_cycle_with_no_scored_match_has_a_report` | "No match could be scored", in a full report | "No match was scored", without tables |
| `test_cycle_report::test_the_paired_counts_stand_beside_the_comparison` | 6 | 24 |
| `test_cycle_report::test_the_window_that_was_scored` | 7 eligible, 1 declined, 6 scored | 28, 4 and 24 |
| `test_record_agreement::test_a_cycle_without_a_scored_match_still_has_a_record` | Criteria and several files | No criteria, only `report.md` |
| `test_rows::test_every_row_is_scored_on_the_matches_that_all_rows_predict` | A match that `Config()` declines leaves every row | It stays, and `Config()` gets counts only. The old check stays for 20 or more declined |
| `test_information::test_the_experience_groups_have_only_matches_that_all_three_predict` | All sides drop to 19 | The same when the locked release declines. When `Config()` declines, only its own count is 19 |
| `test_published_sets::test_every_result_has_its_matches_among_the_recorded_sets` | The candidate lacks 10 predictions | It lacks 20. The assertions stay |
| `test_sets_apart::test_no_combination_of_the_published_sets_gives_away_a_few_matches` | Its model follows the old rule | Its model follows the new rule, worked out in the test and not with `counts_only` |
| `test_information::test_a_parameter_set_is_also_compared_with_no_burn_in[parameter-set]` | 7 matches, 2 of them in the window. Three assertions expect the count 2 | 25 matches, 20 of them in the window. The three expect 20. The values and the sign stay |

Setup only, confirmed by the coordinating session, with no assertion changed and one planted defect for each kind of edit:

- `wide_ledger()` in `score_data.py`, and `result_of()` in `report_data.py`, which uses it by default.
- `test_rows::test_only_the_engine_rows_have_a_point_share` uses that example.

## After the review

The review found the numbers and the verdicts right. It found these faults, and each is corrected with tests in `tests/test_words_for_few.py`, `tests/test_runs_beside_few.py` and `tests/test_one_locked_run.py`:

| Finding | What was done |
| --- | --- |
| The bins of all scored matches less those of the common set give the matches that `Config()` declined. With 60 scored matches, 20 of them declined, and a submitting team's share on those 20 and one more, the share gave the result of that one match | The share is also left out when its matches are 1 to 19 away from the scored matches that `Config()` declined |
| Beside a `Config()` with counts only, the report said that every row is scored on the matches that every row could predict | It says that the other rows are scored on all the scored matches |
| A deviation with fewer than 20 scored matches spoke of "its numbers" | It says that the run decides nothing |
| A report with fewer than 20 scored matches said that tuned baselines use the history of the final export | It names only the locked release |
| The locked report of such a cycle called itself "the cycle's one result" | It is "the cycle's one locked run" |
| For a system that predicted none of the scored matches, the report said that its numbers would give the results of a few matches | It says that there are no numbers, and why |
| Found by the verifier: "the cycle's one locked run" is false after another locked run | It stays only when the log has no other locked run, also none that was refused. When each other one failed with an error or was refused, it is "the cycle's one finished locked run". Otherwise, so after a run whose push failed or that was killed, there is no such sentence |
| Found by the verifier: "It has none" in a deviation whose candidate predicted none of the scored matches is unclear | It says "It has no numbers" |
| Found by the verifier: the table with no minimum of earlier matches said "withheld" for a candidate that predicted no match, while the cell in `information.csv` was empty | The table says "no matches", as on main, and agrees with the file |

One changed test counted as setup only at first. Its expected count changes with its example, so it is now in the table of approved tests.

Known limits, left as they are:

- A small deviation beside a deviation report that this machine did not make gets the warning about two reports, although it has no results.
- A small cycle with a candidate gets no locked result while a part of the report of issue #15 is missing, because that is checked before the matches are counted. CI refuses such a plan anyway.
- `score.json` does not hold how many matches both sides predicted. So a reader cannot check `too_few_matches` from that file when 20 or more matches were scored.
- Reliability and point-share bins with few matches stay as on main. The owner decided this on 2026-12-25. The review found after that decision that large bins of different rows can also be combined to give the results of a few matches of a system that has numbers. That is the same on main, and the owner was not asked about it. Issue #15 looks at both again.
- The submitting team's share is also left out when its matches are 1 to 19 away from the candidate's, which is stricter than needed.
