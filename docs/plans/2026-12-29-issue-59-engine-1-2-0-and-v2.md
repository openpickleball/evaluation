# Plan: Move the evaluation to engine 1.2.0 with `v2` (issue #59)

Risk tier: High. Every lock and every score rests on the pinned engine and its parameter set, the change alters existing behavior and the published method, and it spans many files.

Domain skills: `superpowers:test-driven-development`: invoke. Django, Celery, API, React, Expo, email and design skills: not applicable, because this is a command-line Python package.

It has to merge before cycle 1 locks.

## Acceptance criteria

1. `release.json`, `pyproject.toml` and `uv.lock` name the published wheel of `openpickleball-engine` 1.2.0 and the set `v2`. In `uv.lock` only the engine's entries change.
2. `METHOD.md` has the wording below and no other change. `tests/test_method_release.py` holds that section 4 and `release.json` agree.
3. `engine_caps.py` has the caps of 1.2.0, tested against the engine's own script. `KNOWN_ENGINES` has 1.2.0 after the comparison below. `team-weight` stays on hold.
4. A cycle report under `v2` says that everyone starts at the same rating, 3.0 in this release, taken from the settings that ran, and keeps the limitation that the settings come from the play of one club.
5. The rating bands and the settling distance are in the units of `v2`. The bins of lopsided teams hold the same matches under `v1` and `v2`. A test fails when a later release changes the scale or the start, so these numbers cannot go stale unseen.
6. A test shows on simulated ledgers that `v1` and `v2` count the same matches and give the same expected shares and win probabilities within 1e-12, and that no rating reaches a bound there. Another shows a ledger on which ratings do reach one.
7. The label-change check still covers every rating setting, now moved from the values of `v2`.
8. The parity tests against the first evaluation run on 1.2.0 with `v1`, are not skipped, and their golden files are unchanged.
9. `simulate --compare reports/behavior-2026-11` finds no difference on 1.2.0. No file in `reports/`, `preregistration/` or `writeup.md` changes, and the studies still use `v1` by name.
10. `lock` on simulated data records 1.2.0 with `v2`, and `tests/stand_in_cycle.py` runs a whole cycle on it.

## What the changelog of 1.2.0 means for the evaluation

| Entry | For the evaluation |
| --- | --- |
| `shown_rating` | None. It is for display, and the engine never calls it. Reports show the engine's real ratings |
| Parameter set `v2` | Cycle 1 locks it. New units, the same predictions until a rating reaches a bound |
| A rule for a change of units | Section 9 of `METHOD.md` refers to it |
| README example loads `v2`, wording of "provisional", package description | None |
| Snapshots of 1.1.0 do not load | The evaluation loads none |

## Decisions for the maintainer

**Approved by Brad on 2026-12-29:** A and B as proposed, the wording in C, the list in D, and commits, a push and a pull request on this branch only.

**A. Rating bands (`segment_groups.py`, `METHOD.md` section 10).** Proposed: below 2.0, 2.0 to 3.0, 3.0 to 4.0, 4.0 to 5.0, 5.0 and above.

- The old edges in the new units are 1.86, 3.0, 4.14 and 5.28, so these are the old bands, rounded.
- The evidence says little about the rounding. On eight invented seasons each band held the same number of matches as before, but every match fell in the two bands from 2.0 to 4.0. So the seasons say nothing about the edges at 2.0, 4.0 and 5.0. A match whose mean rating is between an exact and a rounded edge (1.86 to 2.0, 4.0 to 4.14, 5.0 to 5.28) changes band. Brad kept the rounded bands knowing this, on 2026-12-29.
- The start is on an edge, as 3.5 was under `v1`.
- Keeping 3.0, 3.5, 4.0 and 4.5 would put about half of the matches in "below 3.0".
- Bands with the start in the middle (2.5 to 3.5) would put about 99% of the invented matches in one band.

**B. The settling distance (`stability.py`, `SETTLE_WITHIN`), which the issue does not name.** A rating counts as settled when it stays within 0.25 points of its later level. Kept, it would be 2.28 times as strict. Proposed: 0.57, which is 0.25 in the new units.

**C. The wording of `METHOD.md`,** below.

**D. The changed assertions in existing tests,** below.

## Files that change

**The release**
- `release.json`: 1.2.0, wheel `38e4f0bbd3512075ed24e017697968b3e3760eae27834d22f452664a7b542ff8`, `v2`, `90cd033631e6dc04`. Installed-files digest: `772b643126fe4f2cdd79ca4222cb4278396c55ac4a2c4f30e37545bf544b9e5f`.
- `pyproject.toml`, `uv.lock`. The local uv also raises `revision` in `uv.lock` from 3 to 5: put that line back and check `uv sync --locked`.
- `src/open_evaluation/engine_caps.py`: 1.2.0 gets the same table as 1.1.0. The script's git blob is the same in both tags (`a4df14cf60fee9166d2ba7ee77685a25820464c8`). Share one constant, do not copy the table.
- `src/open_evaluation/team_weight.py`: add 1.2.0 to `KNOWN_ENGINES`.

**The units**
- `src/open_evaluation/segment_groups.py`: `BANDS` and `_EDGES` (A).
- `src/open_evaluation/stability.py`: `SETTLE_WITHIN = 0.57` (B), with a comment on where it comes from.
- `src/open_evaluation/cycle_report.py`, `_limitations`: "Every player starts at the same rating, 3.0 in this release, so the engine predicts worst for new players.", with the number from `default_rating` of the settings that ran. For `v2`: "The settings `v2` are those of `v1` in other rating units. They were fitted on the league and tournament play of one club, not on matches submitted through OPEN." For a set that a label change made from `v2`: "The settings `v3` have the rating settings of `v2`, which are those of `v1` in other rating units. They were fitted ..." The sentences for `v1` and for sets made from it stay as they are.
- `src/open_evaluation/cycle_result.py` and `score.py`: carry the sets that have the rating settings of `v2`, beside `like_v1`, through the existing `sets_like`.
- `src/open_evaluation/label_matches.py`: comments that say what `v1` reaches. The made-up matches themselves do not change.

**No change needed, checked**
- `lopsided_teams.py`: it already divides by the release's own scale, so a gap is on the scale of 2.9 under any set. A test for `v1` against `v2` is added.
- `rating_gap.py`: it uses the ratio of two slopes, so the unit of the rating cancels. A test is added.
- `rating_shifts.py`: a candidate against the locked release, with no threshold in points.
- `standin.py`: its skills are its own invented scale and never enter the engine.
- `simulations/`: they name `v1` and convert by its scale. They stay on `v1`.

**Docs**
- `METHOD.md` (C). `README.md`: the sentence on which engines repeat the simulations. `cycles/README.md`: the example plan on 1.2.0 with `v2`, and the example of an approved move, from 3.0 to 3.1.
- `writeup.md`, `reports/` and `preregistration/` do not change.

## C. The wording of `METHOD.md`

| Place | New text |
| --- | --- |
| Limitations, `v1` | "The current parameter set `v2` is `v1` in other rating units (section 9), and `v1` was fitted on one club's league and tournament play, not on play submitted through OPEN. Every cycle tests it on a different population from the one it was fitted on." |
| Limitations, start | "No player is seeded. Everyone starts at the same rating (3.0 under `v2`), so the engine predicts worst for new players." |
| Limitations, calibration | "(`a` = 0.476 in `v1` and `v2`)" |
| Limitations, section 1 link | the model description at `v1.2.0`, "at release 1.2.0" |
| Section 2, `confirmed_teams` | "engine 1.2.0 with `v2`" |
| Section 3, scored formats | "because that is what the calibration of `v1`, which `v2` keeps, was fitted on" |
| Section 4, release | version, wheel, digest, `Config.published("v2")` and fingerprint of 1.2.0. After the sentence on provenance: "v3 named engine 1.0.0 with the parameter set `v1` (fingerprint `f9149f3c38a01efc`), and this draft named engine 1.1.0 with `v1` until 2026-12-29. The release changed so that cycle 1 tests the engine and the settings that OPEN runs in the pilot. `v2` is a change of rating units (section 9)." |
| Section 4, defaults | "That release is the named set `v2`, not `Config()`." |
| Section 4, protocol | "Every player starts at the same rating: 3.0 under `v2` and 3.5 under `Config()`. No player is seeded." |
| Section 5 | "`v1` and `v2` use `a` = 0.476 and `Config()` uses `a` = 1.0. The engine's `a` comes from the fit of `v1` and is never refitted in a cycle." |
| Section 6 | "while the engine's values were fitted once, for `v1`, on one club's play" |
| Section 9, parameter-set rule | "The locked release is the named set `v2`, not the engine's `Config()` defaults, so the rule tests a new set against `v2`." |
| Section 9, code candidates | "`w = 0.5` reproduces the locked release" |
| Section 9, golden numbers | "The golden numbers were made with engine 1.0.0 and `v1`, and engines 1.1.0 and 1.2.0 give the same ones with `v1`, so the tests run on all three, always with `v1`." |
| Section 10, bands | the bands of A, and: "They are in the rating units of `v2`." |
| Section 11, convergence | "A rating has settled when it stays within 0.57 of its later level, which is the first evaluation's 0.25 in the units of `v2`." |

The power figures in section 8 (`Config()` against `v1`) are history and stay.

A new part of section 9, after "A change of a label only":

> ### A change of rating units
>
> A change of rating units says the same thing in other numbers. It multiplies every scale, `k_min`, `k_max` and each rating-gap limit that is on by one factor, and it can move the start and the ends of the rating scale. The engine's rule for it is ["A change of units"](https://github.com/openpickleball/engine/blob/v1.2.0/docs/parameters.md#a-change-of-units).
>
> `v2` is `v1` changed in this way, with the factor 2.28, a start of 3.0 and a lowest rating of 0.0. The maintainer decided it before cycle 1 ([openpickleball/engine#249](https://github.com/openpickleball/engine/issues/249)), so that a gap of one point between two teams means a side-out game of about 11-4. It did not have to pass a cycle. No cycle had locked a release that it would replace, and while no rating reaches an end of the scale, it predicts the same as `v1` apart from float rounding, so a cycle would have had no difference to test. On eight invented seasons with 12,540 matches, no win probability differed by more than 1e-12 and no rating reached an end. In invented seasons with skills four times as far apart and rallies that the stronger team won more often, some ratings did reach one, and a win probability then differed by up to about 0.1. No report describes `v2` as a gain in accuracy.
>
> This was for the time before the first lock only. After it, a change of units has no rule of its own here and is a normal candidate.

The two rows on the start were corrected after a review, because `Config()` starts everyone at 3.5. Brad approved this on 2026-12-29.

The last paragraph follows from the present rules and adds none: only a change of labels ships without a cycle.

## D. Changed assertions in existing tests

Measured in a throwaway clone with only the pin moved: 384 failures and 267 errors. With the caps and `KNOWN_ENGINES` added, 173 failures and 180 errors in the 72 files that had any. Nearly all come from shared fixtures that name 1.1.0 or `v1` beside the real `release.json`. The kinds of edit allowed:

1. **The current release.** Version, wheel, set, fingerprint and digest in `test_release.py`, and the tests that repeat them (`monitor_data`, `test_licenses`, `test_lock`, `test_score`, `test_score_guards`, `test_candidate`, `test_team_weight*`, `test_fit_command`, `test_label_change`, `test_caps_of_unknown_release`, `simulations/test_*_report`). New values come from `RELEASE` where a test can read them.
2. **Fixtures of candidates and settings** built on `Config.published("v1")` that meant "the locked release": they use the set of `RELEASE`. Tests of a set called `v1` as such stay.
3. **The rating bands** in `test_segment_groups.py`, `test_segments_apart.py`, `segment_data.py`: names and edges of A.
4. **The report's limitations**: the start, and the new sentence for `v2`.
5. **`test_label_settings.py` and `test_label_matches.py`**: moves from the values of `v2`. The scale runs from 0 to 8, so the widest gap is 8.
6. **Engine lists**: 1.2.0 is added to `ENGINES` of the two parity files and to the set in `test_engine_caps.py`. The invented unknown release there becomes 9.0.0.
7. **`SETTLE_WITHIN`** where a test states 0.25.

**Beyond the list as first approved.** Two kinds of edits went further than kinds 1 to 7. Brad approved them on 2026-12-29:

- The band edits of kind 3 in five more files: `test_even_chances.py`, `test_odd_and_even.py`, `test_share_beside_tables.py`, `test_breaks_apart.py` and `lopsided_data.py`.
- A candidate of its own for `test_the_decision_reads_the_two_way_interval`, with a real effect on the predictions. This is not kind 2.

No test is removed, skipped or loosened. An assertion that fails for any other reason is a stop: `BLOCKED`, with the test and the reason.

### Found while working

- `test_the_decision_reads_the_two_way_interval` needs two intervals that differ. The shared candidate only moves the start, which changes no prediction. Under `v1` the intervals differed by float rounding alone, and under `v2` not at all. So this test has a candidate of its own that also moves `rd_shrink_per_match` from 0.08 to 0.0801. This went beyond the list as first approved, and Brad approved it on 2026-12-29. The assertion and the shared candidate stay.
- The invented ratings of the searches in `test_breaks_apart.py` and `test_lopsided_apart.py` all fell in one of the new bands, so the searches lost their split by band and still passed. They lie on both sides of an edge again, and each search now counts its cycles with matches in several bands. The ratings of `test_even_chances.py` and `test_share_beside_tables.py` have edits of the same kind, and `test_odd_and_even.py` looks up the new name of a band. All five went beyond the list as first approved, and Brad approved them on 2026-12-29.
- In `test_label_change_report.py` the invented sets made from `v1` are now `v5` and `v6`, because `v2` is a real set with its own sentence (kind 4).
- `test_method_release.py` also holds that `METHOD.md` has the starts, the bands and the settling distance of the code, and that `cycles/README.md` has the width of the rating scale. Those tests are new.

## Order of work

1. Pin, `release.json`, caps, `KNOWN_ENGINES`, fixtures of kinds 1, 2 and 6. Suite green but for the units.
2. New test file `tests/test_rating_units.py` first and red where it can be: criteria 5 and 6, the lopsided bins, `rating_gap`, and the guard on the scale and start of the current release.
3. Bands, settling distance, report text (test first for each).
4. Label settings under `v2`.
5. `METHOD.md`, `README.md`, `cycles/README.md`.
6. `simulate --compare`, the whole gate, live drive.

## Risks

- **A number in rating points that nobody listed.** Riskiest part. The search covered `src/`, `tests/` and the docs, and found B beyond the issue. The finders look for more.
- **A fixture edited to green that hides a fault.** Hence the closed list in D, and finders check each changed assertion against it.
- **A rating at a bound in real play.** The range of `v2` is 2.18 to 5.69 in the units of `v1`. Predictions then differ from `v1`, which is the engine's own stated behavior.
- **Real ratings below 2.0** can fall in the lowest band, while an app may show such a player 2.0 or more. The report shows real ratings.

Not done here: the engine release, the backend's switch (backend#881), the values of `v2`, and the evidence rule of #47. The four published studies are not rerun in full (about 26, 8, 28 and 106 minutes): the engine's code is the same in both releases apart from docstrings, `shown_rating`, the list of sets and the version, as measured below.

## Proof

| Criterion | Proof |
| --- | --- |
| 1, 2 | `test_release.py`, `test_method_release.py`, `test_licenses.py`, `git diff uv.lock` |
| 3 | `test_engine_caps.py` against the script's copy, `test_team_weight*.py`, `test_candidate_hold.py` |
| 4 | `test_cycle_report.py`, `test_label_change_report.py` |
| 5, 6 | `test_rating_units.py`, `test_segment_groups.py`, `test_stability.py`, `test_lopsided_teams.py` |
| 7 | `test_label_settings.py`, `test_label_matches.py` |
| 8 | `test_parity.py`, `test_rows_parity.py`, `simulations/test_simulation_parity.py` run and are not skipped |
| 9 | the output of `simulate --compare`, `git diff --stat` on the three paths |
| 10 | live drive: the stand-in cycle, then its `lock.md`, `score.json` and `report.md` name 1.2.0 and `v2`, say 3.0, and have no 1.1.0. A lock with a wrong version, set or wheel is refused and changes nothing |

**Gate.** All of it, with the light checks beside the suite. The suite already uses every processor, so it is not split further:

- `uv sync --locked`, then at the same time:
  - `uv run pytest -n auto`
  - `uv run ruff check && uv run ruff format --check && uv run open-eval check-cycles --repo . --base origin/main && uv run open-eval check-terms --repo . --require-list && uv run python tests/stand_in_cycle.py --out <new folder outside the checkout>`

**Measured before the plan** (engine 1.2.0 from PyPI, this package at `1c336ab`):

- Wheel sha256: the same from PyPI and the GitHub release. `gh attestation verify` with `--source-ref refs/tags/v1.2.0` passes, built by `release.yml` at commit `50a6bca`.
- Syntax trees of `src/open_engine` in `v1.1.0` and `v1.2.0` without docstrings: only `shown_rating` with its constants and exports, the list of published sets and the version differ. So `_compute` and `_update_players` are the same, which is the comparison that `KNOWN_ENGINES` asks for.
- Stand-in, seeds 1 to 8, `v1` against `v2`: the same matches counted, win probabilities within 2.7e-15, expected shares within 1.5e-15, ratings within 5.4e-15 of `3.0 + 2.28 * (v1 rating - 3.5)`. No rating reached a bound. The lowest under `v2` was 1.61 and the highest 4.44.
- With an SD of skill of 1.8 in place of 0.45 and a rally slope of 0.8 in place of 0.35, ratings reached a bound under `v2` in both seeds tried, and win probabilities differed by up to 0.092. With an SD of 3.0, by up to 0.101. With an SD of 1.8 and the usual slope, none reached one.
- The made-up matches of the label-change check reach both ends of the scale under `v2`, and gaps of 8.0 in singles and between partners, so its full width.
- Existing suite on `main` before any change: 7589 passed.
