# Runbook

What the maintainer does to run an evaluation cycle, and when. [`METHOD.md`](METHOD.md) has the rules, and it wins where the two differ. [`cycles/README.md`](cycles/README.md) has the details of each command, the file formats and what to do when something goes wrong. The section names in quotes below are headings there.

> **Not possible yet.** No cycle has locked. The backend export that everything here starts from is not live ([openpickleball/backend#789](https://github.com/openpickleball/backend/issues/789)). A plan can name a candidate now, because the report on one can be made. Only a candidate that is code in this repository and gives no ratings has to wait. To see a whole cycle on invented matches, see "Running it" in the [README](README.md).

## The calendar

| When | What | Section |
| --- | --- | --- |
| Once, before cycle 1 | Records folder, backup, access, engine, plan | [Setup](#setup) |
| Every Monday, before 10:00 UTC | Export, `validate`, `count`, then `monitor`, deletions and backup | [The weekly session](#the-weekly-session) |
| The Monday whose count sets the stopping date | Also lock the next cycle, in the same session | [Lock a cycle](#lock-a-cycle) |
| 12:00 UTC on export day, a little over 30 days later | Export again, score, PDF, report | [Close a cycle](#close-a-cycle) |
| As soon as a cycle has locked | Write and merge the plan of the next one | [Plan the next cycle](#plan-the-next-cycle) |

All times are UTC. The session is open from 00:00 to 10:00 UTC on Monday, which is still Sunday evening in much of America. This prints 10:00 UTC in your own time: `date -d "10:00 UTC"`

## How to read the commands

The commands are for Linux. Run them from the top of a checkout of this repository, unless a step says otherwise. Replace these words with your own whole paths, without a space in them, and `1` or `01` with the number of the cycle:

- `RECORDS`: the private records folder, for example `~/open-evaluation/records`
- `DATA`: the folder of today's export, for example `~/open-evaluation/incoming/2027-02-01`
- `FITS`: the private folder of all fits for a plan, for example `~/open-evaluation/fits`
- `BACKUP`: the folder on the encrypted backup disk

## Setup

Do this once, before the first count.

### 1. The private folders

They are ordinary folders on your own encrypted disk, outside every checkout. They are not links to another disk, and no cloud service syncs them.

```sh
mkdir -m 700 ~/open-evaluation ~/open-evaluation/records ~/open-evaluation/incoming ~/open-evaluation/fits
```

`fits` has the result of every `fit-team-weight`. It is not inside `RECORDS`, because `delete-exports` checks every name there and does not know this one.

Check that the disk is encrypted. The output has to have a line with the type `crypt`. Without one, stop: the folder cannot be used.

```sh
lsblk -s -o NAME,TYPE,FSTYPE "$(findmnt -nvo SOURCE --target RECORDS)"
```

Check that only your account can open the folder. This has to print `drwx------` and your own name:

```sh
stat -c '%A %U' RECORDS
```

Check for links. This has to print nothing:

```sh
find RECORDS -type l
```

Then look at the settings of every cloud or sync program on the computer. None may cover this folder or one above it.

### 2. The backup

Keep one backup, on an encrypted disk that is offline except while you copy. Connect it, and run the `lsblk` check above with `BACKUP` in place of `RECORDS`. Then check that `BACKUP` really is on that disk. This has to print two different lines, because an empty folder for a disk that is not connected is on your own disk:

```sh
findmnt -nvo SOURCE --target RECORDS && findmnt -nvo SOURCE --target BACKUP
```

The copy itself is a step of the weekly session.

### 3. Access

- `gh auth status` has to show your account, and this has to print `true`, because only an admin can push the tags of a lock: `gh api repos/openpickleball/evaluation --jq .permissions.admin`
- A lock cannot ask for a password or passphrase. Use an SSH agent or a stored credential. This has to work without a question: `GIT_TERMINAL_PROMPT=0 git push --dry-run origin origin/main:refs/heads/access-check` (it pushes nothing)
- The clock of the computer has to be right. This has to print `yes`: `timedatectl show -p NTPSynchronized --value`

### 4. The code, the engine and the hash list

```sh
git switch main && git pull --ff-only && git fetch --tags origin && uv sync --locked
uv run pytest tests/test_release.py tests/test_method_release.py
uv run open-eval check-terms --repo . --require-list
```

The first test checks that the installed engine is the one in `release.json`, and the second that `METHOD.md` names it. The last command checks that the hash list of the wording check is there. [`checks/README.md`](checks/README.md) says how the list is made. Its private source stays in a private folder too.

### 5. The first lock

Cycle 1 locks at the first Monday session at which all of these hold ([`METHOD.md`](METHOD.md), section 8):

- the Privacy Policy that covers the export is published. No export may run before that (section 2)
- the backend export exists and has run, and submitted matches have started to arrive
- the code, `release.json` and the hash list are merged

Merge a plan for cycle 1 before that Monday ("[Plan the next cycle](#plan-the-next-cycle)"). A missing plan does not hold up the lock: the cycle then takes the standard plan, and the report says so as a deviation.

On that Monday, do steps 1 to 3 of the weekly session, lock, and make the backup. The first count is a week later.

## The weekly session

Every Monday, before 10:00 UTC. Start early, so that there is time to try again. A Monday without a count is a reported deviation.

1. Look at the time in UTC, and update the checkout:

   ```sh
   date -u
   git switch main && git pull --ff-only && git fetch --tags origin && uv sync --locked
   ```

   **When main has changed a rule for eligible matches, the stopping date or the metrics since the open cycle locked**, run `count` and `monitor` from a checkout of that cycle's lock instead, here cycle 1. Make that checkout once, and use it again on later Mondays. No command notices such a change. `lock` always runs from main.

   ```sh
   git worktree add ../count-01 cycle-01-lock
   cd ../count-01 && uv sync --locked
   ```

2. Make today's export from OPEN, and put it in a new folder of its own, `DATA`. Do the rest on the day on which it is made, because its 18 months are counted from the day on which `count` or `lock` first reads it.
3. Check it:

   ```sh
   uv run open-eval validate --data DATA
   ```

   It prints `estimates: no estimates.csv` for every weekly export. That is right, so add no such file. It stops at the first bad row. Correct nothing by hand: the export has to be mended in the backend and made again. **Delete an export that `count`, `lock` or `score` did not use**, because it was refused, replaced or too late for the session, from `incoming` and at once. No record names it, so no command will ever tell you to. Keep the printed `data_version` in mind, because deletions go by it.

4. Count:

   ```sh
   uv run open-eval count --data DATA --records RECORDS
   ```

   Only one count a day is possible, and it stands. If it names missed Mondays, record the reason ("Recording a reason or a finding").

5. **When the count says "Cycle 2 locks in this session", [lock that cycle](#lock-a-cycle) now**, before anything else.
6. Monitor, after any lock. This can also be done later in the day:

   ```sh
   uv run open-eval monitor --records RECORDS
   ```

   When it says that the alarm went off, see "[An alarm](#an-alarm)". When `count` or `monitor` says that the engine is not the one of the lock, "Monitoring the open window" says from which checkout to run it.

7. See which exports are due for deletion, and do "[Deletions](#deletions)" when there are any:

   ```sh
   uv run open-eval delete-exports --records RECORDS --repo .
   ```

8. Connect the backup disk, check again that it is there ("[The backup](#2-the-backup)"), and copy what is new. No file in the records ever changes, so the copy leaves the files that are there alone:

   ```sh
   rsync -a --ignore-existing RECORDS/ BACKUP/records/
   ```

   Then compare the two. This has to print nothing. A line means that a file is damaged on one side: find out which one before you use or copy either.

   ```sh
   rsync -rcn --itemize-changes RECORDS/ BACKUP/records/
   ```

   When you made a fit since the last copy, copy the fits too:

   ```sh
   rsync -a --ignore-existing FITS/ BACKUP/fits/
   rsync -rcn --itemize-changes FITS/ BACKUP/fits/
   ```

   The second line compares both and has to print nothing.

   Disconnect the disk.

## An alarm

An alarm means "investigate". It stops nothing, and it decides nothing about the open window: no rule, lock or stopping date changes, and the weekly counts go on.

1. Read the record that `monitor` named. Its numbers stay private while the window is open, and the finding may not repeat them.
2. Look for a cause: a change in the export or the backend, one league or event with other scoring or another kind of play, wrong dates, or a jump in one match type.
3. Record what you found, in words and without a name, a code or a figure. The report shows this text to the public. "Nothing was found" is a finding too:

   ```sh
   uv run open-eval note --records RECORDS --repo . --cycle 1 --about alarm --checkpoint 100 --text "One league played with another scoring."
   ```

`score` refuses the cycle until each alarm has a finding.

## Lock a cycle

The lock of the next cycle belongs to the session whose count set the stopping date, and it uses the same export. **It counts only when GitHub shows that its branch was created before 10:00:00 UTC.** From that second on it never counts.

1. Lock, here cycle 2. For a candidate with its own engine, add `--candidate-wheel`:

   ```sh
   uv run open-eval lock --repo . --data DATA --records RECORDS --cycle 2
   ```

   Do not suspend or close it, and keep the computer awake. If it stops or fails, read the top of [`cycles/README.md`](cycles/README.md) before anything else. Running the same command again is safe.

2. Read when GitHub says that the lock was published. The command prints it. If it could not, ask as "When a lock was published" says.
3. Open the pull request that the command printed, and merge it when its checks pass:

   ```sh
   gh pr create --base main --head lock/cycle-02 --title "Lock cycle 2" --body "Refs #9"
   ```

4. Go on with step 6 of the weekly session, and work out the export day of the cycle that just ended ("[Close a cycle](#close-a-cycle)").

### When a lock is late

There are two cases, and they are not the same:

- **You did not lock in the session of the count**, and nothing was pushed. Lock in the next Monday session, before 10:00 UTC. Do that day's count first, and give the reason, which becomes public: `uv run open-eval lock --repo . --data DATA --records RECORDS --cycle 2 --late-reason "The session ended before the lock."`
- **The lock was published at 10:00:00 UTC or later.** It never counts, and its number is used up. Do not delete its tag or branch. Follow "After a lock that was too late": declare that cycle ended with the reason `locked late`, and lock the same plan under the next number in the next Monday session. A plan that was already merged for that next number has to make way for it.

## Close a cycle

Export day is 32 days after the stopping date, or the lock date of the next cycle when that is later. For a stopping date of 2027-03-12:

```sh
date -d "2027-03-12 + 32 days" +%F
```

Before that day, record every reason and finding that is missing, and run `monitor` once more. "Scoring a cycle" has each step below in full.

1. **Export at 12:00 UTC** on export day, with `window_counts.json` and `estimates.csv`, into a new folder `DATA`, and check it with `validate`. When it prints `estimates: no estimates.csv`, add the file now: the first `score` command fixes the export, and without the file the report has no comparison with the players' own estimates. An earlier export is refused. A later one is a reported deviation, and needs its reason:

   ```sh
   uv run open-eval note --records RECORDS --repo . --cycle 1 --about late-export --text "The export job started late."
   ```

2. **Make a checkout of the lock**, and stay in it until the PDF is made. Only what was locked can score the cycle:

   ```sh
   git fetch --tags origin && git worktree add ../score-01 cycle-01-lock
   cd ../score-01 && uv sync --locked
   ```

3. **Look at the submitters.** This writes the private list and computes no result. It also names each count or reason that is still missing:

   ```sh
   uv run open-eval score --repo . --data DATA --records RECORDS --cycle 1
   ```

   For a candidate with its own engine, add `--candidate-wheel PATH` to this command and to the one that scores.

   Does one submitter stand far above the rest? The report says only whether you found something, never who.

4. **Score**, with `found` or `nothing-found`. The result becomes public in this step and cannot be taken back:

   ```sh
   uv run open-eval score --repo . --data DATA --records RECORDS --cycle 1 --submitter-check nothing-found
   ```

   If it stops, "When something goes wrong" says what to do. Mostly it is to run the same command again.

5. **Read the report through**, from the first word to the last. Look for a name, a hint at one person or club, and a claim that goes further than the numbers. If the command printed a `WARNING` about publishing, stop and settle that first. Only words can change, never a number:

   ```sh
   git worktree add ../report-01 score/cycle-01
   ```

   Edit `../report-01/cycles/01/report.md` there.

6. **Make the PDF**, look at each page, and run the commit command that it prints. After another edit, make it again:

   ```sh
   uv run open-eval pdf --repo ../report-01 --records RECORDS --cycle 1
   ```

7. **Open the pull request**, and merge it when its checks pass. After the merge nothing in the report can change:

   ```sh
   git push origin score/cycle-01
   gh pr create --base main --head score/cycle-01 --title "Report on cycle 1" --body "Refs #9"
   ```

8. Copy the records to the backup, as in the weekly session.

If the locked code cannot finish, see "A run that is not the locked one" and "A cycle that ends without a result". Never change anything only to get another result.

## After a ship

This needs a scored cycle with a candidate.

When the score says that a release ships, open a pull request of its own that moves the pin to it. **No later window can be scored before it is merged**, and a cycle that locks before then locks the old release. So merge it before the next lock.

1. Move the pin and the lock file, here to an invented version: `uv add "openpickleball-engine==9.0.0"`
2. Copy the four fields under `ship` in `cycles/NN/score.json` into `release.json`, and copy the change caps of the release into `src/open_evaluation/engine_caps.py`. "The caps of an engine release" in `cycles/README.md` says from where.
3. `METHOD.md` and the tests name the release too. [#41](https://github.com/openpickleball/evaluation/pull/41) shows the places. One needs new words at the first ship: "The release that cycle 1 will lock" in section 4 must not name a release that cycle 1 did not lock, and `tests/test_method_release.py` compares that sentence with `release.json`. The maintainer approves the text of `METHOD.md`.
4. Compare the update step of the new engine, `_compute` and `_update_players` in `open_engine/_engine.py`, with what `src/open_evaluation/team_weight.py` assumes of it: `_update_players` still runs once for each update, and its surprise is still the match's performance minus the expected share of the mean ratings. If so, add the version to `KNOWN_ENGINES` in that file. If not, change the code first. Until then a plan with the candidate `team-weight` is refused, and `fit-team-weight` too. That candidate is also on hold ("Fit the team weight"), and a new engine version does not end that.
5. Run all tests, open the pull request and merge it.

For the engine's `PARAMETERS.md`, `uv run open-eval changelog --repo . --cycle 1` prints the scored cycle in the form of an entry there.

When the outcome is `evidence`, nothing ships yet. "An engine release after evidence" says what can follow within 90 days of the report.

An engine release that changes only a label, such as the threshold of `established`, needs no cycle. "An engine release that changes only a label" in `cycles/README.md` has the steps. Don't merge one while a locked cycle with a candidate waits for its result.

## Plan the next cycle

Merge the plan of the next cycle as soon as the present one has locked. Nobody knows in advance which Monday sets the stopping date, and a plan that is not on main by then is not used: the cycle takes the standard plan, which is a reported deviation.

1. On a new branch, write `cycles/02/plan.md`: what the cycle tests and why, in plain words. It is public.
2. Write `cycles/02/cycle.json` beside it. For a cycle with no candidate it is this, with its own number:

   ```json
   {
     "cycle": 2,
     "rule": "none",
     "candidate": null,
     "fitted_value": null,
     "standard_plan": false,
     "standard_plan_reason": null,
     "reason": null
   }
   ```

   "The format of `cycle.json`" has the other rules.

3. Commit both with `git commit -s`, because a check wants each commit signed off. Then check them:

   ```sh
   git fetch --tags origin main && git merge origin/main
   uv run open-eval check-cycles --repo . --base origin/main
   uv run open-eval check-terms --repo . --require-list
   ```

   A `WARNING` about a change cap means that the report will say that the candidate broke the caps, and that it cannot ship. Approve the move in the plan or change the candidate now, because after the lock it is too late. `lock` gives the same warning, but in the lock session it is too late to change the plan calmly. A plan that takes the place of a late lock has to stay the same, so there the warning changes nothing. For a candidate with its own engine, the check needs the wheel of the plan:

   ```sh
   uv run open-eval check-cycles --repo . --base origin/main --candidate-wheel PATH
   ```

4. Open the pull request and merge it.

If the engine release changes after a plan with a candidate was merged, bring that plan up to date before the lock. Changes to `METHOD.md` and the code also merge between locks. They count from the next lock on and never for a cycle that has locked.

### Fit the team weight

**The candidate `team-weight` is on hold since 2026-12-27, by a decision of the maintainer.** No plan can use it: `fit-team-weight` gives no value, and `check-cycles` and `lock` refuse a plan with it. In [a study on simulated leagues](reports/team-weight-2026-12/team-weight.md) the rule offered a value by mistake in 16.5% of the leagues of one world, for one fit at 6,400 matches, and the bar was 5%. Only a later decision of the maintainer, in a reviewed pull request, ends the hold, for example after a new study with a check for compressed ratings.

**Do not fit now for a plan.** A fit still runs, is saved in `FITS` and counts as a look at the outcomes. The screen and the `.md` file say that the hold is the reason for no value, whatever the data show. The private file keeps the fit and its intervals. They are no offer, and no plan may use them. The steps below are for the time after the hold.

A plan with the candidate `team-weight` needs a value that was fitted before the lock ([`METHOD.md`](METHOD.md), section 9). Decide first that the next cycle should test it, because every fit is a look at the outcomes.

1. Use the export of a Monday session, after `count` or `lock` has kept it in the records. Fit it from main, here on the export of 2027-03-15:

   ```sh
   uv run open-eval fit-team-weight --data DATA --export-date 2027-03-15 --out FITS
   ```

   **Use the same `FITS` for every fit, and keep every file in it**, also those with no candidate. The command counts the earlier fits from them. A fit can be repeated, and counts once as long as the export, its date, the release and the version of this code are the same. With any of these changed it is another fit. Only one fit can run at a time.

   **`--export-date` is the Monday on which this export was made**, not the day of the fit. The export does not hold that date, so a wrong one gives a false last day. When the screen shows a `WARNING` that the last match is more than 7 days older, check the date before you go on.

2. Read the `.md` file that it names. It is private, and only its part "For the plan" may be made public.
   - **On hold** means that no value is given, whatever the data show. Plan the cycle without `team-weight`.
   - **No candidate** means that this export gives no value to test. Plan the cycle without `team-weight`. Do not choose a value by hand, and do not try other dates or exports until one gives a value. A later cycle can fit a newer export.
   - **A value** means that the weaker player seems to count for more than half. It does not show why. Compressed ratings, skewed skills and fixed partners can look the same, and in a simulated world with compressed ratings, whose strength we chose, and equal weights, the rule offered a value by mistake in 16.5% of the leagues for one fit and 17.0% for five looks, the last at 6,400 matches. One fit at a smaller size did so in at most 1.0%. In six other worlds the rule never did, in 200 leagues each. It also misses much: in most of the worlds, more than half of the leagues with a true weight of 0.58 were missed at every size, and of those with 2/3 up to 3,200 matches. The part on other K values shows whether the weight may only stand in for a K that does not fit.
3. With a value, copy the fields into `cycle.json`, with the rule `parameter-set`, and the sentences into `plan.md`. They state how many other fits there were before, and how many of them found a value. Leave these numbers in. Add `package_version`, `package_sha256` and `built_on` to the candidate.
4. **Merge the plan on or before the last day that the file names**, 28 days after the date of the export. No check tests this. After that day, fit a newer export. The one exception is a plan that takes the place of a late lock: it is copied as "After a lock that was too late" in `cycles/README.md` says, and its value is not fitted again.
5. Until the plan is merged, add `--keep DATA_VERSION` with the data version of this export to every `delete-exports`, also to the one that only lists. After the merge, the plan names the export, and the command keeps it by itself, but never for more than 18 months. After that limit it deletes the export, also when a plan or `--keep` names it.
6. **If the export would pass 18 months before the report of the cycle, fit the value again** on a newer export, and merge the plan with it before the lock.
7. When the release changes after the fit, the value does not have to be fitted again for that reason. The sentences in `plan.md` name the release that it was fitted with. Leave them as they are when you bring `built_on` up to date.
8. Copy `FITS` to the backup, as in the weekly session.

## Deletions

Exports have to go when their time is over ([`METHOD.md`](METHOD.md), section 14). The command knows which ones. "Deleting the exports that are due" explains each rule.

1. Read the list of `delete-exports`. Check the date, the `origin` and each export that is `due`. While you fit a value for a plan on a weekly export, keep that export with `--keep DATA_VERSION`.
2. Delete them. **This is final.** The command remembers nothing from the last run, so add every `--keep DATA_VERSION` here again. Run no other `open-eval` command meanwhile:

   ```sh
   uv run open-eval delete-exports --records RECORDS --repo . --delete
   ```

3. The command prints the data versions of the exports that went and the files that went with them. **Delete the same ones by hand** in the folders that they came in under `incoming`, and in `BACKUP/records/`. The command cannot reach either. A data version is the start of the file's sha256, and two weeks without new matches can share one, so look at every folder: `sha256sum ~/open-evaluation/incoming/*/matches.csv`. Keep each `break-totals.json`, in the records and in the backup: it holds no code, and without one of them no later report has running totals
4. With the backup disk connected, list what the backup still has and the records do not. Every file in the list has to be one of those that you were told to delete. Delete these, and only these. A file or folder with `.pending-` in its name was copied while a lock or a correction was unfinished. Once `RECORDS` has the finished one, delete it from the backup too, because it can hold codes. Any other file has gone missing from the records: find out why, and put it back from the backup.

   ```sh
   rsync -rn --ignore-existing --itemize-changes BACKUP/records/ RECORDS/
   ```

## Never

- **Never score a cycle again to get a better answer**, and never declare a cycle ended because you do not like its result.
- **Never change the computer's clock**, and never lock or count at another time than the session.
- **Never create, move or delete a branch or tag named `lock/*`, `score/*` or `cycle-*` by hand**, apart from the push of the report in "[Close a cycle](#close-a-cycle)". An admin can bypass the rules of the repository. Don't, and never force a push. Another exception is a leftover `score/` branch of a cycle without a result ("When something goes wrong").
- **Never put an export or the records in a checkout, a cloud folder, an email or a chat**, and never reach them through a link.
- **Never edit or delete a file in the records folder**, except as `cycles/README.md` says for a damaged file or a deletion.
- **Never share a number of the monitoring while the window is open**, or the list of submitters at any time.
- **Never publish a code, a name, or anything about one person, club or event.** Notes, reasons and plans are public too.
- **Never delete a published result to score its cycle again.** Its running totals and the new ones could be compared, and that can give away the results of a few matches.
- **Never change a published file** in `cycles/` or `label-changes/`. A correction is a new file.
- **Never let a scoring export come near 18 months without its result being public.** Without the export the result can never be published, and later cycles are stuck.
