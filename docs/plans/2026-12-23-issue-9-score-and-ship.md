# Plan: Score a cycle and record its ship decision (issue #9, second of three)

Risk tier: High. A score run fixes a cycle's one result for good and decides whether an engine release ships. It reads private data, writes public files, pushes to a remote and spans many files.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development`, `superpowers:subagent-driven-development` and `dataviz` (two figures): invoke. Django, Celery, allauth, API, React, Expo, email, web design: not applicable, because this is a command-line Python package.

This pull request holds `score`, the cycle report, the ship record, the engine-release check, the format of the chain counts and the list of held exports. `monitor` and relock come in the third. The rating-shift, segment and change-cap sections of a candidate report belong to #15. It says "Refs #9".

`METHOD.md` wins where issue #9 differs:

| Issue #9 | `METHOD.md`, followed here |
| --- | --- |
| Score, then lock the next cycle in one sitting | Cycle N+1 locks at the close. Cycle N is scored after the wait, on the export of 12:00 UTC on export day (sections 2 and 8) |
| Compare a candidate with the current release | Compare it with the cycle's locked release. The current release only decides whether a pass can ship (section 9) |
| Rule `defaults` | Rule `parameter-set`, which also needs the change caps (section 9) |
| Elo's K comes from the lock | Every baseline is tuned at scoring, on the history (section 6) |
| Changed hashes are allowed with `--deviation` | Such a run is evidence only and gives no result sentence and no ship (section 14) |

## Acceptance criteria

1. `open-eval score` refuses before 12:00 UTC on export day, with or without `--deviation`. Export day is the later of S + 32 days and the lock date of the next cycle. It refuses while the cycle has no stopping date or the next cycle has no lock.
2. A locked run happens only in a clean checkout of the cycle's lock tag, with the package, `METHOD.md`, `plan.md`, `cycle.json`, `release.json` and every engine as the lock fixed them. Anything else needs `--deviation REASON`.
3. The first locked run is the result. A second one is refused on any machine, because the first is public as a tag. While no locked result exists, `--deviation` is refused when nothing differs from the lock, and also unless the private log has a run of the locked code that failed on the same export with a recorded cause. So nobody can look at a result before the run that counts, and one changed comment is no way around that. The cause is the error that ended a started run before its report, or a refusal because the locked code cannot read the export or cannot make a part of the report. A run that was stopped or killed has no recorded cause, and is run again. When one of its runs wrote a report, the locked code works, and only a repeat is possible. A deviation's look at the submitters follows the same rule. Both are also refused once a look or a locked run of the locked code, one that was not refused, has read another export: the result can only come from that one, and the numbers of a second export would let somebody choose between them.
4. A locked run uses the export of the cycle's first logged run. It cannot choose another one. A look at the submitters for a deviation reads that deviation's own export and does not count as the first run. A deviation that ran does count. So after it a locked run is possible on the same export only. That run is the result, because it is the first one on what the lock fixed (section 14), and its report names the deviation, its reason, and that it came before the result. The private log is read again as the last step before the push. When any run was logged since the locked run started, a mere look included, nothing is pushed and the command asks to run score again, because the report lists every run and would leave that one out. The repeat names it. A run that only finishes an earlier one needs no such check: it commits the report of a result that is already public, and a repeat after a failed push computes everything again.
5. The report has every row, table and count that sections 5, 6, 7, 11 and 13 name for a cycle with no candidate, except the monitoring note (third pull request). Section 13's limits on percentiles hold everywhere.
6. No match dated after S affects any number. Tuning reads only matches dated on or before L.
7. Each criterion has its own sentence, word for word from section 9. No sentence says that a candidate, a cycle or OPEN passed. Every bar is strict.
8. A ship is decided only when: the run is a locked one, every criterion of the rule passes, the candidate can ship directly, and its locked release is still the current release. Section 9's other outcomes get its other sentences.
9. The ship record is public from the moment of the score run, in one push of a branch and a tag. No later step can change it. A run whose push failed leaves nothing public and can be repeated with the same result.
10. While a decided ship's pin is not on main, no window is scored.
11. A cycle with a candidate has no locked run until the sections of section 10 and the change caps can be produced (#15). Its deviation report says at the top that it is not complete, and which parts are missing. CI refuses a plan with a candidate until then.
12. A candidate with its own engine runs in its own process from its own wheel. The predictions are joined by `match_id`, and the report gives the paired count and both counts of declined matches.
13. `open-eval check-engine-release` shows whether a published release repeats an evidence candidate's predictions within 1e-12 on the same window. CI lets `release.json` change, once a cycle has locked, only for a decided ship's pin or with that record.
14. Every deviation of section 14 that the data and records can show is in the report with its count and reason.
15. Every public text goes through `write_public_texts`, with every code of every export that was read, and the hash list of the commit that is run.
16. `open-eval exports` lists each export that is held and every record that still names it. Nothing deletes an export.
17. No option or environment variable changes the clock, the package index or a guard. No test reaches the network or a remote that is not a local folder. The question to PyPI uses no proxy, and trusts only the certificates at the paths that OpenSSL was built with, whatever the environment names. Without them it is refused. No test writes into this repository's `cycles/`, `reports/` or `release.json`.
18. `score` changes nothing in `release.json`, `pyproject.toml`, `uv.lock` or the engine's repository, and tags no release.

## Files that change

New under `src/open_evaluation/`, with a test file for each (`information_report.py`, `report_numbers.py` and `cycle_result.py` are tested through `test_cycle_report.py`, and `score_sources.py`, `score_export.py` and `score.py` through `test_score.py` and the `test_score_*.py` files for its guards, candidates, retries, deviations, command and a run on the stand-in; what `check_cycles.py` gains is tested in `test_check_reports.py`, `test_check_release.py` and `test_check_branches.py`, on the small repository of `tests/proposal.py`): `window_counts.py`, `commits.py`, `export_day.py`, `criteria.py`, `releases.py`, `package_index.py`, `engine_run.py`, `cycle_data.py`, `rows.py`, `information.py`, `stability.py` (settling and weekly changes), `quartiles.py` (the only percentile summary), `play_checks.py`, `game_share.py`, `candidate_sections.py`, `report_text.py`, `cycle_result.py` (what a report is made from), `deviations.py`, `cycle_report.py`, `information_report.py` (its sections that decide nothing), `report_numbers.py` (how it shows a number), `report_csv.py`, `cycle_figures.py`, `score_record.py`, `run_record.py` (the private record of one run), `score_sources.py` (the locks, the commit that runs and what differs between them), `score_export.py` (the export and what earlier exports hold), `score.py`, `engine_release.py`, `held_exports.py`, `published_sets.py` (which matches each result is about), `compared_reports.py` (the private record of them, and how it compares with earlier runs; tested in `test_two_reports.py`). A module can be split or joined with another where the code is clearer for it; then this list is edited.

Edited: `lock.py` (its commit builder and its checks of the checkout and the remote move to `commits.py`; its reader of `--cycle` is public, for `score`; behavior unchanged, except the help of `--late-reason` and three refusals before the lock: a late reason or a plan's reason that a report could not show, such as one with a code of the export, and a candidate's wheel that needs another package or holds other files. CI passes such a plan, because it has neither the export nor the wheel), `records.py`, `intervals.py` (the number of resamples can be given, for tests), `eligibility.py` (the count of earlier matches is shared with the experience groups; behavior unchanged), `metrics.py` (the bin of a value is public, for the intervals of the bins), `candidate.py` (one way to unpack a wheel, for the lock and the score; the lock also refuses a wheel that needs another package or imports another engine), `codes.py` (codes are hidden in the messages of a candidate's engine, and text in the form of a code is found in a reason), `publish.py` (the check of a reason), `paths.py` (git ignores replace refs), `cycle_plan.py` (an engine candidate that is the release it was built on is refused), `terms.py` (a faster check of plain ASCII text; behavior unchanged), `withheld.py` (counts of withheld chains between two days), `count.py` and `lock_record.py` (docstrings only: which fields can never change), `check_cycles.py`, `cli.py`, `cycles/README.md`, `README.md` ("Layout" rows), `tests/lock_repo.py` only if it needs an addition, and `conftest.py`, `test_candidate.py`, `test_check_cycles.py`, `test_cli.py`, `test_codes.py`, `test_eligibility.py`, `test_intervals.py`, `test_lock.py` and `test_terms.py` in `tests/`.

Not touched: `METHOD.md`, `release.json`, `checks/`, `reports/`, `preregistration/`, `writeup.md`, `pyproject.toml`, `uv.lock`, the CI workflow. No `cycles/NN/` folder is made. The frozen tests of the first pull request (`test_bad_input.py`, `test_plan_rules.py`, `test_records_links.py`, `test_lock_sources.py`, `test_lock_retry.py`, `test_count_unfinished.py`, `test_push_deadline.py`, `test_git_addresses.py`, `test_ssh_addresses.py`, `test_file_errors.py`) are not edited.

## Order of work

### 1. `window_counts.py`: the chain counts

The scoring export has a third private file, `window_counts.json`, beside `matches.csv` and `withheld.csv`. `typed_json` reads it, so a missing, extra or repeated field is refused, but for one field that can be left out. The weekly exports do not need it, and `count` and `lock` ignore it.

| Field | What it holds |
| --- | --- |
| `format` | `1` |
| `exported_at` | The time of the database snapshot that all three files come from, with its UTC offset |
| `matches_sha256`, `withheld_sha256` | The sha256 of the two files it belongs to. The form allows `null` for `withheld_sha256`. Such a file is refused for now. It is not logged as a failed attempt when the rest of it is valid. With an unknown or missing field as well, it is logged as unreadable |
| `window_start`, `stopping_date` | The window that the counts are for, both days included |
| `unconfirmed_window_matches` | A list of `state`, `submitted_via` (`user` or `app`), `has_event` (true or false) and `chains`. A combination with no chain is left out |
| `corrected_window_chains` | One whole number |
| `disputed_window_chains` | A list of `state` and `chains`. An export is refused when it has more of them in a state than withheld and unconfirmed chains together |
| `expiry_runs` | The times at which the daily expiry job completed in the 48 hours before `exported_at` |
| `overdue_window_matches` | Matches of the window that a run of that job at `exported_at` would have settled |
| `withheld_window_chains` | Optional, absent or `null`. A list of `state` and `chains`, the withheld chains of the window. It must agree with `withheld.csv` state by state, or the export has to be made again. The report uses `withheld.csv` |

The last field and the `null` are there because counts by state may later replace `withheld.csv`. The locked code refuses a field that it does not know, so the form cannot change once a cycle has locked. `METHOD.md` still requires `withheld.csv`, and so does the package.

The states are those of `withheld.csv`. No combination appears twice, every count is 0 or more, and a listed one is 1 or more. The file has no code of any kind. Its hashes and window must match, so counts of another export or window are refused. `METHOD.md` fixes what is counted; this file only gives it a form. A deviation is reported when `expiry_runs` has no run at 03:30 UTC or later on one of the two days before the export time.

### 2. `commits.py`

`lock.py`'s `_Builder`, `_check_clean`, `_check_addresses` and the reading of remote refs move here unchanged, so that `score` builds and pushes commits the same way. Run the lock tests before and after.

### 3. `export_day.py` (pure)

`export_time(stop, next_lock_date)`: 12:00 UTC on max(S + 32 days, L of cycle N+1). `score` refuses when the clock or `exported_at` is before it. An `exported_at` in a later minute than 12:00 is a reported deviation with its time.

### 4. `engine_run.py` and `rows.py`: the predictions

- The ledger is every match of the final export dated on or before S. Later rows are dropped before anything else, and only their number is kept.
- Scored set: the matches that `eligible` returns in the window (L+1 to S) that the locked release predicted. Matches on which the two disagree are counted and flagged.
- Every row of section 6: locked release, `Config()`, the three tuned baselines calibrated and uncalibrated, their defaults, higher-rated team wins, coin flip. All on the common set. `fit` gets the matches dated on or before L. A calibration at either end of the grid is reported as at its bound. Untuned rows say why.
- For each row: every metric of section 5 with its two-way interval and its date interval, and the paired difference against the locked release with its paired count. No log loss for the hard call.
- `IntervalError` gives "no interval" in the report, never a crash.
- Candidate of kind `engine`: the wheel given with `--candidate-wheel`, whose record from `candidate_lock` must equal the one in the lock, is unpacked to a temporary folder. `python -I -B` runs a script that puts that folder first on the path, checks that `open_engine` was imported from it, reads the ledger from a private temporary file and prints the predictions as JSON. JSON of another shape, or a match id that is not text, is a refusal like any other failure of that engine. A wheel whose metadata needs another package outside an extra is refused. Kind `parameters` runs in this process with the locked engine. Kind `in_repository` calls the registered predictor. `CycleData.candidate_cfg` is set for kind `parameters` only. Ratings of the other two kinds need an extension in #15, which must not take the locked settings instead.
- Candidate comparison: paired differences (locked minus candidate) of Brier score and log loss on the scored-set matches both predicted, the number the candidate declined, and the number of eligible window matches the candidate predicted and the locked release declined.

### 5. `information.py`, `play_checks.py`, `game_share.py`: sections 11 and 13

The definitions are those of the first evaluation (`reports/initial-2026-11/technical-report.md`, sections 3 to 5) and of `preregistration/analysis-plan-v3.md`, section 10, with `METHOD.md`'s changes.

- By match type. Singles and rally matches in the window. Tournaments (distinct events with a match of type `tournament`) and tournament matches in the window.
- Experience groups 0, 1 to 4 and 5 or more, counted per rating format with category matches feeding overall doubles, with no burn-in: locked release, `Config()` and tuned Elo.
- Live against frozen on tournament matches of the window: frozen is a replay through the day before the match date. By experience group and all together.
- Settling and stability under the locked release on every match through S, for overall doubles: settling for players with at least 30 matches (later level: mean of the last 10; the match from which on a rating stays within 0.25 of it), weekly changes and rank correlation for players with at least 10, from replays every 7 days up to 7 days after the last match date (a week in which all of those players have equal ratings has no correlation). Section 13 allows only the median and quartiles, and only for at least 20 members. So the first evaluation's 90th percentile, largest change and lowest correlation are left out, and a smaller group gives "fewer than 20". The share of players within 0.25 and the number who never settled are left out as well, and so is the number of players behind the quartiles of the match at which a rating settled: the players of one cycle are in the next one too, so two exact numbers would tell it of a player who came in between. Brier score and accuracy by month of the window, on the scored set. The months of the history are left out: they overlap the report of the cycle before, and subtracting one from the other would give the results of a few matches.
- Reliability and point-share tables of the locked release on the scored set, and reliability of each tuned baseline on the common set, with date intervals.
- `game_share.py`: the exact expected share of a match's points, for a series too, and the favourite-side bias against it.
- For the rule `parameter-set`, the result with no burn-in, with the two counts of section 7 for its own set beside it: matches of the window with no burn-in that the locked release predicted and the candidate declined, and those that the candidate predicted and the locked release declined.
- Section 13: match-type mix; share won by the submitting team over user-submitted matches with a `submitter_team`, given only for at least 20 of them from at least 20 different submitters (20 matches of one player would give that player's share of wins), and not when 1 to 19 matches are in either these or the scored set but not in both, because the bins of `reliability.csv` would then give the results of those few; matches per submitter as median and quartiles; players outside the largest group connected by play in the ledger, and the number of groups; withheld chains in the window by state (a chain belongs to the window when any of its rows is dated in it); the counts of `window_counts.json`.
- The per-submitter distribution goes to the private run folder. Section 13 asks the maintainer to look at it, and the report says only whether that found anything. So `score` needs `--submitter-check found` or `nothing-found`. Without it, it writes the distribution (submission counts only, no result) and stops before scoring.
- A group by match type, experience or month with fewer than 20 matches shows its count and no metric. `METHOD.md` sets no limit here. The strict reading is taken, because one match's score with its prediction points at one match. A small group must not follow from a published total either. So where groups together make up matches whose total is published (match types, the experience groups of live against frozen, and the months of the window), and the hidden groups together hold 1 to 19 matches, the smallest shown group is withheld too (of equal ones the first in the table), until the hidden ones hold 20 or more or nothing is shown. Counts and totals stay. The report says of such a group that it is withheld, so that a smaller group cannot be worked out. The months hold the scored set and nothing else. They cross the match types, so a month less a match type could give a few matches too, for example 25 tournament matches in a month of 30. `METHOD.md` asks for the match types and names no table by month. So the fewest months are withheld, the smallest first, until no sum of the shown months, the shown match types and the total gives 1 to 19 matches. `tests/test_months_and_types.py` checks this by the same algebra. The table of experience groups has no published total and keeps the simple rule. The result with no burn-in would be such a total. So it shows its count only, and is said to be withheld, when any part of its matches is small. A part is the matches of one experience group that the same of the engines and tuned baselines predicted, among all that the locked release or the candidate predicted. Every published set with their results, but for the months and match types, is made of whole parts, so with 20 matches or more in each part no sum of the sets gives fewer. Months and match types are inside the scored set, where this result adds nothing to the candidate's own comparison. `tests/test_sets_apart.py` checks this by linear algebra on generated declines, with the months and match types. The ten bins of the reliability and point-share tables are shown in full, because section 5 fixes them.

### 6. `releases.py`, `package_index.py`: the current release

- Score records are the tags `cycle-NN-score` on `origin`. `score` reads them with `ls-remote` and fetches them by name, without making local tags.
- The pin of a ship is merged when a commit on main's first-parent history after the record's parent has a `release.json` that is the same release (section 9). While one is not, `score` refuses. When all are, the current release is main's `release.json`. That is the latest of the ships and the merged engine releases, because CI (step 10) lets nothing else change the file after the first lock.
- A candidate can ship directly when it is a published engine release with a published parameter set: kind `parameters` with `parameters` null, or kind `engine` with `parameters` null, a final version number and a wheel that PyPI already had, not withdrawn, at the lock time. The lock time is the strict reading: section 9 says that a candidate that was not a published release can ship only later, by an engine-release pull request, and that way stays open. `package_index.py` asks PyPI's JSON for that version. The function behind the command takes the index as an argument, for tests. If PyPI does not answer, `score` stops before it scores.

### 7. `criteria.py` (pure): the decision

- Takes the intervals, the rule, the result of the change caps, whether the candidate can ship directly and whether its locked release is still current. Gives the criteria with their sentences and one `Outcome`: `no_candidate`, `does_not_ship`, `superseded`, `evidence` or `ships`, in that order of checking.
- Every sentence is a constant with the words of section 9. A test compares each with `METHOD.md`, with quotes and line breaks normalised.
- A deviation run gets the numbers of the criteria and no result sentence.

### 8. `candidate_sections.py`: the place for #15

`REQUIRED = ("rating_shifts", "segments")` and, for `parameter-set`, `"change_caps"`. A registry, empty until #15, holds a builder for each. A builder gets the cycle's data (ledger through S, scored set, both sides' predictions and configurations, plan) and gives a section of the report, its CSV files and its private files. The one for the change caps gives `within`, `broken` or `none`. `missing(rule)` names what is not registered. Tests register invented builders.

- A locked run of a cycle with a missing part is refused before any score is computed.
- A deviation run goes on, and its report starts with "This report is not complete" and the missing parts.
- `check-cycles` refuses the plan of an unlocked cycle with a candidate while a part is missing, because the lock would fix code that can never give that cycle a result. The check is in the command and not in `check_cycles()`, whose behavior a frozen test holds.

### 9. `report_text.py`, `cycle_report.py`, `cycle_figures.py`: the report

`report_text.py` writes only what #10 will read: headings (`#` to `###`), paragraphs, `- ` lists, pipe tables, images on a line of their own, and inline bold and code. Outside text (a plan's reason, a deviation's reason) is put on one line and escaped, so that it cannot add a heading, a table cell, a link or an image. `cycles/README.md` describes the format.

Order of `report.md`: title and status (locked result, or deviation with its reason and everything that differs from the lock); plain-language summary (its range for the favourite is kept within 0% and 100%, while the tables keep the interval as computed); criteria, each in its own sentence, and the rule outcome; the candidate comparison; the baseline table with the note on fairness of section 6; calibration tables and two figures; favourite-side bias; candidate sections; the information-only results; self-submitted play; what was scored (data version, window, counts, flags); deviations; changes to the method and the code since the previous cycle's lock (which hashes changed, and the short commit ids that changed them); limitations, drawn from `METHOD.md`, "Limitations first".

Every table is also a CSV file with full precision: `rows.csv`, `differences.csv`, `reliability.csv`, `point-share.csv`, `information.csv`, `chains.csv`. Figures are SVG with their text as text, so that the checks read it, and with fixed metadata, so that the same run gives the same bytes.

### 10. `score_record.py`, `score.py`, `check_cycles.py`, `engine_release.py`

`cycles/NN/score.json` is the public record of a locked run: cycle, lock commit, `decided_at`, data version and sha256 of the export, scored matches, the sha256 of the candidate's predictions (null when there is no candidate), criteria with their numbers, `outcome`, the locked release, the release that ships (four fields of `release.json`) or null, and the sha256 of each report file.

`open-eval score --repo DIR --data DIR --records DIR --cycle N --submitter-check VALUE [--candidate-wheel PATH] [--deviation REASON]`:

1. Clean checkout, one address for `origin`, private folders outside every checkout.
2. The private lock records of cycles N and N+1 are read, and each must render to the `lock.md` of its tag on `origin`. A tag `cycle-NN-lock-r<k>` of one of the two is refused: corrected records come with relock. Such a tag of cycle N-1 refuses nothing, because that could cost cycle N its result: the report compares with the original record, and names the tags under "Changes since the previous cycle".
3. If `cycle-NN-score` is on `origin` and this machine has the run that it names, finish that run (step 10). Otherwise a locked run is refused.
4. Time guard. Then what differs from the lock is listed; criterion 2 and 3 of this plan decide between a locked and a deviation run.
5. A locked run of N is refused while cycle N-1 has neither a score record nor a published deviation report.
6. The export is parsed and kept with its counts file, and the run is logged in `scores/cycle-NN/run-<k>/run.json` before anything is computed: time, kind, reason, commit, package, export hashes and the number of resamples. `--submitter-check` is refused unless an earlier logged run of the cycle read the same `matches.csv` and its private list of matches per submitter is still there, because the report says that somebody looked. A run is refused when another one was logged after its checks. A failed run stays in the log, with the kind of its error in `failure.txt`. Two refusals are logged too, as runs of the kind `refused` with their cause and no code: the locked code cannot read the export, or cannot make every part of the report. A mistake that can be corrected is not logged: files that do not belong together, a file that is missing or not valid JSON, a wrong window or time, a wrong option. The whole export is checked before missing parts are logged. The counts are read first for that, because they name the other files. A refused run does not fix the export of the cycle. A locked run must have the export of the first logged run whose files could be read, and a repeat of it must have the same number of resamples.
7. Predictions, rows, information, criteria.
8. Texts are written to the run folder through `write_public_texts`, with the predictions (for a later parity check) and the private files beside them.
9. The remote is read again. If main, a score record or a lock moved, or if the day in UTC is not the one that the report names, stop. Otherwise a signed-off commit on `origin/main` adds `score.json`, and one `git push --atomic --no-verify` sends it to `refs/heads/score/cycle-NN` and `refs/tags/cycle-NN-score`. This is the moment of the decision. If the push fails, the message says what `origin` shows. A repeat computes the same numbers from the same export, and decides again on the current release of that moment.
10. A second commit with the report files is made on the local branch `score/cycle-NN`, not pushed, because section 15 asks that each report is read through first. The command prints how to read it, push it and open the pull request.

A deviation run pushes nothing. Without a locked result, its report says which run of the locked code failed and why. Its report goes to `cycles/NN/deviation-<k>/` in a commit on a local branch `score/cycle-NN-deviation-<k>`, with k one above the highest on main, on local and remote branches and in the run log. The score tag is read again before that commit, because the report says whether there is a locked result.

A reason that a person gives (`--deviation`, and `--late-reason` of `lock`) is refused when it holds a code of any export that the records name for the cycle, anything in the form of a code, or a forbidden term. After an S, a word counts as a submitter's code when it follows a dash, or when it follows other marks and holds a digit, so that "U.S. Thanksgiving week" passes. A deviation's reason is held to the hash list of the lock too, because the locked run shows it later. Without this, one bad reason could stop the locked run for good.

Two reports of one cycle can give away the matches that differ between them, and section 14 has both published. So each run keeps the match ids of every set that its report gives results for, in the private `published-sets.json` of its folder: the scored set, the common sets, each shown group and bin, the submitting team's matches, what the candidate predicts, and the whole ledger when the settling or weekly changes are shown. The functions that compute the results name the sets themselves (`published_sets.py`), so a table cannot be forgotten. When any set differs from those of an earlier run with a report, or such a run cannot be compared (another machine's, or one that kept no sets; a published deviation counts as this machine's only when every CSV file of it is the one that a logged run with that number wrote), the report warns at its top and the command says that the maintainer has to agree before the report is published. The warning gives no match, code or size. The hash of the export plays no part.

`score.json` is pushed before the read-through because section 9 says that a ship counts from the score run and must not wait for a merge. It holds only numbers, hashes and fixed words.

`check_cycles.py`, added to CI's existing job:

- `score.json` equals the one of the tag `cycle-NN-score`. The CSV and SVG files have the sha256 that it names. `report.md` can differ, because the read-through can lead to another wording, and the pull request shows that change.
- A report folder without a score tag has only `deviation-<k>/` folders. Published report files do not change or go away. `report.pdf` can be added (#10). A published deviation folder gains nothing else.
- Every entry in `cycles/` and `release.json` is a regular file, not a link or a submodule, and no two names differ only in case.
- `release.json` can change freely before the first lock tag. After it, the new release must be the one of a decided ship whose pin is not merged, or match a new `cycles/NN/engine-release.json` for a cycle whose outcome is `evidence` and whose locked release is the one that the base has, with no unmerged ship.

`open-eval check-engine-release --repo DIR --records DIR --cycle N` runs in the checkout of an engine-release pull request, where `release.json`, `uv.lock` and the installed engine are the new release (`check_engine`). It reads the score record of N, the kept scoring export and the kept candidate predictions of the run that gave the public result. The records folder keeps the export with its hashes, so there is no `--data`, and the predictions must have the sha256 in `score.json`. It passes when both sides predict the same matches of the window and every win probability and expected share is within 1e-12. Then it writes `cycles/NN/engine-release.json` (cycle, release, score record commit, data version, matches compared, largest difference) to the checkout through `write_public_texts`, to be committed in that pull request. The cycle's `score.json` has to be on main before, or in the same pull request.

### 11. Deviations in the report

From the count records: missed Mondays. From the lock record: a late lock with its reason, the standard plan with its reason, rows dated after L. From the export: a late export, missed expiry runs with `overdue_window_matches`, history matches added and removed since the lock (by `match_id` against `history.csv`). From the previous cycle's scoring export: matches of its window that were counted then and are not now, and those that count only now. When that cycle has a public result, only a run on the result's export is compared, and without one the report says that the window was not compared. The windows of all cycles before that one are compared with the same export, because the report of the previous cycle already has their changes up to it. So each change is reported once, under its own cycle. An export that was deleted, or that this version cannot read, does not stop the score: the report says which of the two it is and that no window was compared. The codes of an unreadable one are still collected, by their form. An older window is left out, and named, when a lock record that gives its days is missing or cannot be used. From the run log: every other run of the cycle, with its kind and reason.

`METHOD.md` asks that a late lock is listed with its reason, so the help of `lock --late-reason` now says that the report shows it.

### 12. `held_exports.py`

`open-eval exports --records DIR` prints each kept export by data version, with the counts, locks and score runs that name it, and any plan whose fitted value was made on it (from the lock tags' `cycle.json`, when `--repo` is given). It names a fit export that is missing. It never says that one can be deleted, because section 14 lets a rerun or a later count of deviations still need it, and that is the maintainer's judgement.

### 13. Docs

`cycles/README.md`: the files of a scored cycle, the scoring session step by step, the recovery after a failed push, the format of `score.json`, `engine-release.json` and `window_counts.json`, the subset of Markdown that a report uses, how #15 adds its sections, and that a plan with a candidate waits for them. `README.md`: the "Layout" rows.

## Risks

- **A wrong number decides a ship.** Every metric, difference and interval comes from the scoring core that has a parity test. New analyses have hand-computed tests. The decision is a pure function with a test for each combination of its inputs, and at each bar exactly.
- **A second look.** Guards 3, 4 and 5 of the acceptance criteria. What stays possible: someone with the export can compute anything outside this tool. The private log and the deviation rule cannot prevent that.
- **A push that lands late.** It has no closing time, unlike a lock. If two machines score at once, the tag is created once and the other push fails.
- **The tag ruleset** lets only an administrator create a tag, as for a lock.
- **A decision between CI and a merge.** CI checks an engine-release pull request when it changes. A ship decided after that check and before the merge is not seen. The pull request's own change to `release.json` conflicts in git once another pin is merged.
- **Outside text in public files.** Reasons pass the identifier and wording checks and are escaped.
- **Accepted limits.** None gives a wrong result. Most are rare.
  - A locked run that the system always kills leaves no recorded cause, so the cycle gets neither a result nor a deviation. A later version can add a rule, since a deviation runs newer code.
  - Disputed chains whose counts never balance have the same effect: every export is refused as a mistake that can be corrected.
  - A passing error, such as a full disk, counts as a failure of the locked code and opens the deviation on that export.
  - A lock of cycle N-1 that is corrected before N-1 is scored blocks cycle N, unless the third pull request merged before the two cycles locked.
  - A deviation that is logged between the last read of the log and the push, or on another machine, whose log this one cannot see, is not named by the report of the result.
  - After a deviation on an export that the locked code cannot read, a corrected export gives no result. The cycle has the deviation as evidence only.
  - When a deviation finishes while a locked run is ending, each may have been compared before the other's report existed. Then neither has the warning about two results on different matches.
  - `count` and `lock` accept a match with `win_by` 1 or a `cap` without a message. `score` refuses the whole export and logs it as unreadable, which opens a deviation on that export. A later pull request settles the rule.
  - The comparison with no burn-in was withheld in 59 of 135 simulated windows of about 415 scored matches, each time because the group 0 had 1 to 19 matches. It is also withheld when only the scored group is divided into a small part.
  - No command records the reason of a missed Monday, a late export or a missed expiry run, so the report says that none is recorded. The person who reads the report through adds it (criterion 14).
  - When matches of an earlier window changed, the report says that that cycle's result stays as it was, also when that cycle has only a deviation. The person who reads the report through corrects it.
- **Not done:** no automatic deletion, no PDF, no monitoring, no relock, no rating shifts, segments or change caps, no simulation of a plan's expected half-width.

## Proof

- `tests/test_fixed_forms.py` pins the exact text of `lock.md` and of the private lock, count and run records, because the code of a locked cycle reads what newer code writes.
- `tests/score_repo.py` builds on `lock_repo.py`: a throwaway repository with two locked cycles, count records and a small invented export with every match type, two clubs, mixed formats, withheld chains and a `window_counts.json`. Remotes are local folders and git allows no other protocol.
- Each acceptance criterion has a test, and every refusal has one that also shows that nothing changed on the remote, in the checkout's refs or in the records (except the run log).
- End to end on the stand-in: lock, weekly counts to a close by count and one by time, the next lock, scoring, a refused second score, a deviation, and a changed `METHOD.md` refused.
- Live drive (High): the same through `open-eval`'s own functions in a throwaway repository, with an engine candidate from the real wheel of 1.0.0 with other parameters and invented builders for the missing parts; a ship and its unmerged pin; a failed push; an engine-release check that passes and one that fails; `check-cycles` on merge commits.

Frozen tests, with the maintainer's decisions of 2026-12-23:

- Three changes to what frozen tests expect were kept: ad339d9 and d7b1ac5 in `tests/test_hidden_groups.py`, and 8f22b2d in `tests/test_previous_result.py`. They were approved after they were made, not before.
- `tests/test_month_groups.py` may be rewritten, because the month table is to show only the months of the cycle's own window. This was approved before the change.
- The rewritten file fails on 385b5ea, 17 times, because months of the history are in the table: `assert {'2027-01': 2...'2027-04': 23} == {'2027-03': 22, '2027-04': 23}`, and `assert 63 == 43` for the matches in the table against the scored set.
- The maintainer approved five more changed assertions before they were made: `test_the_months_by_hand`, `test_a_month_leaves_out_what_the_locked_release_declined` and `test_a_cycle_with_no_match_at_all_has_every_part` in `tests/test_information.py` (the month table), `test_a_locked_run_is_repeated_with_the_same_resamples_only` in `tests/test_score_moments.py` and `test_two_deviations_never_get_one_number` in `tests/test_run_log_race.py` (the look and the failed run are in the log too).
- The coordinator of this work, not the maintainer, approved before they were made the edits that change only a setup: a look first, or a failed run of the locked code first, in `tests/test_prediction_hash.py`, `tests/test_reason_codes.py`, `tests/test_score_moments.py`, `tests/test_run_log_race.py`, `tests/test_two_reports.py` and the helper `ScorePlace.score()`, and a candidate that declines nothing in one test of `tests/test_information.py`. The condition was that each of these tests still fails when the behaviour it is for is broken.
- The maintainer approved a correction of `tests/test_log_before_push.py` on 2026-12-24, before it landed. The deviation test loses one case that could never pass, because the locked run had already written its report at that moment. The look test runs at that later moment too. No assertion line changed. Three of its cases fail without the fix, and all four pass with it.
- `test_other_work_after_a_lock_passes` in `tests/test_check_cycles.py`, which is on main and is not a frozen test, has another input: a deviation's report instead of `cycles/01/report.md`, which is refused now while the cycle has no result. What it expects is the same. `test_a_cycle_without_a_score_has_no_other_file` in `tests/test_check_reports.py` covers the refusal.
- When a cycle is scored twice on different data, both results are published. The command and the report warn, and the maintainer is asked before the second one is published.

Measured on the default branch, for the test that says two inputs behave alike:

- The locked engine run from its unpacked wheel in a separate `python -I -B` process gives the same predictions as the installed engine. Command: `predict` on the stand-in with seed 1 under `v1`, both ways. Result: 1,600 of 1,600 predictions with equal `match_id`, expected share and win probability, bit for bit.

Gate: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest`, `uv run open-eval check-terms --repo . --require-list`, `uv run open-eval check-cycles --repo . --base origin/main`, and the test suite on Python 3.12.
