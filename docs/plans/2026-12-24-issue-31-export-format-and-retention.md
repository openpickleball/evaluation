# Plan: The export format, the game rules and the time limits of exports (issue #31, first of two)

Risk tier: High. It changes the input format and the fixed fields of the private records, and it adds a command that deletes private files for good.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development` and `superpowers:subagent-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, web design, dataviz: not applicable, because this is a command-line Python package and nothing new is drawn.

This pull request says "Refs #31". It holds the eight export answers, the game rules, the chain counts, the records, the time limits, and their text in `METHOD.md`. The second pull request ("Closes #31") holds the four scoring rules and the approved exceptions to the change caps, and gets a plan of its own. The two flagged rules of section 9 and the rule for a lock that is pushed late are now decided by Brad, and belong to that second pull request too. Not in either: #10, #11, #15, #28, #30, #34.

## Choices and strict readings

Each one is listed in the pull request. None is approved by the maintainer yet, unless it says so.

| Point | Built here |
| --- | --- |
| The engine takes the codes of the players who confirmed, and the export gives teams | The reader names one player for each team that confirmed: the first of the team by code. The engine only asks whether each team has one. `write_matches` turns them back into teams |
| `played_at` | The column stays, and only an empty cell is accepted |
| `sequence` | Whole number, 0 or more, as today. The reader does not ask for a place without gaps. A tie is still settled by `match_id` |
| `cap` | Empty, or a whole number of at most 5 digits above `points_to`. The backend's field holds no more |
| Categories in the code | The reader refuses them, so no later step can meet one. The code and tests for them behind the reader stay, because they follow the engine |
| `count` and `lock` | They read `win_by` and `cap` too, and refuse a value that `score` would refuse. The other columns that they do not read stay unread, because section 8 limits what `count` sees |
| The hash of `withheld.csv` | It goes from the records of a lock, a count and a run. No cycle has locked, so the fields can still change. A `null` kept for good would mean nothing |
| `window_counts.json` | Format 1 as the backend writes it: `withheld_sha256` has to be there and `null`, and `withheld_window_chains` has to be there |
| A file named `withheld.csv` beside an export | It is not read and not kept |
| When a cycle used an export | A cycle uses the export of its lock, the export of each count that set its stopping date or reached a monitoring checkpoint, every export that a run of its score read, the export that its fitted value was made on, and the export that the cycle before it was scored on, which its report compares with |
| "The report" that starts the 90 days | The last report of the cycle that came onto main, of a result or of a deviation. Its day is the UTC date of the commit on main that brought it |
| "90 days after" | Deleted from the day after the 90th day on. So a check of an engine release on day 90 still has its export |
| "None is kept more than 18 months" | 18 calendar months, as the backend counts its last possible day. An export whose limit comes before the next weekly session is deleted in this one |
| The day of an export | The earliest day that a record gives: `exported_at` of a scoring export, or the day of the first count, lock or run that read it |
| A weekly export that `monitor` has not handled | It is kept and named, and the command ends with an error, so that `monitor` is run first. At 18 months it goes all the same |
| A weekly export that a value is being fitted on, whose plan is not on main yet | No record can show it. `--keep DATA_VERSION` keeps it. It does not get past 18 months |
| Deleting is final | `open-eval delete-exports` only lists what is due. With `--delete` it deletes |
| What goes with an export | `history.csv` of its lock, and every private file of a run on it except `run.json`, `failure.txt` and the `report` folder, which hold no code |
| What the command cannot reach | The folder that the export came in, and the encrypted backup. The command names the exports to delete there too |
| An export that is not there and has no record of a deletion | Taken for deleted by hand, as today, unless the exports may be away. They are there when `records/exports` is a folder and holds the folder of any export, or a deletion of any export is recorded. Else the command refuses |
| A match removed because a player was under 13 | The file does not say why a match is gone. The report's counts of matches that no longer count include it, and say so |

### Added while building

None of these is approved by the maintainer, except where it says so. Each one deletes less or refuses more.

| Point | Built here |
| --- | --- |
| The records folder | An ordinary folder on the maintainer's encrypted disk, with no links. This is Brad's decision. So a link in the place of `records/exports` is refused, with what to do, and no other disk or link has support or a test |
| A link below the records folder | `delete-exports` refuses any link on the way to a file that it would delete, also one that stays inside the records folder |
| A `cap` of up to 5 digits | The whole number is accepted up to 99999, which is more than the backend's field holds |
| `write_matches` | It refuses a match whose confirming player did not play in it, because the file could not say it |
| A hash for `withheld.csv` | A plain refusal of the export. It opens no way to a deviation |
| A file in the folder of an export that the deletion does not name | `delete_export` refuses. `delete-exports` names every file that is there, so a half-written one goes too |
| When a file counts as deleted by a rule | Only when a deletion record lists that very file |
| No folder of any export in `records/exports` | `note`, `relock`, `score`, `monitor`, `exports` and `delete-exports` refuse, unless a deletion of any export is recorded. When `records/exports` is missing, they always refuse. One rule in `records.py`, `check_deleted`, decides it for all |
| A cycle whose first scored export was deleted | `score` on another export is refused as before, and the message names the deletion |
| The lock tags | Each lock tag of origin must be in the checkout with the same commit, and each lock of the records must be on origin, and the reverse. A lock that stopped after its push is the one exception |
| Records of which a part may be away | Refused: no count of a cycle whose successor locked, no score run of a cycle with a report or a result, or no lock of a cycle with counts or runs |
| A shallow checkout | Refused by `delete-exports` and `check-engine-release`, because its first commit seems to bring every file |
| The day of a report | The newest first-parent commit of main that added a `report.md` that is still there. An edit of a report does not start the 90 days again |
| A run after the last report | Its export is held for 90 days after the run at least, because its own report is still to come. The check of an engine release still goes by the report alone |
| The export that the cycle before was scored on | The one of the run that `score` itself would compare with |
| The day of an export with no record | The day of its oldest file, by the clock of the disk |
| Two different exports with one data version, a record of a later day than the clock, `--keep` of an export that is not there | Refused |
| A kept `matches.csv` that is not the recorded one | The whole command is refused, and nothing is deleted |
| What was made from an export that went by hand | It is due by the same rules, so a `history.csv` does not stay behind |
| The sentence on players under 13 | One paragraph after the list of deviations, when a match of the history or of an earlier window no longer counts. The items of the list keep their words, which tests of main hold |
| Another repository with the same cycle numbers | Refused. `lock.md` at each lock tag of origin must be the one that the private record gives, on the commit that it names (as last corrected). A lock that stopped after its push is checked in the same way. The run of each result on origin must be in the log. When a correction cannot be used, the original lock stands in, as in the report of the next cycle: its `lock.md` must match, and the parent is not compared |
| A record written while `delete-exports` runs | Everything is read again before each deletion. When the export is not due any more with the same files, the command stops with an error. A record written at that very moment is not seen, so the guide says to run no other command |
| The day of an export after a recorded deletion | `exported_at` always counts, so a scoring export that is read again goes again at the next session. Of the days of records and files, only those after the deletion count. When there are none, the files are the rest of a deletion that stopped, and the day of its record stays. So the record holds the time, not only the day |
| Files that no record can date | A history in the folder of a lock without its `lock.json`, files in the folder of a run without its `run.json`, a folder of an export without `matches.csv` that nothing names and that would be due, and any name that the package itself never gives: in the records folder, in `exports`, `locks` or `scores`, in the folder of a lock, or in that of a cycle's runs. A folder whose name only looks like that of an unfinished lock is not one, and holds no export. They are named with what to do, the others are handled, and the command ends with an error |
| A scoring export whose counts no logged run names | Kept until 18 months, and the list says why |
| The date that the command goes by | Printed above the list, in UTC |
| A `--delete` run that stops partway | It still names the exports that did go, because their other copies remain |
| Which repository the command went by | Above the list, also with `--delete`: the address of `origin` without user, password, query and fragment, and the commit of its main. When it is not certain which part is which, only that is said. **Known limit:** a fork with the same lock tags and an old main is not noticed, and a weekly export that a newer plan names can then be due. No check is certain, because such a main looks the same as the right one some time ago. Before the first lock nothing is due but by the 18 months, because no count can be recorded |
| An address in an error of git | One with `://` loses its query and fragment too, in every command. It lost only the user before. A bare local path that git repeats keeps them |
| A deletion record of a later day than the clock | Refused, like any other record of a later day |
| The words of a refusal | Each one says what to do. When a record is damaged and no good copy is left, the guide says to delete by hand what is past its limit |
| A reason in a plan with text in the form of a code | `lock` refuses it, and `check-cycles` for a cycle that is not locked. **Approved by Brad** on 2026-12-24 for `lock`. The check of the pull request was asked for by the coordinator |
| A weekly export that set a stopping date or reached a checkpoint | Held as a use by its cycle, until 90 days after its last report. This is question 16 B of the backend's privacy review. The list of uses here was first taken from the short text for `METHOD.md`, which left it out. **Chosen by the run's coordinator, not by Brad**, with the sentence in `METHOD.md` |
| When the records cannot show whether a count set a stopping date or reached a checkpoint | Held in the same way, and the list says why: `monitor` left the count to a report that was written, its record says that the export was not kept, the record is missing before a later one, or it is not one that `monitor` can have made. After a missing record, later ones of the cycle that have 100 scored matches and leave out an unknown look are held too. This is for the counts through the one that set the stopping date. `monitor` never handles a later one, so its export goes at the next count, unless a record put there by hand names a checkpoint. **Chosen by the run's coordinator, not by Brad** |
| A record of `monitor` whose count has no record any more | `delete-exports` refuses the whole command and deletes nothing, whether that record can be read or not, until the record of the count is back. Only the count said which export it read and whether it set the stopping date, and the record of `monitor` can be a copy or damaged itself. `monitor` refuses the same state. It was first built to hold the export that the record names, and the review showed that this can go wrong when both records are damaged. **Approved by Brad** on 2026-12-24, with the change of the four cases below. He was told that nothing is deleted while the record of a count is missing, not even files past 18 months. When the count is there and the two name different exports, both are held (chosen by the run's coordinator, not by Brad). **Known limit:** a count of which neither record is left is not noticed. When the lock is there, its export then goes, even if a note names that count |
| A folder of a cycle without a finished lock | `count`, `monitor`, `score`, `note` and `relock` all need a finished lock before they write. So any folder of a cycle in `counts`, `monitoring`, `scores`, `notes` or `corrections`, whatever it holds and even an empty one, shows that a part of the records is away when the cycle has no finished lock record. `delete-exports` then deletes nothing, also when origin has no tag of the lock. The message says what to do, and never to delete a folder. When origin has the tag, the lock is unfinished, and `open-eval lock` finishes it. A `lock.md`, a `lock-rN.md`, a report or a result on origin proves that the cycle locked, and so does any of them or a tag of a later cycle, because cycles lock in order. Then only the backup helps, and the command refuses even when nothing of the cycle is left in the records. Else the lock has to come back, or, when the cycle never locked, the folders can be moved out of the records folder. **Approved by Brad** on 2026-12-24: moving out in place of deleting by hand. A monitoring record without its count and a damaged count keep their own message, with this one after it. An unfinished lock with nothing else is no reason to refuse. **Chosen by the run's coordinator, not by Brad.** **Known limit**, agreed by the coordinator as an exception: a cycle of which nothing is left in the records, or only a renamed copy of a folder such as `cycle-02 (copy)`, is not noticed when origin has no lock tag of it and nothing on main proves its lock. The offline backup, the right `--repo` and reading the list before `--delete` protect against both. The tag of a correction (`cycle-NN-lock-r1`) alone is not taken for proof either. **Known limit of a message:** when a lock is unfinished, its `lock.md` is on main and its tag is gone from origin, the command refuses and asks for the backup. It does not say that pushing the tag again, to the commit in the name of the pending folder, and then running `open-eval lock` finishes it |
| A count that waits for `monitor` while something else holds its export | It is named all the same, with `--keep`, an unfinished lock and the last count too, and the command ends with the error. Once the report is written it is too late to monitor it. The newest count itself is never named, because it was only just made. An export that goes at 18 months does not wait. **Chosen by the run's coordinator, not by Brad** |
| The report of a deviation while the result is still open | The last report counts, a deviation's included, also while the cycle has no result yet. **Decided by the run's coordinator, not approved by Brad.** The list and `--delete` name each such cycle before the first file goes, and say what the deletion costs it and that `--keep` holds the export. An export that goes at 18 months gets no such line, because nothing can hold it. "No result" means no score tag on origin. The section "A deletion while the result is open" has what really happens |
| For PR 2 | **Decided by Brad** on 2026-12-24: `delete-exports` keeps the exports of a cycle until the cycle has its official result or the maintainer declares it ended without one, then for 90 days more, and never past 18 months. Section 14 of `METHOD.md` will say so. This pull request keeps the present behaviour with its warning. **Known gap until then:** three sentences of section 14 are not true for a cycle with a deviation report and no result: that an export is kept "while any rule of this method can still use it", that "the report gives the number of history matches added and removed since the lock", and that each deviation "is reported with its counts and its effect". The docs check found two more sentences there for that pull request. The 90 days start at the last run of a cycle's score on the export when that is later than its report, and the text names the report alone. And a match left out because a player was removed for being under 13 has no count of its own, because the export does not say why a match is gone |
| A code without its first separator | Taken for a code when it holds a digit and the rest is joined by dashes or nothing. With other marks, as in "mabcd 0000 0101", only that of a match with a digit in two groups. There can be several marks between two groups. A word of five letters with a year from 1900 to 2099 after it ("check-2026") is left out, unless dashes join it to a third group after an M, as in "MABCD-2027-0101". So is the word "match". An M with four letters before two plain numbers of four digits that do not start with 0 is a count and no code, as in "makes 1600, 1700 and 1800 matches", when only spaces, commas, semicolons and slashes stand between all three. With any other mark it is refused, a dash included, as in "makes 1600-1700 matches" and "March: 1600, 1700", because "MABCD 1234-5678" can be a code. The refusal says to put other words between them, as in "from 1600 to 1700 matches". Reasons and the documents here have such words. **Chosen by the run's coordinator, not by Brad.** **Known limit:** "PABCD 0001", "MABCD 0000 WXYZ", "MABCD, 1234, 5678", "MABCD 1234 5678", "MABCD 2027 0101", "MABCD 2027-0101", "mabcd - 2027 - 0101", "MABCD--2027 0101" and "PABCD-2027" pass, because "event 2027", "makes 1600 when", "March 2027, 1600 matches" and "check-2026" have the same form |
| `check-engine-release` before the report is on main | Allowed as before, because the report can come in the same pull request |

## Acceptance criteria

### Format

1. `matches.csv` has the 20 columns of the backend's export, with `confirmed_teams` in place of `confirmed_by`. A `played_at` that is not empty, a doubles category, and any other header are refused.
2. A self-reported match with `A;B` is rated by the engine, and one with `A`, `B` or nothing is not, as before with player codes.
3. `win_by` 1 and 2 and a cap are read. Such matches are history, count toward the 5 earlier matches, count toward the 400 when they are eligible, and are scored. The game-points diagnostic uses each match's own rules.
4. For every value of `win_by` and `cap`, `count`, `lock` and `score` accept or refuse alike, with the same message. The lock's `history.csv` holds both columns.
5. `window_counts.json` as the backend writes it is accepted, and one with a hash for `withheld.csv` or without `withheld_window_chains` is refused. The report's withheld chains come from it. A disputed chain must still be withheld or unconfirmed, state by state.
6. No code reads, keeps or names `withheld.csv`, and no record has a field for it.
7. `validate` accepts an export with and without `window_counts.json`, checks both files and prints counts only.
8. The stand-in has the new format, with `sequence` from 0 on each day. Every golden value of parity stays the same.

### Time limits

9. `open-eval delete-exports --records DIR --repo DIR` lists every export that is due with the rule that makes it due, and changes nothing. With `--delete` it deletes them and everything made from them that holds a code.
10. It never deletes an export that a rule still needs: the newest count's, one that a cycle without a report uses, one within 90 days of the last such report, one of a count that set a stopping date or reached a checkpoint or may have reached one (both as a use by its cycle), one that `monitor` still has to handle, one named by a plan on main or in a lock tag, one given with `--keep`, one of an unfinished lock. Only the 18 months go before these.
11. It deletes nothing at all when it cannot be sure: a record or plan that cannot be read, a count that `monitor` recorded and that has no record itself, an origin that cannot be reached, a lock tag that the checkout does not have, a disk that may be away, a link that leads out of the records folder.
12. Each deletion is recorded before the first file goes. A run that was stopped halfway is finished by the next one.
13. A recorded deletion is told from an export that is away by `score`, `check-engine-release`, `relock`, `note`, `monitor` and `exports`. An empty `records/exports` without such records is refused as a disk that may be away.
14. `score` works when the export of the lock and its history were deleted at 18 months: the report says that the changes to the history were not counted, and why.
15. When the export of the cycle's own runs was deleted, `score` and `check-engine-release` say so and name the rule.
16. `check-engine-release` refuses more than 90 days after the report of the cycle came onto main, as section 9 of `METHOD.md` says. A later run changes nothing here, although `delete-exports` then holds the export for longer.

### Everything

17. `METHOD.md` holds the text below and no other change. Its other rules, and the published records, are untouched.
18. An end-to-end test on simulated data in the backend's exact format passes: lock, weekly counts, monitoring, second lock, score, a deletion that is due, and the next score. It holds singles, rally, win by 1, caps, all four values of `confirmed_teams`, and `S-` codes of 32 hex digits.
19. Every test on main passes, apart from the changes that the maintainer approved.

## Files that change

In `src/open_evaluation/`:

- `dataset.py`: columns, `confirmed_teams`, `win_by`, `cap`, `played_at`, two rating formats, `_cells`, and the docstrings.
- `schedule.py`: `win_by` and `cap` join `SCHEDULE_COLUMNS` in the order of the file, so there are twelve. `confirmed_by` leaves `_CODE_COLUMNS`, and `confirmed_teams` holds no code.
- `game_share.py`: the final scores for win by 1 or 2, with or without a cap. The search stops when a level score is less likely than `_NO_CHANCE`, so a large cap costs nothing. A cap ends a game at the cap, whatever the margin.
- `standin.py`: no change. Its `sequence` already starts at 0 on each day, so only the header of its file changes.
- `withheld.py`: deleted. `window_counts.py`: the states, a reader that needs no window for `validate`, the null hash, the required field, `check_disputed` from the counts alone. `check_withheld` goes.
- `records.py`, `lock_record.py`, `run_record.py`, `count.py`, `lock.py`, `score.py`, `score_export.py`, `play_checks.py`, `publish.py`, `validate.py`, `held_exports.py`: without the second file.
- `records.py`: `deletions/`, one file for each deletion, and the difference between deleted and away. `delete_export` lives here, because no other module removes a record.
- `retention.py`, new: which exports are due and why, and the command `delete-exports` with `--records`, `--repo`, `--keep` (more than once) and `--delete`.
- `score_export.py`: `Earlier.history` can be `None`. The codes of a deleted export are left out, only for a recorded deletion.
- `deviations.py`, `cycle_report.py`: a history that was not compared, and the sentence on players under 13.
- `engine_release.py`: the 90 days after the report, and the message for a deleted export.
- `records.py`: `cycles` sees a cycle that has a folder in any part, and `shown_locked` gives those that need a finished lock.
- `codes.py`: what a refusal says of a text in the form of a code, for `publish.py` and `check_cycles.py`.
- `score_sources.py`: `read_public_lock`, which compares a lock on origin with a private record. `lock.py` and `check_cycles.py`: a reason in the form of a code.
- `monitor_record.py`: `uses_of_counts`. `codes.py`: a code without its first separator.
- `held_exports.py`: deleted exports apart from missing ones, and a pointer to `delete-exports`.
- `commits.py`: the address of `origin` that can be shown. `paths.py`: the messages of git lose the query and the fragment of an address.
- `monitor.py`: `has_report` for `retention.py`, and the advice to leave an empty folder in place of an export that is moved out.
- `cli.py`: the command.

Also `METHOD.md`, `README.md`, `cycles/README.md`, and the tests.

### The rule of `retention.py`

For each data version that is kept or named by a record: `first_day` is its earliest day, or its earliest one after its last recorded deletion (`exported_at` always counts); `limit` is that day 18 calendar months later, or the last day of that month.

1. Due by the limit when `limit < today + 7 days`. Nothing below holds it.
2. Held when an unfinished lock names it, or `--keep` does.
3. Held when a cycle that uses it has no report on main, or `today` is at most 90 days after the later of its last report and its last run on the export. `uses_of_counts` in `monitor_record.py` says which counts are such a use, from `CountRun.stop` and the records of `monitor`.
4. Held when a count names it and no later count of any cycle is recorded.
5. Held when a count that names it waits for `monitor`. Such a count is named with the error of the table above whatever holds the export, unless it is the newest one.
6. Held when it has a `window_counts-*.json` that no logged run names.
7. Otherwise due, by the weekly rule when only counts name it and none is a use of point 3, and else by the 90 days.

A kept export that no record names is due once a count was recorded after its files were written.

A deletion record is `deletions/<data_version>-<date>.json` with `data_version`, `matches_sha256`, `first_day`, `deleted_at` (UTC), `rule` (`next-count`, `after-report`, `eighteen-months`) and `files` (their places in the records folder). The files made from the export go first, and `matches.csv` last. So an export whose `matches.csv` is there is still found by the next run. When the same export is read again later, for example after a week in which nothing changed, its files count and not the old record.

## Text of `METHOD.md`

The wording is that of "Suggested METHOD.md text" in the backend's privacy review, with these additions where that text leaves something open or untrue.

- Section 2, the `cap` row: "A whole number above `points_to`, or empty (no cap)".
- Section 2, `confirmed_teams`: "The engine asks for a confirming player on each team, so the evaluation names one player of each team listed here to it. Which one changes nothing."
- Section 2, "The chain counts": the lead-in, the list of states, the unconfirmed, corrected and disputed counts stay as they are. "Dependency" says that the backend writes the export as defined here (openpickleball/backend#789) and that no export runs before the Privacy Policy that covers it is published.
- Section 2, order of play: "Rows are read in the engine's order of play: by `played_on`, then by `sequence`, then by `match_id`."
- "Limitations first": the order within a day "comes from the place in the day that the export gives, which rests on the times and sequences submitted".
- Section 3: "Matches with `win_by` 1 or 2, with or without a cap, all have one" beside the rule on the win model, and that a match in another format stays in the history. The rule for the 5 earlier matches says "in the match's own format, singles or doubles".
- Section 3, after the sentence on matches that the engine declines (added by the maintainer on #31): "The same goes for a self-reported match that OPEN counts because an organizer sent the same match, when no player of one of the teams confirmed it: it counts as an earlier match and toward the 400 of section 8, and it is never scored."
- Four clauses for the same case, approved by Brad on 2026-12-24. They change no rule:
  - "Limitations first": "A match a player submits counts once one player on each team confirms it, or once an organizer or approved app sends the same match."
  - Section 2, after "the submitter's own confirmation counts for their team.": "A self-reported match is also confirmed when a verified organizer or an approved app, out of its trial, sends the same match (section 3)."
  - Section 2, on v3: "scores them like any other, apart from the case that section 3 names."
  - Section 13, "Fabricated or colluding player submissions": the brackets become "(a trial match can also be released by a moderator, and a self-reported match is also confirmed when a verified organizer or an approved app, out of its trial, sends the same match)".
- Section 8, "The weekly count": `win_by` and `cap` join the format fields that `count` reads.
- Section 11, the game-points diagnostic: "under the match's own game rules".
- Section 14, "Retention": the suggested text, then: "A cycle uses the export of its lock, the export of each count that set its stopping date or reached a monitoring checkpoint, every export that a run of its score read, the export that its fitted value was made on, and the export that the cycle before it was scored on. Its report is the last one that it published, a deviation's included. Each deletion is recorded privately, so that a deleted export is not taken for a missing one. When a limit takes an export that a report would compare with, the report says what was not compared. The offline backup follows the same limits." The reason for keeping them ("every published number and every later check can be reproduced") gets "until then".

## Order of work

1. The reader, the schedule, the share of points, the stand-in, parity.
2. The chain counts in place of `withheld.csv`, and the records.
3. Deletions in the records, and every command that can meet a deleted export.
4. `delete-exports`.
5. The 90 days of `check-engine-release`.
6. The report's wording.
7. `METHOD.md`, `README.md`, `cycles/README.md`.
8. The end-to-end test, then the full gate and the live drive.

Tests on main are frozen. Write new tests in new files first. Change a test on main only as the approval that the coordinator sends allows, and never further.

Review: two rounds, and a third fix round for five points. The third goes past the review-loop limit of the skill. That was the decision of the run's coordinator, not Brad's. The review of the exports that a cycle's counts use, and of a lost count, was an extra round. That was the coordinator's decision too, not Brad's. So is the round after it, and a standing permission for up to two more, as long as no existing test, no rule, no option and no sentence of `METHOD.md` changes.

The rounds since the first verifier:

| Found | Fixed | Reviewed by |
| --- | --- | --- |
| The verifier, on e52a219: a weekly export that set a stopping date or reached a checkpoint goes too early, and a code without its first separator passes | c75b155 holds it as a use by its cycle. 21c03c1 finds the code | The review of c75b155 |
| The review of c75b155: counts left unsaid or let go, several marks between two groups of a code, and exports that go unnoticed while a result is open | 761b27b names the counts and warns. 17ea858 finds the codes | The review of 761b27b |
| The review of 761b27b: match counts taken for codes, and an export let go when the record of its count is lost and that of `monitor` is wrong | 04d15dd lets the counts pass. 6d6e5a9 refuses until the record of the count is back | The review of 6d6e5a9 |
| The review of 6d6e5a9: a code with a dash between its numbers passes as a count, a cycle with only monitoring records is not seen, and a sentence of the guide is wrong for counts after the stopping date | ec892fb. The commit after the tests `test_code_count_joins.py` and `test_retention_lock_away.py` completes two of the three: it lists the marks that a count can have, and sees a cycle that only has notes or corrections | The review of 145a9a0. It found the check of codes clean |
| The review of 145a9a0: a folder of a cycle that holds no named record is not seen, so an export can go too early, and a stray folder of a cycle that never locked has no way out. This is the first of the two rounds under the standing permission | The commit after the tests `test_retention_leftovers.py`: one rule for every part, and a message that names the folder | The review of bf84313. It found the rule right, with no false refusal |
| The review of bf84313: the message can say to delete real records of a cycle that locked, and for a lost or damaged count it does not say that the lock is away. This is the second and last round under the standing permission | The commit after the tests `test_retention_advice.py`: the advice goes by what is public and by what the folders hold | The review of a0e12a3. It found that the command decides right |
| The review of a0e12a3: three messages advise wrongly. One says to delete records that are a level too deep, one asks whether a cycle locked that has its `lock.md` on main, and a damaged count without its lock gets no advice of its own. The run's coordinator approved this round beyond the two of the standing permission, not Brad | The commit after the tests `test_retention_locked_on_main.py`: one advice for every folder, and `lock.md` as proof. `delete-exports` gets no further case in this pull request | The review of dc1ba97. It found nothing deleted that was not before, no false refusal, and two points of wording: one is corrected in the guide, the other is a known limit |

## Risks

- A deletion that is wrong cannot be undone. So the command lists by default, asks origin for the reports, works out everything before it touches a file, and refuses on any doubt. Every reason to keep an export has a test in which it is the only one.
- A locked cycle is scored by its own code. All of this has to be on main before cycle 1 locks.
- The engine works out the win chance of a capped game point by point, and the time grows with the square of the cap. Measured: 0.4 seconds for a cap of 3,000, 0.9 seconds for 5,000 and 3.6 seconds for 10,000, for each match and each pass. So a submitted cap of 32,767 could cost about a minute for each prediction. `count` and `lock` never predict, so they are not slowed. `score` and `monitor` are. No result is wrong, and no row is refused because of it. It is reported to the maintainer and not solved here.
- A self-reported match that OPEN counts because an organizer sent the same match, with only one team's or no confirmation, counts toward the 5 earlier matches and the 400, is never scored, and is in the report's flag of section 3. The maintainer decided that on #31. The code did this already, so only a test and the sentence in `METHOD.md` are new.

## A deletion while the result is open

Run with the real commands and a set clock, on simulated data with a local folder as the remote. A deviation comes before the result only after the locked code failed or was refused, so a cycle without either gets no deviation. Its report is on main for 90 days, and the exports are deleted on day 91.

| Case | What happens |
| --- | --- |
| a. The locked code was refused, no locked run ever started, and the lock's export is deleted | The locked code is refused again for its own reason. If it can read the export after all, it gives the result, and the report says that the history matches added or removed since the lock were not counted |
| b. A locked run failed, and the scoring export is deleted | `delete-exports` does not get there while the next cycle has no report, because that report compares with this export. Once it has one, the export goes. Without another copy of the two files there is no locked run. With one, `score` first wants its look at the submitters again, and then gives the result, but warns against publishing the report, because the deviation's could not be compared with it |
| c. As b, with a newer export of the same window | Refused: "run 1 of this cycle read another export, and a cycle keeps its first one. But export ... was deleted". A deviation on it is refused too |
| d. As b, with only the lock's export deleted | The locked run gives the result. The report says that the history changes were not counted |

The export of a count is not read by `score`: in b, that of the count that set the stopping date was gone too.

## Proof

Which test covers which criterion:

| Criterion | Tests |
| --- | --- |
| 1, 2, 4 | `test_export_format.py`, `test_dataset.py`, `test_schedule.py` |
| 3 | `test_export_format.py`, `test_game_rules_share.py`, `test_game_share.py`, `test_whole_cycle.py` |
| 5 | `test_chain_counts.py`, `test_window_counts.py`, `test_withheld_counts.py`, `test_disputed_chains.py` |
| 6 | `test_chain_counts.py`, `test_scoring_export.py`, `test_records.py`, `test_fixed_forms.py` |
| 7 | `test_validate.py` |
| 8 | `test_parity.py`, `test_export_format.py` |
| 9 | `test_retention.py`: `test_each_export_is_due_by_the_rule_that_holds_it`, `test_everything_made_from_a_scored_export_goes_with_it`, `test_without_delete_the_command_only_lists`, `test_with_delete_what_is_due_goes_and_nothing_else` |
| 10 | `test_retention.py`: the tests from `test_the_export_of_the_last_count_stays` to `test_an_export_that_nothing_names_stays_until_a_count_after_it`, and `test_no_reason_holds_an_export_past_18_months`. `test_retention_checkpoints.py` for the counts that a cycle uses, `test_retention_waiting.py` for those that `monitor` still has to handle, `test_retention_open_cycle.py` for a cycle without a result |
| 11 | `test_retention.py`: the tests from `test_records_of_which_a_part_is_away_are_refused` to `test_a_clock_without_a_zone_is_refused`. `test_retention_doubts.py`, `test_retention_ways_out.py`, `test_retention_strays.py`, `test_retention_exact_names.py`, `test_origin_shown.py`, `test_retention_of_corrections.py`, `test_retention_no_count.py`, `test_retention_lost_counts.py`, `test_retention_only_monitoring.py`, `test_retention_lock_away.py`, `test_retention_leftovers.py`, `test_retention_advice.py`, `test_retention_later_lock.py`, `test_retention_locked_on_main.py` |
| 12 | `test_deletions.py`: `test_the_record_comes_first_and_the_matches_go_last`, `test_a_deletion_that_stopped_is_finished_by_the_next`. `test_retention.py`: `test_a_deletion_that_stopped_is_finished_by_the_next` |
| 13 | `test_deletions.py`, `test_deleted_exports.py`, `test_exports_away.py`, `test_note.py`, `test_reason_rules.py`, `test_exports_for_monitoring.py`, `test_monitor_deletions.py`, `test_deleted_by_hand.py` |
| 14 | `test_deleted_exports.py`: `test_a_score_says_that_the_history_was_not_compared` |
| 15 | `test_deleted_exports.py`: `test_a_score_whose_first_export_was_deleted_names_the_rule`, `test_a_release_whose_export_was_deleted_is_told_so` |
| 16 | `test_deleted_exports.py`: `test_a_release_is_checked_through_the_90th_day`. `test_release_after_a_late_run.py` |
| 17 | `git diff` of `METHOD.md` against the text above |
| 18 | `test_whole_cycle.py`: `test_two_cycles_with_a_deletion_between_their_scores` |
| 19 | The whole suite, and the table below |

The other additions: `test_reason_forms.py`, `test_code_forms.py`, `test_code_marks.py`, `test_code_counts.py`, `test_code_count_dashes.py`, `test_code_count_joins.py`, `test_refused_counts.py`, `test_under_13.py` and `test_one_sided_confirmation.py`.

A live drive must show, on simulated data in throwaway folders: `validate` on the new format and its refusals; `count` and `lock` refusing a bad `win_by` and `cap`; a full cycle; `delete-exports` listing, keeping, deleting, and refusing with the disk away; `score` after a deletion.

### Measured on main before this plan (8bcc619)

The suite: 3,428 tests collected and passing. Three of them need `open-eval` on the path.

The privacy review's check, repeated with the evaluation's own `predict`, `eligible` and baselines, with weekly replays. Data: the stand-in season (about 1,600 matches) with invented times, categories, singles, self-reported matches, confirming players, win by 1 and caps. "Full" is the old format, and "reduced" the new one.

| What was reduced | Result |
| --- | --- |
| Order in the day in place of the time | Every prediction of `v1` and of `Config()`, and the eligible matches with their order, exactly equal (seeds 1 to 3) |
| One player for each confirming team | The same |
| Doubles in place of the categories | The predictions of plain doubles matches exactly equal, for the engine and for all three baselines (seeds 1 to 3). Ratings at all 68 weekly replays exactly equal (seeds 1 to 8, about 12,000 ratings each) when the same two teams always have the same category |

Two things differ, and both come from answer 5 B:

- A category match is now predicted from the overall doubles ratings, and its 5 earlier matches are all doubles matches. So more matches are eligible (827 in place of 450 with seed 1, where 44% of the matches had a category).
- The engine counts repeats of a self-reported match-up in each category apart. When the same two teams report matches under two categories, the old format gives the second one more weight. With categories drawn at random for each match this happened once in seeds 1 to 3, and one day's ratings differed by up to 0.028. The privacy review found no difference, because its data had no such pair. In OPEN it takes a change of a player's division or of the match's category between two reports.

### Frozen tests whose setup changed

`test_origin_shown.py::test_before_the_first_lock_a_wrong_repository_makes_nothing_due` was frozen with a mistake in its setup: it called `run_count` with the real clock, which only runs on a Monday before 10:00 UTC. The coordinator of the run approved the edit of the setup, under Brad's standing rule for setup: a set clock and its imports, and no assertion. As frozen, 1 test of the file failed with `SessionError` and 42 passed. With the edit, 43 passed. The test fails when the refusal of `count` before the first lock is taken out, and when the hold on an export that no record names is taken out.

`test_retention_checkpoints.py::test_a_late_lock_leaves_the_export_of_the_stopping_date_to_its_cycle` and `::test_a_missing_record_between_two_others_holds_the_export` were frozen with a mistake in their setup: they put a report of cycle 2 on main, and no run had scored cycle 2, so `delete-exports` refused the records. The coordinator of the run approved the edit of the setup, under Brad's standing rule for setup: a scored run of cycle 2 before each of the two reports and the import of its day, and no assertion. The file was taken out of `.claude/fix-lock` for this edit. As frozen, 2 tests of the file failed and 14 passed. With the edit, 16 passed. With the edit and `retention.py` of e52a219, before the fix, 14 failed, both of these among them.

Then the new and the changed test files ran with the default clock, the dates of git and the times of new files moved: to a Monday at 09:00 UTC and at 11:00 UTC, a Sunday at 23:59 UTC, and days in 2027, 2028 and 2031. Four new tests failed from 2027 or 2028 on, because the time of a file that the test had just written looked like a new reading: `test_a_deletion_that_stopped_is_finished_by_the_next` in `test_retention.py`, and the three cases of `test_a_deletion_that_stopped_is_due_on_every_later_day`. Their files now get a set time. No test of main changed its result.

### Cases of this branch that changed

These files are new on this branch, so no test of main changes here. The first four rows changed when the refusal for a lost count replaced the hold, and the last two when the advice on a missing lock changed.

| Case | Before | After | Approved by |
| --- | --- | --- | --- |
| `test_retention_lost_counts.py::test_a_record_without_its_count_holds_the_export`, both cases | The export is held, until 90 days after the report | `test_a_record_without_its_count_is_refused`: the command refuses and nothing changes, also on days 90 and 91 | Brad, 2026-12-24 |
| `test_retention_lost_counts.py::test_a_look_without_its_count_is_known_to_the_later_ones` | The export of the look is held, and the next one goes | `test_a_look_without_its_count_is_refused`: the same refusal, also after one more count | Brad, 2026-12-24 |
| `test_retention_checkpoints.py::test_a_look_counts_when_the_record_of_its_count_is_gone` | The export is held through day 90 | `test_a_look_is_refused_when_the_record_of_its_count_is_gone`: the same refusal | Brad, 2026-12-24 |
| `test_retention.py::test_a_lock_that_stopped_after_its_push_is_no_reason_to_refuse` | Its setup took the counts of cycle 2 away and left their monitoring records | One more line of setup takes those away too. The assertion stays | The run's coordinator, under Brad's standing rule for setup |
| `test_retention_leftovers.py`, the helper `refused` that 20 cases use | The message has "by hand" | It has "moved out" | Brad, 2026-12-24 |
| `test_retention_leftovers.py`, the fixture `cleared` | `lock.md` of cycle 2 stayed on main | It is taken off main, because it proves the lock. No assertion changes | The run's coordinator, setup only |

The proof for `test_retention_leftovers.py`: with both edits and the new code all of `test_retention*.py` passes, 228 of 228 without the new file. The file as it was fails 22 of 22 with the new code. The edited file fails 20 of 22 on a0e12a3, and 20 of 22 with the rule taken out of the new code. The coordinator repeated the first three with the draft.

The proof for the others. With `monitor_record.py` and `retention.py` as they were (761b27b), the first four cases (three tests) fail, and 10 of the 12 cases of the new `test_retention_no_count.py`. With the refusal taken out, so that the export goes, the same four fail, the test of a damaged record, and 9 of the 12. For the line of setup, in a scratch copy: with the new code all 183 tests of `test_retention*.py` pass. With the two files as they were, exactly `test_a_look_counts_when_the_record_of_its_count_is_gone` and `test_a_lock_that_stopped_after_its_push_is_no_reason_to_refuse` fail. With the hold for unfinished locks taken out, the test with the new line fails.

## Changed tests

The tests of main that changed, against 8bcc619. Brad approved the seven groups: 1 time, 2 formats, 3 confirmations, 4 game rules, 5 `withheld.csv`, 6 deleting exports, 7 the stand-in's fingerprint, with their data and helpers. Setup that the format forces on data and helpers was approved by the coordinator of the run too. "Guard out" says which guard was taken out of the code, and how many tests then failed.

### Setup and data

| File | Group | What changed |
| --- | --- | --- |
| `conftest.py` | 3, 5 | `match_row` has `confirmed_teams`. `withheld_row` is gone |
| `lock_repo.py` | 5 | `write_data` and `write_run` without the second file |
| `score_repo.py` | 2, 5, 6 | Match 201 is a doubles match, the club of `CANCELLED` is only in the locks' exports, the withheld chains are in the counts. New: `after_the_stop`, `delete_exports` |
| `monitor_data.py` | 3, 5 | `league_row`, `Folder.count`, `Folder.log_run` |
| `notes_repo.py` | 2, 5 | `add_early_count`. The invented figure `QUIET_TOO` 0.017391 became 0.018391, because an interval of the report now ends at -0.0174 |
| `report_data.py` | 5 | `LOCK_RECORD`, `COUNTS` and `result_of`. `WITHHELD` is gone |
| `test_fixed_forms.py` | 5 | The records without `withheld_sha256` |
| `test_lock_record.py`, `test_lock_correction.py` | 5 | The records and the lists of private fields without the hash. Guard out: the full hash in `lock.md`, 3 fail |
| `test_run_record.py`, `test_monitoring_report.py`, `test_count.py`, `test_held_exports.py` (`FIT`, `WEEKLY`, `SCORING`, `hashes`), `test_cycle_report.py`, `test_score_deviation.py`, `test_relock.py` | 5 | The data without the second file or its hash |
| `test_monitor.py`, `test_two_cycles.py` | 3, 5 | The same |
| `test_submitters_share.py`, `test_published_sets.py` | 5 | `build_play_checks` without the withheld matches |
| `test_engine_run.py` | 2 | The ledger without a mixed match |
| `test_two_reports.py` | 2 | The mixed row is a doubles one |

### Tests

| Test | Group | What replaces it | Guard out |
| --- | --- | --- | --- |
| `test_cli.py`, `OPTIONS` | 6 | `delete-exports` with `--records`, `--repo`, `--keep`, `--delete` | |
| `test_dataset.py`: the row, the empty cells, the allowed and the bad values, the canonical form, the order | 1, 2, 3, 4 | The same tests with the new columns. The order is that of `sequence` | |
| `test_schedule.py`: the columns, the parser, the written schedule | 1, 2, 4 | Twelve columns for ten | |
| `test_schedule.py`: every format, the codes, a wrong code column | 1, 2, 3, 4 | The same, without categories and without codes in the confirmations | |
| `test_monitor_checkpoints.py`: `test_a_checkpoint_is_the_first_matches_in_order_of_play` | 1 | The order comes from `sequence` | |
| `test_game_share.py`: `test_rules_that_no_export_has_are_refused` | 4 | `test_the_other_rules_of_an_export_have_a_share` | |
| `test_validate.py`: the summary, the printed counts, the first bad row | 4, 5 | The same, with chain counts and a cap | |
| `test_validate.py`: `test_command_says_when_there_is_no_withheld_file`, `test_a_broken_withheld_link_is_not_taken_for_no_file` | 5 | The same two about `window_counts.json` | |
| `test_validate.py`: `test_a_withheld_match_cannot_also_count` | 5 | Removed. No file lists withheld matches | |
| `test_withheld.py`, all 9 tests | 5 | Removed with the file | |
| `test_withheld_counts.py` | 5 | The chains are required, of every state, and a hash is refused. Removed: `test_a_file_that_does_not_give_them_says_nothing`, `test_chains_that_agree_with_the_withheld_file_leave_the_report_to_it`, `test_chains_that_do_not_agree_have_to_be_exported_again`. `test_counts_without_a_withheld_file_are_refused_for_now` and `test_null_is_refused_too_when_there_is_no_file_beside_it` go too, because `null` is now the only right value | |
| `test_window_counts.py`: the types, the refusals, the states | 5 | The same with the new form. The states are those of `METHOD.md` | |
| `test_disputed_chains.py` | 5 | The same, against the withheld chains of the counts | |
| `test_play_checks.py`: the withheld chains | 5 | `test_the_withheld_chains_of_every_state_come_from_the_counts` | |
| `test_play_checks.py`: `test_no_code_is_in_the_result` | 5 | The codes of the matches | Submitter codes in the result: 2 fail |
| `test_records.py`: the two of a missing or another second file | 5 | `test_an_export_can_lack_its_second_file` is removed, and `test_the_same_matches_can_come_with_other_withheld_ones` is now about other counts | |
| `test_records.py`: `test_an_export_is_read_with_its_versions`, `test_an_export_is_kept_once_under_its_version` | 5 | The same, without the hash and the kept file of the withheld matches | |
| `test_score_deviation.py` | 5 | The asserted sentence "The withheld matches or the counts differ" is now "The counts differ" | |
| `test_run_record.py` | 5 | The case of another `withheld` is gone | |
| `test_scoring_export.py` | 5 | The same with two files. `test_a_scoring_export_without_its_counts_is_refused` | A kept file with another hash: 10 fail, in three files |
| `test_paths.py`, `test_exports_away.py` (`link_of_withheld`) | 5 | `window_counts.json` as the second file, or no such case | |
| `test_publish.py` | 5 | The codes of the matches alone. `test_codes_can_come_from_matches_alone` is removed, because there is nothing else | The check of codes: 4 fail |
| `test_lock.py`: the record, the refused code; `test_no_withheld_file_is_refused` | 5 | A code of the matches. The last is removed | Only the history's codes: 3 fail |
| `test_plan_reason.py`, `BAD` | 5 | A code of the matches | The same guard |
| `test_plan_reason.py`: `test_a_reason_that_only_looks_like_a_code_does_not_stop_a_lock` | Approved by Brad on its own, 2026-12-24 | Now `test_a_reason_that_only_looks_like_a_code_stops_a_lock`: "See M-ABCD-0000-0101." is refused | |
| `test_reason_codes.py` | 5 | `test_a_code_that_only_the_export_of_the_lock_holds_is_refused`, and other codes in two more | The codes of the lock's export: 3 fail. Of the other runs: 3 fail |
| `test_reason_rules.py` | 5, 6 | A club's code as the example, and recorded deletions. The `withheld-*` cases of a kept file with other bytes are gone. `test_a_count_without_withheld_matches_gives_its_codes` and `test_the_file_that_is_left_of_an_export_is_read` are removed | The codes of the named exports: 23 fail. By form: 1 fails |
| `test_note.py` | 5, 6 | The same | The same guard |
| `test_relock_guards.py`, `test_relock.py` | 5 | The same example | The same guard |
| `test_score_guards.py` | 5 | The same example, and no case of the second file | Another export accepted: 2 fail |
| `test_score.py`: `SCORED`, the private files, the code of the previous export | 2, 5 | 24 scored matches for 23, because match 201 is now one. A match after the stop has the code | The codes of the previous export: 3 fail |
| `test_previous_result.py`, `test_unreadable_previous.py` | 5 | A match after the stop has the code. The second one no longer asks for match 779, which was only in `withheld.csv` | The same guard |
| `test_engine_release.py` | 5 | A club's code as the example, and no case of the second file | No codes: 1 fails |
| `test_held_exports.py`: `test_a_named_export_that_is_gone_is_missing`, `test_the_command_names_the_plans_that_it_could_not_read` | 6 | The same, with another export kept, because none at all now means that the disk may be away | That refusal: 1 fails, in `test_deleted_exports.py` |
| `test_held_exports.py`: `test_an_export_without_one_of_its_files_is_not_whole` | 5 | Two files | |
| `test_parity.py` | 7 | The fingerprint `5261667371ee` became `5c9cc59ea2ae`. No golden value changed | |
