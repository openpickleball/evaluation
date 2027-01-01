# Plan: how many matches a retune needs, on simulated leagues (issue #76)

This design, its seed and its bars are public before the study runs. The study's seed is used by no test or trial. If a bug is found after a result was seen, the report says what changed. The maintainer approved the rules below on 2026-12-31, and asked that data decide engine changes, with accuracy of prediction first.

## The proposed rules that the study checks

1. A routine cycle of 400 matches reports on the current engine and never approves new settings.
2. The first retune is fitted on 5,000 eligible matches. "No change" is a valid answer.
3. A retune is tested on 3,500 new eligible matches within 12 months. With fewer the result is "inconclusive".
4. It ships under the parameter-set rule of `METHOD.md`, section 9, and only if the estimated Brier gain is at least 0.001.
5. A test needs matches from at least 10 clubs.
6. Doubles and singles each become official only after their own check: 3,500 matches, the interval of the favourite-side bias wholly within +/-0.03, and not worse than tuned Elo by 0.005. Doubles can come first. Rally play has its own check.

Singles and rally will have far fewer matches. If the study finds that their check needs more than they can be expected to reach, the maintainer decides what a smaller check may claim, and the report states its margin.

## What was known before the design

An exploratory run (4 worlds, 20 leagues each, other seeds) found that a change within the 20% caps has a margin of 0.0007 to 0.0024 at 3,500 matches. Changes with a mean gain of 0.0011 or more passed there in 17 to 20 of 20 leagues, and in 9 to 19 of 20 at 2,000. One with a gain of about 0.001 passed in 4 of 20 at 3,500. No change gained 0.005; the largest gain was about 0.004. So the sizes above are informed by it, and this study repeats it with new draws, more worlds and more leagues.

## The leagues

- Seed 20261231, 200 leagues in each cell, engine 1.2.0, locked release `v2`. The command is `open-eval study --name match-counts`.
- 720 players and 20 sessions a week, each of 3 courts and 4 rounds, with new partners in each round. The sessions are shared among the clubs. In doubles that is 240 matches a week.
- True skill is normal with SD 0.5 around the mean of the club. A form term is added in each match. A game is to 11, win by 2, and each point is won with a fixed chance on the scale 2.9. Side-out service is not simulated point by point.
- **Retune worlds:** steady skill; changing skill; little noise; clubs that are further apart and rarely meet; one club. Their numbers are in `match_count_study.py`.
- **Variety worlds:** 1, 2, 5, 10 or 20 clubs with the same players and matches in all, where each club has its own amount of noise.

## The questions and the bars

A candidate moves K, the win calibration or both by 10% or 20%. Its **true gain** in a world is its mean Brier gain on the 5,000 matches after the lock, over all 200 leagues.

| Question | Bar |
| --- | --- |
| Does a change without a true gain pass? | At no size may a cell's 95% Wilson interval be wholly above 5% |
| How large must a test be? | The least of 400, 1,000, 2,000, 3,500 and 5,000 at which every candidate with a true gain of 0.0015 or more passes in at least 80% of leagues, also at each larger size |
| How many matches does a fit need? | The least of 1,000, 2,500 and 5,000 at which the best of 25 settings has a true loss in at most 5% of leagues, in every world |
| How many clubs? | The least number at which the measured gain at 3,500 matches has an SD between leagues of at most 0.0005, for the candidate that varies most |
| How large must the check before official ratings be? | For each group, the least of 400, 1,000, 2,000 and 3,500 that passes in at least 80% of leagues, in every world where the engine is sound: a mean bias below 0.015 and no worse than tuned Elo on average. The history has 1,000 matches |

For information: how often a K change that truly loses 0.001 or more in singles or rally is caught there as clearly worse.

## What follows

- Where a bar gives another number than the proposed rules, the rule takes the number of the study, or the report and the issue say why not.
- Where no size meets a bar, the report says so and the maintainer decides. No bar changes after the run.
- A simulated result says how sure a test is. It is no evidence for any setting of the engine.

## What the study cannot show

Real play can differ from every world here. The fit chooses among two settings only. The fits use the first matches of a league, when ratings are still settling. The number of players and match dates is not varied, so any minimum for them stays a judgment.
