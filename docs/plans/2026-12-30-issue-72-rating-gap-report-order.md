# Plan: Say which order counts for two rating gap reports in a row (issue #72)

Risk tier: Low. One paragraph of the method and the test that pins it. No code changes what it does, and no report has this result yet.

Domain skills: `superpowers:test-driven-development`: invoke. Django, React, Expo, email, Sentry, `dataviz` and the others: not applicable, because only the text of the method and one test file change.

Every commit is signed off (`git commit -s`).

## Decision

Made by the maintainer on 2026-12-30: **the cycle number counts**, not the order of scoring. It is fixed in advance, so scoring a cycle late can't change which reports are neighbours. When a cycle between the two has no official result yet, the rule waits until it has one or is declared ended without a result. Two reports with neighbouring numbers never wait for an older cycle.

## Acceptance criteria

1. `METHOD.md`, section 11, says that two reports are in a row by cycle number, and not by the order in which the cycles were scored.
2. It says that the rule waits while a cycle between the two has neither an official report nor a declaration that it ended without a result. A cycle that is declared ended is still skipped.
3. It says that a cycle with a lower number than both is not waited for.
4. The range, the least data, the calculation and all code stay as they are.
5. A test fails when one of these sentences goes away.

## Files that change

- `METHOD.md`, section 11, "What would reopen the meaning of a rating gap":
  - In the paragraph that starts "**The decision is reopened only when", replace "The two have to be consecutive: any other result in between," with "The two have to be consecutive by cycle number, not by the order in which the cycles were scored: any other result in between,".
  - At the end of that paragraph, after "and is skipped.", add: "While a cycle between the two has neither an official report nor such a declaration, the rule waits for it. It never waits for a cycle with a lower number than both."
  - In the first paragraph, replace "its cross-check on 2026-12-27 and its last details on 2026-12-29, before any estimate was read by this evaluation ([issue #47](https://github.com/openpickleball/evaluation/issues/47))" with "its cross-check on 2026-12-27, further details on 2026-12-29 and the order of the reports on 2026-12-30, before any estimate was read by this evaluation ([issue #47](https://github.com/openpickleball/evaluation/issues/47), [issue #72](https://github.com/openpickleball/evaluation/issues/72))".
- `tests/test_method_rating_gap.py`: one new test beside `test_a_cycle_that_ended_without_a_result_has_no_official_report`, which stays as it is.

Not changed: `README.md` and the published study say "two reports in a row", which stays true. `reopens` in `src/open_evaluation/rating_gap.py` compares two outcomes and knows no cycles. Code that applies the rule to reports is not in this issue.

## Order of work

1. The test, seen to fail on the present text, committed alone.
2. The text of `METHOD.md`.
3. The gate: the commands of `.github/workflows/ci.yml`.

## Risks

- The text could be read as waiting for every earlier cycle. The last sentence rules that out.
- The method can change only between locks. No cycle has locked, and this has to be merged before cycle 1 locks.

## Proof

- Criteria 1 to 3 and 5: the new test.
- Criterion 4: the diff, and the unchanged tests on the values of the rule.
- The example of the issue, read against the new text: cycles 1 and 3 are above the range and cycle 3 is scored before cycle 2. The rule waits. When cycle 2 gives "no large miss found", the decision is not reopened. When cycle 2 is declared ended without a result, it is.
- No live drive: nothing that runs changes.
