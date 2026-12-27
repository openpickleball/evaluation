# OPEN engine evaluation

This repository holds the methodology and results of the first evaluation of the [OPEN reference rating engine](https://github.com/openpickleball/engine) (release 1.0.0 and its published parameter set `v1`) on real pickleball play. Most results ran on a pre-release build of the engine, with a configuration tuned on the earlier matches only; the writeup says which results are for `v1`.

> **Status:** Initial evaluation, not pre-registered. The method was fixed before each result was computed, but it was not locked in advance, so no result here is confirmatory. No OPEN rating is live.

> **What comes next:** this evaluation used one club's data to get the engine and the method started. The next evaluation will run on matches that players submit through OPEN, under a method published here before any of that play is scored. The pre-registered test in `preregistration/` was withdrawn on 2026-12-05 for that reason. The draft of that method is [`METHOD.md`](METHOD.md).

## The short version

- On one club's play (1,601 doubles matches, 189 players, August 2025 to November 2026), the tuned engine's point estimates were ahead of tuned Elo, Glicko-2 and TrueSkill on the main test. Against tuned Glicko-2 and TrueSkill the intervals include zero. Across four rolling test blocks the results swung: in one block tuned Glicko-2 beat the engine, with an interval that excludes zero, and the lead over tuned Elo was close to zero. The comparison favours the engine: only the engine had a fitted win calibration (before it, the engine was behind Glicko-2 and TrueSkill), and only the engine uses point scores, while the baselines see wins and losses.
- The engine predicts worst for brand-new players, who all start at 3.5.
- `v1` scored better than the engine defaults on every point estimate, but not by a measurable margin, so the defaults were kept and `v1` ships as a named parameter set.
- Simulations show that carrying, sandbagging, fabricated league matches and closed groups can each move ratings, and reliability does not flag any of them.

Start with [`writeup.md`](writeup.md). Its "Limitations first" section comes before anything else.

## Self-reported matches on simulated leagues

[This study](reports/self-reported-2026-12/self-reported.md) compares other settings of the engine with the present ones: a weight of 0.40 for a self-reported match, and a limit on how much repeated matches between the same teams count. **Its results depend on noise that we assumed**, and on leagues that we made up. It has no real match, so it can't say which setting is right, and it recommends none.

Every simulated world was rated under two sets of base settings, `v1` and the engine defaults, and a case below is one world under one of them. The cases share players and schedules, so they don't confirm each other independently. The differences are in Brier score, and we chose 0.001 as the smallest one that counts.

- **The weight, in a random pool of 32 players.** Where the entered self-reported results were as reliable as league results, also when some players left out their losses, at least one weight from 0.60 to 1.00 was better than 0.40 in 6 of 8 cases. In the other 2, the study did not settle it. In those 6, the best of 13 settings, picked on other leagues, gained 0.0010 to 0.0013. That is with a win calibration fitted for each setting. With the present calibration kept, a higher weight was better in 1 of the 8 cases. Where we added noise, wrong scores or made-up matches, no setting was better in any of 20 cases, and in 1 of them a better one is not ruled out. At two and three times the noise, a weight of 1.00 was worse in all 8 cases.
- **The limit, in small groups that mostly play each other.** Where the same four players or four fixed pairs met on most nights and every match was real, the present limit declined 60% to 69% of the matches inside the group. Without the limit, predictions were better in 47 of 48 comparisons (inside the group and against outsiders, in 24 cases), and 1 was not settled.
- **The limit, elsewhere.** In a random pool of real matches it applied to less than 0.2% of self-reported matches, so the study says little about it there. In a group of eight with changing partners it reduced the weight of 18% of the group's matches and declined almost none, and removing it made no material difference.
- **What the limit protects against.** Where four players entered made-up matches, removing the limit made predictions worse in all 4 cases, by 0.010 to 0.011.

## Layout

| Path | What it holds |
| --- | --- |
| `METHOD.md` | The draft method for evaluating matches submitted through OPEN |
| `RUNBOOK.md` | What the maintainer does to run a cycle, and when: setup, the weekly session, the close of a cycle |
| `writeup.md` | The full evaluation: method, data, validation design, results with intervals, limitations, related work |
| `reports/initial-2026-11/` | The initial evaluation: plain-language summary, technical report, rolling splits, figures |
| `reports/v1-fit-2026-11/` | The `v1` fit and the test of whether `v1` should replace the defaults |
| `reports/v1-gap-2026-11/` | What a rating gap means under `v1`, as point share and win probability |
| `reports/declared-scale-2026-11/`, `reports/ridge-check-2026-11/`, `reports/side-out-unit-2026-11/` | Checks on the rating scale and K |
| `reports/behavior-2026-11/` | System behavior, doubles and gaming on simulated leagues, with CSV and figure files |
| `reports/self-reported-2026-12/` | A study of the self-reported weight and the repeat limit on simulated leagues, with CSV and figure files. Its results depend on noise that we assumed |
| `preregistration/` | The plan for a pre-registered test on play after 2026-11-24, and its lock record. Withdrawn on 2026-12-05 and never scored; see its README |
| `src/open_evaluation/`, `tests/` | The code for the next evaluation: the input validation, the privacy and wording checks, the weekly count and the lock of a cycle, the correction of a wrong lock record, the monitoring of the open window, the deletion of exports that are due, a cycle's score, report, PDF and ship decision, the scoring core (predictions, metrics, baselines, intervals), the simulations and a synthetic stand-in for the match data. A report on a candidate also has how far its ratings move, its results by match type, club and rating band, and the check of its change caps |
| `cycles/` | The format of a cycle's plan and result, how a cycle is locked, monitored and scored, how its lock record is corrected, and how exports are deleted. Each cycle that locks gets a folder here |
| `release.json` | The engine release that the next lock takes up |
| `checks/` | How the wording check works and how its hash list is made |

## Running it

You need [git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/), and no private data and no account. The commands are tested on Linux. Clone the repository, and install the code with the engine and the other packages at their fixed versions:

```sh
git clone https://github.com/openpickleball/evaluation.git && cd evaluation && uv sync --locked
```

**A whole cycle on invented matches.** This takes about half a minute:

```sh
uv run python tests/stand_in_cycle.py --out ../stand-in-cycle
```

It invents a season of matches (the stand-in) and runs one cycle on it with the commands of a real one: `validate`, `lock`, a `count` for each Monday, `monitor`, `score` and `pdf`. It prints each command with its output, and at the end the path of the report and its PDF. It is a demonstration, and the report says so. Its numbers say nothing about real play. A real lock needs a Monday morning, this repository and GitHub's public log, so the script stands in for these with an invented clock and a repository in the new folder. It has no way to reach this one. The commands themselves have no option for that.

**Only the matches, to look at the input.** The folder has to be outside every git checkout:

```sh
uv run open-eval stand-in --out ../stand-in --seed 1 && uv run open-eval validate --data ../stand-in
```

**The simulated part of `reports/behavior-2026-11/`**, compared with the published numbers:

```sh
uv run open-eval simulate --out ../simulations --compare reports/behavior-2026-11
```

Engine 1.0.0 and engine 1.1.0, the one installed here, both give the published numbers again. That holds for these simulations and says nothing about live OPEN ratings, which can differ between the two releases.

**The study in `reports/self-reported-2026-12/`**, compared with the published numbers. It took about 26 minutes with 10 processes, and `--jobs` sets their number:

```sh
uv run open-eval study --name self-reported --out ../self-reported --compare reports/self-reported-2026-12
```

**The tests**, on as many processors as the computer has:

```sh
uv run pytest -n auto
```

They include the parity tests, which compare the scoring code with numbers that the code behind the first evaluation gave on the stand-in. To run a real cycle, see [`RUNBOOK.md`](RUNBOOK.md).

## What is not here

- **Match data.** The data are private and are not published, even with names removed. The published reports hold aggregates only, and each was written through a player-name check. The match data in `tests/` are invented.
- **The first evaluation's own code.** The published reports were made by code that reads the private data, and that code is not here. Its scoring rules and its simulations are, in `src/open_evaluation/`: they were ported for the next evaluation, without the parts that read that data. The private data and the private record of when each rule was fixed are being retired, so the published reports will not be rerun on the original data. The simulations read no match data, so they can be rerun (see "Running it").
- **Results of the new method.** No cycle has locked yet. The export of submitted matches from OPEN is not live.

## Challenging a result

If you think a result here is wrong, overstated, or missing a caveat, [open an issue](https://github.com/openpickleball/evaluation/issues/new). Say which file and section you mean, what you think is wrong, and your evidence: a calculation, a reference, or a check anyone can repeat. A maintainer will add the `needs-evidence` label if more is needed to settle it.

The match data are private, so a challenge can't rerun the evaluation on them. It can still question the method, the arithmetic in the reports, or how a result is worded. Corrections are made in new commits, and nothing already published is rewritten.

## Licenses

- **Code:** every file with an AGPL SPDX line at its top is licensed under [AGPL-3.0-or-later](LICENSE-CODE).
- **Everything else:** the method, the reports, the figures and the other files are licensed under [CC BY 4.0](LICENSE).
