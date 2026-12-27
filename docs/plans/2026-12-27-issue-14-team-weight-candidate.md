# Plan: the candidate `team-weight` (issue #14, first of five pull requests)

Risk tier: Medium. It is code whose predictions a cycle can judge, and it changes what `check-cycles` and `lock` refuse. It is new code beside the old, and parity can test it exactly.

Approval: this run is autonomous. The maintainer has not separately approved this plan. He decided four points on 2026-12-27, listed below.

Domain skills: `superpowers:test-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, web design, charts: not applicable, because this is a command-line Python package and this part draws nothing.

Commits and pull requests say "Refs #14". The issue stays open: its result needs real matches.

## The five pull requests

1. **This one:** the candidate, its parity tests, and a real lock, check and score of it in a temporary repository.
2. The fit of `w`: `open-eval fit-team-weight`, with the runbook steps.
3. The report part: the residual of lopsided teams by partner-gap bin, and the fit repeated at scoring.
4. The code and the fixed plan of a small simulated study of false alarms, power and bias.
5. The run of that study.

## Who decided what

- **The maintainer, on 2026-12-27:** (1) a new bullet for section 11 of `METHOD.md`, which belongs to pull request 3; (2) the two-way interval decides whether the data exclude 0.5; (3) a value is offered for a plan only when that whole interval lies above 0.5; (4) two changed expectations in existing tests. The one that belongs here: in `tests/test_candidate.py`, `assert IN_REPOSITORY == {}` becomes `assert IN_REPOSITORY.keys() == {"team-weight"}`, and the test is renamed `test_the_registered_candidates`. No other assertion or test case on main may change.
- **The coordinating session:** `w` alone is the candidate, five pull requests in this order, the check of the setting in `check-cycles` and `lock`, and that an engine version that the code does not know is refused with a message that says what to do.
- Everything else here is a reading of the session that wrote this.

## What `w` changes

A doubles team's rating is `w * weaker + (1 - w) * stronger`. With it the expected point share of a doubles match changes, and through that its win probability and the surprise that moves all four players. Singles never change. Each player's K, RD, the split of a change between partners, the weight of a match, reliability, the clamps, every filter and the win calibration stay the engine's own. Splitting the change by partner is not tested, for the reason in the issue.

## Design

`src/open_evaluation/team_weight.py`:

- A private subclass of the public `RatingEngine` overrides one private step, `_update_players(match, work, frozen, effective_weight, surprise)`. That step gets the surprise against the mean rating. The override adds `share(0.5) - share(w)` to it, from the ratings in `work` before the update, and calls the engine's own step. At 0.5 it adds exactly 0.
- A team's rating is `math.fsum((w * weaker, (1 - w) * stronger))`, which at 0.5 is bit for bit the engine's `fsum / 2`. A team of one is its player.
- No private name is imported, so another engine can never break the import of the package.
- The loop over the matches is the engine's `_prequential`: ledger order, predict, record, keep what counted. Only side-out doubles are kept, as in `predict.predict`. A win chance that the engine does not model is NaN on both sides.
- **It fails loudly** when (a) the engine's version is not in `KNOWN_ENGINES` (only 1.1.0), with a message that says what to compare and where to add it; (b) a counted match did not go through the override once for each update that counted, which is what would happen if the engine stopped calling the step; (c) the surprise that the engine hands over is not the match's performance minus the expected share of the mean ratings, within 1e-12. Parity at 0.5 alone finds neither (b) nor a changed meaning of the argument.
- The engine's `MatchResult` of such a match still holds the expected share of the mean. Nothing here returns or reads it, and the class says so.

`candidate.py`:

- `InRepository` gets `check_setting`, by default `None`. It raises `CyclePlanError` for a setting that the code cannot run or that changes nothing. `check_candidate_rule` calls it, so `check-cycles`, `lock` and `score` all do, before anything is written. Without it a plan with `w` 1.5 would lock and then never have a result.
- `InRepository` also gets `check_engine`, by default `None`, and `candidate_lock` calls it. This was added during the work: `parity_holds` takes every error of the code as a difference, so on an engine that is not in `KNOWN_ENGINES` the lock would have taken the standard plan without the message of (a). It is apart from `check_setting`, because an engine that the code does not know says nothing on the plan: the lock that replaces a late one must not drop the plan for it.
- `IN_REPOSITORY["team-weight"]`: no change at `{"w": 0.5}`, `changes_parameter` true, with ratings.
- The setting has exactly the key `w`, a number (no bool) above 0.5 and below 1. 0.5 repeats the release, and `METHOD.md` has a candidate change something.

## Acceptance criteria

1. At `w` 0.5 predictions and ratings equal the release's bit for bit: on the stand-in, and on an invented ledger with every accepted pair of scoring and length, `win_by` 1, 2 and 3, with and without a cap, `best_of` 1, 3 and 5, every match type, singles, overall doubles and the categories, repeated and unconfirmed self-reported matches.
2. At another `w` a prediction and an update agree with a calculation by hand, in which the weaker player stands first in one team and second in the other. Singles predictions and ratings do not move.
3. Swapping `w` and `1 - w`, or weaker and stronger, fails a test.
4. The three loud failures each have a test, and (a) names the file and the runbook.
5. `check-cycles` and `lock` refuse a wrong setting, name it, and change nothing.
6. In a temporary repository a plan with `w` 0.6 and an approved move passes `check-cycles`, locks as `in_repository` with parity shown, and is scored. The report has the rating shifts, the segments and the change caps with the approved exception. Its candidate numbers are those of the code at 0.6 and not the release's. It never ships: a pass is evidence. Without the approved move the check warns and the report says that the caps are broken.
7. No test reads real matches. Only the approved assertion changes on main.

## Files that change

`src/open_evaluation/team_weight.py` (new), `src/open_evaluation/candidate.py`, `tests/test_team_weight.py` (new), `tests/test_team_weight_cycle.py` (new), `tests/test_candidate.py` (the approved assertion), `cycles/README.md` (the registered candidate, its setting, what `lock` refuses, the example), `RUNBOOK.md` ("After a ship": the step for a new release), `README.md` (the layout row, if it needs it).

## Order of work

1. Tests of the arithmetic and parity, then the module.
2. `check_setting` with its tests, the registration and the approved assertion.
3. The whole cycle in a temporary repository.
4. The documents.

## Risks

- **An override that does nothing passes parity.** Hence (b) and (c) above, and a test at another `w`.
- **Existing tests that register a candidate called `test`** must keep working: `check_setting` is optional.
- **Time in CI:** the cycle test builds one locked place and shares it. New tests together stay under about 30 seconds.

## Proof

- Criteria 1 to 4: `tests/test_team_weight.py`. Criterion 5: there and in the cycle tests. Criteria 6 and 7: `tests/test_team_weight_cycle.py` and the diff of `tests/`.
- Planted faults, each on a copy, next to an unchanged control copy that passes: `max` for `min`, `1 - w` for `w`, the added term with the wrong sign, the override renamed, the check of the setting not called.
- Live drive: `open-eval check-cycles` in the temporary repository, with a right and a wrong setting.
- Measured on main before this plan: a prototype gave exactly equal predictions and ratings at 0.5 on the 1,600 matches of the stand-in (seed 1).
