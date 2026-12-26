# Rating shifts, the changelog entry and the warning on change caps: plan for #15, second pull request

Refs #15.

**Goal:** a candidate's report can say how far each rating moves, a scored cycle can be printed in the form of the engine's parameter changelog, and nobody locks a candidate past an unapproved cap without being told. The run is autonomous, so nobody approved this plan separately.

Risk tier: High. The part reads the rating of every player.

Domain skills: none applies.

## Who decided what

- Brad approved two lines of `OPTIONS` in `tests/test_cli.py` on 2026-12-26, and nothing else in that file: `"changelog": {"--repo", "--cycle"}` and `"check-cycles": {"--repo", "--base", "--candidate-wheel"}`. He also chose the option on `check-cycles` as the way to warn of a candidate with an engine of its own.
- The session that coordinates this run decided that there is a warning and that it is no refusal, how the option treats a wrong wheel, that the lock also screens the names of settings joined, that category ratings are not in the summary, and that two small public tables serve the changelog.
- The other readings below are of the session that wrote this.

## Acceptance criteria

1. Both sides replay the ledger through the stopping date and are read on that date. A match after it changes nothing.
2. A candidate with the settings of the release gives shifts of exactly zero, for all three kinds, and one with other settings does not.
3. Code in this repository that gives no ratings is refused before a locked run, and a deviation lists the part as missing. It is never shown as zero.
4. Doubles and singles are apart. A player whom only one side rates is counted and said.
5. Only the median and the quartiles are published, for at least 20 players. Otherwise the report and the table say "fewer than 20" and nothing more on that group.
6. No code of a player is in the report, a public file, an error message or the terminal. The largest movers are only in the private folder of the run, and `delete-exports` removes them with the export.
7. `open-eval changelog` prints the entry of a scored cycle from public files only, and says plainly when the candidate does not ship or when the result is evidence only.
8. `check-cycles` and `lock` say which moves go past a cap with no approval that covers them. It is a warning. There is none when every move is approved or within its cap.
9. The lock also screens the names of the settings joined, as the report lists them.
10. On main, only the two approved lines of `OPTIONS` change. The parts stay out of `BUILDERS` until the third pull request, and no document says that a candidate report can be made.

## Readings

- **The rating of a player** is the one that a full replay as of the stopping date stores, before any rounding. A player without a stored rating in a format is not rated there.
- **The formats** are doubles and singles. The export has no other (`METHOD.md`, section 2: the categories of doubles are left out, because they show gender divisions). A rating in another format is neither shown nor counted.
- **The change** is the candidate's rating minus the locked release's. The part gives the quartiles of the change and of its size, because changes up and down can cancel out. Its members are the players whom both sides rate.
- **"Fewer than 20" and nothing more** also covers the count of players whom only one side rates in that format: the part does not give it there, and says in general that such players are not in the summary.
- **In a deviation on another release** the shifts are from the release that runs, and the part says so, as the check of the caps does.
- **The largest movers** are the 20 largest changes in size of each format.

## Files that change

- `src/open_evaluation/engine_run.py`: `rate_release(ledger, cfg, stop)` and `rate_candidate(candidate, records, cfg, wheel, stop) -> Ratings | None`. `Ratings` maps `"doubles"` and `"singles"` to the rating of each player by code. For `parameters` it replays with `parameters_config`, for `engine` in a process of its own like the predictions (same flags, same check of the fingerprint, every digit), and for `in_repository` it calls the code's `ratings`, or gives None when it has none. What comes back is checked: finite numbers, and only players of the ledger. No message holds a code (`hide_codes`). An exit of code in this repository (`SystemExit`) is an error like any other, for the predictions too, and only Ctrl-C still ends the run.
- `src/open_evaluation/candidate.py`: `InRepository` gets a fourth field `ratings`, a function of the ledger, the release's `Config`, the setting and the date, None by default. `parity_holds` also compares the ratings at no change, when the code gives them. The stand-in has doubles only, so for the ratings each of its matches gets one of singles after it, between the first players of its teams. The predictions and ratings go through the checks that the score uses too, which `src/open_evaluation/checked.py` (new) has for both, so that nothing locks that the score would refuse for its form. `gives_ratings(candidate)`.
- `src/open_evaluation/cycle_data.py`: `locked_ratings` and `candidate_ratings`, None by default, without a candidate, and with fewer than 20 scored matches. Such a report has no part with ratings, so a candidate whose ratings fail must not lose the outcome `too_few_matches`. The text of `CycleData` on ratings is corrected.
- `src/open_evaluation/rating_shifts.py` (new): `build_rating_shifts(data) -> Section`. The body has a table (format, players, lower quartile, median, upper quartile) for the change and for its size. `files` has `rating-shifts.csv`, with exactly what the body shows, rounded in the same way, because one player's change to every digit is more than a reader needs, and `private` has `rating-movers.csv`. It raises without ratings of the candidate. It names its matches with `publishes`, as the stability results do.
- `src/open_evaluation/candidate_sections.py`: `missing(rule, tested=...)` stays as it is. `missing_for(plan, tested=...)` adds the rating shifts for code in this repository that gives none, and `build_sections` leaves the part out then. The score of a locked run and `plans_that_must_wait` refuse on it too, and still call `missing(rule)`, which tests replace by a function of one argument. This goes by the builder: `build_rating_shifts` is marked with `reads_ratings`, and only a marked builder lacks what the code does not give. A test on main scores code without ratings with an invented builder, and that has to go on working. A marked builder that gets no ratings anyway raises. When only the ratings of the candidate's code are missing, the report and `check-cycles` say that, and not that this package cannot make the part. `Section` gets `within`, the moves within a cap. Where the result of the caps is worked out, the section gets the public file `change-caps.csv`: each move with its setting, cap, old and new value, and whether it is within the cap. The values are JSON in ASCII, so that the changelog reads each back exactly and can compare it with the approved moves. The lock also checks them without the escapes, which could hide a word. It has nothing on approvals, because a test on main compares the tables with and without them. For a release without caps, `within` has every move, with `no caps` in both columns, so that an empty table never stands for moves that nobody listed.
- `src/open_evaluation/candidate_caps.py`: fills `within`. `uncovered_moves(plan, release, settings)`: the moves past a cap that no approved move covers, by the same functions as the report. It renders nothing, because a name that a report cannot show would stop that. `check-cycles` makes such a name a problem of the plan, without repeating it. `check_can_be_shown` also checks the names joined, in the order and with the separators of the report's lists. `public_texts` gives the whole part with the plan's reasons, and its table. The lock checks these after the single texts, because a term can also run from a reason into the next setting, or from the old value into the new one in the table.
- `src/open_evaluation/check_cycles.py`: `--candidate-wheel PATH`. For each plan that is not locked and not stale, under the rule `parameter-set`:
  - `parameters` and `in_repository`: a warning for each uncovered move;
  - `engine` with the wheel: the same. The sha256 is compared with the plan before any code of the wheel runs, and another wheel is a problem;
  - `engine` without the wheel: a notice that the moves of this candidate were not compared with the caps, and how to compare them. It never says or suggests that the candidate is within them.
  The option without a plan with an `engine` candidate that waits for its lock is a problem. Under the rule `feature` the wheel is only compared with the plan, and a notice says that no caps apply. Warnings and notices come after the result, as today, and do not change the exit code.
- `src/open_evaluation/lock.py`: the same warning for every kind, after the names were screened and before anything is written or pushed. It says that the report will say that the candidate broke the caps, and that this cannot be changed after the lock.
- `src/open_evaluation/changelog.py` (new) and `cli.py`: `open-eval changelog --repo . --cycle N`. It reads `score.json` from the tag `cycle-NN-score`, and the plan and `lock.md` from the lock that it names, which has to be the tag `cycle-NN-lock`. The score tag holds `score.json` and no other file of the report, so the two CSV files come from the commit that is checked out: main after the merge of the report, or the branch `score/cycle-NN`. Each has to have the hash that the `score.json` of the tag names, so nobody can change them later. It prints Markdown with the headings of the engine's `PARAMETERS.md`: Reason, Values, Data, Rule and result, Shift summary, Fingerprints, Evidence. The heading names the cycle, because the name of a new set is the engine's to give. It writes nothing, and reads no records folder, export or wheel.
  - Every outcome has its own plain sentence: ships, evidence only, superseded, does not ship, too few matches. Without a candidate it says that there is nothing to enter.
  - Values come from `change-caps.csv`, with the approval and reason of each move past a cap from the plan of the lock. For a `feature` candidate it says that no parameter value is the change under test.
  - A cycle that is not scored, a file that is missing and a hash that differs are errors. Numbers that `score.json` withholds are said to be withheld.
- `cycles/README.md`: the command, the option, the warning in place of "No check warns before the lock", `ratings` in the guide for code in this repository, and the two tables. `RUNBOOK.md`: `check-cycles --candidate-wheel` before the merge of a plan with an `engine` candidate. `README.md` when its list of commands needs it.
- `tests/test_cli.py`: the two approved lines.

## Known limits after the review

- The ratings and predictions of a wheel are first run at the score. The lock only reads its settings and fingerprint, so an engine that fails on real matches is found only then.
- The ratings of code in this repository are only checked at the lock at the setting that repeats the release. At the candidate's own setting they are first made at the score.
- For a cycle whose lock record was corrected by `relock`, the entry of the changelog names the original lock tag.

## Order of work

Tests first in each step: the ratings of each kind, the part, the two tables, the warning, the joined names, the changelog, the documents.

## Risks

- **A code in public.** The part, its table, the terminal, the errors of a wheel and of code in this repository are each tested with codes in them.
- **Zero in place of nothing.** Missing ratings raise in the part, and are refused before a locked run.
- **An open window.** Both replays get the rows through the stop only, and a test adds later rows.
- **Wrong comfort.** The notice for an engine without its wheel is tested for its words.
- **Frozen tests.** Several give `InRepository` three values and replace `missing` by a function of one argument. Both keep working.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 2 | `tests/test_candidate_ratings.py` |
| 3, 4, 5 | `tests/test_rating_shifts.py` |
| 6 | `tests/test_rating_shifts_private.py`, with a scored cycle, its public files, the terminal, failing candidates and `delete-exports` |
| 7 | `tests/test_changelog.py`, with scored cycles in temporary repositories and the real parts registered for the test |
| 8 | `tests/test_cap_warnings.py`, for `check-cycles` and `lock` |
| 9 | `tests/test_names_joined.py` |
| 10 | the diff of `tests/` against main: new files, and two lines of `tests/test_cli.py` |
