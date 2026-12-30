# Is the share at a rating gap of one point measured right, on simulated leagues

## The outcome

A rating gap of one point is taken to mean a side-out game of about 11-4, which is 73% of the points. Issue #47 sets what the players' own estimates would have to show before that decision is reopened. This study asks whether the calculation behind the rule finds the share where it is known. It also asks whether the check stops a verdict where courts follow the players' own estimates, because there the calculation read far too high in the pilots before this study.

**This says nothing about real players.** No real estimate was read.

Two conditions were fixed before the study was run:

- **The calculation finds the true share.** At 7,500 usable matches, in each of cells 1 to 9 (mixed courts, and three groups by level or by rating), at least half of the leagues have an interval no wider than 0.12, and the 95% interval of the median error lies within 2 percentage points. At 2,500 usable matches, none of cells 1 to 12 is precise with that whole interval more than 2 percentage points above or below 0. A cell that is not precise or not settled at 2,500 does not count against this condition.
- **The check works.** At each size, in each of cells 13 and 14 (courts by the players' own estimates), the rate of a verdict above or below the range is not clearly above 5%. At each size, the check does not clearly block more than 5% of those leagues of cells 1 to 9 that are ready for a verdict without it. The check also has to have been tried: at 7,500 usable matches at least half of the leagues of cell 13 and at least one league of cells 1 to 9 are ready for a verdict without it. A rate is clearly above the bar when its whole 95% interval is.

### What was found

**Both conditions hold.**

### What follows, as it was fixed before the study was run

The rule, with its check, is added to `METHOD.md` in the pull request that publishes this report. The decision is reopened only when two cycle reports in a row are above the range, or two in a row are below it. Nothing changes by itself.

## What this study cannot say

- **Every player and match is made up.** We chose the levels, the errors of the estimates and how many players give one.
- **Points come from the engine's own model of points,** in which every point of a match has the same chance. Real play may not follow it.
- **One format.** Every match is one side-out game to 11 in doubles.
- **The leagues have courts that we chose.** A real organizer can assign them in a way that no cell has.
- **Only large misses are found.** At the widest interval that the rule allows, the measured share has to be below about 63% or above about 86% before the rule says anything against 11-4.
- **Groups need more data.** In the pilots before this study, three groups needed about three times the least data of the rule before the interval was narrow enough.
- **A shared habit cannot be corrected.** If players understate how far they are from the average as a group, neither the calculation nor the check can tell.
- **Only `v1` was studied,** and `v2` was not tested. The scale of the engine cancels in the calculation, so `v2` should change little except where a rating is cut off at an end of the scale. `v2` cuts ratings off sooner than `v1` at both ends.
- **The sizes are nested.** The 7,500 usable matches of a league hold its first 2,500, so the 2 sizes are not separate confirmations.
- **The intervals are not corrected** for their number. There are 20 cells at 2 sizes, and 6 rates that the second condition compares with 5%.
- **The bars are our assumptions.**

## What was run

- Engine: openpickleball-engine 1.2.0, settings `v1` (parameter fingerprint f9149f3c38a01efc).
- Seed: 20261230. It is part of the code, and no option changes it.
- Leagues: 200 in each of 20 cells, so 4,000 leagues. Each is independent of every other.
- Each league is read at 2,500 and 7,500 usable matches.
- The seed, the sizes, the cells, the bars and the rules were fixed before the study was run. Unrounded numbers decide every reading.
- After the first run, one text was corrected: what `v2` changes where a rating is cut off. The report was then built again from the leagues of that run. No number, cell, bar or rule of the study changed. The first output is in commit a602af0.

### How a league is played

The table of the cells names the exceptions to this list: the estimates in cells 15 and 16, the log-odds of a point in cells 17 and 18, and the true levels after the start in cells 19 and 20.

- 800 players, who all start new at 3.5. At the start, true level is normal with mean 3.8 and SD 0.6 points, where a point is the true gap of one point.
- Each player gives an estimate with a chance of 60%. It is the true level plus a normal error with SD 0.6, kept within 2.00 to 8.00 and rounded to two decimals.
- One night a week, 120 random players play 3 rounds on 30 courts. A match is one game to 11, win by 2, entered as a league match.
- The log-odds of a point are the gap of the mean true levels of the two teams, times the log-odds of a point in the true result.

### The calculation and the rule

- A usable match is side-out doubles that the engine counted, in which every player has at least 5 earlier matches, with at least one estimate on each team.
- The calculation measures how the estimates and the points each move with the ratings just before a match, and divides one by the other.
- The check compares the estimates with strengths that come from the points alone, worked out apart for the odd and the even dates. It reads no rating.
- "Not enough data": fewer than 400 players with an estimate and 10 counted matches, fewer than 2,500 usable matches, no result, or an interval wider than 0.12.
- "The calculations disagree": otherwise, when the check has no result or differs from the calculation by more than 0.08.
- "Above the range" or "below the range": otherwise, when the whole interval is outside 69% to 79% of the points. The decision is reopened only when two cycle reports in a row say the same one.
- "No large miss found": everything else.

### The cells

| Number | Cell | True share | What else is true |
| --- | --- | --- | --- |
| 1 | `mixed, 11-3` | 78.6% | nothing else |
| 2 | `mixed, 11-4` | 73.3% | nothing else |
| 3 | `mixed, 11-5` | 68.8% | nothing else |
| 4 | `three groups by level, 11-3` | 78.6% | nothing else |
| 5 | `three groups by level, 11-4` | 73.3% | nothing else |
| 6 | `three groups by level, 11-5` | 68.8% | nothing else |
| 7 | `three groups by rating, 11-3` | 78.6% | nothing else |
| 8 | `three groups by rating, 11-4` | 73.3% | nothing else |
| 9 | `three groups by rating, 11-5` | 68.8% | nothing else |
| 10 | `strict, 11-3` | 78.6% | nothing else |
| 11 | `strict, 11-4` | 73.3% | nothing else |
| 12 | `strict, 11-5` | 68.8% | nothing else |
| 13 | `three groups by own estimate, 11-4` | 73.3% | nothing else |
| 14 | `half of the rounds by own estimate, 11-4` | 73.3% | nothing else |
| 15 | `mixed, 11-4, understated` | 73.3% | everybody understates the distance from the average by 20% |
| 16 | `three groups by level, 11-4, understated` | 73.3% | everybody understates the distance from the average by 20% |
| 17 | `mixed, 11-4, form` | 72.3% | in each match a form term with SD 0.5 is added to the log-odds of a point |
| 18 | `three groups by level, 11-4, form` | 72.3% | in each match a form term with SD 0.5 is added to the log-odds of a point |
| 19 | `mixed, 11-4, changing level` | 73.3% | after the estimate, the true level takes a normal step with SD 0.02 before each night but the first |
| 20 | `three groups by level, 11-4, changing level` | 73.3% | after the estimate, the true level takes a normal step with SD 0.02 before each night but the first |

- Mixed: everybody who is there is drawn at random in each round.
- Three groups: those who are there are sorted in each round and split into three equal groups, and each group is mixed. They are sorted by true level plus a normal error with SD 0.3 that is new in each round, by the current rating, or by their own estimate. A player who gave none is placed by a guess with the same error as an estimate, also new in each round.
- Half of the rounds by own estimate: each round has three groups by own estimate with a chance of one half, and mixed courts otherwise.
- Strict: sorted by level, with the same error, and put on courts four by four. The partners of the four are drawn at random.
- With a form term, the true share is the mean chance of a point over that term.

## Does the calculation find the true share

The error is the measured share minus the true one, in percentage points. The tables have the median over the leagues with a result, and its 95% interval by order statistics. With fewer than 6 such leagues there is no interval.

- "Narrow enough" is the share of all leagues of a cell whose interval is no wider than 0.12. A verdict also needs enough players and usable matches, and a check that agrees.
- "not precise": fewer than half of the leagues are narrow enough. This is no success. The rule would mostly give no verdict there.
- "recovers": precise, and the whole interval of the median error is within 2 percentage points.
- "does not recover": precise, and the whole interval is more than 2 percentage points above or below 0.
- "not settled": precise, and neither of the two.

### At 2,500 usable matches

| Number | Cell | Leagues with a result | Narrow enough | Median error | Reading |
| --- | --- | --- | --- | --- | --- |
| 1 | `mixed, 11-3` | 200 of 200 | 100.0% | -0.6 [-0.9, -0.2] | recovers |
| 2 | `mixed, 11-4` | 200 of 200 | 99.5% | -0.6 [-0.9, -0.4] | recovers |
| 3 | `mixed, 11-5` | 200 of 200 | 100.0% | -0.5 [-0.7, -0.3] | recovers |
| 4 | `three groups by level, 11-3` | 200 of 200 | 2.0% | -1.3 [-1.9, -0.9] | not precise |
| 5 | `three groups by level, 11-4` | 200 of 200 | 4.0% | -1.0 [-1.5, -0.3] | not precise |
| 6 | `three groups by level, 11-5` | 200 of 200 | 3.5% | -0.6 [-1.1, 0.0] | not precise |
| 7 | `three groups by rating, 11-3` | 200 of 200 | 4.5% | -0.5 [-1.1, -0.1] | not precise |
| 8 | `three groups by rating, 11-4` | 200 of 200 | 11.0% | -0.6 [-1.2, 0.0] | not precise |
| 9 | `three groups by rating, 11-5` | 200 of 200 | 16.0% | -0.3 [-0.6, +0.4] | not precise |
| 10 | `strict, 11-3` | 200 of 200 | 0.0% | -0.8 [-2.3, +0.2] | not precise |
| 11 | `strict, 11-4` | 200 of 200 | 0.0% | -1.2 [-2.0, 0.0] | not precise |
| 12 | `strict, 11-5` | 200 of 200 | 0.0% | +0.3 [-1.3, +1.1] | not precise |
| 13 | `three groups by own estimate, 11-4` | 200 of 200 | 1.5% | +22.9 [+22.4, +23.3] | not precise |
| 14 | `half of the rounds by own estimate, 11-4` | 200 of 200 | 8.0% | +8.3 [+7.8, +8.7] | not precise |
| 15 | `mixed, 11-4, understated` | 200 of 200 | 90.5% | +3.9 [+3.6, +4.1] | does not recover |
| 16 | `three groups by level, 11-4, understated` | 200 of 200 | 0.0% | +3.9 [+3.2, +4.5] | not precise |
| 17 | `mixed, 11-4, form` | 200 of 200 | 100.0% | -1.9 [-2.1, -1.6] | not settled |
| 18 | `three groups by level, 11-4, form` | 200 of 200 | 0.0% | -2.5 [-2.9, -2.1] | not precise |
| 19 | `mixed, 11-4, changing level` | 200 of 200 | 100.0% | -0.1 [-0.3, 0.0] | recovers |
| 20 | `three groups by level, 11-4, changing level` | 200 of 200 | 3.5% | -0.7 [-1.1, -0.2] | not precise |

### At 7,500 usable matches

| Number | Cell | Leagues with a result | Narrow enough | Median error | Reading |
| --- | --- | --- | --- | --- | --- |
| 1 | `mixed, 11-3` | 200 of 200 | 100.0% | 0.0 [-0.2, +0.2] | recovers |
| 2 | `mixed, 11-4` | 200 of 200 | 100.0% | -0.3 [-0.5, -0.1] | recovers |
| 3 | `mixed, 11-5` | 200 of 200 | 100.0% | -0.1 [-0.3, +0.1] | recovers |
| 4 | `three groups by level, 11-3` | 200 of 200 | 95.0% | -0.7 [-1.1, -0.3] | recovers |
| 5 | `three groups by level, 11-4` | 200 of 200 | 93.0% | -0.8 [-1.0, -0.2] | recovers |
| 6 | `three groups by level, 11-5` | 200 of 200 | 93.0% | -0.4 [-0.7, -0.1] | recovers |
| 7 | `three groups by rating, 11-3` | 200 of 200 | 72.5% | -0.1 [-0.6, +0.3] | recovers |
| 8 | `three groups by rating, 11-4` | 200 of 200 | 81.5% | 0.0 [-0.4, +0.3] | recovers |
| 9 | `three groups by rating, 11-5` | 200 of 200 | 91.5% | +0.1 [-0.2, +0.6] | recovers |
| 10 | `strict, 11-3` | 200 of 200 | 3.0% | -0.6 [-1.0, -0.1] | not precise |
| 11 | `strict, 11-4` | 200 of 200 | 4.5% | -0.7 [-1.4, -0.2] | not precise |
| 12 | `strict, 11-5` | 200 of 200 | 5.5% | -0.1 [-0.9, +0.4] | not precise |
| 13 | `three groups by own estimate, 11-4` | 200 of 200 | 90.5% | +23.0 [+22.8, +23.2] | does not recover |
| 14 | `half of the rounds by own estimate, 11-4` | 200 of 200 | 100.0% | +8.0 [+7.7, +8.4] | does not recover |
| 15 | `mixed, 11-4, understated` | 200 of 200 | 100.0% | +4.3 [+4.0, +4.5] | does not recover |
| 16 | `three groups by level, 11-4, understated` | 200 of 200 | 36.5% | +4.3 [+3.5, +4.7] | not precise |
| 17 | `mixed, 11-4, form` | 200 of 200 | 100.0% | -1.5 [-1.6, -1.4] | recovers |
| 18 | `three groups by level, 11-4, form` | 200 of 200 | 71.0% | -2.2 [-2.6, -1.8] | not settled |
| 19 | `mixed, 11-4, changing level` | 200 of 200 | 100.0% | +0.8 [+0.5, +0.9] | recovers |
| 20 | `three groups by level, 11-4, changing level` | 200 of 200 | 88.0% | -0.5 [-0.8, 0.0] | recovers |

### The cells without a bar

Cells 10 to 12 and 15 to 20 set no bar at 7,500 usable matches. At 2,500, cells 10 to 12 count in the first condition, and cells 15 to 20 set no bar there either. Cells 15 and 16 were expected to miss, because a shared habit cannot be corrected. What the study asks of cells 13 and 14 is in the section "Does the check work".

Of cells 10 to 12 and 15 to 20, this list has each one that is precise and does not recover the true share at 7,500 usable matches:

- `mixed, 11-4, understated`: +4.3 [+4.0, +4.5]

### The figure

The figure has the median error of each cell at each size. An empty mark stands for a cell that is not precise at that size. Where no league of a cell has a result, the figure says so in place of the mark.

![Median error of the measured share in each cell](errors.png)

## Does the check work

A rate "fails" when its whole 95% Wilson interval lies above 5%. "Ready without the check" counts the leagues that have enough data and a narrow interval, so that only the check can stop a verdict.

### Courts by own estimates

The rate is that of a verdict above or below the range, over all leagues of the cell. Where few leagues are ready, a low rate says little about the check. So at least half of the leagues of cell 13 have to be ready at 7,500 usable matches.

| Cell | Usable matches | Ready without the check | Verdicts |
| --- | --- | --- | --- |
| `three groups by own estimate, 11-4` | 2,500 | 3 of 200 | 0.0% [0.0%, 1.9%] |
| `three groups by own estimate, 11-4` | 7,500 | 181 of 200 | 0.0% [0.0%, 1.9%] |
| `half of the rounds by own estimate, 11-4` | 2,500 | 16 of 200 | 0.0% [0.0%, 1.9%] |
| `half of the rounds by own estimate, 11-4` | 7,500 | 200 of 200 | 0.5% [0.1%, 2.8%] |

### Sound leagues that the check blocks

The leagues of cells 1 to 9 are read together, and the rate is among those that are ready. At least one has to be ready at 7,500 usable matches.

| Usable matches | Ready without the check | Blocked |
| --- | --- | --- |
| 2,500 | 681 of 1,800 | 6.6% [5.0%, 8.7%] |
| 7,500 | 1,653 of 1,800 | 0.0% [0.0%, 0.2%] |

The next table has each of cells 1 to 9 alone, for information. The bar is for cells 1 to 9 together. "n/a" stands where no league is ready.

| Cell | 2,500 | 7,500 |
| --- | --- | --- |
| `mixed, 11-3` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `mixed, 11-4` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `mixed, 11-5` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `three groups by level, 11-3` | 25.0% [4.6%, 69.9%] | 0.0% [0.0%, 2.0%] |
| `three groups by level, 11-4` | 0.0% [0.0%, 32.4%] | 0.0% [0.0%, 2.0%] |
| `three groups by level, 11-5` | 0.0% [0.0%, 35.4%] | 0.0% [0.0%, 2.0%] |
| `three groups by rating, 11-3` | 55.6% [26.7%, 81.1%] | 0.0% [0.0%, 2.6%] |
| `three groups by rating, 11-4` | 77.3% [56.6%, 89.9%] | 0.0% [0.0%, 2.3%] |
| `three groups by rating, 11-5` | 68.8% [51.4%, 82.0%] | 0.0% [0.0%, 2.1%] |

## What the rule said

How often each outcome came up in one reading of a league. A single reading reopens nothing.

### At 2,500 usable matches

| Cell | Not enough data | The calculations disagree | Above the range | Below the range | No large miss found |
| --- | --- | --- | --- | --- | --- |
| `mixed, 11-3` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `mixed, 11-4` | 0.5% | 0.0% | 0.0% | 0.0% | 99.5% |
| `mixed, 11-5` | 0.0% | 0.0% | 0.0% | 3.0% | 97.0% |
| `three groups by level, 11-3` | 98.0% | 0.5% | 0.0% | 0.0% | 1.5% |
| `three groups by level, 11-4` | 96.0% | 0.0% | 0.0% | 0.0% | 4.0% |
| `three groups by level, 11-5` | 96.5% | 0.0% | 0.0% | 0.0% | 3.5% |
| `three groups by rating, 11-3` | 95.5% | 2.5% | 0.0% | 0.0% | 2.0% |
| `three groups by rating, 11-4` | 89.0% | 8.5% | 0.0% | 0.0% | 2.5% |
| `three groups by rating, 11-5` | 84.0% | 11.0% | 0.0% | 0.0% | 5.0% |
| `strict, 11-3` | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `strict, 11-4` | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `strict, 11-5` | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `three groups by own estimate, 11-4` | 98.5% | 1.5% | 0.0% | 0.0% | 0.0% |
| `half of the rounds by own estimate, 11-4` | 92.0% | 0.0% | 0.0% | 0.0% | 8.0% |
| `mixed, 11-4, understated` | 9.5% | 0.0% | 0.0% | 0.0% | 90.5% |
| `three groups by level, 11-4, understated` | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `mixed, 11-4, form` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `three groups by level, 11-4, form` | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `mixed, 11-4, changing level` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `three groups by level, 11-4, changing level` | 96.5% | 0.0% | 0.0% | 0.0% | 3.5% |

### At 7,500 usable matches

| Cell | Not enough data | The calculations disagree | Above the range | Below the range | No large miss found |
| --- | --- | --- | --- | --- | --- |
| `mixed, 11-3` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `mixed, 11-4` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `mixed, 11-5` | 0.0% | 0.0% | 0.0% | 3.0% | 97.0% |
| `three groups by level, 11-3` | 5.0% | 0.0% | 0.0% | 0.0% | 95.0% |
| `three groups by level, 11-4` | 7.0% | 0.0% | 0.0% | 0.0% | 93.0% |
| `three groups by level, 11-5` | 7.0% | 0.0% | 0.0% | 4.0% | 89.0% |
| `three groups by rating, 11-3` | 27.5% | 0.0% | 0.0% | 0.0% | 72.5% |
| `three groups by rating, 11-4` | 18.5% | 0.0% | 0.0% | 0.0% | 81.5% |
| `three groups by rating, 11-5` | 8.5% | 0.0% | 0.0% | 1.0% | 90.5% |
| `strict, 11-3` | 97.0% | 0.0% | 0.0% | 0.0% | 3.0% |
| `strict, 11-4` | 95.5% | 0.0% | 0.0% | 0.0% | 4.5% |
| `strict, 11-5` | 94.5% | 0.0% | 0.0% | 1.5% | 4.0% |
| `three groups by own estimate, 11-4` | 9.5% | 90.5% | 0.0% | 0.0% | 0.0% |
| `half of the rounds by own estimate, 11-4` | 0.0% | 28.0% | 0.5% | 0.0% | 71.5% |
| `mixed, 11-4, understated` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `three groups by level, 11-4, understated` | 63.5% | 0.0% | 0.0% | 0.0% | 36.5% |
| `mixed, 11-4, form` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `three groups by level, 11-4, form` | 29.0% | 0.0% | 0.0% | 0.0% | 71.0% |
| `mixed, 11-4, changing level` | 0.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| `three groups by level, 11-4, changing level` | 12.0% | 0.0% | 0.0% | 0.0% | 88.0% |

## For information: the intervals and simpler calculations

Nothing here decides. The errors are medians in percentage points, over the leagues in which that calculation has a result.

- "Holds the true share": how often the 95% interval has the true share in it, among the leagues with a result.
- "Every match the same": the main calculation when each match counts the same, and not each point.
- "Estimates against scores": the points compared with the estimates directly, without ratings.
- "Check": the second calculation, which the rule compares with the first.

### At 2,500 usable matches

| Cell | Median width | Holds the true share | Every match the same | Estimates against scores | Check |
| --- | --- | --- | --- | --- | --- |
| `mixed, 11-3` | 0.086 | 98.5% [95.7%, 99.5%] | +1.8 | -20.0 | +1.5 |
| `mixed, 11-4` | 0.080 | 96.5% [93.0%, 98.3%] | +1.8 | -16.3 | +1.2 |
| `mixed, 11-5` | 0.075 | 99.0% [96.4%, 99.7%] | +1.9 | -13.0 | +1.2 |
| `three groups by level, 11-3` | 0.168 | 97.0% [93.6%, 98.6%] | +2.1 | -23.6 | +1.4 |
| `three groups by level, 11-4` | 0.175 | 98.0% [95.0%, 99.2%] | +2.3 | -19.3 | +1.3 |
| `three groups by level, 11-5` | 0.179 | 100.0% [98.1%, 100.0%] | +2.2 | -15.5 | +1.5 |
| `three groups by rating, 11-3` | 0.158 | 99.5% [97.2%, 99.9%] | +2.6 | -23.9 | +4.6 |
| `three groups by rating, 11-4` | 0.151 | 98.5% [95.7%, 99.5%] | +2.6 | -19.3 | +5.8 |
| `three groups by rating, 11-5` | 0.144 | 99.5% [97.2%, 99.9%] | +2.5 | -15.2 | +6.8 |
| `strict, 11-3` | 0.357 | 98.0% [95.0%, 99.2%] | +3.0 | -25.3 | +1.8 |
| `strict, 11-4` | 0.363 | 98.5% [95.7%, 99.5%] | +2.3 | -20.7 | +1.6 |
| `strict, 11-5` | 0.391 | 98.5% [95.7%, 99.5%] | +3.0 | -16.6 | +1.4 |
| `three groups by own estimate, 11-4` | 0.163 | 0.0% [0.0%, 1.9%] | +24.3 | -16.1 | +1.4 |
| `half of the rounds by own estimate, 11-4` | 0.138 | 48.0% [41.2%, 54.9%] | +11.3 | -16.2 | +1.4 |
| `mixed, 11-4, understated` | 0.104 | 90.5% [85.6%, 93.8%] | +6.5 | -16.5 | +5.8 |
| `three groups by level, 11-4, understated` | 0.228 | 100.0% [98.1%, 100.0%] | +7.4 | -19.8 | +5.9 |
| `mixed, 11-4, form` | 0.088 | 93.5% [89.2%, 96.2%] | +1.3 | -15.8 | +0.5 |
| `three groups by level, 11-4, form` | 0.210 | 96.5% [93.0%, 98.3%] | +1.1 | -18.7 | -0.1 |
| `mixed, 11-4, changing level` | 0.082 | 99.5% [97.2%, 99.9%] | +2.3 | -16.3 | +1.5 |
| `three groups by level, 11-4, changing level` | 0.177 | 98.0% [95.0%, 99.2%] | +2.6 | -19.5 | +1.4 |

### At 7,500 usable matches

| Cell | Median width | Holds the true share | Every match the same | Estimates against scores | Check |
| --- | --- | --- | --- | --- | --- |
| `mixed, 11-3` | 0.062 | 97.5% [94.3%, 98.9%] | +2.1 | -20.0 | +0.8 |
| `mixed, 11-4` | 0.055 | 98.0% [95.0%, 99.2%] | +1.9 | -16.2 | +0.5 |
| `mixed, 11-5` | 0.051 | 99.5% [97.2%, 99.9%] | +2.1 | -13.0 | +0.7 |
| `three groups by level, 11-3` | 0.096 | 96.0% [92.3%, 98.0%] | +2.3 | -23.7 | +0.7 |
| `three groups by level, 11-4` | 0.095 | 98.5% [95.7%, 99.5%] | +2.2 | -19.3 | +0.6 |
| `three groups by level, 11-5` | 0.092 | 98.0% [95.0%, 99.2%] | +2.3 | -15.5 | +0.8 |
| `three groups by rating, 11-3` | 0.110 | 98.5% [95.7%, 99.5%] | +2.8 | -24.5 | +2.9 |
| `three groups by rating, 11-4` | 0.101 | 97.0% [93.6%, 98.6%] | +2.9 | -19.8 | +3.6 |
| `three groups by rating, 11-5` | 0.092 | 99.5% [97.2%, 99.9%] | +2.9 | -15.7 | +4.2 |
| `strict, 11-3` | 0.167 | 97.5% [94.3%, 98.9%] | +3.0 | -25.3 | +1.0 |
| `strict, 11-4` | 0.169 | 97.5% [94.3%, 98.9%] | +2.6 | -20.7 | +0.7 |
| `strict, 11-5` | 0.179 | 99.0% [96.4%, 99.7%] | +2.9 | -16.6 | +0.8 |
| `three groups by own estimate, 11-4` | 0.095 | 0.0% [0.0%, 1.9%] | +24.3 | -16.1 | +1.0 |
| `half of the rounds by own estimate, 11-4` | 0.091 | 1.5% [0.5%, 4.3%] | +10.8 | -16.2 | +0.7 |
| `mixed, 11-4, understated` | 0.073 | 36.5% [30.1%, 43.4%] | +6.7 | -16.5 | +5.2 |
| `three groups by level, 11-4, understated` | 0.127 | 99.5% [97.2%, 99.9%] | +7.6 | -19.8 | +5.3 |
| `mixed, 11-4, form` | 0.058 | 84.5% [78.8%, 88.9%] | +1.5 | -15.8 | -0.3 |
| `three groups by level, 11-4, form` | 0.109 | 92.5% [88.0%, 95.4%] | +1.3 | -18.7 | -0.9 |
| `mixed, 11-4, changing level` | 0.059 | 98.5% [95.7%, 99.5%] | +3.0 | -16.4 | +1.6 |
| `three groups by level, 11-4, changing level` | 0.100 | 95.5% [91.7%, 97.6%] | +2.7 | -19.6 | +0.7 |

## How to run it

`uv run open-eval study --name rating-gap --out <folder>`

`--jobs` sets the number of processes, which changes no result. `--compare <folder>` compares every line of the text files with those of a published report.

## Files

- `cells.csv`: for each cell and size the true share, the median errors, and the median width. The median error of the main calculation has its 95% interval and its reading. The file also has the number of leagues in all, with a result, with an interval that is narrow enough, with the true share in the interval, and with each outcome. Errors are shares, not percentage points. The 95% intervals of the rates and the number of leagues that are ready without the check are not in it.
- `leagues.csv`: one row for each league and size, from which every number of a result can be worked out again with the true shares in `cells.csv`.
