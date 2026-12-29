# Plan: Check a release that changes only a label, and let it ship (issue #28)

Risk tier: High. The check decides whether a release may replace the current one without a cycle. A miss would put a release that no cycle tested in front of players. The command also reads the private export and writes a public file.

Domain skills: `superpowers:test-driven-development`: invoke. `superpowers:systematic-debugging`: invoke if a test fails for a reason that this plan does not name. Django, API, React, Expo, payments, email, Sentry and `dataviz`: not applicable, because this is a command-line Python package and no figure changes.

Commits are signed off (`git commit -s`). The pull request says "Closes #28": pull request #61 did the rest of the issue.

## Decisions of the maintainer

- 2026-12-27: a label-only change ships by pull request without a cycle, with a stated reason and a recorded check of exact equality, and not while a locked cycle with a candidate has no result.
- 2026-12-28: the command is built now, although openpickleball/engine#196, the only such change in sight, is on hold.
- 2026-12-28: this plan is approved, with the sentence in the cycle report (criterion 8) and the words of `METHOD.md` below.
- 2026-12-28: the workflow may commit on the branch of this issue, push it and open the pull request. It never merges.

## Acceptance criteria

1. `open-eval check-label-change --repo . --records DIR --current-wheel PATH --reason TEXT` compares the installed engine, which must be the release in `release.json` of a clean checkout, with the current release on origin's main. PATH is the wheel of that current release, and its sha256 and version must be those that main names.
2. Equal means exactly equal, with no tolerance, for: the stored rating and RD of every player in every format after every match; whether each match counted; which matches are predicted; the expected share and the win probability of each predicted match. The RD shown at 0, 90 and 400 days after the last match has to be equal too, because a player who never returns shows a change of the RD growth nowhere else.
3. The check runs on made-up matches that anyone can make again, and on the newest export that is still held. These matches have singles and doubles, every match type, both scoring types, every game length, matches of up to 5 games, repeats that the engine declines, a self-reported match that one team confirmed, players who come back after more than 365 days, and ratings at both ends of the scale. Any setting of the engine shows on them when it moves, or it is on a list of exceptions with its reason, and a test fails for a setting that is on neither (from the first review round: for example, the rally scale could change unseen). A number moves to both sides, by a small step and as far as it can still show, and the test has the reason where a side or a distance cannot show (from the second review round: a limit of 1.0 or more on the singles gap could come unseen). Without a held export that has matches the record says so with `null`, and the command prints it.
4. When all is equal, the command writes one public file, `label-changes/NN.json`, with the next free number. Any difference: nothing is written, the exit code is 1, and the message gives numbers of matches only, never a code.
5. The command refuses, and writes nothing, when: a decided ship waits for its pin; a locked cycle with a candidate has neither a result nor a declaration on main that it ended; the release is the current one; its version is not a final one; the reason is empty, is not one line of printable ASCII, has the form of a code or fails the wording check.
6. After the first lock, `check-cycles` lets `release.json` change with exactly one new, valid `label-changes/NN.json`. It finds: a record of another release or of another current release, made-up matches that this repository does not give, a missing number, a record without a change of `release.json`, one beside an `engine-release.json` or beside the pin of a ship, and both states of criterion 5 that can hold a merge up. A published record can neither change nor go away. Before the first lock the release stays free, but a record that is there has to be right all the same, because the first report names its change.
7. Every pull request that passed or failed `check-cycles` before does so now, with the same message, except that the message for a release that moves without any record also names the new way.
8. The report of the first cycle that locks with the change names it as a change of a label, with both engines, both parameter sets and its reason, and says that it changes no rating and no prediction. No report calls it a gain. Reports without such a change stay the same to the byte. The limitation that the settings `v1` were fitted on the play of one club stays for every set that label changes made from `v1`, and names the set that ran (from the first review round).
9. `METHOD.md` changes only by the words below.
10. No existing assertion changes, except lists that must name the new command. If another one has to, the implementer stops and returns `BLOCKED`.

## The words of `METHOD.md`, section 9, "A change of a label only"

- "The pull request states the reason for the change and holds the record of a check." becomes "The pull request holds the record of a check, a file in `label-changes/` that also states the reason for the change."
- "The next cycle report names the change as a change of a label, with its reason." becomes "The report of the first cycle that locks with the change names it as a change of a label, with its reason."
- "Until this repository has the command that makes the check, no such change ships." becomes "The command `open-eval check-label-change` makes the check."

## Files that change

- New `src/open_evaluation/label_matches.py`: the made-up matches. Two seasons of `standin.generate(1)`, the second 560 days later with match ids of its own, each doubles match followed by one of singles (`candidate.with_singles`, now public), every fifth match self-reported, others verified recreational play, and every second match in another game format than side-out to 11. Planted beside them: a foursome that repeats often enough to be declined, one that meets again 90 and 91 days later and once with one team confirming, 240 doubles from 1959 to 2024 that take ratings to both ends of the scale, and 336 singles from 1800 to 2010 that do the same and end between players at opposite ends.
- `src/open_evaluation/dataset.py`: `matches_csv`, the bytes that `write_matches` writes, because `check-cycles` needs the sha256 of the made-up matches and no file.
- New `src/open_evaluation/label_change.py`: the script that runs one engine, the comparison, the record with its parser, and the command.
- `src/open_evaluation/candidate.py`: only what the script needs to run an engine from a folder (`ENGINE_SCRIPT`, `unpack_engine`).
- `src/open_evaluation/engine_run.py`: `without_codes`, now public, for the message of an engine that fails.
- `src/open_evaluation/check_cycles.py`: criterion 6. `src/open_evaluation/cli.py`: the command.
- `src/open_evaluation/cycle_result.py`, `score.py`, `cycle_report.py`: criterion 8. The changes are the files of `label-changes/` in the commit that the lock was taken from, without those in that of the lock of the last earlier cycle that has a public report, a result or a deviation on main. So a change is still named when the first cycle that locked with it ended without a report, and it is not named twice (from the first review round). The sentence says when the change is older than the previous lock, and nothing about other reports, because a deviation can come after one that named the change (from the second review round).
- `METHOD.md`; `cycles/README.md` (the steps, the fields of the record, what `check-cycles` finds, and the forms that later code must keep); `RUNBOOK.md` ("After a ship"); `README.md` (Layout).
- Tests: new `tests/test_label_matches.py`, `tests/test_label_settings.py`, `tests/test_label_comparison.py`, `tests/test_label_change.py`, `tests/test_check_label_change.py`, `tests/test_label_change_report.py`. The lists in `tests/test_cli.py` and `tests/test_documents.py` get the command.

## The check

Both engines run the same script in a process of their own (`-I -B`), as `engine_run.py` does: the current one from its wheel, the new one from where it is installed. The matches go through a private temporary folder. Per match the script prints whether it counted and a sha256 over every player's stored ratings and RDs, packed as 8-byte floats. So no rating leaves the process, and none is rounded. The RD shown at 0, 90 and 400 days is hashed as `player_summary` gives it, which is rounded to 4 places. The predictions are those of `prequential_predictions` for every format and scoring with no burn-in, which is more than the side-out doubles that a cycle scores. Two NaN win probabilities are equal.

The record has `format` (1), `number`, `release` and `replaces` (four fields each), `reason`, `made_up` (`sha256` of the matches file, `matches`, `players`, `predicted`) and `export` (`data_version`, `matches`, `players`, `predicted`, or `null`).

The newest export is the held one that a count or a lock read last, or that was made last for a score run, by the `exported_at` of its counts. When a score run reads it says nothing about its age. Only when no count or lock read an export and its `exported_at` cannot be read, the first run gives its time. This rule came from the second review round, and `held_exports.py` shares the reading of `exported_at` with `retention.py`. One without matches is passed over, because `count` keeps an export with only a header. The command also refuses a records folder that is not there, or that lacks a lock that origin has: a wrong folder would otherwise look like one whose exports were all deleted, and the record would say `null`. It refuses an export that this version cannot read, too, and a checkout that has a record already that main does not have.

## Order of work

1. The made-up matches. 2. The script and the comparison. 3. The record and the command. 4. `check-cycles`. 5. The report. 6. The documents.

## Risks

- **A difference that the check does not see** is the riskiest. It can sit in a path that no made-up match takes. The planted kinds of criterion 3 are asserted by their numbers, every setting is moved, and mutated engines (below) show that each compared quantity can fail alone.
- **CI trusts the record.** It has neither the export nor the old wheel, so it checks the form, the releases and the hash of the made-up matches, and does not run the comparison again. The same is true of `engine-release.json`. The documents say so.
- **A lock or a ship between the check and the merge.** `check-cycles` finds it only when it runs again, so the steps say to run it just before the merge.
- **The current engine cannot run this package's code.** Then the command stops with an error and the release is a normal candidate.
- **Not done on purpose:** no choice of a fade rate, no cap check on label values, no download of a wheel, no change to the rules of the other two ways to ship.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 4, 5 | `test_label_change.py`, with a repacked wheel as the current engine, and each refusal leaving the checkout and the records as they were |
| 2 | `test_label_comparison.py`: engines changed in one place each, so that only the rating, only the RD, only the RD growth of absent players, only the counting or only the win probability differs, and one that differs in the last bit |
| 3 | `test_label_matches.py`: the numbers of each kind, and the fixed sha256. `test_label_settings.py`: every setting moved by itself, and the list of exceptions |
| 6, 7 | `test_check_label_change.py`, and `test_check_release.py` with no change |
| 8 | `test_label_change_report.py` |
| 9 | The diff against this file |

Gate, from `.github/workflows/ci.yml`: `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest -n auto`, `uv run python tests/stand_in_cycle.py --out DIR`, `uv run open-eval check-cycles --repo . --base origin/main`, `uv run open-eval check-terms --repo . --require-list`.

Live drive, in throwaway clones with an invented release: a label-only engine passes and its pull request passes `check-cycles`; an engine with one changed rating setting exits with 1; a locked candidate without a result stops both; the next cycle's report has the sentence.

Measured on the default branch (`fbd8b59`), engine 1.1.0, `v1`, on two seasons with singles and self-reported matches (6400 matches, 189 players, 177 with a break of over 365 days):

- `established_reliability_threshold` 70, `connectivity_reliability_cap` 20 and `established_min_verified_matches` 9, one at a time: 0 states, 0 predictions and 0 shown RDs differ, and the fingerprint does.
- `k_max` moved by one unit in the last place: 6388 states and 2341 predictions differ.
- All 6400 matches counted, so without the planted foursome no match is declined.
- One engine takes 1.3 seconds.
- The whole suite passed (7256 tests).
