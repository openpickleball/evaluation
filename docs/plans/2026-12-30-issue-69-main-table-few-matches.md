# Plan: Stop the main results table from giving away how a few matches ended (issue #69)

Risk tier: High. A miss publishes how single matches ended, and that cannot be taken back. The change also decides when a whole cycle gives no result and when a candidate is not tested, adds a field to the public `score.json`, and touches the method and more than a few files.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:subagent-driven-development`: invoke, because there are more than 5 tasks. `superpowers:systematic-debugging`: invoke if a test fails for a reason that this plan does not name. `dataviz`: not applicable, because no figure changes its form. Django, React, Expo, email, Sentry and the others: not applicable, because this is a command-line Python package.

Every commit is signed off (`git commit -s`).

## Decisions

Made by the maintainer in the issue on 2026-12-30:

1. **Withhold.** The main table gets the rule that singles and rally matches have since #30. Published numbers are not rounded.
2. **Case 2, the locked release itself.** When all but 1 to 19 of its calls on the scored matches are even, the cycle is treated like one with fewer than 20 scored matches: counts only, with its own reason, and a candidate is not tested.

Approved by the maintainer with this plan on 2026-12-30:

3. **The candidate's accuracy and favourite-side bias** follow the same rule as those of `Config()`. In practice they are then withheld in most reports: in 20 of 20 invented seasons a candidate with another `k_min` had another favourite than the locked release in only 2 to 15 of about 400 matches. No criterion uses these two numbers. The Brier score, the log loss and all criteria stay.
4. **The experience groups** ("0", "1 to 4", "5 or more") compare the locked release with `Config()` in the same way, so they follow the rule too, each on its own matches. "5 or more" is the main table's set, so there it is needed in any case. In "1 to 4" the accuracy of `Config()` is then withheld in nearly every report (20 of 20 invented seasons).
5. **What stays accepted.** The rule covers the tables on all matches of a system and the experience groups. It does not cover the split of the locked release's or the candidate's numbers by match type, month, club, rating band, break or lopsided team, nor the reliability tables, which show every bin whatever its size (`METHOD.md`, section 10, accepts that today). `METHOD.md` will say so.

Made by the maintainer during the review on 2026-12-30:

6. **Live against frozen follows the rule too.** Its number is a difference of two scores, so a group is withheld when the live and the frozen chances differ in only 1 to 19 of its matches, and so is the total. When the hidden groups together have 1 to 19 such matches, the shown group with the fewest goes too (in the code: after the rule on group sizes, and of the groups that are enough, the one with the fewest). A group in which nothing differs stays. The rule on group sizes stays as it is.

The maintainer confirmed decision 5 on 2026-12-30, after the work had found that the scores of `Config()` can tell of a few matches beside a split of the locked release's scores by month, break or segment. These splits stay accepted. With that the maintainer approved removing three frozen tests from `tests/test_live_beside_scores.py`: `test_the_defaults_with_a_reference_for_each_break_group`, `test_a_month_gives_way_to_the_defaults` and `test_a_segment_gives_way_to_the_defaults`. They assert a rule that the maintainer decided not to make. The one on segments also had data in which an older rule withholds both match types in every case.

## Acceptance criteria

1. **Case 1.** When the locked release and `Config()` have another favourite, or the same one, in only 1 to 19 matches of the main table, by the chances or by the expected shares, or when exactly one match is called exactly 0.5 by only one of the two, the accuracy, its difference and the favourite-side bias of `Config()` are withheld. Its other numbers stay.
2. **Case 2.** When 1 to 19 of the scored matches are not even calls of the locked release (within one millionth of 0.5, and also with exactly 0.5), the public files are `report.md` alone, with counts and its own reason. A candidate is not tested, does not ship and can be tested again. The outcome sentence does not say that fewer than 20 matches were scored.
3. **Case 3.** When the chances or the expected shares of `Config()` equal those of the locked release in all but 1 to 19 matches, `Config()` gets counts only, and takes no match out of the other rows. The same goes when all but 1 to 19 of its own calls are even.
4. **The candidate** follows criteria 1 and 3 beside the locked release. With counts only it is still judged by the rule of its cycle (section 7). When only `Config()` and the candidate together give a few matches away, `Config()` gives way.
5. The rule holds in `rows.csv`, `differences.csv`, `information.csv` (experience groups and the result with no burn-in), the report, the figures and the check of the submitting team's share.
6. The report says which numbers are withheld and why. Turning every result of the window around never changes which numbers are withheld.
7. Each case is tested with 0, 1, 19 and 20 matches that stand out.
8. On a season in which nothing stands out, every number is the same to the last digit.
9. `METHOD.md` says for each case what is withheld, in sections 3, 7, 9, 10, 11 and 13, and what stays accepted. `cycles/README.md` describes the files and the new field.

## Files that change

- `src/open_evaluation/stand_outs.py` (new). It imports nothing of `cycle_data`, `few_sums` or `withheld`, so that these can import it. It takes over from `group_results.py`: `SAME`, `_few_stand_out`, `_nearly_all_even` and the comparison behind `same_chance` and `same_share`. From `segment_groups.py` it takes `favourites`, and from `group_results.py` `_bias_signs`. `MIN_MATCHES` moves here, and `cycle_data.py` imports it, so every present import keeps working. All of them read predictions only.
- `src/open_evaluation/score_sums.py` (new). The one search for a sum of Brier scores that leaves 1 to 19 matches: whole factors from -2 to 2 for each score, at both limits, without rounding. The new scores are tried with every choice, and the scores that the report has already take the factors that leave the fewest matches, in each part of the matches apart. The main tables, the result with no burn-in and live against frozen use it.
- `src/open_evaluation/cycle_data.py`: properties `nearly_all_even` (the locked release on `scored`) and `no_result` (`"too_few"`, `"nearly_all_even"` or `None`; too few comes first). `too_few` keeps its meaning. `rated` in `build_cycle_data` is also false when the calls are nearly all even, so nothing is replayed for a report without results.
- Every place that asks `too_few` to decide whether there are results asks `no_result` instead: `score.py` (`_compute`, `_adds_to_totals`, `_decide`), `cycle_result.py`, `cycle_report.py`, `group_results.py`, `group_report.py`, `information.py`. Where words give the reason, each of the two has its own.
- `src/open_evaluation/criteria.py`: the sentence `NEARLY_ALL_EVEN`: "The locked release called nearly all of the scored matches even, so its numbers would tell how the few others ended. The candidate was not tested. It does not ship and can be tested again in a later cycle." The outcome stays `too_few_matches`, whose description becomes "the candidate was not tested".
- `src/open_evaluation/withheld.py`:
  - `why_counts_only(data)`: a reason for each system with counts only, kept with `kept`. `counts_only` gives its names, so its callers do not change.
  - The reasons, for the candidate first and then for `Config()`: those of today (too few predicted, 1 to 19 declined, sets a few apart); the tests of today again on only the matches that the locked release did not call even, at both limits, where a system with none of them left has no problem; its own calls nearly all even; the same chance or the same share as the locked release in all but 1 to 19 of the matches it predicted.
  - Then, when both still have numbers: the tests of today for both together, also on only the matches that are not even; and the two against each other. For that, a match that only one of them predicted takes the locked release's prediction for the other, because the two published differences to the locked release add up to just that. 1 to 19 matches that stand out give `Config()` counts only.
  - Last, every sum of the scores of these systems and of the locked release, on the set of each and on each shown match type, with whole factors from -2 to 2 (`_sums_leave_a_few`, by `score_sums.py`). The tests above compare one pair at a time, and missed a system that is near the locked release in one part of the matches and even in another. They stay because they give the reason.
  - `Config()` also gets counts only when the candidate's accuracy or bias would tell of a few matches only because of the locked release's row on the matches of `Config()`. That row then goes with it.
  - `hides_favourites(new, given)`: the rule of `group_results._hides_favourites` for any number of given systems, by the chances (`wins=True`) and by the bias signs. `group_results` uses it too.
  - `favourites_hidden(data)`: the systems whose accuracy and bias are withheld. Every system is tested beside every row of the locked release that a main table has: on the scored set, and on the set of each system with numbers. The candidate comes first, and `Config()` is also tested beside the candidate's two numbers when they are shown.
- `src/open_evaluation/rows.py`: `build_table` withholds the accuracy, its difference and the bias of `Config()`, with a note. `_no_favourites` moves here from `group_results.py`. `_counts_row` gets the reason, because "0 declined" explains nothing. `Comparison` gets `favourites_withheld`, and `shown()` takes the candidate's two numbers out. `compare_candidate` keeps them private. The criteria read none of them.
- `src/open_evaluation/information.py`:
  - `_experience` follows the rule for each group on its own matches: all rows of a group are withheld when the locked release called nearly all of it even, those of `Config()` when it is counts only there, and only its accuracy when the favourites would tell.
  - The result with no burn-in is also withheld when, among its matches outside the scored set, 1 to 19 stand out. In each experience group a match can drop out of a sum because the candidate has the chance of the locked release or of `Config()`, where their Brier scores are shown there, or because a call is even, and every choice of one of these for each group is tried. That includes the calls of the locked release alone: when nearly all of them in one group are even, that group is withheld, and the total less the group that is shown would give its numbers back.
  - `_live_against_frozen` withholds by decision 6: it tests its numbers alone, and also beside the other Brier scores of the report. Less this difference, the live score is the frozen one, and a frozen chance for four new players is exactly 0.5. So a review could work out 3 results from the difference and the score of the tournaments. The other scores are those of the locked release by match type, month and experience group, and those of `Config()`, the candidate and the locked release on the sets of the main tables, the experience groups and the result with no burn-in, each only where it is shown. The test alone is needed too: the other scores take the factors that leave the fewest matches, and when these leave none, the few that the difference gives by itself are not seen. The splits by longest break, segment and lopsided team are not among them (decision 5). Only live against frozen gives way: the fewest groups, and of these the ones with the fewest matches in which live and frozen differ, and the total only when no choice of groups is enough.
  - `published_results` leaves out every accuracy that is not shown, so the check of the submitting team's share stays exact.
- `src/open_evaluation/lopsided_teams.py`: the biases that are withheld are not among the numbers that its bins are tested beside.
- `src/open_evaluation/segment_groups.py`: takes `favourites` from its new place. No rule changes.
- `src/open_evaluation/cycle_report.py`: the reasons for counts only and for withheld accuracies, in the sections of the baselines and of the candidate. `_matches_of_the_rows` decides by whether the row is withheld, and no longer by whether `Config()` predicted every match, because it can now have counts only without declining any. `_no_result` and the limitations give the right reason. `information_report.py`: why an accuracy of an experience group is withheld, and the bias table when that of `Config()` is.
- `src/open_evaluation/score_record.py`: a field `nearly_all_even`, there only when true, like `numbers_withheld`. A record with it must have 20 or more `scored_matches`, no criteria, `report.md` as its only file, and the outcome `no_candidate` or `too_few_matches`.
- `src/open_evaluation/score.py`: writes the field, and `_published_breaks` skips such a cycle, which adds nothing to the totals. `changelog.py`: such a record needs no tables, and its sentences give the right reason and not one of the two about fewer than 20 matches.
- `METHOD.md`: section 3 (a cycle with nearly all calls even), 6 (when `Config()` takes no match out), 7 (the rules for the main table and the candidate, stated once for all groups), 9 (the new sentence), 10 (the sentence that accepts "the accuracy of two systems" becomes what decision 5 says), 11 (experience groups, no burn-in, totals), 13. The plain-language part gets one sentence.
- `cycles/README.md`: the table of files, `outcome`, `files`, `nearly_all_even`, and that a withheld number is an empty cell in `rows.csv` and `differences.csv`.

Not changed: `monitor.py` (its numbers are private), `few_sums.py`, `intervals.py`, `metrics.py`, the baselines, the lock and count commands, published records, the rules for singles and rally matches.

## Order of work

1. Save the expected values for criterion 8 (see Proof) before any change to the code.
2. `stand_outs.py`, with no change in behavior. The group tests stay green.
3. Case 2: `no_result`, the sentence, the report without results, `score.json`, totals and changelog.
4. Case 3 and the candidate's counts only: `why_counts_only` and the reasons in the report.
5. Case 1: `favourites_hidden`, the main table and the candidate's comparison.
6. The experience groups, the result with no burn-in, and `published_results` for the share.
7. The attack test over all public numbers of the main tables.
8. `METHOD.md` and `cycles/README.md`.

## Risks

- **A number that repeats a withheld one elsewhere.** The experience group "5 or more" repeats the main table, and the bias of `Config()` has a table of its own. The attack test reads the public files and not the objects, so that it finds such a copy. This is the riskiest part (steps 5 and 6).
- **Withholding by result.** Every function in `stand_outs.py` and `withheld.py` takes predictions and never a score. A test turns all results around.
- **A place that still asks `too_few`.** A cycle of case 2 would then compute results or crash. `CycleResult` refuses results in such a cycle, and a test scores one through the real command.
- **Existing tests on small invented cycles.** With 20 to 100 matches and random predictions, two systems often have another favourite in 1 to 19 of them, so their accuracy is now withheld. Such a test may get other input values, or the new expectation where the accuracy is its subject. No check of anything else may change, and the implementer lists every edited test with its reason.
- **Another cause of a crash:** `few_sums` answers yes when a search gets too long, so the worst case is a number too many withheld.

Not done: rounding (rejected in the issue), the accuracies of the baselines (not in this issue), and the finer tables of decision 5.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 7 | `tests/test_main_favourites.py`: 0, 1, 19 and 20 matches with another favourite, and with the same one, by the chances and by the shares apart; one and two matches that only one system calls exactly 0.5 |
| 2, 7 | `tests/test_nearly_all_even.py`: 0, 1, 19 and 20 calls that are not even, exactly and just inside and outside the limit; without and with a candidate; locked and deviation. One score through the real command: `score.json`, its reader, the changelog, and a later cycle's totals |
| 3, 7 | `tests/test_main_close_chances.py`: 0, 1, 19 and 20 matches that stand out by chance and by share, with the others exactly equal and a rounding error apart |
| 4 | The same three files, with the candidate in the place of `Config()`, and `Config()` against the candidate. A withheld candidate is still judged |
| 5 | `tests/test_experience_few.py`: the experience groups and the result with no burn-in. `tests/test_main_apart.py`: an attack test over random cycles that reads the public CSV files, builds the factor row of every count of wins that is there for the locked release, `Config()` and the candidate on the sets of the main tables, and asks `gives_a_few` for each. It does the same with the biases, and tries every sum of the Brier scores, those of the experience groups and of the result with no burn-in among them. `tests/test_every_locked_row.py` and `tests/test_no_burn_in_few.py`: the gaps that the review found, and those next to them. `tests/test_live_frozen_few.py`: decision 6. `tests/test_live_beside_scores.py`: live against frozen beside the other scores, with 0, 1, 19 and 20 matches that stand out, and a tournament day of new players with the real engine. `tests/test_live_alone.py`: the same numbers of live calls that are not even in a match type, while every frozen call is even. `tests/test_score_sums.py`: the search against one that tries everything. The attack test also draws tournaments with frozen chances that are even in a part, and reads live against frozen with all the other scores. It fails on 16dab11, and with cycles in which nearly all calls of a match type are even it fails on a6a2ad7. `tests/test_no_value_reasons.py`: a system without any prediction. A test of the share beside a withheld accuracy |
| 6 | The withheld cells are the same after every result of the window is turned around. The reason in the report for each case: `tests/test_main_reasons.py` |
| 8 | `tests/test_side_out_unchanged.py`: see below |
| 9 | `tests/test_method_groups.py`: the numbers and the new sentence in `METHOD.md` are those of the code |

Each published Brier score on side-out doubles, and what it is tested beside. "New" means that this number gives way:

| Score | New in | Given in |
| --- | --- | --- |
| Locked release by match type (`information.csv`) | none, it stays | main tables, live against frozen |
| Locked release by month (`information.csv`) | the test of the months, by the sets of matches | live against frozen. Beside `Config()` and the candidate: accepted, decision 5 |
| Locked release by longest break, also in the running totals | the test of the breaks, by the sets of matches | none. Beside every other system: accepted, decision 5 |
| Locked release and `Config()` in the baseline table, with their difference (`rows.csv`, `differences.csv`), and again in the experience group "5 or more" | main tables | live against frozen |
| Locked release and candidate on the matches of both, with their difference (`rows.csv`, `differences.csv`) | main tables | live against frozen |
| Locked release and `Config()` in the experience groups "0" and "1 to 4" | the test of each group, one pair of systems at a time | result with no burn-in, live against frozen |
| Locked release and candidate with no burn-in (`information.csv`) | result with no burn-in | live against frozen |
| Live minus frozen, by experience group and in total. The frozen release has no other number | live against frozen, beside all that this table names as given there | none |
| Locked release and candidate by segment (`segments.csv`) | the test of the segments, by the sets of matches | none. Accepted, decision 5 |
| `lopsided-teams.csv` | has no Brier score. Its split is accepted, decision 5 | none |

The log loss is in `rows.csv` and `differences.csv`, by match type and with no burn-in. It has no search of its own. A match drops out of a log loss for the same reasons, an equal chance or an even call, so it goes with the Brier score of its row. Other sums of log losses are accepted, and so are sums of the mean absolute errors of the point share and sums of only the scores within the experience group "0" or "1 to 4". The maintainer accepted these on 2026-12-30, and section 3 of `METHOD.md` names them. The baselines are accepted in section 10.

Measured on the 20 stand-in seasons below, each without and with a candidate as they are, and with a tenth, half or all of the days turned into tournament days (120 reports in all): live against frozen shows 156 groups and totals at 16dab11, and the same 156 now. No other number of `information.csv` is withheld that was not before.

Criterion 8: in the cycle that `test_side_out_unchanged.py` holds, the locked release and `Config()` have another favourite in 35 of 276 matches, so nothing of "none" may change in `rows.csv` and `differences.csv`. The candidate there has another favourite in 7, so its accuracy and bias are now withheld. Its held hashes are made again **with the code of `origin/main`**, with only the cells that the new rule withholds made empty in its output. The same goes for `information.csv` when an experience group withholds an accuracy. That shows that no other cell moved. A held hash is never copied from the output of the new code.

How the hashes were made, before any change to the code: `tests/hold_side_out.py` runs on a copy of the code and the tests of `origin/main` (d05cf4f). It counts for itself in how many matches the favourites differ, empties the withheld cells and prints the hashes that are then another one. From the top of the checkout, with an empty folder in `OLD`:

```
git archive d05cf4f | tar x -C "$OLD" && PYTHONPATH="$OLD/src:$OLD/tests" uv run python tests/hold_side_out.py
```

Its first line names the package that it ran, which has to be in that folder. The hashes that changed are those of `information.csv` ("none" and "candidate", because the group "1 to 4" and the group "0" have another favourite in 8 matches each) and of `rows.csv` ("candidate").

Existing tests that this change edited, each because of the rule:

| File | What changed, and why |
| --- | --- |
| `tests/test_group_report.py` | An import, because `FAVOURITES_WITHHELD` moved to `rows.py` |
| `tests/test_method_groups.py` | An import, because `SAME` moved to `stand_outs.py`, and two new tests |
| `tests/score_data.py` | `wide_ledger` has five groups of players and not four. The release called all but 16 of the 24 scored matches even, which is case 2 |
| `tests/test_cycle_report.py` | The counts of that ledger (24 to 30 scored, 28 to 35 eligible, 4 to 5 declined). One test sets the stability to none, because the ledger now has 20 players |
| `tests/test_rows.py` | `range(4)` to `range(5)`, for the same ledger |
| `tests/test_criteria.py` | 17 to 18 sentences, for the new one |
| `tests/segment_data.py` | The expected shares of the three systems differ by 0.01 and 0.02, because equal shares are case 3 |
| `tests/test_candidate_ratings.py` | The smallest table of 1 match also holds in `stand_outs.py`. Its small cycles are case 2 otherwise |
| `tests/test_decision_on_few_dates.py` | One test has 120 matches and not 60, so that the accuracy of the candidate is there. The test looks for the word "withheld" |
| `tests/test_hidden_groups.py` | In one test of live against frozen the group "1 to 4" is withheld too. The rule on sizes hides the group "0", but all its frozen calls are even, so its live score in the experience groups gives its result back, and the total less "1 to 4" would give the results of the 3 matches of the small group |
| `tests/test_side_out_unchanged.py` | Three held hashes, made as said above, and the docstring |

Measured on `origin/main` (d05cf4f), with a throwaway script, on 20 invented seasons (`stand-in`, seeds 1 to 20, the first 400 scored matches after a lock on 2026-02-02):

| Two systems, and their matches | Seasons with another favourite in 1 to 19 matches | Range |
| --- | --- | --- |
| Locked release and `Config()`, main table | 1 of 20 | 19 to 45 |
| Locked release and a candidate with `k_min` 0.2 | 20 of 20 | 2 to 15 |
| Locked release and a candidate with `k_min` 1% higher | 4 of 20 (0 in the others) | 0 to 1 |
| Locked release and `Config()`, experience group "1 to 4" | 20 of 20 | 2 to 9 |

No season had nearly all calls even, or nearly the same chances or shares (cases 2 and 3), in any of these. The issue has the numbers of the three cases on `main`, where nothing is withheld.

Live drive: `uv run python tests/stand_in_cycle.py --out <new folder>` and read `report.md`, the PDF, `rows.csv` and `information.csv`. Then through the score command: a cycle of case 1, one of case 2 with a candidate, one of case 3, and one with a candidate whose accuracy is withheld, reading the report of each as a reader would.

Gate, as in CI: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest -n auto`, the stand-in cycle, `uv run open-eval check-terms --repo . --require-list`, and `uv run open-eval check-cycles --repo . --base origin/main`. The full test run takes about 6 minutes here, so the other checks run beside it.
