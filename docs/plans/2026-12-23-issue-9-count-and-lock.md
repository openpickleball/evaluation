# Plan: Count the open window and lock a cycle (issue #9, first of three)

Risk tier: High. A lock makes a public tag that cannot be taken back, and an error in the count or in a lock voids up to 12 months of play. It also writes to a remote and spans many files.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development` and `superpowers:subagent-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, design, dataviz: not applicable, because this is a command-line Python package with no web, chart or interface work.

This pull request holds `count` and `lock`. The second holds `score`, the report, the ship record, the engine-release check and the format of the chain counts. The third holds `monitor` and the correction of a lock record (relock). It says "Refs #9".

`METHOD.md` is newer than issue #9 and wins where they differ:

| Issue #9 | `METHOD.md`, followed here |
| --- | --- |
| The window starts at the first match date after the lock | On the calendar date after the lock date L (section 8) |
| `lock` tunes Elo and records its K | Tuning happens at scoring (section 6) |
| `lock` refuses play dated on the lock day | That play is history. A lock runs before 10:00 UTC instead (section 8) |
| Score, then lock the next cycle in one sitting | Lock at the close, score after the wait (section 8) |
| Rule `defaults` | Rule `parameter-set` (section 9) |

## Acceptance criteria

1. `open-eval count` runs only on a Monday before 10:00 UTC, once per Monday and cycle. It never reads `games`: a file with unreadable scores gives the same count.
2. Rows dated after the run's UTC date are left out and their number is reported.
3. The stopping date is the first date on which 400 eligible matches since L+1 were reached, in the first run that shows it. If no run before the 12-month date D shows 400, the first run on or after D sets it: the date the count reached 400 if that is on or before D, otherwise D. It is recorded with the data version and date of the run that set it, and no later run moves it.
4. Each run records its data version, keeps its export in the private records folder, and lists the Mondays that were missed since the lock.
5. `open-eval lock --cycle N` runs only on a Monday before 10:00 UTC, checked at the start and again just before the push.
6. `lock` refuses, with a reason and with nothing changed in the checkout or on the remote: uncommitted changes; a checkout that is not at the latest `origin/main`; a running package that differs from the one at that commit; an engine that is not the one in `release.json`; a cycle that is not the next one; a cycle with a tag, a lock branch or a `lock.md`; a missing or empty hash list; a rule in section 9 still flagged for the owner to confirm; no match dated on or before L; no `withheld.csv`; a merged `cycle.json` that is not valid; from cycle 2, no stopping date for the previous cycle, or no count run that day on the same data.
7. With no merged plan, a stale one, or a failed parity test, `lock` commits Appendix A's standard plan first, with the right reason, and records the deviation.
8. `lock.md` holds every field of section 14, "What a lock fixes". The commit it names is the tagged commit's parent. Every commit is signed off. The branch `lock/cycle-NN` and the tag `cycle-NN-lock` reach the remote together or not at all.
9. If main moves while `lock` runs, it refuses. A plan merged later than a standard plan was locked conflicts with the lock branch in git.
10. Rows dated after L are left out of the history record, and their number is recorded.
11. A lock taken in a later session than the count that set the stop is recorded as a deviation, with a reason that `lock` asks for.
12. An interrupted lock leaves either nothing public, or a complete lock that a second `lock` run finishes recording.
13. `lock.md` and the standard plan go through `write_public_texts` with every code of the input and the hash list.
14. CI fails a pull request that changes the plan, `cycle.json` or `lock.md` of a locked cycle, or adds a `cycle.json` that is not valid.
15. No command line option or environment variable changes the clock or skips a guard.
16. No test can reach a remote that is not a local folder.

## Files that change

New under `src/open_evaluation/`, with a test file for each: `clock.py`, `schedule.py`, `source.py`, `typed_json.py`, `window.py`, `records.py`, `count.py`, `cycle_plan.py`, `candidate.py`, `lock_record.py`, `lock.py`, `check_cycles.py`. New: `cycles/README.md`, and `tests/lock_repo.py` with the throwaway repository.

Edited:

- `dataset.py`: the parsing of the ten schedule columns moves to one function that `read_matches` and `schedule.py` share. It accepts and refuses the same rows. A row with two faults can now name the other one first.
- `release.py`: the digest formula of the installed engine files becomes a function that takes files and their bytes, so a wheel gives the same digest. `same_release` compares version, wheel sha256 and fingerprint (section 9).
- `paths.py`: `git` takes optional `stdin` and `index` (the only `GIT_` variable it sets, `GIT_INDEX_FILE`), and a `timeout`.
- `terms.py`: the reading of a hash list's bytes becomes a function, so that `lock` can read the list from the commit.
- `cli.py`: registers `count`, `lock` and `check-cycles`.
- `.github/workflows/ci.yml`: a `cycles` job.
- `README.md`: the "Layout" rows. The runbook belongs to #11.

Not touched: `METHOD.md`, `release.json`, `checks/`, `reports/`, `preregistration/`, `writeup.md`, `pyproject.toml`, `uv.lock`. No `cycles/NN/` folder is made.

## Order of work

### 1. `clock.py`, `schedule.py`

`Clock = Callable[[], datetime]`; `utc_now()`. `session_date(now) -> date` returns the UTC date, or raises `SessionError` unless it is a Monday before 10:00 UTC; it refuses a datetime without a time zone. The functions behind the commands take `clock: Clock = utc_now`. The commands never pass one.

`schedule.parse_schedule(data) -> list[Match]`: engine matches in order of play, with `games=()`. Only the ten columns of section 8 are handed to the parser: `match_id`, `played_on`, `played_at`, `sequence`, `rating_format`, `scoring`, `points_to`, `best_of`, `team_a`, `team_b`. `win_by` is 2 and `cap` is empty in every valid file (section 2). `Match.validate` runs on each row with a made-up valid score, `(points_to, 0)` for each game a win needs, so the same rows are refused as by the full reader without a look at the file's scores. The match is then kept with `games=()`. `eligible` and `ledger_order` accept such matches unchanged (see Proof).

`schedule.codes_in(data) -> frozenset[str]`: the codes in every code column (`match_id`, `event`, `club`, `team_a`, `team_b`, `confirmed_by`, `submitter`), for the identifier check of `lock` only.

`source.py` reads files from a commit with git plumbing, and gives the version and the source sha256 of the package at a commit and of the running package. `candidate.py`, `lock.py` and `check_cycles.py` share it.

### 2. `window.py` (pure functions)

- `twelve_month_date(start)`: the same day 12 months later, or the last day of that month.
- `Stop(played_on, reached, set_on, data_version)`.
- `eligible_dates(matches, cfg, start)` and `find_stop(dates, start, today, data_version, target=400) -> Stop | None`, for a cycle with no stop yet. All matches given are dated on or before `today`.
- `missed_mondays(after, today, runs)`: the Mondays after L and before today with no run.

### 3. `records.py`: the private records folder

`--records DIR` is outside every checkout (`private_path`) and separate from `--data`, the export's folder. Layout:

```
exports/<data version>/matches.csv, withheld-<its own version>.csv
counts/cycle-NN/YYYY-MM-DD.json
locks/cycle-NN/lock.json, history.csv
locks/cycle-NN.pending-<commit>/      an unfinished lock
```

- Folders are made with mode 0700. A file is written to a temporary name, then linked into place, so it is complete or absent and is never replaced. A count record that is already there means that the run of that Monday stands.
- The name of the withheld file holds its own version, because in a quiet week an export can have the same matches and other withheld ones. A fixed name would then stop the count.
- An export that is already kept must have the same full sha256, or the command stops (the version is only 12 digits).
- Each count and lock record names the export it holds and its full sha256. That is the record of which exports are held and why (section 14, "Retention"). Nothing is deleted, except the pending folders of a cycle once its lock is finished. Until then one stays, because the remote can still complete a push that failed here.
- The folder of every write, and the folders of a finished lock, are checked with `private_path` before anything is made there, because any part of the records folder can be a link. A link into the data folder is refused too.
- A pending folder that is already there for the same commit is kept if it is the same, completed if it is half written, and otherwise refused.
- `typed_json.py` writes these records and reads them back with every field and type checked. It reads `cycle.json` too, so a missing, extra or repeated field is refused in both. So are deep nesting, numbers too large for a float, and text with a NUL or half of a surrogate pair. A record is checked in the same way before it is written, so a lock cannot become public with a record that cannot be read. `read_release` uses it as well.

### 4. `count.py`: `open-eval count --data DIR --records DIR`

`run_count(data, records, clock) -> CountRun(cycle, run_at, data_version, matches_sha256, withheld_sha256, rows_after_run_date, eligible_in_window, missed_mondays, stop)`. The open cycle is the last one with a lock record. It refuses before any lock, on the lock date itself (the window has not started), and a second run on one Monday, and a run dated before an earlier one. Eligibility uses the parameter set that the cycle locked. If the installed engine lacks that set, or gives it another fingerprint, `count` refuses and says to count from a checkout of the lock's tag. Once a stop is set, later runs carry it unchanged and count the window up to it. If a pending folder of the next cycle is present, it says that a lock was started and may be unfinished, and still counts and prints its usual lines. When that is the first lock there is nothing to count yet, so it refuses and says how to finish the lock. It prints counts and dates only.

### 5. `cycle_plan.py`: `cycle.json` and the standard plan

`METHOD.md` gives `cycle.json` for the standard plan only. The format for other plans is defined here and in `cycles/README.md`. A file has exactly these keys: the six of Appendix A, and, unless `standard_plan` is true, `reason` (text, required for rule `feature`, otherwise text or null).

- `rule`: `none`, `feature`, `parameter-set`. `candidate` is null exactly when the rule is `none`.
- `fitted_value`: null, or `name`, `value`, `data_version` and `cutoff` (section 9).
- `candidate`, by `kind`:
  - `engine`: `source` (release, tag or commit), `engine_version`, `wheel_sha256`, `parameter_set`, `parameters`, `parameter_fingerprint`, `built_on`.
  - `parameters`, rule `parameter-set` only: `parameter_set`, `parameters`, `parameter_fingerprint`, `built_on`.
  - `in_repository`: `name`, `setting`, `package_version`, `package_sha256`, `built_on`.
- A candidate that changes a parameter value needs the rule `parameter-set`, and any other one uses `feature` (section 9: "A candidate that changes code with no parameter value changed uses the feature rule"). For kinds `engine` and `parameters`, a `parameter_fingerprint` that is not the one in `built_on` means a change. A renamed or removed engine setting also changes the fingerprint, so such a candidate needs `parameter-set` too, which is the strict side. A `parameters` candidate with the same fingerprint changes nothing and is refused.
- `parameters` is null for a published set, or the engine settings that differ from it. `built_on` holds the four fields of `release.json`: the release it was built on, or its parity shown against.

`standard_plan(cycle, reason) -> (plan text, cycle.json text)`. A test compares both with Appendix A of the repository's `METHOD.md`, so neither can change alone. A merged `cycle.json` that says `standard_plan: true` for a cycle that is not locked is refused: only `lock` writes it.

### 6. `candidate.py`

- `is_stale(candidate, release)`: `built_on` is not the same release.
- Engine record of each kind. `engine`: from the wheel given with `--candidate-wheel PATH`, whose sha256 must match `cycle.json`. The version comes from its metadata and the digest from its files. The fingerprint comes from the unpacked wheel in a separate `python -I` process, so it never mixes with the installed engine. The second pull request makes the environment that scores with it. `parameters`: the locked engine and the fingerprint of the changed settings. `in_repository`: the package version and source sha256 in place of a wheel.
- A value that differs from `cycle.json` is refused. So is an in-repository candidate whose package source changed after its plan merged. `check-cycles` shows both of these before the merge.
- `IN_REPOSITORY: dict[str, InRepository]`, empty until #14, holds each candidate's predictor, its no-change setting, and a required field that says whether its setting is a parameter value. `lock` and `check-cycles` both check the plan's rule against that field. `parity_holds(candidate, release)` compares it with `predict` on `standin.generate(1)`, never on real data. It asks for exactly equal numbers and matches, because section 9 says "exactly". An exception in the candidate counts as a failure; a name that is not registered is refused.

### 7. `lock_record.py`

Frozen dataclasses `EngineLock` and `LockRecord`, `render_lock(record) -> str`. Fields: cycle, rule, standard plan reason, commit, `locked_at`, L, window start, D, the sha256 of `METHOD.md`, `plan.md`, `cycle.json`, `release.json` and the package source, the locked release, the candidate, the data version, the history's count, first and last date and sha256, the rows after L, and from cycle 2 the previous stop with the run that set it. `lock.md` is rendered from the record alone, so `score` can check the private record against the public file by rendering it again. A later correction is a new record with its own rendering.

The package source sha256 is over sorted lines `<sha256>  <path>` of the files under `src/open_evaluation` at the commit. The history's sha256 is over `history.csv`: the ten schedule columns of each history row in order of play. The backend never edits a match in place, so the match codes also find later additions and removals.

### 8. `lock.py`: `open-eval lock --repo DIR --data DIR --records DIR --cycle N [--candidate-wheel PATH] [--late-reason TEXT]`

1. Session guard. Clean checkout, untracked files included.
2. `origin` must have one address, the same for fetch and push, so that the push goes where the guards looked. The refusal shows no address, because one can hold a token. When a git command fails, the words of git and ssh can name the remote. `git()` removes the user part from every address with `://`, and from ssh's message that a login was refused. Some rare forms can still show the user part or a piece of it. One is an address that git cannot use, for example because its user part holds a raw `/`, `?`, `#` or a line break, or starts with `-`. Another is an ssh address with two `@` signs, such as `FAKE@TOKEN@host:r.git`: it works, and a refused push can show the part after the first `@`. A third is a user part of about 4,000 characters or more, because git cuts its message before the `@`. The last is an ssh setting of the operator that puts the user into a file name (`%r`). Then `git ls-remote origin` for main, lock tags and lock branches. HEAD must be main's commit there. Nothing is fetched, because a checkout at that commit already has it, and `ls-remote` cannot be out of date. The running package's files must have the sha256 of the package at that commit.
3. If the cycle's tag exists, refuse. (An unfinished lock whose pending folder names the tagged commit is looked for before step 1, because finishing needs no session.) Otherwise the lock tags must be exactly cycles 1 to N-1.
4. The conditions of section 8, with the hash list, `release.json` and `uv.lock` read from the commit and not the checkout, where git can be told to ignore a change: hash list, section 9's flags (the phrase "flagged for the owner to confirm" anywhere in section 9, whatever its line breaks; a `METHOD.md` with no section 9 is refused), the installed release with `check_engine`, a complete export with history.
5. From cycle 2: the previous stop, and today's count run on the same data version. A stop set on an earlier date makes this a late lock, which needs `--late-reason`. The reason stays in the private record; `lock.md` shows the two dates. Giving it for a lock that is not late is refused.
6. Plan: merged, or the standard plan (missing if either file is missing; stale; parity failed).
7. Commits are built with git plumbing (`hash-object`, a temporary index, `write-tree`, `commit-tree`), so the checkout, its index and its branches are never touched, and no commit is reachable until the push. First the standard plan if needed, then `lock.md`. Texts are written by `write_public_texts` to a temporary folder and hashed from there.
8. The export is kept, and `ls-remote` is read again: main must not have moved, and no lock may have appeared.
9. The session guard again, on the same date. The same reading of the clock gives the push its deadline: the seconds left until 10:00 UTC. Then the private record is written to the pending folder.
10. `git push --atomic --no-verify` of the commit to `refs/heads/lock/cycle-NN` and `refs/tags/cycle-NN-lock`, never forced. No hook runs. The push has its own session, so it has no terminal, and git and ssh cannot ask for a login there. A configured askpass program can still ask. Either way the push is stopped at the deadline with every process it started, as long as `lock` itself is running. Then it is handled as any failed push: `lock` asks `origin`, keeps the private record and says to run again. This is the moment of the lock.
11. The tag is made locally, or refused if it is there at another commit, and the pending folder is renamed to its final name, in that order, so a run stopped between the two can still be finished. Other pending folders of the cycle are removed. A record that another run with the same commit already finished is accepted. It prints the command that opens the pull request, with a title and `Refs #9`, because there is no local branch to fill them from.

If the push fails, the pending folder stays and the message says what `origin` shows: no lock, a lock at another commit, or no answer. A second `lock` run finishes the lock if its tag is there, and otherwise locks anew. A lock whose record already has its final name has nothing to finish, so another run is refused. Finishing is allowed at any time, because the tag already fixed the lock.

### 9. `check_cycles.py`: `open-eval check-cycles --repo DIR --base REV`

- Each `cycles/NN` has both plan files or neither, a valid `cycle.json` with its own number, and, before its lock, the candidate that its plan names: the package source and a registered name for one in the repository, and the fingerprint for changed parameters. A stale plan is left alone, as `lock` replaces it.
- A `lock.md` with no tag is refused, because it would stop that cycle's lock. So is a file in a folder that is not a cycle's, such as `cycles/1`, because `lock` would take the plan in it for a missing one.
- Of the files that differ from `REV`, a `plan.md`, `cycle.json` or `lock.md` of a locked cycle must equal the one at its tag. A deleted file differs. So the lock branch's own pull request passes.
- The CI job runs on pull requests only, with the full history and tags, and `--base HEAD^1`, main's side of the merge commit.

### 10. `cycles/README.md`, `README.md`

The format of `cycle.json`, the names of the branch and the tag, what `check-cycles` refuses. No runbook (#11).

## Open points settled

- **Item 7 of the lock list, a plan merged on the morning of a lock.** `lock` reads main again just before the push and refuses if it moved at all. Then the branch adds or replaces `plan.md`, so a different one merged later is a conflict in git, which a test shows. What is left is a merge within the seconds of the push, and the conflict covers it.
- **Item 16, plans for a locked cycle.** `check-cycles` in CI. A pull request that was checked before the lock and not since keeps its green result, so an old one still has to be closed by hand.
- **Where a cycle's state is kept.** Private records, one file per run. The tag stays the public record.
- **Which sessions exist.** Section 8 schedules Mondays only, so `count` and `lock` refuse other days. A second count on one Monday is refused, so that nobody can choose between two runs.
- **One of the two plan files missing** counts as no merged plan.
- **A merged plan that is not valid** is refused, not replaced: section 8 lists three cases for the standard plan, and this is not one of them. CI refuses it before it merges.
- **The draft status line of `METHOD.md`** does not stop a lock, because section 8 does not list it. The owner removes it before cycle 1.
- **Item 23, how a relock branch reaches main,** is left for the third pull request. A lock branch adds only files in `cycles/NN/`, so either answer fits.
- **The chain counts' format** is left for the second pull request. Neither command reads them. `lock` checks for `matches.csv` and `withheld.csv`.

## Risks

- **A real lock by mistake.** Tests and drives use throwaway repositories whose git settings allow the `file` protocol only. A fixture asserts that `origin` is a folder in the test's own directory, and one test shows that an https address is refused.
- **The tag rule on GitHub.** The repository's ruleset lets only administrators create tags, so `lock` works only for one. For anyone else the atomic push fails and nothing is locked.
- **A crash between the push and the private record.** The pending folder and a second run cover it, with a test that stops at each point.
- **A wrong clock on the machine.** Not detected.
- **A login that needs a person.** The push has no terminal, so git and ssh cannot ask there, but a configured askpass program can still ask. The push is stopped at 10:00 UTC either way, as long as `lock` itself is running. The operator should use an SSH agent or a stored credential.
- **A push that was cut off.** The remote can still complete it some seconds later, which can be after 10:00. The private record stays, so a second run finds and finishes it.
- **A `lock` that is killed or suspended with Ctrl-Z, or a machine that sleeps, during the push.** Closing the terminal or losing the connection to the machine kills `lock` too. Nothing then stops the push at the deadline, so an unfinished push could land after 10:00 UTC. This is accepted. Ctrl-C does stop the push. An operator should not suspend `lock`. If it happens, they wait until no `git push` is running, because a push can outlive `lock`. Then they check `origin` for the tag, and when the branch `lock/cycle-NN` was created there. The two are pushed together, and the tag, its commit and `lock.md` do not show when the push landed. GitHub's activity log does show it for the branch. If that is at or after 10:00 UTC on the lock date, or on a later date, they ask the maintainer before they open the pull request, because `METHOD.md` does not say what a late push means for the lock.
- **An option or variable that skips a guard.** A test lists the options of both commands.

Not done here: scoring, ship records, monitoring, relock, deleting old exports, the 28-day limit on a fitted value's export (it depends on the merge date, so the reviewer of the plan checks it).

## Proof

| Criterion | Test |
| --- | --- |
| 1, 2, 4 | `test_clock.py`, `test_schedule.py` (unreadable scores; a patched score parser that raises), `test_count.py` |
| 3 | `test_window.py`: a close by count, a close by time, 400 reached before, on and after D in a late run, 29 February, a later confirmation that would move the stop |
| 5, 6, 10, 11 | `test_lock.py`, one test per refusal, each asserting that the remote's refs and the checkout are unchanged |
| 7 | `test_cycle_plan.py`, `test_candidate.py`, `test_lock.py` for the three reasons |
| 8, 13 | `test_source.py`, `test_lock_record.py`, `test_lock.py`: hashes recomputed with `git show` and `sha256`, a planted code and a planted term refused |
| 9 | `test_lock.py`: a clock hook that merges to the remote during the run; a real `git merge` that conflicts |
| 12 | `test_lock.py`: a stop before the push, after the push, and a push with an unknown result |
| 14 | `test_check_cycles.py`, and the pull request's CI run |
| 15, 16 | `test_lock.py` |

`test_two_cycles.py`, an end-to-end test on the stand-in, cuts its file by date as weekly exports: cycle 1 locks on 2026-02-02, weekly counts find the stop, and cycle 2 locks in that session.

The live drive repeats this from a script in a scratch folder with a local bare repository: two cycles, a killed run between push and record, a late lock, and the refusals. It also runs both commands from the command line, which refuse unless it is a Monday before 10:00 UTC. The script must not use this checkout or its remote.

Measured on the default branch (55b3e35):

- `eligible` on `generate(1)` and `generate(2)` gives the same match ids with the real scores and with `games=()`: 1,048 and 1,024 matches, equal in both.
- `METHOD.md` section 9 holds "flagged for the owner to confirm" twice, so `lock` refuses today. Section 8 also holds the phrase, so the search must keep to section 9.
- `git push --atomic` of a new branch with a tag that exists is refused, and the branch is not created. With `protocol.allow never` and `protocol.file.allow always`, `git ls-remote https://...` fails with "transport 'https' not allowed".
