# How a cycle ends: plan for #31, second pull request

Part of [#31](https://github.com/openpickleball/evaluation/issues/31). This plan was not separately approved. The rules are the owner's decisions on #31, and the text of `METHOD.md` is the text that the owner approved ([comment](https://github.com/openpickleball/evaluation/issues/31#issuecomment-8061798989), changes 1 to 13). Changes 14 to 20 (small numbers, approved exceptions to the change caps) come in a third pull request, which closes the issue.

Risk: high. A wrong rule here can delete an export that is still needed, count a lock that must not count, or lose a result.

## What changes

1. **`METHOD.md`**: changes 1 to 13, word for word.
2. **`cycles/NN/ended.json`**: `{"cycle": 2, "reason": "..."}`, written by hand and merged by a pull request.
3. **The time of a lock**: `score` and `lock` ask GitHub's public activity log.
4. **A lock in the place of a late one**: the same plan, the next number.
5. **`delete-exports`**: keeps a cycle's exports until its result or its declared end.
6. **`cycles/README.md`**: how to declare a cycle ended, and what to do after a late lock.

No command or option is added.

## The declaration (`ended.py`)

- It counts when it is on origin's main, the cycle has a lock tag and no score tag, and the private log has no finished locked run of the cycle. A finished run has `report/report.md` and no `failure.txt`. A declaration of a late lock counts beside a finished run too, because that lock never had a result.
- The reason is one line of printable ASCII, not empty and not in the form of a code. With exactly `locked late` the lock never counted. A near miss such as `Locked  late` is refused.
- `check-cycles` refuses one that is not valid, that is for a cycle with no lock tag, or that is new for a cycle with a score tag. One that is on main can neither change nor go away. It does not complain about one already on main beside a score tag, because a race between the two would leave every later pull request red.
- `score` refuses a locked run of a cycle that is declared ended. A deviation is possible without a failed attempt of the locked code, since no result can come any more. Neither is possible for a late lock.
- `score` of the next cycle accepts a declared cycle before it, and its report lists the declaration with its reason. It refuses while the cycle before has a finished run that is not public, and says to run that score again.

## The time of a lock (`lock_times.py`)

GitHub's log of a repository (`GET /repos/OWNER/REPO/activity`) lists when a branch was created. It is public, needs no login, goes back to March 2023 and keeps deleted branches. It never lists tags. A lock pushes its branch and its tag together, so the first creation of `lock/cycle-NN` gives the time, once it is at the commit of the tag.

- One request, oldest first, for that branch and kind of event. It carries no login and nothing about a person or this computer. The certificates and the refusal of proxies and redirects are those of the package index.
- Late is at or after 10:00:00 UTC on the lock date.

| Answer | `score` of that cycle | `lock` of the next cycle |
| --- | --- | --- |
| In time | goes on | goes on |
| Late, or first created at another commit | refuses: declare it ended, "locked late" | refuses, unless it is declared so |
| No network, rate limit, a time-out, a redirect (renamed repository), 404, another form, not in order of time, no such event | refuses: does not count until GitHub shows it | refuses |
| `origin` is not on github.com | refuses | warns and goes on. Nothing can be asked, and no such lock can ever be scored |

- Later creations of the branch change nothing: a branch that was deleted and restored keeps its first time. For the same reason a long list with more pages is no problem, because the first event is on the first page.
- `lock` asks nothing about a cycle that is declared ended for another reason, so a cycle whose time GitHub never shows has a way out. It then needs that cycle's count, as always.
- `lock` waits a few seconds at most, before it reads the export. The clock is read again before the push, as today.
- After its own push, `lock` prints what GitHub shows. That never makes it fail.
- The functions take the question as a parameter, as with the package index. No option changes it, and no test reaches the network.

## A lock after a late one

- N is declared `locked late`, and GitHub shows it. The lock of N+1 needs no count of N. It keeps the stop that N's own lock record has, which is empty when no cycle before counts. `--late-reason` follows from that stop as today.
- `cycle.json` of N+1 is the one of N, but for `cycle` and, in the candidate, `built_on`, `package_version` and `package_sha256`, and `parameter_fingerprint` when `built_on` differs. With no plan merged for N there is none for N+1. Otherwise the lock refuses, and so waits for the plan.
- "The cycle before" is everywhere the last one that was not locked late: in the locks of a score, the earlier exports, the changes since the previous lock, and in `delete-exports` the export that the next cycle compares with.
- When the lock of N+1 took the count of N although N is declared `locked late`, `score` refuses, because the records contradict each other.

## `delete-exports`

- A cycle holds its exports until it has its result (score tag, and `report.md` on main) or a declaration that counts. Then until 90 days after the latest of: its last report on main, its declaration, its last run on that export. Never past 18 months.
- A missing count is accepted only for a cycle that is declared `locked late` and whose next cycle is locked. This is stricter than "when the next one is locked": any other missing count is a lost record.
- The warnings about a cycle with a report and no result go, because that state no longer makes an export due.
- The three names of the rules stay. The text of `after-report` becomes "an export goes 90 days after the last report of its cycle, or after the cycle was declared ended".

## Changes after the first review

Each one removes a cause that the review found. Where this section and the text above differ, this one holds.

- **A. A declaration is checked before it is merged**, because it is final. `check-cycles` asks GitHub about each new `ended.json` that is valid, has a lock tag and has no score tag. The commit and the lock date come from the tag.

  | GitHub | `locked late` | Another reason |
  | --- | --- | --- |
  | In time | refuses | accepts |
  | Late, or first created at another commit | accepts | refuses: the reason has to be `locked late` |
  | No clear answer, for whatever cause | refuses: run the check again | accepts, and ends with a WARNING: nothing shows the time, the declaration is final once merged, run the check again before the merge |

  The owner approved this form. An earlier one told an answer that can still come from one that never can. A checkout without `origin` counts as no clear answer. `check-cycles` waits as long as `lock` does, 5 seconds.

- **B. `locked late` does not count beside a finished run.** `METHOD.md` section 14 has no exception, and a locked run only starts once GitHub showed the lock in time.
- **C. A finished run is a locked run with `report/report.md`**, whatever else is there. The run writes its private files and the other public files first, and `report.md` after them, in one step.
- **D. A run in flight when the declaration is merged writes no report.** Just before it writes its files, it reads the declarations on origin's main again, by the same rule, and refuses when its own cycle is among them. One beside an earlier finished run does not count, so the repeat goes on. Neither this refusal nor a lost connection there counts as a failed attempt of the locked code.
- **E. Each window is compared since the newest export that a public report of it was made from.** Reports of its own cycle and of every later one before this one count, but not of cycles declared `locked late`. For a cycle with a result, the export is that of the result, and for one with only reports of deviations it is that of each deviation whose report is on main. Newest means by `exported_at`, and an export that was made after the one that is scored never counts, because the changes would be counted backwards. In the ordinary case this is the export of the cycle before. Without any such report it is the export of the first locked run of the window's own cycle, or else of its first run. The same run stands for a cycle when this machine's log lacks its last public deviation. When the chosen export is gone or cannot be read, only a newer one of a later cycle without a report can stand for it, and the report says which changes were not compared. A gone export was made at the latest when the first run on it began, or at the time of the public result. When `delete-exports` recorded its deletion, it was made on the `first_day` of that record. An export of a later day is then newer, and one of an earlier day is older. The order of two exports of one day stays unknown, unless the first run on the gone one came before the other was made (`test_two_exports_of_one_day.py`). In doubt, the window is not compared. Otherwise the report says that the window was not compared, and why. `delete-exports` holds the exports that can be chosen for a cycle (`runs_to_compare`) for the next cycle, and no longer, because section 14 does not allow more.
- **F. Later reports give the alarms of an ended cycle**, as section 12 asks: the date, the checkpoint and the finding, or that no finding was recorded, for each declared cycle that the report lists, unless it is declared `locked late` or has a public report of its own, which is the report of a deviation on main. What the report of another cycle had does not matter. So a finding that is recorded while a score runs is in the next report. No figure is given. Damaged or lost counts, monitoring records and notes of that cycle never stop the score: the report says that they cannot be read. A damaged run log does (see Known limits). A cycle without an alarm, or without a monitored count, is named too. A finding that this report cannot show is left out, as the reason of a correction is.
- **G. The plan that a lock replaced by the standard plan is read from the commit before it.** The export of its fitted value stays while the lock is the newest one or is declared `locked late`. `cycles/README.md` says where to copy such a plan from.
- **H. The lock after a late one refuses a stale plan** when the late lock had not found it stale, and when the same plan is valid with the present release in `built_on`. In every other case the standard plan locks, as section 8 says.
- **I. Two sentences of the report are true again:** the one that there is no earlier lock, when cycle 1 locked late, and "It is a rerun", when nothing ran before.
- **J.** A time that no calendar has is an unclear answer. `check-cycles` names `ended.json` among the files of a cycle without a result. The check of an engine release reads late cycles as `score` does.

## The third round

- **Found** by the verifier of this change, who reproduced it: `score` looked only at the cycle just before. With cycle 2 declared ended, cycle 3 was scored although cycle 1 was still open, even when cycle 1 had a finished run whose push failed.
- **Fix:** both checks, for a cycle without a result and for a finished run that is not public, go back to the last cycle that is not declared ended, for whatever reason it was declared. The refusal for a finished run says that it has to be published before its export is 18 months old. `test_open_cycles.py` tests this.
- **Left as it is:** a deviation of a declared cycle does not follow the order, because it is evidence only. The last finder found this.
- **Reading of `METHOD.md`:** section 14 says of a declaration "The next cycle can then be scored". This change reads it with the order of the cycles before it.
- **Approved** by the coordinating session, not by the owner.

Two known limits were fixed after that. The owner asked for a sound method above all, and the coordinating session then set a general rule: whatever the round, fix anything that lets a result be dropped after it was seen, or that gives a wrong number. That rule approves both fixes. The owner did not approve them one by one.

- **A finished result could be passed by.** Found and reproduced by the last verifier: a locked run of cycle 1 failed, the report of a deviation of it came onto main, and cycle 2 got its result. Then the locked run of cycle 1 was repeated and finished, and its push failed. Cycle 3 was scored without a word. Now `score` looks at every earlier cycle without a result, the oldest first, and refuses while one has a finished run, whatever is on main for it. This replaces the fix above for finished runs. The check for a cycle with neither a result nor a report stays as described there. Publishing the waiting result stays possible, and so do a deviation and finishing a public result. `test_waiting_results.py` tests this.
- **Changes were counted against an export that no public report was made from.** The limit was known since the second review. When the first deviation of a cycle crashed or was never published, its export was still the base. The next report's counts of changed matches were then wrong against what was published. E has the new rule. `test_published_deviations.py` tests this.

The soundness check after that reproduced three more. The coordinating session approved their fixes by the same general rule, not the owner.

- **A report counted backwards.** The last public deviation of cycle 1 had read an export that was made after that of cycle 2. The report of cycle 2 then said that a match no longer counts, although it was only confirmed later. After a first fix, cycle 3 still went by the number of the cycle: it compared with the older export of cycle 2 and gave a change that cycle 1 had reported already. So E now goes by the time of the export. `test_later_exports.py` and `test_base_of_each_window.py` test this, with counts that the tests work out from the files themselves.
- **A deleted export was taken for a newer one.** The export of cycle 1 was first scored after that of cycle 2 was made, and was then deleted by the rules. Its time was that of the first run, so it hid the right base, and the report of cycle 3 never counted the changes. The record of the deletion now gives the day. Two exports with the same rows share a folder, and the record has the day of the first of them. When it names another file of counts too, the other one can be of a later day, and the first run stays the latest time. `test_times_of_deleted_exports.py` and `test_same_rows_exported_twice.py` test this.
- **The report of a public result could not always be finished.** It was checked with the codes of the first run of the cycle before, which the check before the push did not have. `score.json` has the hashes of the texts, and it is compared byte for byte with the public one, so the report is the one that passed. Finishing it now reads only the lock and the runs of its own cycle. A damaged record of an older cycle does not stop it. `test_finish_a_public_result.py` tests this.
- **A code of another run of an earlier cycle could get into a report.** There are two sets of codes now. The whole report, and with it each text that nobody can change any more, is checked as on main: with the codes of the scored export, of the lock's history and export, of the cycle's own runs and of the exports that are compared. A text that can still be reworded or left out is also checked with the codes of all runs of all cycles so far (`known_codes`). A new `--deviation` reason is then refused, and the reason of a declaration or of a correction and the finding on the alarm of an ended cycle are left out, also when an old file cannot be read. That set is read only when there is such a text. `test_unpublished_deviations.py`, `test_codes_of_older_cycles.py` and `test_texts_and_older_codes.py` test this.
- **A deviation could be seen and dropped.** It made its report and was never published, its cycle was declared ended, and no later report said that it had run. Now every report lists the deviations of all earlier cycles in the private log that made their report and have none on main: the cycle, the numbers of the deviation and of its run, and the time, without a figure or a reason. That goes for cycles with a result too, and no such deviation stops the score. A report without such a deviation has no such list. `test_unpublished_deviations.py` tests this.

## Known limits

- A repository that is renamed, private or not on github.com cannot prove the time of a lock.
- When another machine made the last public deviation of a cycle without a result, this machine's log lacks its run. The export that stands for the cycle can then differ from the one that the public report was made from, and the changes between the two are reported twice or not at all. Two machines with a private log each can also give two deviations the same number. When the other one's is public, this machine takes its own run with that number for it, so the comparison can use the wrong export, and its own deviation is not named as unpublished.
- The check for a finished run needs the machine with the private log.
- A cycle that never ran has no export, and none stands for it. Its window is not compared even when a later export is there, unless a later cycle has a public report. The report says so.
- With a result and a public deviation on a newer export, the next report compares with the export of the result. So it can give changes again that the report of the deviation gave already. It is the same on main.
- When nothing is compared with the previous cycle, the codes of an export that one of its runs read are still in the set that checks the whole report. One of them can stop a text that nobody can change any more. It is the same on main, and tests on main need it.
- When an earlier export was deleted, a report can say that a window was not compared although a comparison was possible, or give another reason why it was not. In 3,600 random histories, 949 of them with recorded deletions, this was so for 21 of 7,881 windows, all in histories with a deletion: for 9 a comparison was possible, and 12 had another reason. No window was compared with a wrong export. These histories leave out one case, because the record of a deletion does not say which reading gave its day. When a lock or a weekly count read exactly the same rows on an earlier day than the scoring export, the day is that earlier one. An export in between can then be taken for the newer one, and changes be given twice. When this version cannot read the time in the file of counts, the day is that of the first reading, which can be too late.
- A damaged `run.json` of a cycle that was declared ended stops `score`, `lock` and `delete-exports` until the right file is back, because it can hide a finished run. The message does not name the file, as with any damaged run log before. `cycles/README.md` says where to look. Nothing is deleted or published meanwhile. A damaged `run.json` of any other earlier cycle, also of one with a result, stops `score` for every later cycle, because it can hide a finished run or a deviation that has to be named.
- A code that only an export of an older cycle has, and that is written without its form, stays in a text that nobody can change any more: the reason in a merged plan, of a late lock or of a logged run. Stopping the cycle over such a word would be worse, because the word can be an ordinary one.
- A declaration that is merged in the seconds between the last look at main and the writing of `report.md` does not count, and the result stands.
- A finished run whose push failed must be published at least a week before its export is 18 months old, because `delete-exports` can take the export from then on. Otherwise no later cycle can be scored without a change to the method. The run needs that export to be repeated. Once it is gone, the cycle can neither get its result nor be declared ended. The refusal and `cycles/README.md` say so. They give no date, because the rule for the first day of an export is part of `delete-exports`.
- When the private `scores` folder is lost and a declaration was merged beside a finished run, which the guide forbids, `delete-exports` lists the export of that cycle's lock from the 91st day on. The scoring export stays. Once the `scores` folder is back, the result can still be made, and its report says that the changes to the history were not counted. Without that folder the declaration counts, and the cycle gets no result. The coordinating session accepted this.
- A finding that is recorded after the report of a deviation of an ended cycle is in no later report, unless another deviation of it runs.
- After a late lock, the code of a candidate in this repository can change. The pull request shows it.

## Tests

Tests on main count as frozen. The approved changes are in the table below, which is filled in with the final names.

New tests come first and are frozen: the declaration, the answers of GitHub in the table above (also a renamed branch, a branch deleted and pushed again, and one that somebody created before the lock), late locks end to end (N late, N = 1 late, two in a row), a killed run that is declared ended with the next cycle scored, and the retention cases.

The job `test` in `ci.yml` took 28m17s of its 30 minutes on this pull request, so its limit is now 60 minutes. The coordinating session decided this.

## Changed tests on main

| Test | Before | After | Approved by |
| --- | --- | --- | --- |
| `test_retention_open_cycle.py::test_the_export_of_the_lock_is_not_due_without_a_warning` (2 cases) | The export is due, with a warning | `test_the_export_of_the_lock_stays_without_a_result`: it stays, and nothing warns | Owner |
| `test_retention_open_cycle.py::test_the_scoring_export_is_not_due_without_a_warning` (2 cases) | Three exports are due, each with a warning | `test_the_scoring_export_stays_without_a_result`: all three stay, and nothing warns | Owner |
| `test_retention_open_cycle.py::test_the_warning_comes_before_the_first_file_goes` | The warning is printed before the first deletion | `test_nothing_of_a_cycle_without_a_result_goes`: `--delete` leaves every private file, and the list says why | Owner |
| `test_retention_open_cycle.py::test_each_cycle_without_a_result_is_named_with_all_that_it_loses` | Each warning names the cycle and its losses | Removed, because there are no warnings | Owner |
| `test_retention.py::test_without_delete_the_command_only_lists` | The old text of the rule `after-report` | The new text | Owner |
| `test_retention_advice.py`: `test_the_real_lock_finishes_it`, `test_the_records_of_an_unfinished_lock_stay` (2), `test_an_unfinished_lock_that_origin_does_not_have`, `test_a_cycle_that_locked_needs_its_lock_back` (2), `test_a_folder_with_a_record_can_be_moved_out` (6), `test_a_record_that_can_be_read_is_one_too` | Two readings have the same `due`, `kept`, `stuck` and `warnings` | The same without `warnings` | Owner |
| `test_retention_locked_on_main.py`: `test_its_own_lock_file_proves_it` (5), `test_that_of_a_later_cycle_proves_it` (2), `test_records_one_level_too_deep_are_not_given_up`, `test_a_damaged_count_of_an_unfinished_lock_gets_both_advices`, `test_a_finished_lock_is_none_before_and_after_its_merge` | As above | As above | Owner |
| `test_retention_no_count.py::test_with_the_count_back_it_works_as_before` | As above | As above | Owner |
| `test_retention_locked_on_main.py::test_that_of_a_later_cycle_proves_it` (2), `test_retention_doubts.py::test_a_scoring_export_that_no_run_names_stays` | Cycle 1 has no score tag | Setup only: the test deletes the tag that the helper now makes | Coordinator |
| `retention_repo.py`, `Kept.report`: `test_retention` (14), `test_retention_checkpoints` (10), `test_retention_exact_names` (1), `test_retention_ways_out` (2) | A report came onto main without a result | Setup only: the result comes first, with its score tag, as in a real cycle | Coordinator |
| `score_repo.py`, `ScorePlace.score`, and the local options in `test_monitoring_stays_private.py`, `test_reasons_in_report.py`, `test_score_command.py` and `test_submitter_look.py`: `test_check_branches` (1), `test_corrected_cycles` (28), `test_corrected_previous_lock` (3), `test_correction_chain` (5), `test_corrections_in_report` (6), `test_corrections_long_ago` (4), `test_deleted_exports` (10), `test_disputed_chains` (3), `test_early_deviation` (14), `test_ended_runs` (10), `test_engine_release` (24), `test_export_order` (12), `test_known_reports` (5), `test_log_before_push` (4), `test_monitor` (1), `test_monitoring_stays_private` (5), `test_old_lock_records` (4), `test_older_windows` (2), `test_one_sided_confirmation` (3), `test_operator_words` (2), `test_prediction_hash` (4), `test_previous_result` (2), `test_reason_codes` (19), `test_reasons_in_report` (22), `test_refused_corrections` (19), `test_refused_counts` (5), `test_release_after_a_late_run` (1), `test_relock` (5), `test_replaced_commits` (1), `test_retention_doubts` (1), `test_retention_open_cycle` (2), `test_run_log_race` (2), `test_score` (19), `test_score_candidate` (19), `test_score_command` (5), `test_score_deviation` (14), `test_score_guards` (45), `test_score_moments` (4), `test_score_retry` (15), `test_score_snapshot` (19), `test_score_standin` (1), `test_submitter_look` (3), `test_two_reports` (8), `test_under_13` (2), `test_unfinished_corrections` (11), `test_unreadable_previous` (3), `test_whole_cycle` (1), `test_window_without_result` (1), `test_withheld_counts` (3), `test_wrong_record_deviation` (8) | `score` ran without a question to GitHub | Setup only: `in_time` stands in for GitHub's log | Coordinator |

## Changed tests that are new on this branch

These were frozen too. Each came out of the freeze only for this edit.

| Test | Before | After | Approved by |
| --- | --- | --- | --- |
| `test_retention_ended.py::test_a_late_lock_starts_them_also_beside_a_finished_run` | A declaration `locked late` counts beside a finished run | `test_a_declaration_of_a_late_lock_beside_a_finished_run_starts_none_either`: it does not count, and the exports stay (cause B) | Owner |
| `test_ended_cycles_scored.py::test_a_run_that_failed_after_it_wrote_its_report_is_not_finished` | The declaration counts, and the next cycle is scored | `test_a_run_that_failed_after_it_wrote_its_report_is_finished`: it does not count, and the next score is refused (cause C) | Owner |
| `test_retention_ended.py`: `test_the_days_start_with_the_declaration`, `test_a_report_after_the_declaration_starts_them_again`, `test_a_run_after_the_declaration_starts_them_again` | The helper on main leaves a `report.md` in a run that has to be an unfinished one | Setup only: the test removes that file (cause C) | Coordinator |
| `test_texts_and_older_codes.py::test_a_fixed_reason_with_an_older_code_stops_nothing` (2 cases) | Both cases expect the reason in the report | Only that of the late lock is expected there, and the report of cycle 2 has to be there. The report shows a plan's reason only with a candidate, as on main | Owner |
| `test_times_of_deleted_exports.py::test_a_late_run_on_a_deleted_export_does_not_make_it_newer` | It merged its reports with the real date of the computer, so it failed from 4 May 2027 on | Setup only: the merges have the date of the test | Coordinator |
| `test_lock_after_late.py::test_the_command_says_what_github_shows_of_its_own_lock` | The line of the output is picked with `"github.com" in one`, which CodeQL reports as an unsafe check of a URL | The same line is picked with `re.search`. No assertion changed | Coordinator |

The new tests of this round are `test_declaration_proof.py` (A, and the time of J), `test_declared_meanwhile.py` (B, C, D), `test_windows_after_ended_cycles.py` (E), `test_alarms_of_ended_cycles.py` (F), `test_replaced_plans.py` (G, H), `test_replaced_plan_of_a_late_lock.py` (G) and `test_true_sentences.py` (I, J). `test_later_reports.py` came after the second review: a damaged record of an old cycle does not stop the finishing of a public result (E), and the alarms and findings that a later report gives (F).

## Proof

The counts in the last two rows are the cases that fail with the new code and the old helpers, 27 and 410. `test_without_delete_the_command_only_lists` has a row of its own and is not in the 27. Everything else on main passes unchanged.

Before the new code was there, the new tests failed on the missing modules. With the two new modules alone they failed on the missing parameter `lock_times` and on the old rules.

The whole suite also passed in a network namespace that has only the loopback device, with a hook that refuses and records each connection or name lookup of another computer. It recorded none.

One read-only question to GitHub about a branch of this repository showed that the real answer has the expected form and order.

### Planted defects

Each defect was put into the production code alone, with the changed tests as they are now, and taken out again. The table names the tests of the changed groups. Other tests can fail too.

| Kind of edit | Defect | What failed |
| --- | --- | --- |
| Comparison without `warnings` | `Records.finish` deletes the monitoring records of the cycle | `test_retention_advice.py::test_the_records_of_an_unfinished_lock_stay` (2): the two readings differ |
| The same | `read_retention` remembers a refusal, and adds a line to `stuck` in later readings. The defect wraps `_read_origin` and `_read_named` | `test_a_cycle_that_locked_needs_its_lock_back` (2), `test_its_own_lock_file_proves_it` (5), `test_with_the_count_back_it_works_as_before`: the two readings differ |
| `in_time` in local options | `run_score` prints the monitoring records | `test_no_figure_of_monitoring_reaches_the_public_or_the_terminal`: figures in the output |
| The same | The call of `_check_findings` is gone | `test_the_refusal_of_an_alarm_comes_before_that_of_the_export`: another refusal |
| The same | `_say_listed` names no missing note | `test_the_printed_commands_record_what_is_missing`: an empty list |
| The same | `_say_listed` does not say "No result was computed." | `test_the_first_run_says_where_the_list_is_and_how_to_go_on` |
| The same | The call of `check_looked` is gone | `test_submitter_look.py` (3): did not raise |
| `in_time` in `ScorePlace.score` | `_check_locked_run` does not compare the commit with the lock's | `test_score_guards.py::test_a_run_on_main_is_refused_with_advice`: a prediction was computed |
| The same | `_prepare` lets a deviation run without a failed run | `test_early_deviation.py`: did not raise |
| Score tag made by the helper | `DAYS_AFTER_REPORT` is 91 | `test_retention.py::test_the_export_of_a_cycle_stays_through_the_90th_day_after_its_report` |
| The same | A cycle with its result and report starts no days | `test_retention.py::test_each_export_is_due_by_the_rule_that_holds_it` |
| Score tag deleted in a test | An export whose `window_counts.json` no run names can go | `test_a_scoring_export_that_no_run_names_stays` |
| The same | A `lock.md` on main proves no lock (`_check_records` without `merged`) | `test_that_of_a_later_cycle_proves_it` (2): in one case the command ends well. The other, `[counts]`, still refuses, with another message |

In the same way, 30 defects in the new code were each caught by a new test. One of them, a `report.md` on main without a score tag that started the days, was caught by none at first, so `test_a_report_without_a_result_on_origin_starts_no_days` was added.

### After the first review

The three tests whose setup changed for cause C:

1. As they were frozen, they failed once the code of C was in: the reason said that the cycle "has no report of its result on main", or "has no report on main", instead of the day.
2. With the edit they pass.
3. With the edit all three fail again when a declaration does not start the 90 days. The defect: in `_read_origin` of `retention.py`, the line `over[cycle] = max(day, reports.get(cycle, day))` is deleted. Each one also catches a defect that the other two do not:

   | Defect in `retention.py` | The one that fails |
   | --- | --- |
   | that line becomes `over[cycle] = reports.get(cycle, day)` | `test_the_days_start_with_the_declaration` |
   | that line becomes `over[cycle] = day` | `test_a_report_after_the_declaration_starts_them_again` |
   | `_last_held_day` returns `over + timedelta(days=DAYS_AFTER_REPORT)`, without `read_on` | `test_a_run_after_the_declaration_starts_them_again` |

28 more defects were planted, at least one for each of the causes A to J, except for the calendar time and the list of files in J, whose tests failed before the code. 27 were caught at once. One was not: that only the newest lock, and not one declared `locked late`, holds the export of a replaced plan. `test_replaced_plan_of_a_late_lock.py` was added for it, and catches it.

### After the corrected test of the fixed reasons

Each defect was put alone into `_check_outside_texts` of `score.py`, in a clone, and taken out again. `test_texts_and_older_codes.py` has 8 cases, and all pass without a defect.

| Defect | The one case that fails |
| --- | --- |
| The plan's reason is checked with `all_codes` | `test_a_fixed_reason_with_an_older_code_stops_nothing[the plan]`: "the reason in the plan: holds 1 code from the input" |
| The reason of the late lock is checked with `all_codes` | `test_a_fixed_reason_with_an_older_code_stops_nothing[the late lock]`: "the reason of the late lock: holds 1 code from the input" |
