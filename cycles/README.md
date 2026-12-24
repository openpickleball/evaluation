# Cycles

Each cycle of [`METHOD.md`](../METHOD.md) has a folder here, named with its number: `01`, `02` and so on.

| File | What it holds | Written by |
| --- | --- | --- |
| `plan.md` | The cycle's rule and its reasons, in words | A pull request that merges before the lock, or `open-eval lock` |
| `cycle.json` | The same rule in a form that the code reads | The same |
| `lock.md` | What the lock fixed: hashes, dates and counts only | `open-eval lock` |

`open-eval lock` pushes a branch `lock/cycle-NN` and a tag `cycle-NN-lock` together. The tag is the lock and never moves. The branch reaches main by a pull request. The push has no terminal, so git and ssh cannot ask for a login or a passphrase there. A configured askpass program can still ask, but the push is stopped at 10:00 UTC either way, as long as `open-eval lock` itself is running. Use an SSH agent or a stored credential for `origin`.

While `open-eval lock` runs, do not suspend it with Ctrl-Z, kill it, close its terminal, lose the connection to its machine or let the machine sleep. Its push could then land after 10:00 UTC. If one of these happens:

1. If the command is suspended, resume it with `fg` and let it end. After a sleep, let it end too. A kill, a closed terminal or a lost connection ends the command, but a push that it started can still be running. Wait until no `git push` is running, then look for the tag on `origin`. The remote can still complete a push some seconds after it ended.
2. If the tag is on `origin` and the records folder holds `locks/cycle-NN/lock.json`, the record is complete and there is nothing to run again. Otherwise run the command again. If the tag is on `origin`, this finishes the record of the lock that landed, on any day. If it is not, this tries a new lock, which needs a Monday before 10:00 UTC. From cycle 2 on, a later Monday also needs that day's count and `--late-reason`.
3. If the tag is on `origin`, see in the repository's activity on GitHub when the branch `lock/cycle-NN` was created, before you open the pull request. The branch and the tag are pushed together. The tag, its commit and `lock.md` do not show when the push landed: the "Lock time" in `lock.md` is read before the push. The pull request goes from `lock/cycle-NN` to `main`, with `Refs #9` in its description.
4. If the branch was created at or after 10:00 UTC on the lock date, or on a later date, ask the maintainer before you open the pull request: `METHOD.md` does not say what a late push means for the lock. The lock date is in `lock.md`.

## When a plan is used

A plan is used only when both of its files are on main when the cycle locks. Otherwise the cycle locks with the standard plan of `METHOD.md`, Appendix A. It also does when the plan is stale (its candidate was built on another release than the one in `release.json`), or when a candidate in this repository fails its parity test. A `cycle.json` that is not valid stops the lock.

A plan for a cycle that has locked is never merged as that cycle's plan. Its candidate can go into a later cycle's plan.

## The format of `cycle.json`

The file holds exactly these fields. None can be left out.

| Field | Allowed values |
| --- | --- |
| `cycle` | The cycle's number, for example `2` in the folder `02` |
| `rule` | `none`, `feature` or `parameter-set` (`METHOD.md`, section 9) |
| `candidate` | An object as described below, or `null`. It is `null` exactly when the rule is `none` |
| `fitted_value` | `null`, or an object with `name`, `value` (a number), `data_version` (of the export it was fitted on) and `cutoff` (that export's date). It is `null` when `candidate` is |
| `standard_plan` | `false`. Only `open-eval lock` writes `true` |
| `standard_plan_reason` | `null` |
| `reason` | Why the change is made. Needed for the rule `feature`, otherwise text or `null` |

The standard plan that `open-eval lock` writes is the one in Appendix A. It has no field `reason`.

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
| `setting` | The setting to test, for example `{"w": 0.4}` |
| `package_version` | The version of the package |
| `package_sha256` | The sha256 of its source, as below |

To get the package's sha256, commit the code first and run this from the top of the repository:

```sh
git ls-files src/open_evaluation | xargs sha256sum | LC_ALL=C sort | sha256sum
```

A later change to the package changes this hash, so the plan has to be updated with it.

### Which rule

A candidate that changes a parameter value, or adds a parameter, needs the rule `parameter-set`. Any other one uses `feature` (`METHOD.md`, section 9).

- `engine` and `parameters`: the candidate changes a value when its `parameter_fingerprint` is not the one in `built_on`. An engine that renames or removes a setting also has another fingerprint, so it needs `parameter-set` too, even if it changes no value. This is the strict side. A candidate of kind `parameters` with the same fingerprint changes nothing and is refused. So is one of kind `engine` with the version, wheel and fingerprint of `built_on`.
- `in_repository`: the code that registers the candidate says whether its setting is a parameter value.

### Example

```json
{
  "cycle": 2,
  "rule": "parameter-set",
  "candidate": {
    "kind": "parameters",
    "parameter_set": "v1",
    "parameters": {"default_rating": 3.6},
    "parameter_fingerprint": "0123456789abcdef",
    "built_on": {
      "engine_version": "1.0.0",
      "wheel_sha256": "403201b8d2e543726e322adef2d96dadeb58d067fd703bb7f02f71766133c9c3",
      "parameter_set": "v1",
      "parameter_fingerprint": "f9149f3c38a01efc"
    }
  },
  "fitted_value": null,
  "standard_plan": false,
  "standard_plan_reason": null,
  "reason": "An example. The fingerprint above is not a real one."
}
```

## The check of a pull request

CI runs `open-eval check-cycles` on each pull request. It fails when:

- a folder has one of the two plan files without the other, or a file is outside `README.md` and the numbered folders
- a `cycle.json` is not valid, or has another number than its folder
- the plan of a cycle that has not locked names a package source, a candidate or a fingerprint that this repository does not have, unless the plan is stale. The wheel, version and fingerprint of an `engine` candidate are checked only at the lock, because CI does not have the wheel
- `plan.md`, `cycle.json` or `lock.md` of a locked cycle is not the file that the cycle's tag holds
- there is a `lock.md` for a cycle with no tag

The check runs when a pull request changes. One that was checked before a lock and not since keeps its old result, so it has to be closed by hand.
