# Plan: Port the scoring core and the synthetic stand-in (issue #8)

Risk tier: Medium. The code decides nothing on its own, touches no private data and changes no existing behavior, but later cycles judge engine releases with these numbers, and it spans many files. The parity test covers the numbers.

Approval: this run is autonomous. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development`: invoke. Django, Celery, allauth, API, React, Expo, email, design, dataviz: not applicable, because this is a command-line Python package with no web, chart or interface work.

This pull request also holds the parity test of #11 (its first task), so that a port error shows before more code builds on the core. The simulation code comes in a second pull request (see the comment on #8).

Where issue #8 and `METHOD.md` differ, `METHOD.md` wins:

- **Predictions** use the engine's scheduled replays, every 7 days, with live updates between them (section 4). The issue calls them live.
- **Burn-in** is one rule for every row (sections 3 and 6). The original let the engine and each baseline count their own.
- **Baselines** keep one rating per player per rating format, and a category match also updates overall doubles (section 6). The original rated overall doubles only.
- **Tuning** needs 400 eligible history matches, and each tuned baseline gets a fitted win calibration (section 6). The issue does not list these two.

On a ledger of league and tournament matches in overall doubles, such as the stand-in, the first three give the original's numbers. That is what the parity test checks. The rest has hand-computed tests.

## Acceptance criteria

1. `predict` gives the engine's prequential predictions of every side-out doubles match under section 4's replay protocol. `eligible` gives the matches that are eligible under section 3, with burn-in 5, and never reads a score.
2. Brier score, log loss (clipped to [0.000001, 0.999999]), accuracy, the ten reliability bins, point-share mean squared and absolute error, and favourite-side bias match hand-computed values.
3. Elo, Glicko-2 and TrueSkill run at their defaults and tuned on section 6's grids with its tie rules, beside "higher-rated team wins" and the coin flip. Ratings are kept per rating format, and category matches feed overall doubles.
4. With fewer than 400 eligible history matches, a baseline uses its default and calibration `a` = 1. With 400 or more, it is tuned and `a` is fitted from 0.20 to 3.00 in steps of 0.05, ties to the smaller.
5. The two-way and the date bootstrap give 95% percentile intervals from 2,000 resamples with seed 20261114. The result does not depend on the order of the matches or on the hash seed.
6. `open-eval stand-in --out DIR --seed N` writes a synthetic `matches.csv` that `open-eval validate` accepts. The same seed gives the same bytes. Players carry only an invented true skill.
7. `release.json` records engine 1.0.0, its wheel sha256, parameter set `v1` and fingerprint `f9149f3c38a01efc`. A check fails when the installed engine differs from it.
8. On the stand-in with seed 1, the package matches the original code's numbers within 1e-12, and counts exactly. The test is skipped, with its reason, when the installed engine is not 1.0.0.
9. `ruff check`, `ruff format --check`, `pytest` and `check-terms` pass locally and in CI.

## Files that change

New, under `src/open_evaluation/`: `eligibility.py`, `predict.py`, `metrics.py`, `baselines.py`, `glicko2.py`, `trueskill.py`, `intervals.py`, `standin.py`, `release.py`. One test file for each under `tests/`, plus `tests/test_parity.py` and `tests/parity/goldens-seed1.csv`. `release.json` at the top.

Edited:

- `src/open_evaluation/cli.py`: registers `stand-in`.
- `tests/conftest.py`: adds `DAY` and `engine_match`, which the new tests share.
- `README.md`: the "Layout" rows only. The rewrite belongs to #11.
- `METHOD.md`, section 4: one sentence says `release.json` arrives with issue #7. It arrives here, so the sentence now says that the file exists. No rule changes.

Not touched: `checks/`, the workflows, `writeup.md`, `reports/`, `preregistration/`, `pyproject.toml`, `uv.lock`.

## Order of work

The goldens are made right after the stand-in and before any scoring code exists, so the port cannot shape them.

### 1. Stand-in: `standin.py`

Port of the original generator: skills with a weekly random walk, league nights that reshuffle the players each round, six one-day tournaments with pools and medal matches, and games played rally by rally under side-out rules. Same dates, player counts and constants. Differences:

- Tournament divisions split the entrants by true skill that day, the only measure of how well a player plays. `matches.csv` is the only file.
- No cap: tournament games are win by 2, because `cap` must be empty (section 2).
- Codes: players `P-TEST-####`, with numbers drawn at random without repeats, so that the code says nothing about the player. Matches `M-TEST-0000-####` in order. One club, `C-TEST-0001`, on every match. One event, `E-TEST-####`, per tournament and none for league nights. Submitters are two invented `S-` codes: an app for league nights, and a user who did not play for tournaments. `confirmed_by`, `played_at` and `submitter_team` are empty.
- Each league round reshuffles the previous round's order. The original reshuffled the night's first order every time. The random draws are the same.
- As in the original, team A holds the smallest player code.

`generate(seed: int) -> list[MatchRecord]`. `write_stand_in(out: Path, seed: int)` writes `matches.csv` with `write_matches`. It refuses a folder that is not empty, and a folder inside a checkout (through `private_path`), because `validate` would refuse the data there. Both are `OpenEvalError`s. The command takes `--out` and `--seed`, both required, and prints the match count and data version.

It writes no `withheld.csv`: `validate` accepts a folder without one, and #9 still has to settle the format of the chain counts that go with it.

### 2. Goldens

Run the script under "Proof" with the original code on the seed-1 stand-in and commit its output as `tests/parity/goldens-seed1.csv`. Never edit the goldens to match the port.

The goldens were committed at this step. `tests/test_parity.py` was not: it was written after the baselines of step 5 and passed on its first run, so it was never seen to fail.

### 3. Eligibility and predictions: `eligibility.py`, `predict.py`

- `DOUBLES_FAMILY`; `eligible(ledger: Iterable[Match], cfg: Config, burn_in: int = 5) -> list[Match]`, in order of play over the whole ledger. A match is eligible when it is doubles-family, side-out, in a format `cfg` accepts with `win_by` 1 or 2, and each player has `burn_in` earlier rows in its rating format. Every row counts as an earlier match, whatever its match type (section 3). A category row also counts for its parent while `cfg.category_feeds_parent` is on. It never reads `games`.
- `predict(ledger, cfg, score_from: date | None = None) -> list[PrequentialPrediction]`: the engine's own `prequential_predictions` in `scheduled` mode, side-out, with its default anchor and `burn_in_matches=0`, kept to the doubles family. The caller keeps the eligible ones. Burn-in 0 leaves section 3's rule to `eligible`; it does not change any prediction. The engine's type is used as it is.

### 4. Metrics: `metrics.py`

Every metric is a mean over matches, so each is a function of one match, `(predicted, observed) -> float`: `brier`, `log_loss`, `accuracy` (an even 0.5 counts half), `squared_error`, `absolute_error`, `favourite_bias`. `mean_of(metric, predicted, observed)` averages one and refuses empty or unequal input. The per-match values also feed the intervals and the paired differences.

`bins(predicted, observed) -> tuple[Bin, ...]`: ten bins of width 0.1, `Bin(lower, predicted, observed, count)`, empty ones left out. An edge value goes in the higher bin, also at floating-point edges such as 0.3, and 1.0 goes in the last. It serves the reliability and the point-share tables.

### 5. Baselines: `baselines.py`, `glicko2.py`, `trueskill.py`

- Each system is a small class that rates one pool, with `predict_and_update(match) -> float`, and a frozen settings class with `start(first_day: date)` that makes one. `EloSettings(k)`, `Glicko2Settings(tau, initial_rd, period_days)`, `TrueSkillSettings(beta, tau)`. The formulas are the original's, line for line in effect, including Glicko-2's gap guard and TrueSkill's continued fraction for extreme values. Leave out what nothing uses: the draw margin of TrueSkill, correlations, fits.
- `probabilities(ledger, settings) -> dict[str, float]`: team A's win probability before each doubles-family match, by match id. One pool per rating format. A category match is predicted from its own pool and then also updates the overall doubles pool. Singles are skipped, since no doubles rating depends on them. Every pool's rating periods start on the ledger's first doubles-family match date, as in the original.
- Each grid is a tuple in tie order, so the first setting with the lowest Brier score wins.
- `fit(history, cfg, grid, default) -> FittedBaseline(settings, a, tuned)`: section 6's rule, with `MIN_TUNING_MATCHES = 400`. `cfg` is the locked release's, because `eligible` needs it to count the 400. The caller passes the matches dated on or before the lock date.
- Calibration uses the engine's `calibrate_win_probability`.
- `higher_rated(expected: float) -> float` and `COIN_FLIP = 0.5`.

### 6. Intervals: `intervals.py`

`two_way_interval(matches, values)` and `date_interval(matches, values)` return `Interval(estimate, low, high)` for the mean of `values`. A match is anything with `match_id`, `played_on` and `players`, such as an engine prediction. Both sort by date and match id and take each match's players in sorted order, as the original's callers did, because the random draws depend on the order. The draws are the original's: `random.Random(seed)`, one `randrange` per cluster. Percentiles interpolate between order statistics. Fewer than two dates or players, or matches with different numbers of players, raise an error.

### 7. Release: `release.json`, `release.py`, then parity

- `Release(engine_version, wheel_sha256, parameter_set, parameter_fingerprint)`, `read_release(path)`: exactly these four fields, or an error.
- `check_engine(release, uv_lock) -> EngineRecord`: the installed version, the wheel sha256 in `uv.lock`, the parameter set's fingerprint, and each installed engine file against the hash recorded by its wheel's `RECORD`. The last catches an install that was edited under the same version. A wheel built from elsewhere has a `RECORD` that fits its own files, so an install with a `direct_url.json`, which installers write for every source but the package index, is refused too. `EngineRecord` adds the installed-files digest of section 4, for #9's locks. Failures raise `EngineMismatchError`, which names what differs.
- A test runs the check on the repository's own files, so CI fails when the pin and `release.json` disagree.
- `tests/test_parity.py` is committed last and must pass. A failure is fixed in the port.

## Risks

- **A port error that the stand-in does not show.** Riskiest part. The parity test covers defaults, tuned settings, bins and both intervals. What differs from the original on purpose has hand-computed tests: rating pools, burn-in with categories and self-reported matches, the 400-match rule and `a`. The coordinator also compared the package with the original on seeds 2 and 3, by hand and not in CI: 179 and 176 quantities, with a largest difference of 4.9e-15. Those seeds tune Elo to K 48 and 40, while seed 1 tunes it to the default 32.
- **Floating-point differences between machines.** The tolerance is 1e-12. The parity test first checks the stand-in's data version, so a changed stand-in is not mistaken for a scoring error.
- **Wording.** The wording check has no list yet, so its green result proves nothing. The diff is read by hand against section 15.

Not done here: the simulation code (second pull request), `count`, `lock`, `score` and the baseline table (#9), the information-only analyses of section 11 (#9), the runbook and README (#11).

## Proof

| Criterion | Test |
| --- | --- |
| 1 | `test_eligibility.py` (burn-in per format, category feeding, self-reported rows, scores swapped), `test_predict.py`, parity |
| 2 | `test_metrics.py` with hand-computed values, parity |
| 3, 4 | `test_baselines.py`, `test_glicko2.py` (Glickman's worked example), `test_trueskill.py`, parity |
| 5 | `test_intervals.py`, parity |
| 6 | `test_standin.py`, including two hash seeds in separate processes and `validate` on the output |
| 7 | `test_release.py`: each field changed, an edited engine file, the repository's own files |
| 8 | `test_parity.py` |
| 9 | the gate and the pull request's CI run |

The live drive runs `open-eval stand-in` twice to folders outside the checkout, compares the bytes, runs `validate`, and tries a folder that is not empty and one inside the checkout.

Nothing on the default branch behaves like this code yet, so there is nothing to measure there.

### How the goldens are made

The original code is in the private evaluation repository. Commit 0a319b3 was exported to a scratch folder with `git archive`; its scoring code is the same as on that repository's main branch, 0304a21. The script below reads only the seed-1 stand-in. The command, with Python and engine 1.0.0 from this project's environment:

```sh
python goldens.py ORIGINAL STANDIN/matches.csv tests/parity/goldens-seed1.csv
```

```python
"""Write the parity goldens from the original code. Usage: goldens.py ORIGINAL MATCHES OUT"""

import csv
import hashlib
import sys
from datetime import date
from pathlib import Path

original, matches_csv, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(original))

from evaluation import baselines, glicko2, trueskill  # noqa: E402
from evaluation.bootstrap import cluster_bootstrap, two_way_bootstrap  # noqa: E402
from evaluation.dataset import read_matches  # noqa: E402
from evaluation.metrics import (  # noqa: E402
    accuracy,
    brier,
    favourite_error,
    log_loss,
    point_share_metrics,
    reliability_bins,
)
from evaluation.predict import predict_scheduled  # noqa: E402
from evaluation.v3 import eligible, schedule_of  # noqa: E402
from open_engine import Config  # noqa: E402

LOCK, START = date(2026, 8, 23), date(2026, 8, 24)
ledger = read_matches(matches_csv)
history = [m for m in ledger if m.played_on <= LOCK]
first = min(m.played_on for m in ledger)
rows: dict[str, float] = {}

counted = {a.match_id for a in eligible(schedule_of(ledger), test_start=START)}
rows["matches"] = len(ledger)
rows["history_eligible"] = len(eligible(schedule_of(history), test_start=first))
rows["eligible"] = len(counted)

engines = {
    name: {p.match_id: p for p in predict_scheduled(ledger, score_from=START, cfg=cfg)}
    for name, cfg in (("v1", Config.published("v1")), ("config", Config()))
}
v1 = sorted(
    (p for i, p in engines["v1"].items() if i in counted), key=lambda p: (p.played_on, p.match_id)
)
rows["scored"] = len(v1)
won = [int(p.team_a_won) for p in v1]

elo_k = baselines.tune_elo_k(history, score_from=first)
glicko = glicko2.tune_glicko2(history, score_from=first)
skill = trueskill.tune_trueskill(history, score_from=first)
rows["elo_tuned_k"] = elo_k
rows["glicko2_tuned_tau"] = glicko.tau
rows["glicko2_tuned_initial_rd"] = glicko.initial_rd
rows["glicko2_tuned_period_days"] = glicko.period_days
rows["trueskill_tuned_beta"] = skill.beta
rows["trueskill_tuned_tau"] = skill.tau


def by_id(predictions: list[tuple[str, float, bool]]) -> dict[str, float]:
    return {match_id: prob for match_id, prob, _ in predictions}


def of_elo(k: float) -> dict[str, float]:
    return by_id(baselines.elo_predictions(ledger, score_from=START, k=k))


def of_glicko(settings: glicko2.Glicko2Settings) -> dict[str, float]:
    return by_id(glicko2.glicko2_predictions(ledger, score_from=START, settings=settings))


def of_skill(settings: trueskill.TrueSkillSettings) -> dict[str, float]:
    return by_id(trueskill.trueskill_predictions(ledger, score_from=START, settings=settings))


models = {
    "v1": {i: p.win_prob for i, p in engines["v1"].items()},
    "config": {i: p.win_prob for i, p in engines["config"].items()},
    "elo_tuned": of_elo(elo_k),
    "elo_default": of_elo(baselines.DEFAULT_ELO_K),
    "glicko2_tuned": of_glicko(glicko),
    "glicko2_default": of_glicko(glicko2.DEFAULT_GLICKO2),
    "trueskill_tuned": of_skill(skill),
    "trueskill_default": of_skill(trueskill.DEFAULT_TRUESKILL),
    "higher_rated": dict(
        zip([p.match_id for p in v1], baselines.higher_rated_wins(v1), strict=True)
    ),
    "coin_flip": dict(zip([p.match_id for p in v1], baselines.coin_flip(v1), strict=True)),
}


def intervals(name, items, statistic) -> None:
    """The two-way and date intervals of a mean over (prediction, value...) items."""
    two_way = two_way_bootstrap(
        items, lambda i: i[0].played_on, lambda i: sorted(i[0].players), statistic
    )
    by_date = cluster_bootstrap(items, lambda i: i[0].played_on, statistic)
    rows[name] = two_way.estimate
    rows[f"{name}_two_way_low"], rows[f"{name}_two_way_high"] = two_way.low, two_way.high
    rows[f"{name}_date_low"], rows[f"{name}_date_high"] = by_date.low, by_date.high


for name, model in models.items():
    probs = [model[p.match_id] for p in v1]  # a KeyError here means the sets differ
    rows[f"{name}_brier"] = brier(probs, won)
    rows[f"{name}_accuracy"] = accuracy(probs, won)
    metrics = {"brier": brier}
    if name != "higher_rated":  # a hard call's log loss is not defined
        rows[f"{name}_log_loss"] = log_loss(probs, won)
        metrics["log_loss"] = log_loss
    if name == "v1":
        continue
    for label, metric in metrics.items():

        def difference(sample, metric=metric):
            outcomes = [o for _, _, _, o in sample]
            return metric([q for _, q, _, _ in sample], outcomes) - metric(
                [r for _, _, r, _ in sample], outcomes
            )

        items = [(p, q, p.win_prob, o) for p, q, o in zip(v1, probs, won, strict=True)]
        intervals(f"{name}_minus_v1_{label}", items, difference)

shares = point_share_metrics([(p.expected, p.actual) for p in v1])
rows["v1_point_share_mse"], rows["v1_point_share_mae"] = shares.mse, shares.mae
intervals(
    "v1_favourite_bias",
    [(p,) for p in v1],
    lambda sample: sum(favourite_error(p.expected, p.actual) for (p,) in sample) / len(sample),
)
for table, bins in (
    ("v1_reliability", reliability_bins([p.win_prob for p in v1], won)),
    ("v1_point_share", shares.calibration),
):
    for lower, predicted, observed, count in bins:
        rows[f"{table}_{lower:g}_predicted"] = predicted
        rows[f"{table}_{lower:g}_observed"] = observed
        rows[f"{table}_{lower:g}_count"] = count

with out.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(("quantity", "value"))
    writer.writerows((name, repr(value)) for name, value in rows.items())
print(len(rows), hashlib.sha256(matches_csv.read_bytes()).hexdigest()[:12])
```
