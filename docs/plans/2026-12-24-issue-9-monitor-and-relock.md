# Plan: Monitor the open window and correct a lock record (issue #9, last of three)

Risk tier: High. A corrected lock decides what a cycle is scored with, the alarm is a fixed rule of the method, and both write records that the code of other cycles reads for good.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development` and `superpowers:subagent-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, web design, dataviz: not applicable, because this is a command-line Python package and nothing new is drawn.

This pull request holds `monitor`, `relock`, `note` and three corrections of the report. It says "Closes #9". Not in it: #31, #15, #10, #28 and #30.

## Where the sources differ, and strict readings

`METHOD.md` wins over issue #9 and its comments. Each strict reading is listed in the pull request.

| Point | Built here |
| --- | --- |
| #9: `monitor` refuses while cycle 1 is open | It runs from cycle 1 (section 12) |
| #9, `score` item 2: run from the latest lock tag, a correction's included | `score` runs at `cycle-NN-lock` always and reads the corrected record. A correction's commit adds one text file, so the two hold the same method, plan, code and engines. The commits in the log and in `score.json` keep one meaning |
| "The next report notes the alarm" (section 12) | The report of the alarm's own cycle. A report that comes out while the window is open would publish an interim result, which the same section forbids |
| What the note may show | The checkpoint, the date of the count and the finding. No estimate, no interval and no metric: the first 300 matches less a scored set of 305 would give 5 matches |
| Runs after the stopping date is set | The run that sets the stop is monitored, up to the stop. Later counts of the same cycle are not, because its window is closed |
| "Outside +/-0.03", "excludes 0" | Both strict: an estimate of exactly 0.03, or an interval that touches 0, raises no alarm. The unrounded numbers are compared |
| A checkpoint whose matches give no interval (one date only) | The look counts, there is no alarm, and the record and the terminal say that no interval exists |
| What `score` compares with the lock | Also `rule`, `standard_plan_reason` and `commit`, which it did not compare before. A record that has one of them wrong is refused until it is corrected. A deviation that is refused at the tag of such a lock is sent to `relock` first. From another checkout only a wrong `commit` shows. For another wrong field it is sent to the tag, and the refusal there names `relock` |
| The reason of a correction | One line of printable ASCII. Unicode tables change with the version of Python, and every version must make the same public bytes |
| A correction that is private only | A finished one with no tag on origin is a wrong chain. An unfinished (pending) one never blocks anything: before its push landed it does not count, and once its tag is on origin at the commit it is kept under, `score` reads it with every check of a finished one. `count` and `monitor` read no origin, so for them the record before it stands until `relock` finishes it, and their refusal of an engine says so. One whose number has a finished record too was overtaken by another `relock`, and is not named. A finished one of an earlier cycle with no tag on origin is kept apart from the tags that a report names |
| Deleted exports and the reason of a correction | `relock` goes on. It checks the reason with the codes of the locked history and of every named export that is still kept, and refuses anything in the form of a code. A kept file that is not the one its record names is still refused. So is an export whose disk is away: no `records/exports`, or a broken link in place of it, of a version's folder or of a file. `relock`, `note` and `monitor` tell the two apart in one place |
| A release that needs another package at run time | `relock` runs the release's wheel alone, as it does a candidate's, so it refuses such a release. No release so far needs one |
| A correction of an earlier lock that only the private records have | The report says that origin does not have it and that the original record was used. It gives no tag, because nobody could find it |
| A recorded reason for something that did not happen | The report leaves it out, and its words are not checked |
| A text that a report may not show any more | A note is refused, and a later note counts instead. The reason of a correction is public and fixed, so it is left out for the name of its file |
| A run that failed after it wrote its report | It is one that failed. A `failure.txt` that does not hold the name of a kind of error is refused |
| Who can correct a lock | Only the code of that lock, at its tag. `score` checks the record with that same code, so it can always use a correction that this code made |

### Which checks of `lock` a correction makes

`relock` makes every check that `lock` makes, with these exceptions. Section 14 of `METHOD.md` lifts the first three.

| Check of `lock` | Why `relock` does not make it |
| --- | --- |
| A Monday before 10:00 UTC, at the start and at the end of the push | A correction is made when the fault is found |
| The checkout is the latest main | The checkout is the tag of the lock, whose code scores the cycle |
| The cycle is the next one and is not locked | It has to be locked. The lock tags must still have no gap, and the names of the correction must be free |
| Whether the standard plan replaces a merged one: no plan, a stale one, a failed parity test of a candidate in this package, or a merged file that calls itself the standard plan | That choice was made at the lock and is in the tag's files. A correction cannot change which plan was locked. So the parity test is not run again |
| The export, its split at L, the count of the day, the stopping date and a late reason | A correction reads no new data, and none of these fields can change |
| The codes and terms in the reason that the plan gives | `relock` publishes none of that text |

## Acceptance criteria

### Monitor

1. `open-eval monitor --records DIR` handles every count of every locked cycle that has no monitoring record yet, up to the count that sets the stop, oldest first, from cycle 1 on. A cycle is left alone, and the command says so, once a locked or deviation run of it has written its report. The newest cycle is not enough: on a closing Monday the next cycle locks in the same session, before the last count is monitored. It reads the export that the count kept, so nobody chooses the data, and a monitoring run that was forgotten can be made up with the same result. It has no clock guard, because the count had it.
2. It scores the locked release only: the installed engine has the version, the installed-files digest and the parameter fingerprint of the lock record in force, or it refuses. It never predicts with a candidate or with `Config()`.
3. The scored set so far is what `score` would call scored, with the ledger cut at the earlier of the count's date and the stop. No later match affects anything.
4. Each run records privately: every metric of section 5 with its two-way interval, and the reliability and point-share tables.
5. Checkpoint k (100, 200, 300) is computed once, at the first count whose scored set has at least k matches, on the first k scored matches in the engine's order of play. Several in one run are separate looks. A set that shrinks and grows again gives no second look.
6. The alarm needs both conditions, on the two-way interval of `favourite_bias`.
7. Output goes to the records folder only. The terminal shows the counts done, the checkpoints looked at, whether an alarm went off, and the path. It shows no metric.
8. An alarm changes nothing: no stop, no ship, no rule.
9. An export that is not kept any more gives a record that says so, and the next count goes on. One that this version cannot read stops its cycle with nothing recorded for it, so newer code can do it later. For an export that is wrong itself, the refusal and `cycles/README.md` give the way on: move its folder out of `records/exports`, run `monitor`, and move it back at once, before any `note`, `relock`, `lock` or `score`. The record that it was not kept is final. The refusal of an engine says that the lock record is wrong when the tag's own checkout is refused too, and it points to "Correcting a lock record" in `cycles/README.md`. The other cycles go on, and the command ends with the refusal. An export whose folder is away or behind a broken link is not taken for a deleted one: the command stops and records nothing for it.

### Relock

10. `open-eval relock --repo DIR --records DIR --cycle N --reason TEXT --release-wheel PATH [--candidate-wheel PATH]` works at the tag `cycle-NN-lock`, in a clean checkout, at any time of any day. It never takes a value from the operator. It works out every value from the tag's files, the commit before the tag, and the two wheels.
11. Only these fields can change: `commit`, `rule`, `standard_plan_reason`, the four file hashes, `package_sha256`, `locked_release` and `candidate`. Every other field of `LockRecord` is fixed. A test goes through all fields of the class, so a new one must be put on one side.
12. When nothing differs, it refuses. When the private record is not the public one, it refuses.
13. The commit adds `cycles/NN/lock-r<k>.md` to the latest tag of the lock (the original or the last correction). One atomic push makes the branch `lock/cycle-NN-r<k>` and the tag `cycle-NN-lock-r<k>`. No earlier file or tag changes.
14. The public file has the reason, every changed value before and after, whether the first locked score run came before it, and the full corrected record. It goes through `write_public_texts`, and its reason through `check_reason` with the hash lists of the lock and of main. The reason is public at once, so it must hold no figure of the monitoring. The help and `cycles/README.md` say so, and nothing checks for it, because an honest reason can name version 1.0.0.
15. An interrupted relock can be finished by running it again, as for a lock.
16. The branch reaches main by an ordinary pull request that adds the one file. If the lock's own pull request is still open, that one merges first. The branch of a later correction stands on the one before, so the pull request of that one merges first, and then this one adds the one file. The tag stays on its commit whatever way the pull request is merged.
17. `check-cycles` accepts `lock-r<k>.md` only with the tag of that name, only when it is the tag's file, and never lets it change or go away.
18. `score` of N reads the last correction of N and N+1. `count` and `monitor` read the last one of the open cycle. `check-engine-release` works with corrected locks. So a correction of N-1 or of N, before or after N-1 is scored, blocks neither.
19. A correction is used only when the whole chain is right: numbers 1 to k with no gap, each commit's parent the one before and only its own file added, the private record giving the public file again byte for byte, and every fixed field equal to the original. Otherwise the score of N is refused when it is a lock of N or N+1, with the words of today. For the previous cycle the report compares with the original record and says so, as today. For a cycle before that one, corrections that cannot be read stop no score, and its window is left out: the folder or a record in it is a broken link, is no folder or no file, or gives no rights. For a cycle that the score needs, each of these is refused with the path in the message, and is never taken for a record that was not made. Two cases go on refusing the score of every later cycle: a folder of corrections that leads into a checkout, which is a fault of privacy, and one whose path cannot be resolved at all, because nothing then shows that it is outside a checkout (see "Risks").
20. A correction after the first locked score run gives no new result: a score without `--deviation` is refused or finishes the old one, as today. A locked run that was never published can still be repeated.
21. Each report lists every correction of its own cycle's lock and of all earlier ones, with its date and reason and what it changed, as a reported deviation: the result stands. A reason that a later hash list refuses is replaced by the name of the file.

### Notes and the report

22. `open-eval note --records DIR --repo DIR --cycle N --about missed-monday|late-export|missed-expiry|alarm --text TEXT` keeps a reason or a finding privately. `missed-monday` needs one or more `--date`, each a missed Monday of the cycle. `alarm` needs `--checkpoint`, one whose alarm went off. The text passes `check_reason`. A finding cannot hold a decimal number, the usual forms of an exponent (4e-2) or a percentage either (for a percentage, the sign, or any word of the family percent, per cent, percentage and pct, in any case, with a number or without), because the report shows it word for word and the figures of monitoring stay private. This does not find every figure: "4.e-2" and "4 x 10^-2" pass, as "4 in 100" does. A later note on the same thing counts instead of the earlier one, and all are kept.
23. The report gives the recorded reason for each missed Monday, the late export and the missed expiry runs. Without one it says "No reason is recorded", as today, and `score` names the missing ones with the command that records them, already at the look at the submitters.
24. The report has a part on monitoring: which counts were monitored, which checkpoints were looked at, each alarm with its finding, or that none went off, and any count that was not monitored. `score` with `--submitter-check` is refused while an alarm has no finding.
25. The list of other runs says of a locked run that it failed, with the kind of the error, or that it had no report and no recorded error when this run started.
26. For an earlier window whose cycle has no locked result, the report does not say that its result stays. It says that the cycle has no locked result and that the report of its deviation stays as it was.
27. Just before the push, `score` reads origin's refs, the log with the end of each run and whether its report and its published sets are there, the notes and the monitoring records again, and pushes nothing when any of them changed. The refs are main, every `cycle-*` tag and every `score/*` branch, because the privacy warning depends on the branches of deviations too. A deviation is never pushed, so this look is for a locked run only. A deviation looks again at the score tag of its cycle and at nothing else, so its report can lack what arrived while it ran. When a locked run is refused here, its report is written and `monitor` leaves the cycle alone, so the refusal names the counts that are still not monitored.

### General

28. No test on main changes (no assertion, no case, no setup) but for three entries in `OPTIONS` of `tests/test_cli.py`: the options of `monitor`, `note` and `relock`. The maintainer approved them on 2026-12-24, before they were made. After the first review the setup of three tests that this branch had added changed: `test_a_correction_needs_no_export_at_all`, `test_a_code_of_a_deleted_export_is_refused_by_its_form` and `test_a_deleted_export_refuses_nothing` delete each folder inside `records/exports`, and not `records/exports` itself. No assertion and no case changed. The approval is from the session that coordinates this run, under Brad's standing rule for setup-only fixes. It is not Brad's own answer.
29. Nothing real is monitored, relocked or scored. No `cycle-*` tag, no `lock/*` or `score/*` branch outside throwaway repositories. `METHOD.md`, `release.json`, `reports/`, `writeup.md` and `preregistration/` stay as they are.
30. Every file that the code of another cycle reads (the correction's record and its public file, the monitoring record, the note) has its exact text in a test, and `cycles/README.md` says that it is fixed from the first lock on.

## Files that change

New in `src/open_evaluation/`, each with its test file:

- `lock_correction.py`: `LockCorrection(cycle, number, corrects, corrected_at, reason, first_score, lock)`, the set of fields that can change, `render_correction(correction, before)`, `read_corrections(store, cycle)` and `lock_in_force(store, cycle)`.
- `relock.py`: the command.
- `reason_rules.py`: the known codes and the joined hash lists that a reason or a note is checked with, for `relock` and `note`.
- `monitor_record.py`: `MonitorRun` with its `Checkpoint`s, the rule of the alarm, `counts_to_monitor(store, cycle)` and `read_monitoring(store, cycle)`. It is apart from `monitor.py` so that the report can read it without an import cycle.
- `monitor.py`: `run_monitor` and the command.
- `notes.py`: `Note`, `read_notes(store, cycle)` and the reason or the finding in force for each thing. It is apart from `note.py` so that the report can read it without an import cycle.
- `note.py`: `add_note` and the command.
- `monitoring_report.py`: the words of criterion 24, written from a type that has only what may be public.
- `note_subjects.py`: what a report needs a note for, and the command that records it, for the look, the score and their refusals.

Edited:

- `records.py`: `corrections/cycle-NN/`, `monitoring/cycle-NN/` and `notes/cycle-NN/`, with the same rules as the other records (private, checked against links, written once, a pending correction under its commit).
- `commits.py`: the parents of a commit, and whether it only adds one file.
- `lock_record.py`: the sections of the text after its first lines become a function of their own, for the correction's file. No byte of `lock.md` changes.
- `lock.py`: its checks of the lock tags and of the flags in section 9 become functions that `relock` calls too. What it refuses, and its words, stay.
- `score_sources.py`: `CycleLocks` gets the corrections. `_check_uncorrected` goes away for the reading of the chain. The refusal keeps the words "which this version cannot read".
- `score.py`: criteria 18 to 27.
- `deviations.py`: new fields with defaults: `PreviousWindow.has_result`, `OtherRun.ended`, and on `Deviations` the corrections (also those not read, and the cycles of those without a tag) and the reasons.
- `cycle_result.py`, `cycle_report.py`: the same in words. The part on monitoring is a heading of level 3 inside "Deviations", before "Other runs of this cycle", with no list items when nothing happened. The list of `##` headings is fixed by a test on main.
- `score_export.py`: `PreviousWindow.has_result`, and `known_codes(store, cycle)`, which goes on without a deleted export.
- `count.py`: the lock in force. Its output can only gain the hint to run `monitor` if no test on main fixes the output. Otherwise the README says it.
- `release.py`: a check of the installed engine against an `EngineLock`.
- `information.py`: `bin_rows` becomes public, for `monitor`.
- `check_cycles.py`: criterion 17. The names of corrections come from one function of `lock_correction.py`, and `cycle_report.py` lets no section of a report take one.
- `cli.py`, `cycles/README.md`, `README.md` (layout rows).

Not touched: `METHOD.md`, `release.json`, `checks/`, `reports/`, `preregistration/`, `writeup.md`, `pyproject.toml`, `uv.lock`, the workflows, and every existing file in `tests/`, helpers included, but for the three entries of criterion 28. New helpers go into new files.

## Order of work

1. `records.py`, `lock_correction.py`, and the split in `lock_record.py`. The tests of the fixed forms stay green.
2. `relock.py`. The base is `read_base` of `score_sources.py`, so a corrected record is right by the check that `score` makes (`differences`). The release's wheel must have the sha256 of `release.json` at the tag, its files the digest of the installed engine, and its published set the locked fingerprint, read in a process of its own as `candidate.py` does. `first_score` is `public` when origin has the score tag, else `started` when the log has a locked run, else `not_started`. Only `public` says that the published result stands. The refs are read again just before the push.
3. `score_sources.py`, `count.py`, `score.py`, `check_cycles.py`: reading corrections.
4. `monitor.py`. It uses `parse_matches`, `eligible`, `predict`, `metrics` and `two_way_interval` as they are, so that #31 and later changes of the reader reach it with no work here. It does not call `build_cycle_data`, which predicts the candidate.
5. `notes.py`, `note.py`.
6. The report: criteria 21 and 23 to 27.
7. Fixed forms, `cycles/README.md`, `README.md`.

## Risks

- **A correction as a way to change what was tested.** No option takes a value, and `score` checks the fixed fields again.
- **A correction that blocks its cycle.** It is made and checked by the code that scores. The code of cycle N-1 also reads a correction of N, so its form is fixed from the first lock on.
- **Subtraction.** The report gets no number from monitoring. The private folder holds them all.
- **Order of runs.** One rule for all: a score is made from what the log, the notes, the monitoring records and origin's refs held at its start, and is not pushed when any of them changed. Between that last look and the end of the push a change can still go unseen. That window is known, and it exists for the log today.
- **An empty `records/exports`.** It can be the mount point of a disk that is away, and it counts as "every export was deleted". The code cannot tell the two apart. `monitor` then records exports as not kept, and `relock` and `note` do not know a code that is only in an export. A reason of a correction is public for good. This is a known limit, with no guard: `cycles/README.md` says to connect the disk before each of the three.
- **The rules that monitoring uses.** They are those of the package that runs, and the record does not name it. After a change of the eligibility or metric rules on main, a count that is made up late can get other numbers. One run handles every locked cycle with the same engine by the rules of that one package. So `cycles/README.md` says to finish the monitoring of a cycle, from its own tag if the rules changed, before the first count of the next one. When counts of two cycles with different rules already wait, one of them gets the other's rules, and its record is final. This is a known limit.
- **A folder of corrections whose path cannot be resolved.** That is a loop of links, or on Python 3.12 and 3.13 a link to a place whose parent gives no rights. It refuses the score of every later cycle, also when the cycle is long ago. The message names the path, and the score goes on once the link is repaired. This is a known limit.
- **#31.** It will change the reader, the retention and the fields of `LockRecord`. The correction holds a whole `LockRecord` and lists the fields that can change, so a nullable `withheld_sha256` needs nothing here. A deleted export is already a case of `monitor`.

## Proof

New test files, named by subject. Beside the plain cases:

| Criterion | Test |
| --- | --- |
| 1, 5 | Counts that go 90, 130, 95, 310 matches: looks at 100 in the second, 200 and 300 in the fourth, none twice. Made up late, the records are the same bytes but for their time |
| 3 | Changing the result of every match after the cut changes nothing |
| 5 | The first k in order of play with times within one day and rows in another order in the file |
| 6 | A table of estimates and intervals on and next to both edges, both signs |
| 2, 7 | A candidate in the plan is never called. No number of the record is in the output |
| 11 | All fields of `LockRecord`: each fixed one, when changed in a correction, is refused by `score` |
| 10 to 15 | Locks made wrong on purpose (by a patched hash, digest, commit or rule) in throwaway repositories. Without relock the locked score is refused, with it the numbers equal those of a right lock |
| 18 | Whole cycles: N corrected before and after its count, N-1 corrected before it is scored, N+1 corrected before N is scored, each up to the result of both |
| 19 | A gap, a foreign parent, a second changed file, a private record that differs |
| 21, 24 | Text of the report. No figure of a monitoring record in any public file of a run |
| 27 | A note or a monitoring record that arrives while the score computes: nothing is pushed |

The live drive: simulated data, throwaway repositories, through the real commands: two cycles with weekly counts and monitoring, an alarm that the simulated data cause, its finding, a missed Monday with its reason, a wrong lock with its correction and pull-request check, both results.

Measured on main (b9b2874): `score_sources._check_uncorrected` refuses any tag `cycle-NN-lock-*` of N or N+1, so a corrected lock blocks both N-1 and N today (`tests/test_score_guards.py::test_a_corrected_lock_is_refused`, and that test's tags hold no correction, so its refusal stays). `cycle_report._window_changes` says "That cycle's result stays as it was" for every cycle: `PreviousWindow` has no field that could tell. The baseline is 2524 passed.
