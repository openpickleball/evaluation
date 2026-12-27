# Plan: `open-eval fit-team-weight` (issue #14, second of five pull requests)

Risk tier: High. It decides whether a value may go into a cycle plan, it reads real matches once there is an export, and it changes what `check-cycles`, `lock` and `score` refuse.

Approval: this run is autonomous. The maintainer has not separately approved this plan. Commits and pull requests say "Refs #14". Domain skills: `superpowers:test-driven-development`: invoke. Nothing else applies.

**Goal:** one command turns a Monday export into either one value of `w` for a cycle plan, with the text that the plan needs, or "no candidate". Every look at the data leaves a dated private file.

## Who decided what

- **The maintainer, on 2026-12-27:** the two-way interval decides, and the date interval stands beside it, labelled too narrow. A value is offered only when the whole two-way interval lies above 0.5. One new line in `OPTIONS` of `tests/test_cli.py`, after `"exports"`: `"fit-team-weight": {"--data", "--export-date", "--out", "--jobs"},`.
- **The coordinating session:** the point share as the loss, `w` alone as the candidate and the fit with other K values as information, a private file for every run, the sentence on earlier fits, no private output inside a checkout, what the screen may show, the warning about look-alike causes, the two tests of the interval, that a `team-weight` plan needs a matching `fitted_value`, and that the tests of pull request 1 may get one in their setup.
- Everything else here is a reading of the session that wrote this.

## The fit

`src/open_evaluation/weight_fit.py`, which knows no files:

- **Matches:** the ledger is every match dated on or before the export's date (`METHOD.md`, section 9). The loss is over the burn-in-eligible ones (section 3) that the engine predicts.
- **Loss:** the mean of (expected point share - actual point share) squared. It is not the metric that judges a cycle.
- **Grid:** `w` = 0, 0.1, ..., 1, each with a full replay. The fit is the lowest point of the parabola through the best grid value and its two neighbors. Of equal losses the one nearest 0.5 wins. The offered value is rounded to 0.01.
- **Interval:** the loss of match i also gets its own parabola through the same three values. With `s_i` its slope at the fit and `H` the curvature of the mean loss, the match's value is `fit - (s_i - mean s) / H`. These values go into `two_way_interval` and `date_interval` of `intervals.py` unchanged, so the estimate is the fit. This is the first-order change of the fit when matches get other weights. It does not replay the ratings for each resample.
- Added after the review: all 11 weights have to score the same matches, or the fit is refused. A parameter set with `max_doubles_partner_gap` can break this, because that limit reads the ratings. A pair of K values that scores other matches is left out of the comparison below.
- **With other K values, information only:** `k_min` and `k_max` each times 0.8, 0.9, 1, 1.1 and 1.2, with the grid of `w`. It gives the pair with the lowest loss and the fit of `w` there. It says whether the weight only stands in for a K that does not fit. It never changes what is offered.

No value is offered when, in this order: there are fewer than 400 matches; `w` changes no loss (for example only fixed partners); the best grid value is 0 or 1; the two-way interval is not wholly above 0.5; the rounded value is not above 0.5 and below 1; the export can no longer be used in a plan.

Added during the work: matches of a single date give no interval, so they have a reason of their own, after the end of the grid. Losses count as unchanged when no loss of a match differs by more than 1e-12 between the weights, because with fixed partners the sums differ in their last digits.

## The command

`src/open_evaluation/fit_command.py`: `open-eval fit-team-weight --data DIR --export-date DATE --out DIR [--jobs N]`.

- `--export-date` is the Monday on which the export was made. It has to be a Monday and not after today (UTC). Matches after it are left out and counted. The result says until when a plan with the value can merge: 28 days after that date. When that day has passed, the fit still runs, so that an old fit can be repeated, but no value is offered.
- `--data` and `--out` go through `private_path`, and neither may hold the other. Both are checked before anything is read or fitted.
- The settings are those of `release.json` in the checkout of this code, after `check_engine`. The result names the release and the package.
- **Every run writes a new file** `team-weight-<export date>-<data version>-<UTC time>.json` in `--out`, and one with the same name and `.md` to read, whatever they show. An existing file is never written over. The files are written before anything is printed.
- They hold: the export (data version, date, matches left out), the release and package, the number of matches and dates, the loss at each `w`, the fit, both intervals with their labels, the fit with other K values, the verdict with its exact reason, the last day for a plan, and the text for the plan. They hold no code of a match, player or club.
- **Earlier fits:** the command reads the earlier results in `--out`. The text for the plan says how many other fits there were before, and how many of them found a value. A fit is another one with another export date, data version, release or package. A repeat with all of these the same counts once. The runbook says to always use the same folder. A result that cannot be read stops the command before the fit.
- Changed after the review: the count was by export and date alone, so a second look under another release or package dropped the first one. It also went by the value for the plan, so a fit after the last day counted as one without a value. Now it goes by what the fit found. It reads only the fields that it needs, so that a later field in the results does not stop every fit.
- Added after the review: a run holds `--out` with a lock of the system from its count to its files, and a second run at the same time is refused. Otherwise neither would count the other. The lock ends with the process and leaves no file.
- Added after the review: the result has the date of the last match on or before the export's date. When that is more than 7 days earlier, the screen warns that the date may not be that of this export and that the last day would then be wrong. The export has no time of its own, so this cannot be shown for certain, and nothing is refused.
- **With a value**, the text for the plan has the `fitted_value`, the `setting` and the approved move as JSON, and the sentences.
- Changed after the review: the text for the plan has the whole rule, because `METHOD.md` (section 9) wants the value fitted by a rule that is written in the plan. It names the release that the value was fitted with, and the JSON has `"rule": "parameter-set"`. The last day is that of the first merge, because after a late lock the same plan locks under the next number without a new fit (section 8).
- Added after the review: the `.md` says when the best pair of K values is at an edge of those that were tried.
- **Warnings that are always there:** a `w` above 0.5 can also come from something that looks like it (compressed ratings, skewed skills, fixed partners), and how often this rule offers a value by mistake has not been measured yet. The second goes when the study of pull request 5 is published.
- **The screen** shows the data version, the offered value or why there is none, the last day for a plan, and where the files are. A reason that depends on who won what is always the same sentence, "the fit gives no value that a plan can use", so the screen never tells where the fit or its interval lies. It is private, but a terminal gets copied (section 12).
- Added during the work: **an export that is too old is named on the screen before the fit is looked at**. In the file the exact reasons keep their order. On the screen that order would tell that the fit itself had cleared its bar.
- Added during the work: `--out` has to be there already, because a typing error would start a new folder, in which no earlier fit is counted. An earlier result also stops the command when it has another name than its content gives, or when only its text is left.
- Added during the work: the text for the plan has the value and no other result, because `METHOD.md` (section 12) lets only the value out while a window is open.
- **The folder of the fits stands beside `RECORDS` and not in it**, because `delete-exports` lists every name in the records folder that it does not know. The backup gets a second copy command for it. The files are written as the records are, through a new function `write_private` in `records.py`.
- The code that runs has to be the one at HEAD of its checkout, as for a score, because the result names the package.
- There is no option for a seed, a grid, a limit or a clock.

## The plan of a cycle

`InRepository` gets `fitted`, the name of the setting that has to be fitted before the lock, or `None`. `check_fitted_value(plan)` in `candidate.py` refuses a plan with such a candidate when `fitted_value` is null, has another name, or has a value other than the setting's. The message says to fit it with `open-eval fit-team-weight`. It runs wherever `check_candidate_rule` runs. `cycles/README.md` says so.

The check does not test the 28 days or whether a fit ever ran: a plan on main gets older with every later pull request, and the private results are not in the repository. The runbook has both as steps.

## Acceptance criteria

1. On invented matches in which the weaker player really counts more, the command offers a value above 0.5, and its text makes a plan that `check-cycles` accepts. On the stand-in, which has no such effect, it says "no candidate".
2. Each reason for no value has a test, with the exact reason in the file and only the allowed words on the screen.
3. The interval's values agree with a calculation by hand on a few matches, and with a real refit on a small case: the weighted losses of a resample are minimized again, and the change agrees to first order. A test fails when the two-way interval and the date interval are swapped, or when the slopes or the curvature are wrong.
4. Any number of jobs gives the same file apart from the time.
5. Every run leaves its files, also "no candidate", and never writes over one. The number of earlier fits is right for a repeated export, another export and an earlier offer.
6. A match dated after the export's date changes nothing but its count. A result inside a checkout is refused before the fit.
7. No file and no error holds a code of a player, match or club.
8. `check-cycles`, `lock` and `score` refuse a `team-weight` plan without a matching `fitted_value`, and change nothing. Other candidates are not affected.
9. In existing tests only the approved line of `OPTIONS` changes, and the setup that gives the plans of `tests/test_team_weight_cycle.py` a fitted value. Each of those tests still fails on its planted fault.
10. The runbook has the steps: one folder for all fits, keep every run, state the number in the plan, `--keep` for the export until the plan is merged, the last day and its exception after a late lock, a new fit when the export would pass 18 months before the report, a release that changes after the fit, what "no candidate" means, and the look-alike causes.

## Files that change

New: `src/open_evaluation/weight_fit.py`, `src/open_evaluation/fit_command.py`, `tests/test_weight_fit.py`, `tests/test_fit_command.py`, `tests/made_up_leagues.py` (the matches with an effect). Changed: `candidate.py`, `records.py`, `cli.py`, `check_cycles.py`, `lock.py`, `score_sources.py`, `tests/test_cli.py` (the approved line), `tests/test_team_weight_cycle.py` (setup), `RUNBOOK.md`, `cycles/README.md`, `README.md`.

## Risks

- **Repeated looks.** A fit every four weeks gets several chances to clear 0.5. The count in the plan makes this visible, and the study will measure one look and not several.
- **The interval is a first-order one.** In the pilots it was somewhat narrower than a refit in each resample at 400 matches (0.61 against 0.69) and about the same at 3,200. The study tests the whole rule.
- **Time:** about 5 seconds for the main fit on 6,400 matches and about 80 seconds of work for the K values, shared by the jobs. Tests use fewer K values or few matches.

## Proof

Tests as above. Planted faults on copies, beside an unchanged control: swapped intervals, the verdict on the date interval, the verdict on the fit alone, plain values without the slopes, a cutoff that lets later matches in, the check of the fitted value not called, an overwritten result, a detailed reason on the screen. Live drive: the command on the stand-in and on invented matches with the effect, then `check-cycles` on a plan made from its text.
