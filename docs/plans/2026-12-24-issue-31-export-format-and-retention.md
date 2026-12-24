# Plan: The export format, the game rules and the time limits of exports (issue #31, first of two)

Risk tier: High. It changes the input format and the fixed fields of the private records, and it adds a command that deletes private files for good.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development` and `superpowers:subagent-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, web design, dataviz: not applicable, because this is a command-line Python package and nothing new is drawn.

This pull request says "Refs #31". It holds the eight export answers, the game rules, the chain counts, the records, the time limits, and their text in `METHOD.md`. The second pull request ("Closes #31") holds the four scoring rules and the approved exceptions to the change caps, and gets a plan of its own. Not in either: #10, #11, #15, #28, #30, #34, the two rules of section 9 that are flagged for the owner to confirm, and a rule for a lock that is pushed late.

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
| When a cycle used an export | A cycle uses the export of its lock, every export that a run of its score read, the export that its fitted value was made on, and the export that the cycle before it was scored on, which its report compares with |
| "The report" that starts the 90 days | The last report of the cycle that came onto main, of a result or of a deviation. Its day is the UTC date of the commit on main that brought it |
| "90 days after" | Deleted from the day after the 90th day on. So a check of an engine release on day 90 still has its export |
| "None is kept more than 18 months" | 18 calendar months, as the backend counts its last possible day. An export whose limit comes before the next weekly session is deleted in this one |
| The day of an export | The earliest day that a record gives: `exported_at` of a scoring export, or the day of the first count, lock or run that read it |
| A weekly export that `monitor` has not handled | It is kept and named, and the command ends with an error, so that `monitor` is run first. At 18 months it goes all the same |
| A weekly export that a value is being fitted on, whose plan is not on main yet | No record can show it. `--keep DATA_VERSION` keeps it. It does not get past 18 months |
| Deleting is final | `open-eval delete-exports` only lists what is due. With `--delete` it deletes |
| What goes with an export | `history.csv` of its lock, and every private file of a run on it except `run.json`, `failure.txt` and the `report` folder, which hold no code |
| What the command cannot reach | The folder that the export came in, and the encrypted backup. The command names the exports to delete there too |
| An export that is not there and has no record of a deletion | Taken for deleted by hand, as today, unless `records/exports` holds no export at all. Then its disk may be away, and the command refuses |
| A match removed because a player was under 13 | The file does not say why a match is gone. The report's counts of matches that no longer count include it, and say so |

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
10. It never deletes an export that a rule still needs: the newest count's, one that a cycle without a report uses, one within 90 days of the last such report, one that `monitor` still has to handle, one named by a plan on main or in a lock tag, one given with `--keep`, one of an unfinished lock. Only the 18 months go before these.
11. It deletes nothing at all when it cannot be sure: a record or plan that cannot be read, an origin that cannot be reached, a lock tag that the checkout does not have, a disk that may be away, a link that leads out of the records folder.
12. Each deletion is recorded before the first file goes. A run that was stopped halfway is finished by the next one.
13. A recorded deletion is told from an export that is away by `score`, `check-engine-release`, `relock`, `note`, `monitor` and `exports`. An empty `records/exports` without such records is refused as a disk that may be away.
14. `score` works when the export of the lock and its history were deleted at 18 months: the report says that the changes to the history were not counted, and why.
15. When the export of the cycle's own runs was deleted, `score` and `check-engine-release` say so and name the rule.
16. `check-engine-release` refuses more than 90 days after the report of the cycle came onto main.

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
- `engine_release.py`: the 90 days, and the message for a deleted export.
- `held_exports.py`: deleted exports apart from missing ones, and a pointer to `delete-exports`.
- `cli.py`: the command.

Also `METHOD.md`, `README.md`, `cycles/README.md`, and the tests.

### The rule of `retention.py`

For each data version that is kept or named by a record: `first_day` is its earliest day; `limit` is that day 18 calendar months later, or the last day of that month.

1. Due by the limit when `limit < today + 7 days`. Nothing below holds it.
2. Held when an unfinished lock names it, or `--keep` does.
3. Held when a cycle that uses it has no report on main, or `today <= last report + 90 days`.
4. Held when a count names it and no later count of any cycle is recorded.
5. Held, with the error of the table above, when a count that names it waits for `monitor`.
6. Otherwise due, by the weekly rule when only counts name it, and else by the 90 days.

A kept export that no record names is due once a count was recorded after its files were written.

A deletion record is `deletions/<data_version>-<date>.json` with `data_version`, `matches_sha256`, `first_day`, `deleted_on`, `rule` (`next-count`, `after-report`, `eighteen-months`) and `files` (their places in the records folder). The files made from the export go first, and `matches.csv` last. So an export whose `matches.csv` is there is still found by the next run. When the same export is read again later, for example after a week in which nothing changed, its files count and not the old record.

## Text of `METHOD.md`

The wording is that of "Suggested METHOD.md text" in the backend's privacy review, with these additions where that text leaves something open or untrue.

- Section 2, the `cap` row: "A whole number above `points_to`, or empty (no cap)".
- Section 2, `confirmed_teams`: "The engine asks for a confirming player on each team, so the evaluation names one player of each team listed here to it. Which one changes nothing."
- Section 2, "The chain counts": the lead-in, the list of states, the unconfirmed, corrected and disputed counts stay as they are. "Dependency" says that the backend writes the export as defined here (openpickleball/backend#789) and that no export runs before the Privacy Policy that covers it is published.
- Section 2, order of play: "Rows are read in the engine's order of play: by `played_on`, then by `sequence`, then by `match_id`."
- "Limitations first": the order within a day "comes from the place in the day that the export gives, which rests on the times and sequences submitted".
- Section 3: "Matches with `win_by` 1 or 2, with or without a cap, all have one" beside the rule on the win model, and that a match in another format stays in the history. The rule for the 5 earlier matches says "in the match's own format, singles or doubles".
- Section 8, "The weekly count": `win_by` and `cap` join the format fields that `count` reads.
- Section 11, the game-points diagnostic: "under the match's own game rules".
- Section 14, "Retention": the suggested text, then: "A cycle uses the export of its lock, every export that a run of its score read, the export that its fitted value was made on, and the export that the cycle before it was scored on. Its report is the last one that it published, a deviation's included. Each deletion is recorded privately, so that a deleted export is not taken for a missing one. When a limit takes an export that a report would compare with, the report says what was not compared. The offline backup follows the same limits." The reason for keeping them ("every published number and every later check can be reproduced") gets "until then".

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

## Risks

- A deletion that is wrong cannot be undone. So the command lists by default, asks origin for the reports, works out everything before it touches a file, and refuses on any doubt. Every reason to keep an export has a test in which it is the only one.
- A locked cycle is scored by its own code. All of this has to be on main before cycle 1 locks.
- The engine works out the win chance of a capped game point by point. It took 0.4 seconds for a cap of 3,000 and grows with the square of the cap, so a submitted cap of 32,767 could cost about a minute for each prediction. No result is wrong. It is reported to the maintainer and not solved here.

## Proof

Which test covers which criterion: the implementer adds the names here.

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
