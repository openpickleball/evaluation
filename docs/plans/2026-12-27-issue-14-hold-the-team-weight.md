# Hold the candidate `team-weight` (issue #14, part 5)

The study planned in `2026-12-27-issue-14-team-weight-study.md` was run once, from the commit that fixed its design, and its bar failed. This part publishes the study and carries out what that plan names for a bar that fails.

## What came out

- **Mistakes (true weight 0.50):** one of 35 cells fails, `compressed weak end` at 6,400 matches: 33 of 200, 16.5% [12.0%, 22.3%]. With five looks it is 17.0% [12.4%, 22.8%]. The six other worlds had none.
- **Misses:** a true weight of 0.58 was usually missed at every size, and one of 2/3 up to 3,200 matches. "Usually missed" is the study's reading: found in clearly less than half of the leagues in at least 5 of the 7 worlds.
- **Probable cause:** a bias. Ratings that are compressed at the weak end look like a weight above 0.5. The mean fit was 0.02 too high at 400 matches and 0.08 at 6,400. We chose how strong the compression is. A small check outside the study, with true strengths only and on a coarse grid, pointed the same way.

## Decisions

Of the maintainer, 2026-12-27:

1. The candidate is on hold. The command still fits and saves privately, and offers no value. No cycle can lock with the candidate. Only a later decision of the maintainer in a reviewed pull request lifts the hold, for example after a new study with a check for this bias.
2. One line of an existing test changes: in `tests/test_fit_command.py`, `WARNINGS` asks for the measured rates and no longer for "has not been measured yet".

Of the coordinating session:

1. `InRepository` gets the field `on_hold` with the reason. `check-cycles` and `lock` refuse such a candidate after their other checks. In the lock two checks still come later, because a refusal needs neither: the comparison of the code with the release, and the search for codes in the texts of the approved moves. `check-cycles` makes that search before the hold. `score` does not check it, so that a locked cycle can always be finished.
2. Existing tests of the steps after a fit lift the hold in their setup. No other assertion, case or parameter changes.
3. The command says on the screen and in its file that the hold is the reason, whatever the data show. The private file keeps the fit and its intervals, and the count of earlier fits goes by what each found.

## What does not change

The bar, the worlds, the seed, the rules, the first output of the study, `METHOD.md`, and the fit that the study and a cycle's report use. The warning with the measured rates also stands in a cycle's report, as the old one did.

## Known limit

If a hold were set after a cycle had locked too late with that candidate, the next lock would refuse the same plan. If the release had changed too, it would first ask for the plan to be brought up to date. No cycle has locked, so this cannot happen for `team-weight` now.
