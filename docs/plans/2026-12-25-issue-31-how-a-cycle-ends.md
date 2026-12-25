# How a cycle ends: plan for #31, second pull request

Part of [#31](https://github.com/openpickleball/evaluation/issues/31). This plan was not separately approved. The rules are the owner's decisions on #31, and the text of `METHOD.md` is the text that the owner approved ([comment](https://github.com/openpickleball/evaluation/issues/31#issuecomment-8061798989), changes 1 to 13). Changes 14 to 20 (small numbers, approved exceptions to the change caps) come in a third pull request, which closes the issue.

Risk: high. A wrong rule here can delete an export that is still needed, count a lock that must not count, or lose a result.

## What changes

1. **`METHOD.md`**: changes 1 to 13, word for word.
2. **`cycles/NN/ended.json`**: `{"cycle": 2, "reason": "..."}`, written by hand and merged by a pull request.
3. **The time of a lock**: `score` and `lock` ask GitHub's public activity log.
4. **A lock in the place of a late one**: the same plan, the next number.
5. **`delete-exports`**: keeps a cycle's exports until its result or its declared end.
6. **`cycles/README.md`**: how to declare a cycle ended, and what to do after a late lock.

No command or option is added.

## The declaration (`ended.py`)

- It counts when it is on origin's main, the cycle has a lock tag and no score tag, and the private log has no finished locked run of the cycle. A finished run has `report/report.md` and no `failure.txt`. A declaration of a late lock counts beside a finished run too, because that lock never had a result.
- The reason is one line of printable ASCII, not empty and not in the form of a code. With exactly `locked late` the lock never counted. A near miss such as `Locked  late` is refused.
- `check-cycles` refuses one that is not valid, that is for a cycle with no lock tag, or that is new for a cycle with a score tag. One that is on main can neither change nor go away. It does not complain about one already on main beside a score tag, because a race between the two would leave every later pull request red.
- `score` refuses a locked run of a cycle that is declared ended. A deviation is possible without a failed attempt of the locked code, since no result can come any more. Neither is possible for a late lock.
- `score` of the next cycle accepts a declared cycle before it, and its report lists the declaration with its reason. It refuses while the cycle before has a finished run that is not public, and says to run that score again.

## The time of a lock (`lock_times.py`)

GitHub's log of a repository (`GET /repos/OWNER/REPO/activity`) lists when a branch was created. It is public, needs no login, goes back to March 2023 and keeps deleted branches. It never lists tags. A lock pushes its branch and its tag together, so the first creation of `lock/cycle-NN` gives the time, once it is at the commit of the tag.

- One request, oldest first, for that branch and kind of event. It carries no login and nothing about a person or this computer. The certificates and the refusal of proxies and redirects are those of the package index.
- Late is at or after 10:00:00 UTC on the lock date.

| Answer | `score` of that cycle | `lock` of the next cycle |
| --- | --- | --- |
| In time | goes on | goes on |
| Late, or first created at another commit | refuses: declare it ended, "locked late" | refuses, unless it is declared so |
| No network, rate limit, a time-out, a redirect (renamed repository), 404, another form, not in order of time, no such event | refuses: does not count until GitHub shows it | refuses |
| `origin` is not on github.com | refuses | warns and goes on. Nothing can be asked, and no such lock can ever be scored |

- Later creations of the branch change nothing: a branch that was deleted and restored keeps its first time. For the same reason a long list with more pages is no problem, because the first event is on the first page.
- `lock` asks nothing about a cycle that is declared ended for another reason, so a cycle whose time GitHub never shows has a way out. It then needs that cycle's count, as always.
- `lock` waits a few seconds at most, before it reads the export. The clock is read again before the push, as today.
- After its own push, `lock` prints what GitHub shows. That never makes it fail.
- The functions take the question as a parameter, as with the package index. No option changes it, and no test reaches the network.

## A lock after a late one

- N is declared `locked late`, and GitHub shows it. The lock of N+1 needs no count of N. It keeps the stop that N's own lock record has, which is empty when no cycle before counts. `--late-reason` follows from that stop as today.
- `cycle.json` of N+1 is the one of N, but for `cycle` and, in the candidate, `built_on`, `package_version` and `package_sha256`, and `parameter_fingerprint` when `built_on` differs. With no plan merged for N there is none for N+1. Otherwise the lock refuses, and so waits for the plan.
- "The cycle before" is everywhere the last one that was not locked late: in the locks of a score, the earlier exports, the changes since the previous lock, and in `delete-exports` the export that the next cycle compares with.
- When the lock of N+1 took the count of N although N is declared `locked late`, `score` refuses, because the records contradict each other.

## `delete-exports`

- A cycle holds its exports until it has its result (score tag, and `report.md` on main) or a declaration that counts. Then until 90 days after the latest of: its last report on main, its declaration, its last run on that export. Never past 18 months.
- A missing count is accepted only for a cycle that is declared `locked late` and whose next cycle is locked. This is stricter than "when the next one is locked": any other missing count is a lost record.
- The warnings about a cycle with a report and no result go, because that state no longer makes an export due.
- The three names of the rules stay. The text of `after-report` becomes "an export goes 90 days after the last report of its cycle, or after the cycle was declared ended".

## Known limits

- A repository that is renamed, private or not on github.com cannot prove the time of a lock.
- The check for a finished run needs the machine with the private log.
- After a late lock, the code of a candidate in this repository can change. The pull request shows it.

## Tests

Tests on main count as frozen. The approved changes are in the table below, which is filled in with the final names.

New tests come first and are frozen: the declaration, the answers of GitHub in the table above (also a renamed branch, a branch deleted and pushed again, and one that somebody created before the lock), late locks end to end (N late, N = 1 late, two in a row), a killed run that is declared ended with the next cycle scored, and the retention cases.

## Changed tests on main

| Test | Before | After | Approved by |
| --- | --- | --- | --- |

## Proof
