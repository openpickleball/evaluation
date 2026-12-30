# Cycles

Each cycle of [`METHOD.md`](../METHOD.md) has a folder here, named with its number: `01`, `02` and so on. [`RUNBOOK.md`](../RUNBOOK.md) says what to do and when. This file has the details.

| File | What it holds | Written by |
| --- | --- | --- |
| `plan.md` | The cycle's rule and its reasons, in words | A pull request that merges before the lock, or `open-eval lock` |
| `cycle.json` | The same rule in a form that the code reads | The same |
| `lock.md` | What the lock fixed: hashes, dates and counts only | `open-eval lock` |
| `lock-r1.md`, `lock-r2.md` and so on | A correction of the lock's record: its reason, the values before and after, and the full corrected record | `open-eval relock` |
| `ended.json` | That the cycle ended without a result, and why | A pull request, by hand |
| `score.json` | The one result of the cycle: its criteria, its outcome, the result of the comparison with the players' own estimates if there is one, and the hashes of its report | `open-eval score` |
| `report.md` | The report, for readers. Its figures are `reliability.svg` and `differences.svg` | The same |
| `report.pdf` | The same report as a PDF, with the same words and figures | `open-eval pdf` |
| `rows.csv`, `differences.csv`, `reliability.csv`, `point-share.csv`, `information.csv`, `chains.csv`, `groups.csv` | The numbers of the report, unrounded, except those of the comparison with the players' own estimates, which are only in `report.md` and its PDF. With fewer than 20 scored matches of side-out doubles, or when the locked release called nearly all of them even, there are none of these files and no figure. In `rows.csv` and `differences.csv` an empty `value` is a number that is withheld (`METHOD.md`, section 7), and the report says why, or there was no match to score, and then `matches` is 0 | The same |
| `rating-shifts.csv`, `segments.csv`, `change-caps.csv`, `lopsided-teams.csv` | For a cycle with a candidate: how far the ratings move, rounded as in the report, the results by match type, club and rating band, and for a parameter set each setting that the candidate moves, and for the candidate `team-weight` the results of lopsided teams ("The parts for a candidate" below) | The same |
| `deviation-1/`, `deviation-2/` and so on | The report of a run that is not the locked one. It is evidence only and decides nothing | `open-eval score --deviation` |
| `engine-release.json` | That a published engine release repeats the candidate that this cycle tested | `open-eval check-engine-release` |

`open-eval lock` pushes a branch `lock/cycle-NN` and a tag `cycle-NN-lock` together. The tag is the lock and never moves. The branch reaches main by a pull request. The push has no terminal, so git and ssh cannot ask for a login or a passphrase there. A configured askpass program can still ask, but the push is stopped at 10:00 UTC either way, as long as `open-eval lock` itself is running. Use an SSH agent or a stored credential for `origin`.

While `open-eval lock` runs, do not suspend it with Ctrl-Z, kill it, close its terminal, lose the connection to its machine or let the machine sleep. Its push could then land after 10:00 UTC. If one of these happens:

1. If the command is suspended, resume it with `fg` and let it end. After a sleep, let it end too. A kill, a closed terminal or a lost connection ends the command, but a push that it started can still be running. Wait until no `git push` is running, then look for the tag on `origin`. The remote can still complete a push some seconds after it ended.
2. If the tag is on `origin` and the records folder holds `locks/cycle-NN/lock.json`, the record is complete and there is nothing to run again. Otherwise run the command again. If the tag is on `origin`, this finishes the record of the lock that landed, on any day. If it is not, this tries a new lock, which needs a Monday before 10:00 UTC. From cycle 2 on, a later Monday also needs that day's count and `--late-reason`. A lock in the place of one that was too late needs no count ("After a lock that was too late" below).
3. If the tag is on `origin`, the command says when GitHub shows that the branch `lock/cycle-NN` was created. The branch and the tag are pushed together, so that is the time of the lock. The tag, its commit and `lock.md` do not show it: the "Lock time" in `lock.md` is read before the push. When the command has no answer from GitHub, ask again as the next section says. Then open the pull request from `lock/cycle-NN` to `main`, with `Refs #9` in its description.
4. If the branch was created at or after 10:00:00 UTC on the lock date, the lock never counts. Do as "After a lock that was too late" says. The lock date is in `lock.md`.

## When a lock was published

A lock counts only when GitHub shows that its branch was first created before 10:00:00 UTC on the lock date, at the commit of the lock's tag (`METHOD.md`, section 8). GitHub keeps a public log of this for each repository. To read it for cycle 1:

```sh
gh api "repos/openpickleball/evaluation/activity?ref=refs/heads/lock/cycle-01&activity_type=branch_creation&direction=asc&per_page=100" --jq '.[] | [.timestamp, .after] | @tsv'
git ls-remote origin refs/tags/cycle-01-lock
```

Each line of the first command is one creation of the branch, the oldest first: its time in UTC and its commit. Only the first line decides. Its commit has to be the one that the second command shows, and its time has to be before 10:00:00 UTC on the lock date. A branch that was deleted and pushed again keeps its first time. When the first line has another commit, somebody created the branch before the lock, and the lock never counts. So never create a branch with such a name by hand.

`open-eval` asks the same question by itself, without a login:

- `score` asks about its own cycle before anything else. It refuses when the lock was too late. It also refuses while GitHub gives no clear answer, and then you can run it again later. Only when the result is public already, and the command just finishes the report, it asks nothing.
- `lock` asks about the cycle before, from cycle 2 on, and waits 5 seconds at most. It refuses when that lock was too late and nobody declared it, and also when GitHub gives no clear answer. So lock early enough in the session to try again. It asks nothing about a cycle that is declared ended for another reason than `locked late`.
- `lock` also says what GitHub shows of its own lock, once that is there.
- `check-cycles` asks about each new `ended.json`, because a declaration is final ("How to declare a cycle ended" below).

The answer is only clear for a public repository at its present address. When the repository was renamed or moved, give `origin` the new address first: `git remote set-url origin ADDRESS`. While it is private, no cycle can be scored, and a cycle after the first can only be locked when the one before is declared ended for another reason than `locked late`. When `origin` is not on github.com, `lock` only warns, because there is nothing to ask, and no cycle can ever be scored.

## A cycle that ends without a result

A cycle ends without a result when its lock was published too late, or when the run on what its lock fixed can never finish (`METHOD.md`, section 14). It ends with a file that you write by hand and merge by a pull request.

### The format of `ended.json`

The file holds exactly these two fields, for example `{"cycle": 2, "reason": "locked late"}`.

| Field | Allowed values |
| --- | --- |
| `cycle` | The cycle's number |
| `reason` | Exactly `locked late` when the lock was too late. Otherwise the reason why the run cannot finish, in plain words: one line of printable ASCII. It is public, so it can hold no code and no forbidden term. `check-cycles` refuses text in the form of a code, and `check-terms` a forbidden term |

### How to declare a cycle ended

1. Be sure. A declaration is final: once it is on main it can neither change nor go away, and the cycle gets no result any more. First ask GitHub when the lock was published, as "When a lock was published" above says. When the lock was too late, the reason is exactly `locked late`, and never anything else.
2. When the lock was not late, look at the runs of the cycle on the machine with the private records. Once a run on what the lock fixed has made its report, the cycle cannot end this way, also when its push failed or another error came after the report. Run `score` again, which publishes that result. **Do that at least a week before the export of the run is 18 months old**, because `delete-exports` can take it from then on. Without the export the run cannot be repeated, and no later cycle can be scored without a change to the method. A result that you do not like is no reason.
3. Make the file on a branch of its own, for example for cycle 2: `git fetch origin && git switch -c end-cycle-02 origin/main && mkdir -p cycles/02 && echo '{"cycle": 2, "reason": "locked late"}' > cycles/02/ended.json`
4. Check it: `git add cycles/02/ended.json && git commit -s -m "Declare that cycle 2 ended without a result" && uv run open-eval check-cycles --repo . --base origin/main`
5. Push the branch, open a pull request and merge it: `git push -u origin end-cycle-02 && gh pr create --base main --title "Declare that cycle 2 ended without a result" --body "Refs #9"`

`check-cycles` asks GitHub when the lock was published, and compares the answer with the reason:

| GitHub | `locked late` | Another reason |
| --- | --- | --- |
| In time | Refused | Accepted |
| Too late, or the branch was first created at another commit | Accepted | Refused: the reason has to be exactly `locked late` |
| No clear answer | Refused. Run the check again | Accepted with a `WARNING`. **Run the check again before you merge**, until it gives none, or until it is clear that no answer will ever come |

GitHub can give no clear answer for a while, because the machines that run CI share addresses and GitHub limits the questions from each one. A declaration with a wrong reason cannot be taken back after the merge. So read the end of the check's output also when it passed.

The declaration counts from the merge on. `check-cycles` cannot see the private records, so it lets a declaration through that stands beside a finished run. `score` and `delete-exports` do see that run on the machine that has it, and do not take such a declaration, whatever its reason: that cycle still has to be scored, and no later one is scored before it. A locked run that is under way when the declaration is merged stops before it writes its report.

After the declaration the next cycle can be scored, once every earlier cycle that was not declared ended is settled ("Scoring a cycle" below). Its report gives the declaration with its reason. Unless the lock was too late, that report and each later one also give the alarms of the ended cycle with what was found, until a report of a deviation of that cycle is on main. So record a missing finding with `open-eval note` for the ended cycle before that score. A deviation can still report on the ended cycle, unless its lock was too late.

### After a lock that was too late

Say cycle 2 locked too late. Cycle 3 then takes its place:

1. Declare cycle 2 ended with the reason `locked late`, as above, before the next Monday session. The pull request of the late lock itself does not have to be merged.
2. Give cycle 3 the same plan. When cycle 2 had a merged plan, copy its `plan.md` and `cycle.json` to `cycles/03`, and change the number in the field `cycle`. Take them from the commit before the lock: `git show cycle-02-lock~1:cycles/02/cycle.json`. When cycle 2 locked with the standard plan, the lock had replaced the merged one, which is then at `cycle-02-lock~2`. When the release or the code of this package changed meanwhile, also change what names them in the candidate: `built_on`, `package_version`, `package_sha256`, and `parameter_fingerprint` when `built_on` changes. Change nothing else. Merge it by a pull request. When cycle 2 had no merged plan, cycle 3 gets none.
3. Run no `count` and no `monitor` for cycle 2. Its window is no window. If somebody made a count, it changes nothing. When `delete-exports` then asks for `monitor`, run it.
4. Lock cycle 3 in the next Monday session, before 10:00 UTC: `uv run open-eval lock --repo . --data DIR --records DIR --cycle 3 --late-reason "The lock of cycle 2 was published too late."` It keeps the stopping date of the last cycle that counts, here cycle 1. When no earlier cycle counts, there is no stopping date: leave `--late-reason` out.
5. Go on with cycle 3 as usual. Cycle 1 is scored as if nothing had happened, and keeps the export day that the lock date of cycle 2 gave it.

The lock of cycle 3 asks GitHub whether the lock of cycle 2 really was too late. It refuses when that lock was in time, when GitHub gives no clear answer, or when the plan is not the same. It also refuses a plan that only became stale after the lock of cycle 2, while the same plan can still be brought up to date, and names the values to merge. In every other case a stale plan gives way to the standard plan, as for any lock.

From then on, "the cycle before" is everywhere the last one that was not declared `locked late`.

## When a plan is used

A plan is used only when both of its files are on main when the cycle locks. Otherwise the cycle locks with the standard plan of `METHOD.md`, Appendix A. It also does when the plan is stale (its candidate was built on another release than the one in `release.json`), or when a candidate in this repository fails its parity test. A `cycle.json` that is not valid stops the lock.

`open-eval lock` also refuses a few things that CI does not see, so a merged plan can still stop the lock:

- a `reason` in `cycle.json`, also that of an approved move, that holds a code of the lock's export. CI has no export to compare with
- an approved move from `null` of a setting that neither the locked release nor the engine in the wheel has, such as a name with a typing error, and an engine under the rule `parameter-set` that does not give its settings. CI does not have the wheel
- under the rule `parameter-set`, a candidate that moves a setting whose name or text no report could show: one with a forbidden term, a code or the form of a code, or a name with a mark such as `|`. CI only looks at the names in `approved_moves`, and only for the form of a code
- the wheel of an `engine` candidate that needs another package outside an extra, that holds files outside `open_engine` and its `.dist-info` folder, or that imports another engine. CI does not have the wheel
- after a lock that was too late, a plan that is missing, is not the same, or can still be brought up to date ("After a lock that was too late" above). The standard plan does not take its place then

A plan for a cycle that has locked is never merged as that cycle's plan. Its candidate can go into a later cycle's plan.

## The format of `cycle.json`

The file holds exactly these fields. Only `approved_moves` can be left out.

| Field | Allowed values |
| --- | --- |
| `cycle` | The cycle's number, for example `2` in the folder `02` |
| `rule` | `none`, `feature` or `parameter-set` (`METHOD.md`, section 9) |
| `candidate` | An object as described below, or `null`. It is `null` exactly when the rule is `none` |
| `fitted_value` | `null`, or an object with `name`, `value` (a number), `data_version` (of the export it was fitted on) and `cutoff` (that export's date). It is `null` when `candidate` is. The candidate `team-weight` needs it, with the name `w` and the value of its setting. That candidate is on hold ("Candidates" below) |
| `standard_plan` | `false`. Only `open-eval lock` writes `true` |
| `standard_plan_reason` | `null` |
| `reason` | Why the change is made. Needed for the rule `feature`, otherwise text or `null` |
| `approved_moves` | The moves past a change cap that the maintainer approves, as described below. Only for the rule `parameter-set`, and left out when there are none |

The standard plan that `open-eval lock` writes is the one in Appendix A. It has no field `reason` and no `approved_moves`.

### Candidates

The field `kind` says which kind a candidate is, and each kind has its own fields. All of them have `built_on`, which holds the four fields of `release.json`: the release that the candidate was built on, or that its parity was shown against.

**`engine`**: an engine release, tag or commit, with its own wheel. The person who locks gives the wheel with `--candidate-wheel`.

| Field | What it holds |
| --- | --- |
| `source` | The release, tag or commit of `openpickleball/engine` |
| `engine_version` | The version in the wheel's metadata |
| `wheel_sha256` | The sha256 of the wheel |
| `parameter_set` | The published parameter set it uses, or starts from |
| `parameters` | `null`, or the engine settings that differ from the set, by their names in `Config.to_dict()` |
| `parameter_fingerprint` | The fingerprint of the result |

**`parameters`**: the locked release with other parameter values. It has `parameter_set`, `parameters` and `parameter_fingerprint`, as above.

**`in_repository`**: code in `src/open_evaluation/`.

| Field | What it holds |
| --- | --- |
| `name` | The name that the code registers the candidate under |
| `setting` | The setting to test, for example `{"w": 0.6}` |
| `package_version` | The version of the package |
| `package_sha256` | The sha256 of its source, as below |

To get the package's sha256, commit the code first and run this from the top of the repository:

```sh
git ls-files src/open_evaluation | xargs sha256sum | LC_ALL=C sort | sha256sum
```

A later change to the package changes this hash, so the plan has to be updated with it.

The code registers itself in `IN_REPOSITORY` of `src/open_evaluation/candidate.py`, as an `InRepository`. Its function `ratings` gives the rating of each player for the summary of the rating shifts. It gets the matches through the day on which the window ended, the settings of the release, the candidate's setting and that day, and gives a rating per player for `doubles` and for `singles`. A category format is left out. At the setting that repeats the release, the predictions and the ratings have to be exactly those of the release, and the lock checks that on invented matches, for the ratings also on singles. Every number has to be a plain `float` or `int` of Python, because the score refuses any other, for example one of numpy. Code without `ratings` cannot have that summary, so a cycle with it gets no locked result. The report never shows it as no change.

An entry can also have `check_setting`, which refuses a setting that the code cannot run or that changes nothing, and `check_engine`, which refuses an engine that the code does not know. CI and `open-eval lock` run both and show what to do, and so does `open-eval score`. With `fitted`, the name of a setting, they also refuse a plan whose `fitted_value` does not have that name and the value of the setting.

With `on_hold`, the reason why no plan may use the candidate for now, CI and `open-eval lock` refuse every plan with it. CI does so after its other checks of the plan, so that the hold hides no other fault. The lock does so before it compares the code with the release and reads the texts of the approved moves. `open-eval score` does not, so that a cycle that has locked can always be finished.

One candidate is registered, and it is on hold:

| Name | What it changes | Setting | Repeats the release at |
| --- | --- | --- | --- |
| `team-weight` | The rating of a doubles team is `w * weaker + (1 - w) * stronger` and no longer the mean of its two players. Singles never change | Exactly `w`, a number above 0.5 and below 1 | `{"w": 0.5}` |

Its setting is a parameter value that the release does not have, so its plan has the rule `parameter-set`, and it breaks the change caps without an approved move, for example `{"setting": "w", "from": 0.5, "to": 0.6, "reason": "An example."}`. The value is fitted before the lock with `open-eval fit-team-weight`, and `RUNBOOK.md` has the steps ("Fit the team weight").

**The candidate `team-weight` is on hold since 2026-12-27, by a decision of the maintainer.** No plan can use it, and `fit-team-weight` gives no value, whatever the data show. In [a study on simulated leagues](../reports/team-weight-2026-12/team-weight.md) its fit offered a value by mistake too often in one of seven worlds, and it usually missed a weight that was a little above 0.5. Only a later decision of the maintainer, in a reviewed pull request, ends the hold.

### Which rule

A candidate that changes a parameter value, or adds a parameter, needs the rule `parameter-set`. Any other one uses `feature` (`METHOD.md`, section 9).

- `engine` and `parameters`: the candidate changes a value when its `parameter_fingerprint` is not the one in `built_on`. An engine that renames or removes a setting also has another fingerprint, so it needs `parameter-set` too, even if it changes no value. This is the strict side. A candidate of kind `parameters` with the same fingerprint changes nothing and is refused. So is one of kind `engine` with the version, wheel and fingerprint of `built_on`.
- `in_repository`: the code that registers the candidate says whether its setting is a parameter value.

### Approved moves past a change cap

A parameter set may move a setting past its change cap when the maintainer approves that move (`METHOD.md`, section 10). That also goes for a setting that the caps list as "no move". `approved_moves` is a list with one object for each such setting:

| Field | What it holds |
| --- | --- |
| `setting` | The setting, by its name in `Config.to_dict()`. A value of a mapping is named with its key, for example `match_weights[league]`. A mapping as a whole cannot be approved, and no setting can be there twice |
| `from` | The value in the locked release. For a setting that the locked release does not have, see below |
| `to` | The furthest value that is approved. It is of the same kind as `from`, unless one of them is `null` |
| `reason` | Why the move is approved. The report shows it |

For example: `"approved_moves": [{"setting": "default_rating", "from": 3.0, "to": 3.1, "reason": "An example."}]`

**A setting that the locked release does not have** has no cap there, so any value of it is a move past the caps and needs approval too:

- For an `engine` candidate, `from` is `null` and `to` is the candidate's value: `{"setting": "team_weight", "from": null, "to": 0.4, "reason": "An example."}`. A new setting that is `null` in the candidate needs no approval, and one that holds a mapping cannot be approved.
- For an `in_repository` candidate, `from` is the value at which the code repeats the release, as the code that registers it says. That goes for every setting of the code, also one with the name of an engine setting.
- A `parameters` candidate runs on the locked release, so it cannot have such a setting.

**A setting that the candidate does not have any more** moves to `null`, and that is past any cap:

- An engine that renames a setting needs two approved moves: the old name from its value to `null`, and the new name from `null` to its value. When the old one holds a mapping, its removal cannot be approved.
- For an `in_repository` candidate, a setting of the code that the plan leaves out counts as moved to `null`. So name every setting in `setting`, also one that does not change.

For every move:

- **A move past a cap that the list does not cover is a `WARNING`**, from `check-cycles` before the plan is merged and from `lock` before it writes or pushes anything. Neither stops: the cycle can lock, and then the report says that the candidate broke the caps, and it is too late to approve the move. So approve it or change the candidate before the lock. A plan that takes the place of a late lock cannot do either, because it has to stay the same ("After a lock that was too late" above). There the warning only says what the report will say.
- **The settings of an `engine` candidate are in its wheel**, so CI cannot compare them and shows a `NOTICE` that says so. Before the plan is merged, run the check where the wheel is: `uv run open-eval check-cycles --repo . --base origin/main --candidate-wheel PATH`. It runs the code of the wheel, but only after the sha256 of the file is found to be the one in the plan. Another wheel is an error, and so is the option when no plan that waits for its lock has an `engine` candidate.
- `lock` refuses a candidate when the report could not show its settings: when a name or value has the form of a code, or when it holds a forbidden term. It looks at the names together too, as the report lists them, because two names side by side can make a term.
- **The merge of the plan is the approval.** So only the maintainer merges a plan with this field.
- **Only the list in the lock counts**: the one in the `cycle.json` that the tag `cycle-NN-lock` holds. A move that a later commit adds, widens or rewords changes nothing, also not in a deviation that runs on that commit. The plan that takes the place of a late lock has to have the same list.
- When `from` and `to` are numbers, every number from the one to the other is approved, both included. Any other value is approved only when it is exactly `to`.
- No approved move adds a key to a mapping or removes one.
- One move past a cap that the list does not cover breaks the caps, also when it covers all the others.
- The gain and non-inferiority criteria stay as they are.
- The report shows every move of the list, also one that the candidate did not need, and all of them when the change caps were not checked.

### The caps of an engine release

The caps are those of the release in the lock. The engine publishes them in `scripts/check_parameter_caps.py`, and its wheel does not have them, so `src/open_evaluation/engine_caps.py` holds a copy for each release. A new engine release needs its caps copied there before a parameter set can be planned on it. Take them from the tag of that release, also when they did not change. Until then CI, `open-eval lock` and `open-eval score` refuse a plan with the rule `parameter-set` on that release.

### Example

```json
{
  "cycle": 2,
  "rule": "parameter-set",
  "candidate": {
    "kind": "parameters",
    "parameter_set": "v2",
    "parameters": {"default_rating": 3.1},
    "parameter_fingerprint": "0123456789abcdef",
    "built_on": {
      "engine_version": "1.2.0",
      "wheel_sha256": "38e4f0bbd3512075ed24e017697968b3e3760eae27834d22f452664a7b542ff8",
      "parameter_set": "v2",
      "parameter_fingerprint": "90cd033631e6dc04"
    }
  },
  "fitted_value": null,
  "standard_plan": false,
  "standard_plan_reason": null,
  "reason": "An example. The fingerprint above is not a real one."
}
```

## Monitoring the open window

Run `uv run open-eval monitor --records DIR` after each weekly count. On a Monday that also locks a cycle, run it after the lock. It needs no other option. It scores the locked release on the export that each count kept (`METHOD.md`, section 12), and handles every count that has no monitoring record yet, so a week that was forgotten is made up by the next run. The numbers are then the same as on the day itself, but only with the same version of this package: `monitor` uses the rules for eligible matches and for the metrics of the package that runs, and its record does not say which one that was. One run handles every locked cycle with the same engine, all by the rules of that one package. So finish the monitoring of a cycle before the first count of the next one, and once main has changed one of those rules, do it from a checkout of the older cycle's own tag `cycle-NN-lock`. When counts of two cycles with different rules already wait, one of the two gets the other's rules, and a record is final. Counts after the one that set the stopping date are not monitored.

- Everything it finds stays in the private records folder. The command shows only the counts, the checkpoints (100, 200 and 300 scored matches), whether an alarm went off, and the path of the record. Do not share the numbers in the record while the window is open. The report never shows them either.
- An alarm means "investigate". It stops nothing and decides nothing. Write what you found with `open-eval note` (see below). Until then `open-eval score` refuses to score the cycle. When the cycle ended without a result, the reports of later ones say what is recorded, until a report of a deviation of that cycle is on main, and do not wait for it.
- Monitor every count of a cycle before you score it. Once a run has written its report, monitoring leaves that cycle alone, and the report names each count that was not monitored.
- An export that was deleted cannot be monitored any more, and the record says so. When the folder `records/exports` is only away, for example because it was moved or not restored yet, the command stops and records nothing. The same goes for a folder `records/exports` that holds no folder of any export, when `open-eval delete-exports` has never recorded a deletion. A damaged `matches.csv` of a count that still waits for monitoring stops the command. Any kept file that is damaged stops `open-eval note` and `open-eval relock` for its cycle, and for every later cycle too when a score run used it. A damaged `run.json` in a run of a cycle that was declared ended also stops `score`, `lock`, `monitor` and `delete-exports` for every cycle, because it can hide a finished run. For the same reason, one of any other cycle without a result stops `score` for every later cycle. The message can then say only that the JSON is not valid: look in `scores/cycle-NN/run-*` of the cycles without a result, and put the right file back from the backup. For a kept file, put the right one back too. If there is none, delete the damaged kept file and leave its folder: the file then counts as deleted, also when it was the only export.
- When this version cannot read the export of a count, the command stops at that count and records nothing for it, because the count can have had the first look at a checkpoint. Newer code may read it later. If the export itself is wrong, so that no newer code will read it, there is one way on:
  1. Move the folder that the message names out of `records/exports`, and keep it. Leave an empty folder with the same name there. It shows that the exports are not away.
  2. Run `monitor`. It records that the export of this count was not kept, and goes on with the later counts. That record is final.
  3. Move the folder back in place of the empty one right after that, before any `note`, `relock`, `lock` or `score`. A lock or a score can need it, and while it is out, `note` and `relock` do not know the codes that only it holds.
- When the installed engine is not the one that a cycle locked, the command says so and does the other cycles. For that cycle, run it from a checkout of its tag `cycle-NN-lock` after `uv sync --locked`. If it refuses there too, the lock record is wrong. Correct it as described below.

## Recording a reason or a finding

`METHOD.md` asks for the reason of each deviation and for what the investigation of an alarm found. `open-eval note` records them:

```sh
uv run open-eval note --records DIR --repo . --cycle 1 --about missed-monday --date 2027-02-01 --text "The machine was down."
uv run open-eval note --records DIR --repo . --cycle 1 --about late-export --text "The export job started late."
uv run open-eval note --records DIR --repo . --cycle 1 --about missed-expiry --text "The daily job was off for a day."
uv run open-eval note --records DIR --repo . --cycle 1 --about alarm --checkpoint 100 --text "One league played with another scoring."
```

`--date` can be given more than once. The text is one line of printable ASCII, and **a report shows it to the public**. It cannot hold a code or a forbidden term, but no check knows a person's or a club's name, so leave those out. A code is known from the exports that are kept, so `records/exports` has to be there. When it is missing, the command refuses. It also refuses when that folder holds no folder of any export and no deletion was ever recorded. A finding must not repeat any figure of the monitoring record, because interim numbers stay private. The command refuses a decimal number, the usual forms of an exponent (4e-2), the sign % and every word for a percentage (percent, per cent, percentage, pct), with a number or without. It cannot see every figure ("4 in 100", "4.e-2" and "4 x 10^-2" pass), so say what you found in words. Nothing changes or removes a note. A later note on the same thing counts instead of the earlier one, for a missed Monday date by date. The reason of a missed Monday, a late export or a missed expiry run must not repeat such a figure either, and nothing checks it for one. Write the notes before the run of the score with `--submitter-check`: a reason that is missing by then is reported with "No reason is recorded", and a missing finding on an alarm stops the score.

## Correcting a lock record

A lock never changes. But its record can be wrong from the start, for example with the hash of another file (`METHOD.md`, section 14). `open-eval score` compares the record with the files and the engine that were locked, and refuses a wrong one. `open-eval relock` then corrects the record. It works on any day. A count that says that the installed engine is not the one of the lock, also at the tag of the lock, shows a wrong record too, and it is only possible until 10:00 UTC. Do not correct a lock while a lock or a score runs: a lock or a locked score stops with nothing pushed and has to be run again, and the report of a deviation can lack the correction.

1. Make a clean checkout of the lock: `git fetch --tags && git worktree add ../relock-01 cycle-01-lock`. Go to that folder and run `uv sync --locked`. Only the code of a lock can correct it.
2. Get the wheel of the locked release: the file whose sha256 is in `release.json` there. A lock with an `engine` candidate needs the candidate's wheel too.
3. Run `uv run open-eval relock --repo . --records DIR --cycle 1 --reason "TEXT" --release-wheel PATH`, and `--candidate-wheel PATH` if it is needed. The reason is one line of printable ASCII. It becomes public at once and cannot be changed later. It must hold no figure of the monitoring, and nothing checks for one. `records/exports` has to be there: a code that is only in an export is not known without it. When it is missing, the command refuses. It also refuses when that folder holds no folder of any export and no deletion was ever recorded.
4. Open the pull request that the command names. It adds one file, `lock-r1.md`. Merge the one of the lock itself first, and later corrections in the order of their numbers.

You give no value: the command works each one out from the locked files and engines, and says which ones it corrected. When nothing is wrong it refuses. It can correct the commit, the rule, the reason of a standard plan, the hashes of files and package, the locked release and the candidate. The dates, the window, the counts and the export of a lock cannot be corrected.

The original file and tag stay. The correction gets the tag `cycle-NN-lock-r1`, the next one `-r2` and so on, and from then on the last one is used. It never makes a new result: a result that is public stands. Each report of this cycle or a later one, by a run that starts after the correction, lists it with its reason. It gives the name of the file instead when a later check refuses the reason, and only the tag when it cannot use the correction of an earlier cycle.

If the command stops during or after its push, run it again. It finishes the correction that is on `origin`, or makes it again when the push did not arrive. Until then `count` and `monitor` use the record before it.

## Scoring a cycle

A cycle is scored once, from exactly what its lock fixed. This needs the lock of the next cycle, because that lock fixes the stopping date. Locked runs go in the order of the cycles. Cycles that were declared ended are skipped, and the last one before that was not declared ended has to be settled first: it needs its result on `origin`, or, when it can get none, the report of a deviation on main. A finished run whose result is not public stops every later cycle on the machine that has the run, however old its cycle is. Neither the report of a deviation nor an `ended.json` is enough then: run the score of that cycle again. **Do that at least a week before the export of the run is 18 months old.** Without that export the result can never be published, and then no later cycle can be scored without a change to the method. The command first asks GitHub when the lock was published, and refuses every run unless that was in time ("When a lock was published" above). It only asks nothing to finish the report of a result that is public already. A cycle that was declared ended gets no locked run any more. A deviation can still report on it, also without a failed run of the locked code, unless the lock was too late. Such a report is evidence only, so it does not have to wait for the cycles before it. The report also names each deviation of an earlier cycle that made its report and was never published ("A run that is not the locked one" below). The export is made at exactly 12:00 UTC on the export day (`METHOD.md`, section 2, "When a match is final"). The command refuses an earlier one. One after 12:00 can still be scored, but the report publishes it as a deviation.

1. Get the export: `matches.csv`, `window_counts.json` and `estimates.csv`, in a folder outside every checkout. Run `uv run open-eval validate --data DIR` on it. It says how many estimates there are, or that the file is missing. Add a missing file before step 3, because that run fixes the export. Without it the cycle is scored too, but its report has no comparison with the players' own estimates (`METHOD.md`, section 11). A file that breaks a rule stops the score before anything is logged. Export again then, or leave the file out.
2. Make a checkout of the lock, for example for cycle 1: `git fetch --tags && git worktree add ../score-01 cycle-01-lock`. Go to that folder and run `uv sync --locked`.
3. Run `uv run open-eval score --repo . --data DIR --records DIR --cycle 1`. An `engine` candidate also needs `--candidate-wheel`. This computes no result. It writes the matches per submitter to the private records folder and says where. It also names each count that `monitor` can still do, and each reason or finding that is not recorded, with the command for it.
4. Look at that list (`METHOD.md`, section 13). Then run the same command with `--submitter-check nothing-found` or `--submitter-check found`. The command refuses this answer when no run wrote the list for the same `matches.csv`. A deviation on another export needs a look of its own, with the same `--deviation`.
5. The command computes everything, then pushes a branch `score/cycle-NN` and a tag `cycle-NN-score` together, with `score.json` only. **From that moment the result counts**, a ship included, and it cannot be taken back.
6. The report is on the local branch `score/cycle-NN`. Read it through. The command prints how to read it, push it and open its pull request, with `Refs #9` in the description. The other files must keep the hashes that `score.json` names, but the words of `report.md` can still change. To change them, edit `report.md` in a worktree of that branch, as "The PDF of the report" below says. Where the report says "No reason is recorded", such an edit can still give the reason. CI checks the edited text for forbidden terms only. The next step also checks it for codes of players, matches, events, clubs and submitters, so do not push an edit before it.
7. Make the PDF after the last edit of `report.md`, as the next section says. Commit it on the same branch before you push, so that it goes in the same pull request.

After a ship, move the pin and `release.json` to it in a pull request of its own. No cycle is scored until that pull request is merged.

### The entry for the engine's changelog

The engine lists its parameter sets in its `PARAMETERS.md`. `uv run open-eval changelog --repo . --cycle N` prints a scored cycle in the form of an entry there: the reason, the values, the data, the rule and its result, the rating shifts, the fingerprints and the evidence. It prints one for every outcome, and its first sentence says whether the candidate ships. Only a ship is an entry of a released set. The engine names the set, so the heading is the cycle.

The command reads public files only, writes nothing, and works in any clone: `score.json` from the tag `cycle-NN-score`, the plan and `lock.md` from the lock that it names, and `rating-shifts.csv` and `change-caps.csv` from the commit that is checked out. Those two have to have the hashes that `score.json` names. So run `git fetch --tags` first, and take main once the report is merged, or the branch `score/cycle-NN` before that. On `origin` that branch has only `score.json` until the report is pushed to it, so until then the entry can only be made on the machine that made the score.

### The PDF of the report

`open-eval score` does not make `report.pdf`, because the words of `report.md` can still change. Make it on the machine with the private records that the score used, while the export of the score is still kept. Without the run or its export nobody can know which codes to look for, and the command refuses.

The branch of a report is built on main, so a checkout of it can hold newer code than the lock. Stay in the checkout that made the score, and give the branch a worktree of its own. Then the code and the versions of the lock make the PDF. For cycle 1:

1. In the checkout that made the score, run `git worktree add ../report-01 score/cycle-01`.
2. Edit `../report-01/cycles/01/report.md` when its words have to change.
3. Still in the first checkout, run `uv run open-eval pdf --repo ../report-01 --records DIR --cycle 1`. The command writes `report.pdf` beside `report.md` and changes no other file.
4. Look at each page. Then run the commit command that was printed. It commits `report.md` and `report.pdf` together in `../report-01`.

For a deviation, take the branch `score/cycle-NN-deviation-K` and add `--deviation K`.

After another edit of `report.md`, run steps 3 and 4 again. Once it is on main, it cannot change any more.

The command checks `report.md`, its figures and the PDF for forbidden terms and for the codes of the kept exports. It reads the PDF back, and its words have to be those of `report.md` and the figures. When a check fails, it writes nothing, and a PDF that is there already stays as it is. It takes only the forms that "What a report is written in" below names, and gives the number of the first line with another one. A mark that is only text needs a backslash, as in `k\_min`.

The same report gives the same bytes, but only with the same versions of typst and matplotlib. The `uv.lock` of the checkout that runs the command fixes them.

### When something goes wrong

- **The push failed, or its end is not known.** Run the same command again. If the result did not reach `origin`, it computes the same numbers from the same export and tries again. If it did, it only finishes the report branch.
- **The command stopped after the push.** Run it again on the same machine. It computes nothing and finishes the report branch.
- **"Another run of cycle N was logged", or "ended".** Another run started or ended on this machine meanwhile, in another checkout for example. Nothing was pushed. Run the same command again: the new report names that run.
- **"A run of cycle N made its report, or its records became unreadable".** That is a run of another cycle, and somebody can read its running totals by longest break, which do not have this cycle. Nothing was pushed. Run the same command again: when the result of that run is not public by then, the new report has no running totals and says why.
- **A note or a monitoring record of the cycle that is scored was written while the command ran.** Nothing was pushed. Run the same command again: the new report has it. A finding on an earlier cycle that ended without a result stops nothing. This report can lack it, and the next one gives it, as long as that cycle has no public report of its own.
- **"Main, a cycle's tag or a score branch moved on origin", or "it is now another day in UTC".** Something merged while the command ran, or it ran past midnight UTC. Nothing was pushed. Run the same command again.
- **"cycles/NN/ended.json came onto main while this run computed".** The cycle was declared ended meanwhile. The run wrote no report, and the cycle gets no result any more.
- **"There is a branch score/cycle-NN"**, and the cycle has no result. See what is on that branch, then delete it.
- **"Cycle N already has its result."** Another machine published it, or this one did and its report is on main. A further run needs `--deviation`.
- **The export changed.** A locked run needs the export of the cycle's first logged run. A refused run and a look for a deviation do not count as that run, so after a refusal a corrected export is still possible, until a deviation has run. The records folder keeps that export, and the message names its files. Put them in a folder under their first names.

### A run that is not the locked one

`--deviation "the reason"` runs the cycle on something else than its lock fixed, or runs it again after its result. The reason is public. It cannot hold a forbidden term, or a code of any export that a run of this cycle or an earlier one read. When a plain word is refused as a code, use another word. After a declaration that the cycle ended, it needs nothing more, but it takes only the export that the locked code read, if there is one. Before the cycle has a result or a declaration, such a run is only possible when a run of the locked code has failed on the same files of the export with the same contents, with or without `estimates.csv` as in that run, and with a known cause (`METHOD.md`, section 14). So run the locked code first on that export, at the tag `cycle-NN-lock` and without `--deviation`. These count, when they are in the private log of the same machine:

- a locked run that started, and that an error ended before its report. Its folder has a `failure.txt` with the kind of the error
- a locked run that was refused because the locked code cannot read the export, or cannot make every part of the candidate's report. It is logged with the kind `refused` and the cause in `refusal`

A run that wrote its report and failed later, for example at the push, does not count: repeat it. Repeat a run too that you stopped, or that ended without a `failure.txt` because the system killed it. A mistake that you can correct does not count either, such as a missing wheel, a wrong option, a cut-off `window_counts.json`, or files that do not belong together or are for another window or time. The report says which run failed and why.

Two more rules keep the numbers of a deviation from choosing the export of the result:

- once the locked code has listed the submitters or has started on one export, no deviation runs on another export before the result
- after a deviation, a locked run is possible on the same export only. It is the result, and its report names the deviation, its reason, and that it came before the result

Its report is on a local branch `score/cycle-NN-deviation-K`, nothing is pushed, and its first lines say what differs. A deviation that made its report cannot disappear. Until that report is on main, every report of a later cycle that is made on this machine names the deviation with its cycle, its number and its time, and says that its report is not public. It gives no figure and no reason.

`METHOD.md`, section 14, has both results of such a cycle published. When the two are not built on exactly the same matches, a reader who has both can work out the results of a few matches, or even of one. So the command compares the matches behind every result with those of the cycle's reports that are finished at that moment. Those behind the comparison with the players' own estimates are compared only with a report that shows a share of it too. When any of them differ, or when a report cannot be compared, for example because another machine made it, the command prints a warning and the report has it at its top. **Then ask the maintainer before you publish the second report.** Two runs that end at the same time can miss each other: when a deviation finishes while a locked run is ending, each may have been compared before the other's report was there, and then neither has the warning. So when two runs of a cycle overlapped, ask the maintainer as if the warning were there. The warning does not hide anything: both reports still show all their results. The lists that are compared are in the private `published-sets.json` of each run and never leave the records folder.

### The format of `score.json`

| Field | What it holds |
| --- | --- |
| `format`, `cycle` | `1`, and the cycle's number |
| `lock_commit` | The commit of the tag `cycle-NN-lock` |
| `decided_at` | When the result was made, in UTC, just before its push |
| `data_version`, `matches_sha256` | The export that was scored |
| `scored_matches` | How many matches of side-out doubles were scored |
| `criteria` | One entry for each criterion of the cycle's rule, in the order of the report: `name`, `passed`, and the `brier` and `log_loss` intervals that it was decided on, with `bar`, `estimate`, `low` and `high`. They are `null` when the matches that both sides predicted are on fewer than 30 dates. On 4 to 29 dates the intervals still decided, and `numbers_withheld` is there. On 3 dates or fewer there is no interval, and `gain` and `non_inferiority` are then not passed. `non_inferiority` uses only the Brier score, so its `log_loss` is always `null`. The other criteria use no interval, so both of theirs are always `null`. Differences are the locked release minus the candidate. `passed` is `null` when no change caps applied. For the change caps it is `true` in two cases: the candidate stayed within them, or it moved past them only by approved moves. The sentence in the report says which. Empty for the rule `none`, and when the outcome is `too_few_matches` |
| `outcome` | `no_candidate`, `too_few_matches` (the candidate was not tested, because fewer than 20 matches were scored or predicted by both sides, or because the locked release called nearly all of the scored matches even), `does_not_ship`, `superseded`, `evidence` or `ships` |
| `locked_release` | The four fields of `release.json` at the lock |
| `ship` | The same four fields of the release that ships, or `null` |
| `candidate_predictions_sha256` | The hash of the private file with the candidate's predictions, or `null` without a candidate or when it was not tested |
| `files` | The sha256 of each file of the report, as the command wrote it. With fewer than 20 scored matches of side-out doubles, or with `nearly_all_even`, that is only `report.md`, which then has the chain counts and the counts of the other groups too |
| `nearly_all_even` | Only there when the locked release called all but 1 to 19 of the scored matches even (`METHOD.md`, section 3), and then `true`. The report then has no result, although 20 or more matches were scored. `criteria` is empty, and `outcome` is `no_candidate` or `too_few_matches` |
| `numbers_withheld` | Only there when the candidate was judged on numbers that the report does not give (`METHOD.md`, section 7), and then `true`. Either the candidate gets counts only, or the matches that both sides predicted are on 4 to 29 dates and only the ends of the intervals are withheld. The criteria have no intervals then, so nobody can check `passed` from this file |
| `rating_gap` | Only there when the report has the comparison with the players' own estimates (`METHOD.md`, section 11), and then its result: `not enough data`, `the calculations disagree`, `above the range`, `below the range` or `no large miss found`. Later reports read here whether two reports in a row reopen the decision |

### The format of `window_counts.json`

A scoring export writes this file beside `matches.csv`. It holds counts only.

| Field | What it holds |
| --- | --- |
| `format` | `1` |
| `exported_at` | When the export was made, with its UTC offset |
| `matches_sha256` | The hash of the `matches.csv` beside it |
| `withheld_sha256` | Always `null`. No export has a `withheld.csv`, and one that names its hash is refused |
| `window_start`, `stopping_date` | The window that the counts are for |
| `unconfirmed_window_matches` | Chains that nobody ever confirmed: `state`, `submitted_via` (`user` or `app`), `has_event`, `chains` |
| `corrected_window_chains` | Chains that were corrected at least once and do count |
| `disputed_window_chains` | Chains that had a dispute and do not count: `state`, `chains` |
| `expiry_runs` | The times of the daily expiry job's runs in the 48 hours before the export |
| `overdue_window_matches` | Matches of the window that a run of that job would have settled |
| `withheld_window_chains` | The withheld chains of the window: `state`, `chains`, each state once |

### What a report is written in

`report.md` uses a small part of Markdown, so that other tools can read it: headings from `#` to `###`, paragraphs, lists with `- `, tables with `|`, images on a line of their own, and bold and code inside a line. Text from a plan or from a deviation's reason is put on one line and escaped, so it can only be text. An address in it is broken with a space, and `@` becomes `(at)`.

### The numbers of singles and rally matches

`groups.csv` has the counts of the four groups of `METHOD.md`, section 3, and the numbers of each group of singles or rally matches that can have them by the rules of that section. Its columns are `run`, `group`, `row`, `settings`, `note`, `kind`, `measure`, `matches`, `value`, `two_way_low`, `two_way_high`, `by_date_low`, `by_date_high` and `hidden`.

- `kind` is `count`, `score` or `row minus locked release`. A `count` has only its `measure` (`in_window`, `eligible`, `scored` or `history_eligible`) and its number in `matches`.
- `measure` is otherwise a metric, or `mean_favourite_chance`: the mean chance that the locked release gave its favourite.
- `hidden` says `withheld` when a number would give the results of 1 to 19 matches together with the others of the report, or when the matches that the engine's defaults predicted cannot have a table of their own, or when nearly all calls of these defaults were even, or nearly all their chances or expected shares of the points were equal to those of the locked release (`METHOD.md`, section 7). The report gives the reason. When these defaults predicted none of the group's matches, their rows have 0 in `matches`, and `value` and `hidden` are empty.
- The numbers of side-out doubles are in the other files, and here are only its counts.

### The parts for a candidate

A cycle with a candidate also needs a summary of the rating shifts and results by match type, club and rating band. A parameter set needs the check of the change caps too. This package makes all three. The candidate `team-weight` has a part of its own after them, on lopsided teams. No rule asks for that one. Only code in this repository that gives no ratings has to wait: CI refuses a plan with it, and a locked cycle that has it gets no locked result. The same would go for a part that has no builder. Each part is a function that takes the cycle's data and gives a `Section`, registered in `src/open_evaluation/candidate_sections.py`: in `BUILDERS` when a rule asks for the part, and in `OWN_BUILDERS` under the name of the candidate when it is that one's own.

- No part is made with fewer than 20 scored matches of side-out doubles, or when the locked release called nearly all of them even. The check of the change caps is not made for a candidate that is not tested either.
- The check of the change caps gives `caps`: `"within"`, `"none"` when no caps applied, or `"broken"` for every candidate that goes past a cap. With `"broken"` it gives all moves past a cap in `moves`, each a `CapMove` of `src/open_evaluation/change_caps.py`. It names a setting as `approved_moves` does. The values have the form of `Config.to_dict()`: the old one is that of the release, or for code in this repository the one at which the code repeats it, and the new one is the candidate's. A mapping that gets or loses a key is one move of the whole mapping. The part does not look at `approved_moves`, and its text does not say what follows from a move: this package compares the moves with the list, adds the table and sets the result. A part that says `"approved"` itself is refused, and so is one that gives no moves with `"broken"` when the plan has approved moves.
- The summary of the rating shifts gives `rating-shifts.csv`: `format`, `measure` (`change` with its direction, or `size` without it), `players`, `q1`, `median`, `q3`, `one_side_only` (how many players only one side rates) and `hidden`. The numbers have four decimals, as in the report, because more digits could be the exact change of one player. With fewer than 20 players rated by both sides, `hidden` says `fewer than 20` and every number of the row is empty. The largest movers are in `rating-movers.csv`, in the private folder of the run only. It holds codes, and it goes with the export.
- The check of the change caps gives `change-caps.csv`, with one row for each setting that the candidate moves: `setting`, `cap`, `from`, `to` and `within_cap` (`yes`, `no`, or `no caps` when the release has none). The values are JSON in ASCII, with escapes for every other character, so each can be read back exactly. The table does not say what was approved, because the plan does.
- The results by match type, club and rating band give `segments.csv`, with one row for each number: `kind` (`match_type`, `club` or `rating_band`), `segment`, `from` and `to` (the bin, empty for the whole segment), `side` (`locked` or `candidate`, empty for what happened), `measure`, `matches`, `value`, `two_way_low`, `two_way_high`, `by_date_low`, `by_date_high` and `hidden`. For a whole segment `measure` is `favourite_won`, `favourite_chance` or `brier`, and for a bin it is `observed` (the share that team A won) or `predicted`. For both sides a match is in the bin of the locked release's chance. An empty bin has no row.
- `hidden` says why a row has a count and no number: `fewer than 20`, `fewer than 50 matches or 20 players` (only for `other clubs` and `no club`) or `withheld`, when the number would give the results of 1 to 19 matches together with the others of the report. `src/open_evaluation/segment_groups.py` decides that, and who won never changes it.
- The tables are on the scored matches that both sides predicted. When the candidate gets counts only, they are on all scored matches and have the locked release alone. A club has a row of its own, and its rank, by all its scored matches and by the different players in those. Its count in the table can be lower, because it is of the matches that both predicted. The names of the clubs are `Club 1`, `Club 2` and so on, and no file that a score writes says which club that is, also not a private one.
- The part on lopsided teams gives `lopsided-teams.csv`: `kind`, `from` and `to` (the bin, with no end for the last one), `side`, `measure`, `matches`, `value`, `two_way_low`, `two_way_high`, `by_date_low`, `by_date_high` and `hidden`. The rows of `kind` `bin` have the mean `residual` of a side (`locked` or `candidate`): the lopsided team's share of the points minus the expected one. An empty bin keeps its rows, with 0 matches. `equal_gaps` is a count only. The two rows of `fit` have the weight `w`: of the `plan`, which has no other number there, and `repeated` on the matches of the scoring export up to the plan's cutoff. The plan's value is rounded to 0.01, and the repeated one is not.
- In that file `hidden` says `fewer than 20`, `withheld` or `counts only` for a bin. For the repeated fit it says `fewer than 400 matches`, `no weight`, `end of the grid`, `too few dates`, `could not be repeated`, or `cutoff in the window` when the plan's cutoff is not before the window. `too few dates` means 3 or fewer, where no fit is shown. `fewer than 30 dates` means that the fit is there and the ends of its intervals are withheld. The bins are the last numbers of a report to be shown: `src/open_evaluation/lopsided_teams.py` compares them with every share of the points that the report has, and nothing else gives way to them. A new number that is made from the points of the matches has to be added there. The exception is the comparison with the players' own estimates: its main share and its check are not compared. Neither is a sum with the factors 1 and -1, both need the private estimates and are shown as whole percentages, and `METHOD.md`, section 11, accepts what is left.
- In every CSV file of a report `two_way_low`, `two_way_high`, `by_date_low` and `by_date_high` are empty when the matches of the row are on fewer than 30 dates (`METHOD.md`, section 7). This rule takes out only the ends, never the value or the count.
- None of these tables has a column `run`, because each compares the candidate with one release only: the locked one, or in a deviation on another release the one that ran.
- A part with results by match leaves out every number of a system that `counts_only` in `src/open_evaluation/withheld.py` names, and those of the locked release on the matches that only this system's row or comparison is made of. It also leaves out the accuracy and the favourite-side bias of a system that `favourites_hidden` in the same file names. No sum of its tables with the others may leave 1 to 19 matches.

## What later code must keep

A cycle is scored by the code of its own lock. That code also reads files that newer code writes, and a field or a word that it does not know stops it. So once a cycle has locked, these can never change:

- the text of `lock.md` and the fields of the private `lock.json`, because a cycle is scored with the lock of the next one
- the text of `lock-r1.md` and so on and the fields of its private record, because the locked code reads the corrections of the cycles around its own
- the fields of the private count records, because newer code can write the last counts of a window that is still open
- the fields of `release.json`, `score.json` and `window_counts.json`, and the columns and allowed values of `matches.csv`, because the locked code reads the release on main, the results of other cycles and the newest export. The words of `outcome` and of `rating_gap` are fixed too
- the columns and the rules of `estimates.csv`, because the locked code refuses a file that breaks one, and the name `estimates-` with 12 hex digits and `.csv` that it has beside its export in the records folder, because the deletion goes by it
- the columns of `rating-shifts.csv` and `change-caps.csv`, the JSON of the values and the words `yes`, `no`, `no caps` and `fewer than 20`, because `open-eval changelog` reads the files of old cycles
- the fields of the private `run.json` of a score run, because a later deviation on newer code reads the runs of the locked code, and the locked code reads those of a deviation. The names `failure.txt`, `report/report.md` and `published-sets.json` in its folder stay too, because other versions go by them
- the private `break-totals.json` of a locked run, because the code of every other cycle adds these records up for the running totals by longest break, also that of an earlier cycle that is scored late:
  - its name, its fields and the names of the eight groups in it. `run` is the number of the locked run. `batches` has the waiting matches that joined a total in this report, each as a group and the cycles that they are of. Later code takes them as they are and never decides again what has joined, because that total is public
  - `sha256`, which is that of the same file with an empty text in this field. So the form of the JSON cannot change either
  - the range of the factors, 0 to 2147483646
  - the number 20 for the reading (`LEAST_IN_A_RECORD`): a cycle with 20 or more scored matches needs a record, unless its `score.json` has `nearly_all_even`, and a shown group and a batch have at least 20 matches. It stays when the smallest table of a report changes. Then new code still has to write records that this rule accepts
- the fields of the private monitoring records and notes, because newer code can write those of a cycle that is locked but not scored yet. The kinds of `--about` are fixed too: the locked code refuses a note of a kind that it does not know
- the two fields of `ended.json` and the reason `locked late`, because the locked code reads the declarations of all cycles
- the name and the fields of `label-changes/NN.json`, because the report of a later deviation reads the records that an old cycle locked with
- the fields of the private deletion records and the names of their three rules, because the locked code reads them to tell a deleted export from a missing one

`tests/test_fixed_forms.py` holds the exact text of `lock.md` and of the private records. `tests/test_fixed_corrections.py`, `tests/test_fixed_monitoring.py` and `tests/test_fixed_notes.py` hold those of a correction, a monitoring record and a note. `tests/test_deletions.py` holds that of a deletion, and `tests/test_fixed_breaks.py` that of the sums by longest break.

The locked code uses the last correction of a lock (the tag with the highest number, `cycle-NN-lock-r1` and so on) when every correction of it is right: no number is missing, each commit only adds its own file to the one before, and each private record gives its public file again. If one is not, the locked code refuses to score that cycle and the one before it. For the previous cycle such a correction stops nothing: the report says that the original record was compared.

## An engine release after evidence

When the outcome is `evidence`, a published engine release that repeats the candidate's predictions can ship without a new cycle.

1. Open a pull request that moves the pin, `uv.lock` and `release.json` to the release, and that copies the change caps of the release into `src/open_evaluation/engine_caps.py` ("The caps of an engine release" above). It also does step 4 of "After a ship" in `RUNBOOK.md`, for the candidate `team-weight`. The report of the cycle has to be on main before it, or in the same pull request.
2. In a clean checkout of it, run `uv sync --locked` and `uv run open-eval check-engine-release --repo . --records DIR --cycle N`, on the machine with the records of the locked run.
3. If every expected share and win probability agrees within 1e-12, the command writes `cycles/NN/engine-release.json`. Commit it in the same pull request. If not, it writes nothing and exits with 1, and the release can only be the candidate of a later cycle. The check is made within 90 days of the day on which the last report of the cycle came onto main, also when a run on that export came later. After that the command refuses, and the release can only be such a candidate too.
4. Run the `cycles` job again just before the merge. A ship that was decided since its last run stops this pull request, and a new tag does not start the job by itself.

`engine-release.json` holds `format` (`1`), `cycle`, `release` (the four fields of `release.json`), `score_commit` (the commit of the tag `cycle-NN-score`), `data_version`, `matches` (how many matches both sides predicted) and `largest_difference`.

## An engine release that changes only a label

Reliability and `established` are labels, and no rating or prediction is made from them. A published engine release that changes nothing else can ship without a cycle (`METHOD.md`, section 9).

1. Open a pull request that moves the pin, `uv.lock` and `release.json` to the release. It also does steps 2 to 4 of "After a ship" in `RUNBOOK.md`, apart from the copy of the four fields: here they are those of the new release.
2. Get the wheel of the release that `release.json` on main names. `uv.lock` on main has its address on the package index.
3. In a clean checkout of the pull request, run `uv sync --locked` and `uv run open-eval check-label-change --repo . --records DIR --current-wheel PATH --reason "TEXT"`, on the machine with the records. The reason is one line of plain text, and it becomes public.
4. If both engines give exactly the same, the command writes `label-changes/NN.json`. Commit it in the same pull request. If anything differs, it writes nothing and exits with 1. It then says in how many matches, and the release can only be the candidate of a cycle.
5. Bring the branch up to date with main and run the `cycles` job again just before the merge. A cycle that locked with a candidate, or a ship that was decided, since its last run stops this pull request, and a new tag does not start the job by itself.

The command compares, without any tolerance, the rating and the RD of every player after every match, which matches count, which are predicted, and both predictions of each. It also compares the RD 0, 90 and 400 days after the last match, as the engine shows it, to 4 places, because nothing else shows how the RD of a player who never returns grows. It does this on made-up matches, which `src/open_evaluation/label_matches.py` gives, and on the newest export that is still held: the one that a count or a lock read last, or that was made last for a score run, by the `exported_at` of its counts. When a score run reads it says nothing about its age. Only when no count or lock read an export and its `exported_at` cannot be read, the first run gives its time. One without matches is passed over. Without any export it says so, and compares the made-up matches only.

On the made-up matches, each setting of the engine that can move a rating or a prediction shows when it changes. `tests/test_label_settings.py` moves each one by itself, a number to both sides, by a small step and as far as it can still show. It lists the settings that show no difference, with the reason: they only decide a label, only tell the platform how often to replay, or are for imported ratings or for mixed, men's and women's doubles, which no `matches.csv` holds. An engine with a new setting fails this test until the setting is covered or listed.

What remains: a limit on the rating gap of 8.0 or more shows nothing, because no two ratings are further apart. Values between the ones that the test tries, and two settings that change together, are not tried. And a release that changes the code of the engine, not a setting, shows only if a made-up match or the export takes that path.

Nothing stops a merge that ends the way of a candidate whose score has the outcome `evidence`, whether its report is on main yet or not: that candidate can then no longer ship through "An engine release after evidence", and is retested (`METHOD.md`, section 9). If it is to ship, merge its engine release first. The label release is then compared with that one, so it has to contain the candidate's change too. A merged plan with a candidate, for a cycle that has not locked, becomes stale with a label change, as after a ship.

The command refuses, and writes nothing, while a decided ship waits for its pin, or while a locked cycle with a candidate has neither its result nor an `ended.json` on main. It also refuses when the current engine cannot run the code of this package. Then the release can only be a candidate too.

**CI does not make the comparison again**, because it has neither the export nor the old wheel. It checks the form of the record, both releases, the made-up matches and what can hold the merge up. So whoever merges trusts the person who ran the command, as with `engine-release.json`.

`label-changes/NN.json` holds:

- `format` (`1`) and `number`, that of the file
- `release` and `replaces`: the four fields of `release.json`, of the new release and of the one that was current
- `reason`
- `made_up`: `sha256` of the made-up `matches.csv`, `matches`, `players`, and `predicted`, how many matches both engines predicted
- `export`: `data_version`, `matches`, `players` and `predicted` of the export, or `null` when none with matches was held

The report of the first cycle that locks with the change names it with its reason. When that cycle ends without a public report, the next report names it.

## The exports that are kept

`open-eval exports --records DIR --repo .` lists each export in the private records folder, with every count, lock, score run and fitted value that names it. An export that a count names is also needed while `open-eval monitor` still has to handle that count, and for longer when the count set the stopping date or reached a checkpoint (see below). It handles none after the one that set the stopping date, and none of a cycle whose report is written. `open-eval exports` deletes nothing, and it does not say that an export can be deleted. `open-eval delete-exports` does (see below). Two kinds are needed to finish a cycle: the export that it locked on, and every export that a logged run of `score` for it has read. When one of them is missing and no deletion of it was recorded, `score` stops. When `delete-exports` recorded the deletion, `score` can go on. Without the export of the lock, the report says that the changes to the history were not counted. A locked run still takes only the files of the cycle's first logged run, so once they are deleted it needs another copy of exactly those. A refused run and a look for a deviation do not count as that run. `check-engine-release` needs the scoring export of its cycle. The report of a cycle also says how many matches of every earlier window no longer count, and how many count only now, since the scoring export of the previous cycle. When cycles before it ended without any report, each window is compared since the export of the last public report that covered it, or since its own export. For a cycle with only reports of deviations, that is the export of the last deviation on main. When such an export is gone, or this version cannot read it, a later one stands for it, and the report says which changes were not compared. Without any, it can only say that the window was not compared. The same goes for a window whose lock record is gone.

`records/exports` is an ordinary folder inside the records folder. `delete-exports` refuses a link in its place.

### Deleting the exports that are due

`METHOD.md`, section 14, says how long an export is kept. Run this in the weekly session, after `count`, `lock` and `monitor`:

```
uv run open-eval delete-exports --records DIR --repo .
```

It changes nothing. It first prints the UTC date that it goes by. Check it, because a clock that is ahead makes exports due too early. Then it says which `origin` it went by, without user, password, query or fragment, and the commit of its main. Check that too: a fork with the same lock tags and an old main has fewer plans, so an export that a merged plan names can look due, and no check can tell. A token that is a plain part of the path of an address is not recognised. Then it lists each export that is due with the rule and its files, and each one that stays with the reason. Read the list, and then run it again with `--delete`. **A deletion is final.** Do not run another `open-eval` command meanwhile. The command reads the records again before each deletion, and stops when they changed, but it cannot see one that starts at that very moment.

- `next-count`: a weekly export that nothing else uses goes at the next count.
- `after-report`: any other goes once each cycle that used it has its result with `report.md` on main, or is declared ended. It goes from the 91st day after the last report of the cycle came onto main, after its `ended.json` did, or after the last run of the cycle on that export, whichever was latest. The report of a deviation alone starts no days. The scoring export of a cycle is also used by the next one whose lock was not declared late. For a cycle with only reports of deviations, those are the exports of all its deviations whose report is on main. A report compares each earlier window since the newest export that a public report on it was made from, and never with one that was made after its own export. For a cycle with a result, only the export of the result counts, not that of a deviation beside it. When that export is gone, the report says what was not compared.
- A weekly export goes by `after-report`, and not by `next-count`, when its count set the stopping date of its cycle or was the first to reach a checkpoint of `monitor`. The same goes when the records cannot show whether it reached one: `monitor` left the count alone because the report was written, it did not find the export, or its record is missing or not one that it can have made. A count after the one that set the stopping date is not looked at in this way, because `monitor` never handles one. Its export goes by `next-count`, unless someone put a record there by hand that names a checkpoint. The list names the count and the reason.
- `eighteen-months`: none is kept longer than 18 months, even when a rule could still use it. An export that would pass that limit before the next weekly session goes in this one. Nothing holds it, `--keep` included. For a scoring export the time runs from `exported_at`. For any other it runs from the day on which a count or a lock first read it, or from the date of its oldest file when no record names it. So read an export on the day on which it is made. A scoring export that went at 18 months and is read again goes again at the next session, because its `exported_at` stays the same. For any other export that is read again after its deletion, the 18 months start anew on that day.

With the export goes all that was made from it and holds a code: the `history.csv` of its lock, and the files of its score runs, except `run.json`, `failure.txt`, `break-totals.json` and the report. `break-totals.json` holds counts and sums by longest break and no code. Keep it: while the one of any other cycle with a result is missing or damaged, a report has no running totals and names that cycle. Then put it back from the encrypted backup. A record that was never written, or that is lost without a backup, means no totals in any later report, and nothing can make it again. Never delete a published result to score its cycle again: the totals of both could then be compared, and that can give away the results of a few matches. Each deletion is written to `records/deletions/` first. If the command stops halfway, run it again. It names the exports that did go, whose other copies have to be deleted by hand. A process that was killed cannot do that, and the next run does not name what is gone already. `records/deletions/` has a file for each, and `uv run open-eval exports --records DIR` lists those that a record names.

- Add `--keep DATA_VERSION` for a weekly export that you are fitting a value on, until the plan that names it is on main. It can be given more than once.
- When `monitor` still has to handle a count, the command keeps the export, names the count and ends with an error, also when something else holds the export. The others are still handled. Run `monitor`, and then this again. It does not name the newest count.
- It also ends with an error, after it has handled the others, when it finds files that no record can date: the history of a lock that stopped at once, a folder of an export without its `matches.csv`, a folder of a run without its `run.json`, or a name that this package never gives, such as a copy: in the records folder itself, in `exports`, `locks` or `scores`, in the folder of a lock, or in that of a cycle's runs. It names the folder and says what to do. Run the lock again when its history is what is left. Put a missing `run.json` back from the encrypted backup. Give a file or folder with an unknown name its right name, or move it out of the records folder. Delete by hand only what you have looked at and do not need.
- Once the next cycle is locked, a cycle without any count is accepted only when it is declared `locked late`. Any other missing count is a lost record, and the command refuses.
- A scoring export whose `window_counts.json` or `estimates.csv` no logged run names stays until 18 months, because the record of a run may be missing. The estimates are deleted with their export.
- It refuses, and deletes nothing, when it cannot be sure: `origin` cannot be reached or is another repository than the one of these records, the checkout lacks a lock tag (`git fetch --tags`) or is a shallow one, a record or a plan cannot be read, or a part of the records folder may be away. The message says what to do. One sign of that is a folder of a cycle in `counts`, `monitoring`, `scores`, `notes` or `corrections`, even an empty one, without a finished lock of that cycle, because each command that makes one needs the lock first. The message names the folder and says what to do: run `open-eval lock` again when the lock is only unfinished, or else put the lock back from the encrypted backup. If that cycle never locked, move the folder out of the records folder. A `lock.md` or `lock-rN.md` of that cycle or a later one on main proves that it did lock, and then the command refuses even when nothing of the cycle is left.
- An export that is missing counts as deleted by hand as long as `records/exports` is there and holds the folder of any export, or a deletion of any export was ever recorded. So when you take exports out by hand before the first recorded deletion, leave an empty folder of one of them.
- When `monitor` has a record of a count and the record of the count itself is missing, the command refuses and deletes nothing, not even files past 18 months. It names the day, the cycle and the folder. Put `counts/cycle-NN/YYYY-MM-DD.json` back from the encrypted backup, and run it again. Without a good copy it goes on refusing. Then delete by hand what is past its limit, as in the next point.
- When a record is damaged and no good copy is left, the command goes on refusing, because it cannot know what that record needs. Then delete by hand what is past its limit: the folder of the export, and the files made from it that are named above. The same goes for the time until a day that a wrong clock put in a record. A folder of an unfinished lock with a damaged `lock.json` can be deleted by hand when `origin` has no tag of that lock and `main` has no `lock.md` of that cycle.
- **Delete the same exports by hand** in the folders that they came in and in the encrypted backup. The command names them, and it cannot reach those copies.

## The check of a pull request

CI runs `open-eval check-cycles` on each pull request. It fails when:

- an `ended.json` is not valid, is for a cycle that has not locked or has its result, or is on main and changes or goes away
- a new `ended.json` does not agree with the time that GitHub shows for the lock, or says `locked late` while GitHub gives no clear answer. With another reason and no clear answer, the check passes with a `WARNING` at its end
- a folder has one of the two plan files without the other, or a file is outside `README.md` and the numbered folders
- a `cycle.json` is not valid, or has another number than its folder
- the plan of a cycle that has not locked has a `reason`, or an approved move, with text in the form of a code, also in the name of its setting. Reword it: `lock` refuses it too
- the plan of a cycle that has not locked has an approved move for something that is not a single setting, or with a `from` that is not where the candidate starts, unless the plan is stale. The start is the value in the locked release, `null` for a setting that only an `engine` candidate has, and the value at which the code repeats the release for a setting of an `in_repository` candidate. `lock` and `score` refuse it too. CI takes any new name for an `engine` candidate, and the lock finds one that its engine does not have
- the plan of a cycle that has not locked has the rule `parameter-set` on a release without a copy of its change caps, unless the plan is stale. `lock` and `score` refuse it too
- `--candidate-wheel` gives a wheel that is not the one in the plan, or whose settings cannot be read, or no plan that waits for its lock has an `engine` candidate. CI does not use this option
- the plan of a cycle that has not locked has a candidate in this repository with a setting that has to be fitted, and a `fitted_value` that is missing or does not match it, unless the plan is stale. `lock` and `score` refuse it too. No check tests how old the export of the fit is
- the plan of a cycle that has not locked has a candidate in this repository that is on hold, unless the plan is stale. `lock` refuses it too
- the plan of a cycle that has not locked has a candidate in this repository with a setting that its code refuses, or whose code does not know the engine in `release.json`, unless the plan is stale. `lock` and `score` refuse it too
- the plan of a cycle that has not locked names a package source, a candidate or a fingerprint that this repository does not have, unless the plan is stale. The wheel, version and fingerprint of an `engine` candidate are checked only at the lock, because CI does not have the wheel
- `plan.md`, `cycle.json` or `lock.md` of a locked cycle is not the file that the cycle's tag holds
- there is a `lock.md` for a cycle with no tag
- there is a `lock-r1.md` (or a later one) without the tag of that correction, it is not the file that the tag holds, or one that is on main changes or goes away
- the plan of a cycle that has not locked has a candidate in this repository whose code gives no ratings, or one whose report needs a part that this package has no builder for
- the plan of a cycle that has not locked has a candidate that moves a setting whose name a report cannot show. For an `engine` candidate this needs `--candidate-wheel`
- a folder has files of a report without the tag `cycle-NN-score`, a `score.json` that is not the tag's, or a file that is missing, is not named in `score.json`, or has another hash than it names. The words of `report.md` can differ until it is on main, and `report.pdf` and `engine-release.json` need no name in `score.json`
- a published file of a report changes or goes away, or the folder of a published deviation gains another file than `report.pdf`
- `release.json` changes after the first lock, unless it moves to a decided ship that is not merged yet, or comes with a new `engine-release.json` or a new record in `label-changes/`
- a new record in `label-changes/` is not valid, is for another release than `release.json` has or replaces another one than main has, or names made-up matches that this repository does not give
- a new record in `label-changes/` comes without a change of `release.json`, with a second one, with a new `engine-release.json` or with the pin of a ship, or does not have the next number
- a new record in `label-changes/` comes while a locked cycle with a candidate has neither its result nor a valid `ended.json` on main
- a record in `label-changes/` that is on main changes or goes away, or another file is in that folder
- a file in `cycles/` or `label-changes/`, or `release.json`, is a symbolic link or a submodule, or has a name that differs from another one only in case

It passes with a `WARNING` for each move past a change cap that the plan of a cycle that has not locked does not approve, and with a `NOTICE` for an `engine` candidate whose moves it could not compare ("Approved moves past a change cap" above).

The check needs the tags and the newest main. Before you run it on your own machine, run `git fetch --tags origin main` and merge `origin/main` into your branch. CI checks the merge with main, but on your machine a branch that is behind main looks as if it took away what main has gained.

The check runs when a pull request changes. One that was checked before a lock and not since keeps its old result, so it has to be closed by hand.
