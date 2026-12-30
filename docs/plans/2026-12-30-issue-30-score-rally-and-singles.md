# Plan: Support scoring rally and singles matches (issue #30)

Risk tier: High. The change adds numbers to every public report, and a miss could publish the result of a single match, which cannot be taken back. It also changes the method, more than a few files and the record of the weekly count.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:subagent-driven-development`: invoke, because there are more than 5 tasks. `superpowers:systematic-debugging`: invoke if a test fails for a reason that this plan does not name. `dataviz`: not applicable, because no figure is added or changed. Django, React, Expo, email, Sentry and the others: not applicable, because this is a command-line Python package.

Every commit is signed off (`git commit -s`).

## Decisions (approved by the maintainer on 2026-12-30)

1. **Window.** Side-out doubles alone closes it, at 400, as today. The other groups have no target.
2. **Minimum to report.** 100 scored matches of the group in the window. Below that the report gives the group's counts only. 100 is the size of the first monitoring checkpoint. At 400 matches the half-width of a Brier difference is about 0.014, so at 100 it is about 0.028, and with fewer the numbers say almost nothing. It is far above the 20 of the privacy rules. The minimum counts scored matches and not eligible ones, because the metrics are over those.
3. **Role in shipping.** Information only: no criterion, no alarm, no effect on a stopping date. A later change of the method, merged before a lock, can make a group a criterion for the cycles after it. It needs at least one earlier cycle that scored 400 matches of that group, and it has to state the group's own target and bar.
4. **Burn-in.** 5 earlier matches for each player in the rating format, under either scoring, because side-out and rally move the same rating. This is what the code counts today.
5. **Calibration.** The settings are tested as they are: side-out `a` for singles, though it was fitted on doubles, and the declared rally `a` of 1.0. If a report suggests that singles needs its own `a`, that is an engine issue.
6. **Never pooled.** No figure, count of matches apart, is over two groups.
7. **Candidates.** A candidate is not scored on the new groups. Its predictions, its comparison and its criteria stay on side-out doubles. The rating shifts already cover singles.
8. **A cycle with fewer than 20 scored side-out doubles** still gives no result, also for the other groups, only their counts.
9. **An edit of a frozen test** (2026-12-30, during the first review round). `test_no_sum_leaves_a_few_matches` in `tests/test_groups_apart.py` ends with a check that each kind of case came up more than 4 times in its 200 random cycles. The maintainer approved taking `few_together` out of that check, and nothing else. The reason: the draws that were added for the biases changed which cycles the seed gives, so this case came up 0 times, although every privacy check passed. The case has a fixed test of its own in the same file, `test_the_share_gives_way_to_the_favourites_of_a_group`. The proof that the edited test still finds the defect is below.
10. **Players** (2026-12-30, after the first review round): a group also needs 20 different players, else it has counts only, as a club has in `METHOD.md`, section 10. Without it, 100 matches between the same two players would show how often one beats the other.
11. **A second edit of a frozen test** (2026-12-30, with the rule on close chances). The maintainer approved changing three input values in `tests/test_group_biases.py` from 0.6 to 0.65, and nothing else but the line wrap that follows. The reason: these cases gave the locked release and `Config()` exactly the same expected share in all but a few matches, and by the new rule `Config()` then has counts only. With other shares the test again covers only its own subject, another favourite in a few matches. No check changed.
12. **Close chances** (2026-12-30, after the last review round): chances within one millionth of each other, or of 0.5, count as equal, and there are counts only when 1 to 19 matches stand out. The reason: each review round found a rarer case of the same cause. The rules looked for exact matches, while the scores use the chances themselves. The rule tests two relations, near 0.5 and near the other system's chance. Rarer patterns beyond it are accepted, and `METHOD.md`, section 3, names examples. That list is not full and cannot be, because the published numbers are unrounded and use the chances themselves.

## Acceptance criteria

1. `METHOD.md` states the rules for all four groups, with the decisions above, and its wording on four players fits singles too (burn-in and two-way interval). The rating bands and experience groups stay on side-out doubles, and the text says so.
2. A run on a stand-in with every group reports the four groups separately, each with its own metrics, intervals, paired differences and match count. Tests cover a group with no matches, one with 99 scored matches (counts only) and one with 100 (numbers).
3. For the same input, every side-out doubles result is the same to the last digit: `rows.csv`, `differences.csv`, `reliability.csv`, `point-share.csv`, the candidate's comparison, the criteria and the stopping date. `information.csv` stays the same too. (First this said that it gets new rows. The new numbers are in `groups.csv`.) One exception: the share won by the submitting team can now be withheld where the new numbers would give a few matches away. What the main table can give away in the same way as the new groups is issue #69.
4. The report says that singles and rally accuracy is untested until a cycle has scored enough real matches, and names the groups for which that holds.
5. `open-eval count` prints and records the eligible matches of each group and still never reads a score.
6. In the new groups, the published numbers of the locked release and `Config()` follow the rules of `METHOD.md`, sections 3 and 7: no sum of them that these rules test leaves 1 to 19 matches, and chances and expected shares within one millionth count as equal for this. Other patterns in the predictions can still give a few matches away. What section 3 names is accepted (decision 12).
7. Each group's baselines are tuned on its own history at 400 eligible matches or more, and otherwise run at their defaults with `a` 1.0, and the report says which.
8. `open-eval stand-in` without the new option writes the same bytes as before for a seed.

## Files that change

- `src/open_evaluation/eligibility.py`: a frozen `Group` (name, rating formats, scoring), the four of them, `SIDE_OUT_DOUBLES`, `OTHER_GROUPS` and `group_of(match)`. `eligible` takes `group: Group = SIDE_OUT_DOUBLES`, so every present caller is unchanged. `with_fewest_earlier` stays as it is.
- `src/open_evaluation/predict.py`: `predict` is unchanged, because the wheel script, parity and label checks use it. New `predict_other_groups(ledger, cfg, score_from)`: one pass of the engine with `scoring=None`, less side-out doubles.
- `src/open_evaluation/cycle_data.py`: a `GroupMatches` for each other group (matches in the window, eligible, scored, eligible in the history, locked and `Config()` predictions) in a new field `groups`, empty by default. `MIN_GROUP_MATCHES = 100` beside `MIN_MATCHES`. `data.ledger`, `scored`, `locked` and `default` keep their meaning.
- `src/open_evaluation/baselines.py`: `probabilities` takes the family of rating formats (doubles by default) and `fit` takes the group. A pool starts at the first match of its own family. **The doubles pools must not start at an earlier singles match**, which would move Glicko-2's rating periods.
- `src/open_evaluation/rows.py`: the part of `build_table` that builds the rows from a scored set, two engines' predictions and tuned baselines becomes a function that both the main table and a group use. The main table's output does not change.
- `src/open_evaluation/group_results.py` (new): for each other group its counts and, from 100 scored matches and 20 different players on, its table, and the mean chance that the locked release gave its favourite beside how often the favourite won. That pair is the check of the calibration. A ten-bin table is left out, because 100 matches in ten bins is noise. One function, `basis`, chooses the matches that all numbers of the group are on: those that `Config()` predicted too, when they are at least 100 with at least 20 different players and it declined none or at least 20. Otherwise they are all the scored matches, and `Config()` gets counts only. The group has numbers when that set has 100 matches and 20 different players, and when not all but 1 to 19 of the locked release's calls on it are even (a win probability within one millionth of 0.5). A call of exactly 0.5 adds the same to the accuracy, the Brier score and the log loss whoever won, and one within the limit nearly the same to the last two, so one number alone can give the results of the others, and it is in other rows too. The matches that `Config()` predicted have to pass the same three rules, else the set is all the scored ones. `Config()` also gets counts only when all but 1 to 19 of its own calls are even, because its Brier score and log loss would tell the same, and when its chances or its expected shares equal those of the locked release in all but 1 to 19 matches. The limit is the constant `SAME`, and exact equality is tested beside it. (Changed after the first review round, the even calls after the verifier's, and the limit with decision 12.) Its accuracy, the difference of that and its favourite-side bias are withheld when the two favourites are other ones, or the same, in 1 to 19 matches. A match that only one of the two calls exactly 0.5 counts in both parts, and the biases have no even calls. That is tested with the favourites by `win_probability`, for the accuracies, and with those by `expected`, for the biases, where 0.5 counts as team A. They are also withheld when exactly one match is called 0.5 by only one of the two, because whether the wins are odd or even then tells who won it. Either test hides all of these numbers. In a group of 100 matches that is likely, and criterion 6 does not allow it. (Added during the work, and the biases after the first review round.)
- `src/open_evaluation/information.py`: `published_results` adds the rows of wins of each shown group, for the locked release and `Config()`.
- `src/open_evaluation/play_checks.py`: the share won by the submitting team covers matches of every format, so its check has to know the new numbers. `few_apart` compares its matches with every union of the scored set and the shown groups, and not with the scored set alone. `few_together` follows from `published_results`.
- `src/open_evaluation/cycle_result.py`, `score.py`: carry the group results. They are computed inside `recorded_sets()`, so the comparison between two reports of a cycle covers them. With too few scored matches there are none.
- `src/open_evaluation/group_report.py` (new), `cycle_report.py`: a section "Singles and rally matches" after the information-only part. It has a table of the four groups (matches in the window, eligible, scored), then for each group its rows with intervals, or why it has counts only. It says that nothing here decides anything and that no figure pools the groups. "What was scored" loses its two lines "not scored" and points to the section, or gives the counts itself when there are no results. A group without a result has its own reason: fewer than 100 scored matches, fewer than 20 different players, nearly all calls even, or no result in the whole cycle. Near the top the report says that its parts are on side-out doubles unless they say otherwise. (Changed after the first review round.) The limitations name the untested groups, and say that the settings were never fitted on singles or rally play.
- `src/open_evaluation/report_csv.py`: a new file `groups.csv`, so the present files keep their columns.
- `src/open_evaluation/report_numbers.py`: takes the function that writes a metric table over from `cycle_report.py`, because both sections use it. (Added during the work.)
- `src/open_evaluation/information_report.py`: words only. The parts on side-out doubles say so, and so do the ones on matches of every kind. `glicko2.py`, `withheld.py`, `candidate.py`: docstrings only. (Added after the first review round.)
- `src/open_evaluation/window.py`, `count.py`: `CountRun.eligible_by_group`, with all four groups up to the stopping date, and one printed line for each. The fields of a count can never change once a cycle has locked. None has, so this is the time for it. The stop still reads side-out doubles alone.
- `src/open_evaluation/standin.py`: `generate(seed, every_group=False)` and the option `--every-group`. The extra matches (side-out singles, rally doubles, a few rally singles on league nights) come from a random generator of their own, so the present matches stay the same. Rally games to 11, 15 or 21, where every rally scores a point. A match is left out on a night with too few players for it. Sized so that in the demonstration singles side-out and rally doubles pass 100 and rally singles stays below.
- `tests/stand_in_cycle.py`: uses `--every-group`.
- `METHOD.md`: plain language, limitations, sections 3 (a table of the groups, burn-in, minimum), 4 (which `a`), 6 (tuning by group), 7 (each of its players), 8 (the count, and what closes a window), 9 (information only, and what would change that), 10 (its tables are on side-out doubles), 11 (the new item in place of the two counts), 12 (monitoring stays on side-out doubles), 13 (what the share of the submitting team is tested against). It also states that the export cannot mark a rally game whose last point must be won on serve, so such a game is predicted as an ordinary rally game.
- `cycles/README.md`: `groups.csv`, and the count's new field if the record is described there. `RUNBOOK.md` and `README.md`: only what became wrong.
- Tests: see Proof. Edited because the behavior changes on purpose: `test_cycle_report.py` (the two "not scored" lines, the list of headings, and "No match of side-out doubles was scored"), `test_fixed_forms.py` and the helpers that build a `CountRun` (the new field), `test_count.py` (the printed lines of the command), `test_cli.py` (the list of options, for `--every-group`). No other expectation may change. The stand-ins for `fit` and `probabilities` in `test_rows.py` take the new argument, and expect the same. (Added during the work.)

Not changed: `monitor.py`, `rating_gap.py`, `weight_fit.py`, `engine_release.py`, `label_change.py`, `engine_run.py`, published records.

## Order of work

1. Before any change, save the public files of a score of `main` on a mixed ledger as the expected values of criterion 3 (a test that holds the numbers or their sha256).
2. `Group` and `eligible`. 3. Predictions and `CycleData`. 4. Baselines and the shared rows. 5. Group results and the privacy checks. 6. The count. 7. Report and `groups.csv`. 8. The stand-in and the demonstration. 9. `METHOD.md` and `cycles/README.md`.

## Risks

- **Privacy, the riskiest step (5).** The groups have no match in common with each other or with side-out doubles, so within a group only the total and `Config()`'s part can be subtracted. The one number across groups is the submitting team's share. An attack test tries it.
- **Side-out numbers move by accident**, through the start of a pool, the shared rows, or a mixed list. Step 1 guards it.
- **A second engine pass** makes a score slower, by about a second on 2,500 matches. Tuning a group with 400 history matches repeats the grids for it.
- **Two reports of a cycle** where a group is on both sides of 100: the existing comparison of match sets then warns, as it does for other tables.

## Proof

| Criterion | Test |
| --- | --- |
| 1 | `test_method_groups.py`: the numbers and group names in `METHOD.md` are those of the code |
| 2 | `test_group_results.py`: 0, 99 and 100 scored matches, tables by group, two players in an interval. `test_stand_in_cycle.py`: the report has the four groups |
| 3 | The saved numbers of step 1, and a case with singles before the first doubles match |
| 4 | `test_group_report.py` |
| 5 | `test_count.py`: counts by group, the same with unreadable scores, and rally or singles never closing a window |
| 6 | An attack test on the public files with `few_sums`, among others 19 matches between the share and a union of groups |
| 7 | `test_baselines.py`: 399 and 400 matches of a group in the history |
| 8 | `test_standin.py`: the data version of a seed, saved from `main` |
| 6, decision 10 | `test_group_biases.py`: the biases of two systems. `test_group_basis.py`: 100 matches and 20 different players in the set of the table |
| 6 | `test_group_even_calls.py`: 0, 80, 81, 99 and 100 even calls in 100 matches, of the locked release and of `Config()` |
| 6, decision 12 | `test_group_close_chances.py`: 0, 1, 19 and 20 matches that stand out, for one system and for two, with the others exactly equal, a rounding error apart and just inside or outside the limit |
| 4, 7 | `test_group_reasons.py`: the true reason for each group, and the tables whose baselines are not tuned |

The edited frozen test (decision 9) still finds the defect. In a worktree at `fea7ecb`, which has the groups and not yet the fix, with only the edited `tests/test_groups_apart.py` copied in, `uv run --locked pytest -q tests/test_groups_apart.py::test_no_sum_leaves_a_few_matches` fails on the check of the biases:

```
>                   assert not gives_a_few(row, rows[:place])
E                   AssertionError: assert not True
tests/test_groups_apart.py:181: AssertionError
1 failed
```

The second edited frozen test (decision 11) still finds its defect too. In a worktree at `fea7ecb`, with only the edited `tests/test_group_biases.py` copied in, `uv run --locked pytest -q tests/test_group_biases.py` fails on the biases, and all 15 cases pass with the rule on close chances:

```
>       assert row.metrics["favourite_bias"].withheld is hidden
E       assert False is True
tests/test_group_biases.py:41: AssertionError
8 failed, 7 passed
```

With the rule of decision 12, `test_no_sum_leaves_a_few_matches` no longer fails on its own when `_hides_favourites` is switched off, because `same_chance` or `same_share` acts first in its cycles. `test_group_results.py` and `test_group_biases.py` guard that rule: 11 of their cases fail then.

Live drive: `uv run python tests/stand_in_cycle.py --out <new folder>`. Read `report.md`, the PDF and `groups.csv`: two groups with numbers, rally singles with counts only. Then the edge paths: a count on a ledger with unreadable scores, and a score with no singles or rally match and with a candidate.

Gate, as in CI: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest -n 4`, the stand-in cycle, `uv run open-eval check-terms --repo . --require-list`, and `uv run open-eval check-cycles --repo . --base origin/main`. The checks other than the tests can run beside them.

Measured on `main` (d4a6ab5) on a stand-in with singles and rally rows added: 1,863 side-out and 591 rally matches (`measure.py`, a throwaway script):

- `prequential_predictions(scoring=None)` gives exactly the union of the side-out and the rally pass: equal.
- `predict()` on side-out doubles, with and without singles in the ledger: equal, also with a singles match 3 days before the first doubles match.
- Baselines on doubles, with that earlier singles match: equal for Elo, Glicko-2 and TrueSkill, because singles are skipped.
- The same pools started 3 days earlier: Elo and TrueSkill equal, **Glicko-2 different**. Hence the rule on where a pool starts.
- `v2` has the scale 2.28 for both scorings, `a` 0.476 for side-out and 1.0 for rally.
