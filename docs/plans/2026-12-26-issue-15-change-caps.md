# The change caps of a candidate: plan for #15, first pull request

Refs #15.

**Goal:** the report on a parameter-set candidate can say whether the candidate stayed within the change caps that were in force at the cycle's lock. The run is autonomous, so nobody approved this plan separately. Brad approved the three texts of `METHOD.md` in this pull request word for word on 2026-12-26, and that a setting which the locked release does not have needs his approval.

Risk tier: High. The result of this check is a criterion of a ship.

Domain skills: none applies. The change is plain Python in a command-line package.

## The three pull requests

1. This one: the caps and the check. The part is built and tested, and it is not registered in `BUILDERS` yet.
2. The rating shifts, for every kind of candidate, and the summary for the engine's parameter changelog.
3. The segments, the registration of all three parts, and the documents. The parts are switched on together, so CI refuses plans with a candidate until then, as on main. The three parts, the split and the readings below were settled by the session that coordinates this run and by this one, not by Brad.

## Acceptance criteria

1. The repository has a copy of the caps of engine 1.1.0, and says explicitly that engine 1.0.0 has none.
2. For every pair of settings, the check finds the same moves as `scripts/check_parameter_caps.py` of the engine at v1.1.0, apart from the readings below.
3. The caps are those of the release that the lock records, also when newer code or a newer release is on main or runs.
4. A release without a copy is an error at the plan, at the lock and at the score of a parameter-set candidate. It never gives `"none"`.
5. A setting that the locked release does not have is a move past the caps, for an engine of its own and for code in this repository. The plan can approve it.
6. A real approved move goes from the plan through the lock and the score to the sentence for approved moves. A move that goes further than its approval breaks the caps.
7. `METHOD.md` has the three approved texts. No document says that a candidate report can be made.
8. No assertion on main changes; one test gets a setup-only edit.

## Readings

- **The same value is no move.** The engine's script compares the settings without a cap as JSON text, so `60.0` to `60` is a move there. Both give the same ratings, and a plan cannot approve such a move, because `from` and `to` are one value. So here it is no move. `true` and `1` stay different. It also goes for a setting that one side does not have and that is `null` on the other, and for two equal values that are no numbers in a setting with a cap. The script reports those too, and no valid set has the second.
- **A value of a mapping without a cap** is named with its key (`match_weights[league]`), as a plan approves it. The script names the mapping only.
- **A new setting without a value** (`null`) is no move. The plan could not approve it either, and `null` is what the plan writes for a setting that is not there. The report names it.
- **A setting that the candidate's engine no longer has** is a move to `null`.
- **A new setting that holds a mapping**, of an engine of its own, cannot be approved, because `approved_moves` has no form for one. It breaks the caps. In code in this repository each value of it starts at a value of its own, and is approved with its key.
- **A setting of code in this repository** that has the name of an engine setting has that setting's cap. Its start is the value at which the candidate repeats the release. One that the code has there and that the plan leaves out is a move to `null`, because the plan does not say its value.
- **A deviation on another release** uses the caps of the lock, and its moves start at the values of the release that runs, as in the other parts of its report. The lock holds no settings of its release, only their name and fingerprint. The report says so, because a move can look smaller or larger from there.
- **When the locked release has no caps** (engine 1.0.0), the result is `"none"`, also for a new setting.

## Files that change

- `METHOD.md`: section 4, "starting with engine 1.0.0", and section 10, the second and third bullet. Exactly the approved words.
- `src/open_evaluation/engine_caps.py` (new): `Cap(kind, limit)` with `allows(old, new)` as in the engine's script (tolerance 1e-9) and its text (`20% of the current value`, `0.1`, and `no move` for a field without a cap). A setting that the release does not have gets the text `none for a new setting`. `CAPS_BY_RELEASE: Mapping[str, Mapping[str, Cap | None] | None]` with `"1.0.0": None` and the list of `"1.1.0"`, with the address and the git blob id of the script it was copied from in a comment. `caps_of(version)` raises `EngineCapsError` (an `OpenEvalError`) for any other version, with a message that says what to do: copy the caps of that release here. `compare(caps, old, new) -> Compared`, with `within` and `past` as `CapMove`s and `unset`, the names of new settings without a value. A value of a mapping is named `name[key]`. A mapping that gets or loses a key is one move of the whole mapping, and its values are not named again.
- `src/open_evaluation/candidate_caps.py` (new): `build_change_caps(data: CycleData) -> Section`. The body says which release's caps were used, lists the settings that the candidate changed within their caps in a table (setting, cap, move), and names the unset new ones. Before the moves past a cap it says which of them are settings that the release does not have, that these count as moves past the caps, and what `null` means there. It never says what follows from a move. `caps` is `"none"`, `"within"` or `"broken"`, with every move past a cap in `moves`. It raises when the data have no locked version or no settings of the candidate, and never falls back.
  `check_can_be_shown(plan, release, wheel, check)`: before the lock, every name and text of a setting that the candidate moves goes through the same check as a reason in the plan, and a name that a report cannot hold is refused. The names and texts come from the candidate's own engine or code, and after the lock every score would fail on one. It covers every setting that is new or differs from its start, whatever the caps are.
- `src/open_evaluation/cycle_plan.py`: `CyclePlan.move_names`, the settings of the approved moves, for the same checks. CI looks for the form of a code in them, the lock checks them before any other message can show them, and the score checks them before it computes.
- `src/open_evaluation/candidate.py`:
  - `engine_settings(candidate, wheel) -> dict[str, Any]`: `Config.to_dict()` of an engine candidate without the two labels, from its own wheel in a process of its own, as `_fingerprint` does.
  - `start_settings(candidate, cfg)`: the settings that the moves of a candidate start from. The part and the check of the plan both use it, so an approved move starts where the part starts it.
  - `check_caps_known(rule, version)`: raises `CyclePlanError` when a parameter-set candidate would be judged by a release without a copy.
  - `check_approved_moves` also takes the candidate. For code in this repository a name of `no_change` starts at its value there. That is also so for a name that the release has, as in the part, and the two values can only differ when the code reads the setting in its own way. For an engine candidate a name that the release does not have is accepted with `from: null` and no key. Everything else is refused as today.
  - `check_new_settings(plan, release, wheel)`: at the lock, where the wheel is, an approved move from `null` of a setting that neither the release nor the wheel's engine has is refused, so that a typing error does not cost a cycle. It reads the settings of every engine candidate under the rule `parameter-set`, also without approved moves, so that an engine whose settings cannot be read is found before the lock and not at the score.
- `src/open_evaluation/change_caps.py`: `_span` becomes `span`, because the new part shows its moves in the same form.
- `src/open_evaluation/cycle_data.py`: `CycleData` gets `locked_version: str | None = None`, the engine version in the lock, and `candidate_settings: Mapping[str, Any] | None = None`, the candidate's settings under the names of `Config.to_dict()`, without the two labels. The second is filled only for the rule `parameter-set`, by `candidate_settings`, which the lock uses too. It also gets `runs_instead: Release | None = None`, the release that a deviation runs instead of the lock's. `build_cycle_data` gets the keywords `locked_version` and `runs_instead` with the default None, and the docstring says what each kind of candidate has.
- `src/open_evaluation/score.py`: passes the version of `run.locks.lock.locked_release`, not that of the release that runs, and the release that runs when it is another one.
- `src/open_evaluation/score_sources.py`: `with_locked_moves` refuses a parameter-set plan when the caps of the lock's release are not known, as a `ScoreError`, before a run is logged.
- `src/open_evaluation/lock.py`: `_choose_plan` calls the two new checks. `_check_no_refresh` calls `check_new_settings` on the refreshed plan, because a plan that is refused there after every refresh would block its cycle for good. It does not check the caps, and it goes on when the wheel cannot be read: neither may turn a plan that can be refreshed into the standard plan.
- `src/open_evaluation/check_cycles.py`: `_check_candidate` checks the caps after the stale plan and before the early return for an engine candidate.
- `cycles/README.md`: how a new, a renamed and a left-out setting is approved, what CI and the lock refuse, that no check warns of a move without an approval, and that a new engine release needs its caps copied. `RUNBOOK.md`, "After a ship", has that last step too. It keeps saying that the parts cannot be made yet.
- `tests/new_settings.py` (new): invented candidates with a setting that the release does not have.
- `tests/engine_caps_script_1_1_0.py` (new): the engine's script at v1.1.0, unchanged, as a fixture. Its git blob id is `a4df14cf60fee9166d2ba7ee77685a25820464c8`. When a rule for files here (licence line, format) needs a header, the header comes first and the test takes it off before it checks the id. The header names the source, the tag, the blob id and the licence.

## Order of work

Tests first in each step.

1. The caps list and the comparison, against the engine's script.
2. The settings of each kind of candidate, and the part.
3. The checks at the plan, the lock and the score.
4. From the plan to the report.
5. `METHOD.md` and `cycles/README.md`.

## Risks

- **A missing copy that reads as no caps.** `None` in the table means a release that has no caps, and a version that is not in it is an error. A test takes the list away and looks at the plan, the lock and the score.
- **The caps of the wrong release.** The version comes from the lock record. A test gives newer code another list, and scores a deviation on another release.
- **Another arithmetic than the engine's at the exact cap.** The comparison with the script uses many random pairs with values at the cap, one float past it and past the tolerance.
- **Tests on main with invented releases** such as 9.0.0. A stale plan is not checked, but `tests/test_replaced_plans.py::test_a_plan_that_became_stale_has_to_be_brought_up_to_date` locks a plan that was refreshed for 9.0.0, and criterion 4 refuses that without a copy of the caps. Its setup now gives 9.0.0 the caps of 1.1.0, and no assertion changes. The session that coordinates this run approved that edit.

## Proof

| Criterion | Test |
| --- | --- |
| 1 | `tests/test_engine_caps.py`: the copy equals `CAPS` of the script, the script is unchanged, every `Config` field but the labels is in it, `release.json` on main names a release in the table, an unknown version is an error |
| 2 | `tests/test_engine_caps.py`: seeded random pairs, with exact caps, a base of 0, keys added and removed, whole numbers against others, true against 1, None. The names and the verdict agree |
| 2 | `tests/test_caps_of_nested_values.py`, for mappings inside a list and keys of mixed kinds |
| 3 | `tests/test_candidate_caps.py`, `tests/test_caps_from_plan_to_report.py` and `tests/test_caps_of_a_deviation.py` |
| 4 | `tests/test_caps_of_unknown_release.py` |
| 5 | `tests/test_candidate_caps.py` and `tests/test_approved_new_settings.py`, with an engine wheel that has one more setting and with code in this repository |
| 5 | `tests/test_refresh_with_new_settings.py`, for a plan in the place of a late lock's |
| 5 | `tests/test_names_of_settings.py`, for names and texts that no report can show |
| 6 | `tests/test_caps_from_plan_to_report.py`, with the real part in `BUILDERS` for the test |
| 8 | the diff of `tests/` against main has only new files, and the setup of one test in `tests/test_replaced_plans.py` |

## Known limits after the review

- A move past a cap without an approval that covers it is found in the report only. No check warns before the lock. `cycles/README.md` says so.
- In a deviation on another release, the moves start at the values of that release. The report says so, and a deviation decides nothing.
- The settings of an engine of its own are the ones that its `to_dict()` gives. An engine that leaves out a value there is not found out.
- A setting that is `null` in the release and that the candidate's engine no longer has is no move, and the report does not name it.
- After a late lock, a refreshed plan with a text that the screening has only refused since then can still stop the lock of its cycle. A `reason` in a plan has the same limit on main.
- The lock screens each name of a setting alone. A forbidden term of two words that runs from one new setting's name into the next in the report's list is only found at the score. It takes two or more new settings side by side whose names end and begin with those words.
- `candidate_caps.py` imports `Section` from `candidate_sections.py`, so the third pull request has to move `Section` before it can register the part there.
