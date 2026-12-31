# Plan: Read estimates.csv and report the rating gap comparison (issue #73)

Risk tier: High. It changes what the deletion of private exports covers, it reads a new private file, and it adds numbers to a public report. A cycle's code cannot change once it has locked.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:subagent-driven-development`: invoke, there are more than 5 tasks. Django, React, Expo, email, Sentry, FastAPI: not applicable, this is a Python command line package. `dataviz`: not applicable, there is no chart.

Every commit is signed off (`git commit -s`).

## Decisions

1. **A missing file does not stop a score.** The report says that the export had no `estimates.csv`, and it has no comparison. `validate` says so before anything is logged, so that a forgotten file can still be added. The look at the submitters says so too. But the look is a logged run, so by decision 3 it fixes the export, and it says that the file cannot be added any more. A file with only its header row is not missing: it gives "not enough data" with two counts of 0.
2. **A file that breaks a rule of section 2 stops a locked run before it is logged**, also a look. The message names the line and the rule, never a code or a value. It says to export again, or to leave the file out and have no comparison. This is no "unreadable export", so it never allows a deviation. A deviation goes on without the comparison and says that the file could not be read, because it can be bound to an export that nobody can change any more.
3. **The file belongs to the export.** The first logged run fixes it as it fixes the matches and the counts: with, without or with another file is another export.
4. **Shares are published as whole percentages, and only in `report.md`.** No CSV file, no `score.json` and no command output has them. Unrounded numbers decide, and the report says so.
5. **The ends of the interval follow section 7**: withheld on fewer than 30 dates. The result still stands.
6. **`score.json` gets the field `rating_gap`** with one of the five results, only when the report has the comparison. Later reports read it there, so the rule needs no private record. No cycle has locked, so the format can still change.
7. **A cycle without a result (section 3) has no comparison either.** Its report says so. It counts as a report without the comparison.
8. **An error in the calculation never ends a run.** Its kind is logged without its message, and the report says that the comparison could not be worked out. This is how the running totals by longest break do it.

## Acceptance criteria

1. `estimates.csv` is read and checked as section 2 says: the two columns in order, UTF-8, each player code in the same export's `matches.csv` and unique, each value from 2.00 to 8.00 with exactly two decimals. A file with only the header row is valid.
2. Without the file the cycle is scored, and the report says why it has no comparison (decisions 1, 2, 7 and 8).
3. `read_gap` runs on the matches through the stopping date, with the locked release's ratings just before each match, and leaves out every match that the release declined.
4. The report follows section 11. "Not enough data" gives the two counts and no share. The other four results give the shares and the sentence that only large misses are found. The two averages are there from 400 players on, whatever the result, each with one decimal.
5. An official report says when two reports in a row reopen the decision, by cycle number: cycles that were declared ended are skipped, any other result or a missing comparison in between breaks the row, and a cycle without a report or a declaration in between is waited for. A deviation's report says that only official reports count.
6. The new numbers follow the rules of #69 as far as they apply, and `METHOD.md` says what was checked and what is accepted.
7. The file is private, is kept with its export, and is deleted with it. Two runs on the same matches with other estimates are told apart.
8. The stand-in can include made-up estimates, and the demonstration cycle uses them.
9. The sentence in section 11 that no code reads the file is gone.
10. A stand-in cycle with estimates has the comparison in its report, and each of the five results has a test.
11. No public file holds a player's estimate or code. The comparison changes no criterion, outcome or ship. Every other part of the report, and every other file, is the same with and without the file.

## Files that change

New:
- `src/open_evaluation/estimates.py`: `ESTIMATES_FILE`, `EstimatesError(OpenEvalError)` with exit code 1, `parse_estimates(data, players) -> dict[str, float]`, `estimates_csv(...)`. It must not be an `InputError`, because `score` logs those as an unreadable export.
- `src/open_evaluation/gap_comparison.py`: `GapComparison` (the reading, whether the ends are shown, the two averages, or why there is none), `compare_gap(data, estimates)`, and `gap_series(results, ended)`, a pure function that gives every pair of cycles that reopens the decision and every pair that waits, with the cycles it waits for. A waiting pair is two results off on the same side with only ended or unsettled cycles between them, at least one unsettled.
- `src/open_evaluation/gap_comparison_report.py`: the text.
- Tests: `test_estimates.py`, `test_gap_comparison.py`, `test_gap_comparison_report.py`, `test_gap_scored.py`, `test_estimates_kept.py`.

Changed:
- `records.py`: `Export.estimates` and `estimates_sha256`; `read_scoring_export` reads the file when it is there, after every path was checked, and a broken link is an error; `keep_export`, `kept_export` and `kept_files` handle `estimates-<12 hex digits>.csv` beside the counts; the list of such files.
- `run_record.py`: `estimates_sha256: str | None = None`; `is_of` and `kept_export` use it.
- `score_export.py`: the message of `check_same_export`; `_made_and_deleted`, whose set of the files of one export has to know the new file, or a deleted export with estimates gets a wrong time; the calls of `kept_files`.
- `held_exports.py`, `retention.py`: the new file is named by its run. One that no logged run names stays until 18 months, as with the counts.
- `score.py`: read the file after `read_export_for` and before any refusal is logged; `_record`; the text of `_other_export`, which says "The counts differ"; `_compute`; `_say_listed`; the field of `ScoreRecord`.
- `cycle_result.py`: the comparison and the series, with the checks that a cycle without a result has no reading and a deviation has no series.
- `score_record.py`: `rating_gap`, a `Literal` of the five words left out when `None`, refused with fewer than 20 scored matches or `nearly_all_even`. `typed_json.py` reads no `StrEnum`, and a test keeps the words equal to `Outcome`.
- `cycle_report.py`, `information_report.py`: the part at the end of "For information only", and one sentence in a report without a result. An official one also names the pairs of criterion 5 if there are any, because a declaration can complete one meanwhile.
- `compared_reports.py`: the matches behind the shares in a field of their own.
- `report_numbers.py`: the function that names cycles in a sentence, which `information_report.py` had for itself.
- `lopsided_teams.py`: only its docstring, which names the shares of the comparison as an exception.
- `rating_gap.py`: only its comment "No report uses this yet". The rule and the calculation stay.
- `validate.py`: `estimates: N` or `estimates: no estimates.csv`.
- `.gitignore`: `estimates.csv`, a second net as for `matches.csv`.
- `standin.py`: `--estimates`. A share of the players gives the invented skill at the start plus noise, cut to 2.00 to 8.00. It draws from a generator of its own, so the matches stay the same.
- `tests/stand_in_cycle.py`: the scoring export gets the estimates of the players in it. The weekly exports never do.
- `METHOD.md`: section 2 (decisions 1 to 3), section 11 (decisions 4 to 8, the check of criterion 6, no sentence that no code reads the file).
- `cycles/README.md` (steps, `score.json`, deletion, what later code must keep), `RUNBOOK.md` (the export step), `README.md` (the row on the code, the stand-in).

## How the parts fit

- Ratings just before a match: `player_ratings_before(data)` in `segment_groups.py`, cut to the matches in `data.locked`.
- The average rating: `rate(data.ledger, data.cfg, data.stop)["doubles"]` over the players that `GapReading.players` counts. `rating_gap.py` gives only their number, so `gap_comparison.py` builds the set from `counted_matches`, and a test keeps the two equal.
- `compare_gap` runs inside a `recorded_sets()` of its own. When it shows a share, it names the usable and the counted matches with `publishes`. `published-sets.json` keeps them apart, as `gap_sets`, and they are compared only when both reports show a share. So a report without the file, or with "not enough data", causes no warning beside one with a share.
- The series takes `remote.scored` and `ended`. `_check_nothing_changed` already refuses a push when either moved.

## Order of work

1. `estimates.py` and `validate`.
2. `records.py`, `run_record.py`, `score_export.py`, `held_exports.py`, `retention.py`.
3. `gap_comparison.py` with the series.
4. `score_record.py`, `cycle_result.py`, `score.py`.
5. The report text.
6. The stand-in and the demonstration cycle.
7. `METHOD.md` and the guides.
8. The gate, then the live drive.

## Risks

- **Riskiest: step 2.** A file that deletion does not know would stay on the disk, or stop every later deletion. The tests delete an export with estimates, one with two files of estimates, and one whose deletion stopped halfway.
- A new way to stop a score. Only a file that breaks a rule does, before anything is logged.
- A share could give away how a few matches ended. See Proof. A reader also lacks the estimates, which are private.
- Files that tests pin, such as `test_fixed_forms.py` and `test_later_reports.py`, change because the format does. Only their expected fields may change.
- Not done: any change to the rule or the calculation, the export in the backend (openpickleball/backend#862), and a refusal of `estimates.csv` in a weekly export, which is never read.

## Proof

- 1: `test_estimates.py`. 2, 3, 5 and 11: `test_gap_scored.py`, by whole scores. 3 and 5: also `test_gap_comparison.py`. 4: `test_gap_comparison_report.py`, one test for each result. 7: `test_estimates_kept.py`. 8 and 10: `test_gap_scored.py` on the stand-in, with the limits of the rule patched for the four results that its 189 players cannot reach, and `test_stand_in_cycle.py`. 6 and 9: `test_method_rating_gap.py`.
- 11 compares every public file of two scores, with and without the file, apart from the new part, the hashes in `score.json` and `rating_gap`. It also compares the decision of a cycle with a candidate.

Measured on the default branch (ee384ea):

- A score with an invalid `estimates.csv` in the data folder and one without the file: every public file apart from `score.json` was the same, and the word "estimate" is not in `report.md`. So main ignores the file, and the tests for criterion 11 start from equal reports.
- On the stand-in with seed 1 the matches that a live replay counted are those that the release predicted (1,600 of 1,600), so `data.locked` is the right cut.
- `read_gap` took 0.1 s there. With invented estimates it had 85 players, 935 usable matches and "not enough data".
- Turning the result of one random counted match around and working out all ratings again, in 600 tries: six invented leagues of 800 players with mixed courts, each read at 2,500 usable matches and each with a verdict, under `v1`. The largest move was 0.15 points for the main share, 0.27 for an end of the interval and 0.14 for the check, and the mean was 0.02 to 0.03. A rounded number changed in some tries: the main share in 4, the check in 9, the low end in 35, the high end in 1. These are the largest moves of the tries and not a bound. A reader would also need the private estimates. This replaces a first measurement, which kept the later ratings as they were.

Live drive (High): the demonstration cycle; a score without the file; one with a file that breaks a rule; `validate` on each; `delete-exports` on an export with estimates.

Gate, from `.github/workflows/ci.yml`: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, the whole of `pytest`, `uv run python tests/stand_in_cycle.py --out <new folder>`, `uv run open-eval check-cycles --repo . --base origin/main`, `uv run open-eval check-terms --repo . --require-list`. The suite took 5 minutes in one command on 24 processors. Run it as three parts of the test files at the same time with `-n 7` each, beside the other checks. The parts together hold every test file, and the sum of the tests is compared with `pytest --collect-only`.
