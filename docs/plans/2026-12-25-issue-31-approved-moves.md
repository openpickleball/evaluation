# Approved moves past a change cap: plan for #31, fourth pull request

Closes #31.

**Goal:** the maintainer can approve, before the lock, that a parameter-set candidate moves a setting past its change cap. The report shows each such move as an exception. The run is autonomous, so nobody approved this plan separately. The owner approved the text of `METHOD.md` (changes 17, 18 and 20).

## Rules

1. **The plan lists the moves.** `cycle.json` can have `approved_moves`, a list of `setting`, `from`, `to` and `reason`. It is only for the rule `parameter-set`, and it is left out when there are none. A plan without it keeps its bytes, its hashes and its reports.
2. **`from` is the value in the locked release.** `check-cycles`, `lock` and `score` refuse another one, and a setting that the release does not have. `from` and `to` are of one kind (number, true or false, text, list), unless one of them is `null`.
3. **The lock fixes the list.** Only the moves in the `cycle.json` that the cycle's lock tag holds count. A deviation run on a changed plan is judged by the list of the lock, not by its own.
4. **What a move covers.** A number is covered from `from` to `to`, both included. Any other value is covered only when it is exactly `to`. An approved move never adds or removes a key of a mapping.
5. **One move past a cap that is not covered breaks the caps.** When all are covered, the criterion is met with the sentence for approved moves, and never with "stayed within".
6. **Nothing else changes.** The gain and non-inferiority criteria, every number and what is withheld are the same with and without the list.
7. **The report shows every approved move:** those that the candidate used in a table with the cap, the move and the reason, and the others in one line. A candidate that is not tested has no check of the caps, so the report lists its moves as facts of the plan.
8. A reason with the form of a match code is refused before the lock, like the plan's own reason.

## The place for issue #15

The list of caps and the comparison of a candidate with them stay in #15. Its part gives the moves past a cap, and the result and the table are made here. So that part cannot report an approval that the lock does not hold, or leave one out of the report.

Until #15 is done, a cycle with a candidate has no locked result, as on main.

## Readings of `METHOD.md`

The session that coordinates this run settled them, not the owner: rule 4, that approved moves which the candidate does not need are allowed and listed, and that deviation runs follow the same limits.

## Tests

New tests come first, are committed red and are then frozen.

- At, just inside and just beyond `from` and `to`, upward and downward. A setting without an order. A second setting past its cap without approval.
- The same data with and without the list: the same gain, non-inferiority, numbers, withheld fields and files, apart from the cap check.
- A move added, widened or given another reason after the lock: on main, in a deviation run, and in the plan that follows a late lock.
- The report of a used, an unused and a too small approval, of an untested candidate, and of a deviation run.
- Every form of `approved_moves` that is refused, and a wrong `from`.
- An engine candidate with approved moves, from its plan to its report.

Plans without approved moves give the same files as with main's code, apart from hashes, commit ids and times. A script outside the repository compared them. That is not a test in the suite.

## Changed tests on main

Tests on main count as frozen. One changes: `test_criteria::test_no_sentence_says_that_anything_passed` goes from 16 to 17 sentences. The owner approved 17 on 2026-12-25.

## After the review

The review and the verifier found the verdicts right. They found these faults, and each is corrected or now tested in `tests/test_approved_move_texts.py`:

| Finding | What was done |
| --- | --- |
| A code in full-width characters or with an invisible character inside, or a term with an accent, passed the checks when it stood in `from` or `to`, because JSON writes such characters as escapes. The escapes of a line end and a tab hid a code too | The checks and the report use the characters as people read them, without the escapes of JSON. So `from` and `to` are checked as well as a reason is, with the gap named below |
| The plan approves one value of a mapping, and the candidate sets it and also adds a key. The report said that the candidate did not need the approved move | Such moves have a sentence of their own: the candidate changed which keys the mapping has, and no approved move covers that. The caps stay broken |
| When the approved move starts at another value than the candidate's, the table said "the plan approves only", also for a value between the two ends | It says that the approved move starts at another value |
| In a deviation on another release, a refusal called that release the locked one | It names the release that runs |
| No test failed when a stale plan's own list was compared with the release that runs, when `from` and `to` were left out of the checked text, or when a score did not look for forbidden terms in the moves | Each has a test |

## Known limits

- The list of caps and the comparison with them are not built yet (#15), so every result here rests on stand-ins.
- `lock.md` does not name the approved moves. It fixes them through the hash of `cycle.json`.
- A part that finds a broken cap and names no move stops the score when the plan has approved moves.
- A reason made only of invisible characters passes, as the plan's own reason does.
- After a late lock, the comparison of the two plans treats `1` and `true` as the same value.
- A match code still passes `check-cycles` and `lock` when it is written with a letter of another alphabet that looks the same, or with one of a few invisible characters that `codes.py` keeps (such as U+FE0F, U+034F and U+3164). This goes for every reason, also on main. A later score stops for some of these spellings and not for others. Nobody writes a code like that by accident, and the maintainer reads each plan before it is merged.
- When the part of #15 gives a whole mapping and also one of its values as moves, the report names the approved move of that value twice. The guide tells the part not to do so.
