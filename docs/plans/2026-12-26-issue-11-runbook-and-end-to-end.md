# Plan: publish the runbook and README, and run a whole cycle on the stand-in (issue #11)

Risk tier: Medium. No command, number or rule changes, but the runbook steers real cycles, and CI runs the suite in another way. This plan was not separately approved. It was written in an autonomous run, and the limits come from the coordinating session.

Domain skills: test-driven development, invoke. All others (Django, UI, email, payments), not applicable: this is a Python command line package and its documents.

## What changed since the issue was written

- The parity tests landed with #8 and run on engine 1.0.0 and 1.1.0 since #41. Nothing is left of that task.
- The check of `group_win_predictions` on the 285 real test matches needs private match data, so it is not done here. The pull request gives the steps for the maintainer.
- The suite took 28 to 34 minutes in CI in the last runs (34 in #42).

## Acceptance criteria

1. One command from the README runs the stand-in through `validate`, `lock`, `count`, `monitor`, `score` and `pdf`, as an outsider, without private data or a login.
2. That run weakens no guard. No command gets an option, nothing in `src/` changes, and `tests/test_cli.py` stays as it is.
3. That run cannot reach the real repository, and its plan, report and PDF say that it is a demonstration on invented matches.
4. A CI job runs the README's command and fails when any step fails. It has read access only.
5. The suite runs in parallel in CI in the one job `test`. No test is dropped or changed, and the run fails when a test fails, a worker dies or the workers do not collect the same tests.
6. `RUNBOOK.md` covers setup, the weekly session, an alarm, the close of a cycle, a ship, the next cycle, a late lock, deletions (also in the backup) and what never to do. It points to `cycles/README.md` for detail. Each command is on one line, and each was run.
7. The README's "Layout", "What is not here", "Running it" and "Licenses" are true today. "The short version" does not change.
8. A test refuses a PDF whose end lacks words of the report.

## Files that change

- `tests/stand_in_cycle.py` (new): the demonstration.
- `tests/test_stand_in_cycle.py`, `tests/test_documents.py` (new).
- `tests/test_report_pdf.py`: one new test. Nothing on main in it changes.
- `.github/workflows/ci.yml`: `pytest -n 4` in `test` with a limit of 30 minutes in place of 60, and the job `stand-in`.
- `pyproject.toml`, `uv.lock`: `pytest-xdist` as a development dependency.
- `RUNBOOK.md` (new), `README.md`, and `cycles/README.md` for a pointer to the runbook.

## Design

### The demonstration

`lock` and `count` need a Monday before 10:00 UTC, `score` needs the export day and GitHub's activity log, and no option may change any of that. The options:

- **A command such as `open-eval demo`.** It puts a false clock into the package that locks and scores real cycles, and into the source hash that each lock fixes. Rejected.
- **A tool that changes the computer's clock, with the real commands.** `score` still refuses, because GitHub knows nothing of the lock. Rejected.
- **Only the tests that are there (`tests/test_score_standin.py`).** They prove the functions, but an outsider sees no command, report or PDF. Not enough.
- **A script in `tests/`, chosen.** The false clock, activity log and local remote are in the test helpers already and stay out of the package. The script calls the real commands through `cli.main`, with their real options and output. Only for `count`, `lock` and `score` it gives the function behind the command the parameters that tests give it.

The script takes one option, `--out`, a new or empty folder outside every checkout. It takes no data, records, repository or date, so it cannot run on real matches. Its origin is a folder, and the settings of its repositories refuse every address that is not a folder. The plan says that it is a demonstration, and the report gets that sentence as its first paragraph before the PDF is made, by the same step in which a maintainer edits a report. The user's own git settings are left out, because one that signs commits would stop it.

Somebody who can run Python could always call these functions with another clock. What protects a real cycle is unchanged: the lock and score tags on the real repository, GitHub's log, and `check-cycles`.

### The suite

- **Templates once per run:** they are built once per session already, and what is left is spread over thousands of tests with real git commands. No large gain.
- **A split job:** needs a matrix, a last job that keeps the name `test`, and a proof that every test is in a part.
- **A parallel run with `pytest-xdist`, chosen:** one job, one name and one exit code. Every worker collects all tests, and a difference between them is an error, so no test can be left out.

Session fixtures are built once for each worker, in its own temporary folder.

### Documents

The runbook says what to do and when. `cycles/README.md` keeps the detail and the cases that go wrong. `tests/test_documents.py` parses every `open-eval` command of the README, the runbook and `cycles/README.md` with the real parser, so that a renamed option fails there, and checks that CI runs the README's command.

## Order of work

1. The missing test of the PDF. 2. The demonstration and its tests. 3. The parallel run and the CI job. 4. Runbook and README with their test. 5. A full run of every command in the runbook against a throwaway cycle.

## Risks

- **Tests that disturb each other in parallel.** Measured below, and run again in random order.
- **The runbook drifts from the code.** The parser test catches options. Dates, hours and limits are in few places, each with its section of `METHOD.md`.
- **A step of the runbook is wrong.** The review checks each one against `METHOD.md` and the code.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 3 | `test_stand_in_cycle.py` runs the script with few resamples: the plan, the report and the PDF have the mark, `origin` is a folder, git refuses another address, and the real checkout's refs do not change. A folder that is not empty or is in a checkout is refused |
| 2 | `test_cli.py`, unchanged, and no change in `src/` |
| 4 | The job itself, and `test_documents.py` |
| 5 | The whole suite in one process and in parallel gives the same number of tests. A planted failing test, a worker that is killed and tests that differ between workers each end with an error |
| 6, 7 | `test_documents.py`, and a run of the commands |
| 8 | The new test fails when the check is taken out of `report_pdf.py` |

Measured before this plan: a prototype ran the whole cycle with 2,000 resamples in 26 seconds. The suite with `pytest-xdist` and 12 workers on Python 3.14 passed all 5,082 tests in 2 minutes 46 seconds, with nothing changed.
