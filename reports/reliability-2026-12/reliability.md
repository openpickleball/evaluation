# Reliability against rating error on simulated leagues

## What this study cannot say

- **No number here is a promise to a player.** Every number describes leagues that we made up. Real leagues can differ in every way.
- **The expected errors depend on our choice of scenarios.** The pooled mapping mixes 11 scenarios with equal weight. Other scenarios, or other weights, would give other expected errors.
- **What an input adds follows from the scenarios.** For example, the true skill of the closed group was drawn with a mean 0.8 lower than the pool's. The change of skill during a break is our assumption too, so the study can't say how fast reliability should fade.
- **A result covers these formulas and strengths.** It does not cover the idea behind them: another formula for the same input can do better or worse.
- **The connectivity measure was not attacked.** Its known weaknesses (openpickleball/engine#86) are not simulated here.
- **Only `v1` was studied.** Other settings of the engine can give other results.
- **It is no ship verdict.** `METHOD.md` section 9 decides on real matches, and this study has none. It also proposes no text for players.

## What was run

Reliability is the number from 0 to 100 that the engine reports beside a rating. This study asks three things of it in leagues where true skill is known. Does the rating error fall as reliability rises? Does the error that a value stands for in one world hold in another? And would another input make it tell more?

- Engine: openpickleball-engine 1.1.0, base settings `v1` (parameter fingerprint f9149f3c38a01efc).
- Seed: 20261227. It is part of the code, and no option changes it.
- Worlds: 16. Leagues in each world: 500.
- Leagues 0 to 99 are the tuning leagues. They fit every mapping and pick the strengths. Leagues 100 to 499 are the test leagues, and every other number comes from them.
- Comparisons: 2,113. Each verdict is corrected for that number.
- After the first run, the text about the price of a candidate was corrected, and a table of the cap's price in the closed groups was added. No number of the study changed. The first output is in commit c5a876f.

### The leagues

- A league has 26 weekly nights with 3 rounds each, and a pool of 28 players. True skill is drawn with mean 3.8 and SD 0.5, and kept within 2.5 to 5.5. Everybody starts new.
- Each player comes on a night with their own chance, drawn from 0.4 to 1. Those who came play random doubles. Whoever finds no seat sits out.
- A match is one game to 11, win by 2. A form term, drawn for each match with an SD of 0.6, is added to the difference of the teams' mean skills. The sum gives the chance of each point through `expected_point_share` on the scale 2.9.
- A match is self-reported with a chance of 75%, and is a league match otherwise. All four players confirm a self-reported one. Matches are rated live, in the order of play.

In most scenarios something happens to a few **special players**, or they do something. The **regulars** are the players who are special at no time in that world.

| Scenario | Special players | What happens |
| --- | --- | --- |
| `steady` | none | Nothing. |
| `drift` | none | Everybody's skill takes a random step with an SD of 0.05 before each night after the first. |
| `shock` | 4 of the pool | Their skill drops by 0.6 before night 14 and stays there. |
| `improvers` | 4 of the pool | Their skill rises by 0.04 before each night from night 9 on. |
| `newcomers` | 4 more players | They join on night 10, with true skills of 2.5, 3.0, 4.6, 5.1. |
| `closed group` | 8 more players | They only ever play each other. Their true skill is drawn with a mean of 3.0. |
| `fixed pairs` | 8 more players | They are 4 pairs who always play together, against anybody. A pair comes together, and the first player's chance to come counts for both. |
| `tanking` | 2 of the pool | They lose every match 0-11 on nights 14 to 18, and then play normally. If they meet as opponents, the match is played normally too. Their true skill does not change. |
| `fabricated` | 4 of the pool | After each night they enter 3 self-reported matches that were never played. One of them wins each 11-0, each time with another partner. The same 3 line-ups come back every night, and the engine counts at most 4 self-reported matches between the same two teams in 90 days. So at most 24 of the 78 made-up matches count (nights 1 to 4 and 14 to 17). |
| `breaks` | 4 of the pool | They are absent on nights 11 to 20. Their skill takes a random step with an SD of 0.05 before each of these nights. |
| `self-reporters` | 8 of the pool | Every match with one of them is self-reported, and every other one is a league match. The form of a self-reported match has an SD of 1.2. |

The other assumptions have no part in the pooled mapping:

| Assumption | Special players | What differs |
| --- | --- | --- |
| `less noise` | none | The form has an SD of 0.3. |
| `more noise` | none | The form has an SD of 1.2. |
| `fast drift` | none | Everybody's skill takes a random step with an SD of 0.1 before each night after the first. |
| `wider skill` | none | True skill has an SD of 0.8. |
| `closed group, same level` | 8 more players | They only ever play each other. Their true skill is drawn with a mean of 3.8. |

Leagues with the same number start each kind of random draw from the same seed in every world. So the worlds in a count are not independent confirmations.

### The rating error

- A **counted match** is a match that the engine took into the ratings. It declines some, such as too many self-reported ones between the same two teams.
- A **reading** is one player after one night. A player has a reading after every night from their first counted match on, also after a night on which they were absent.
- The readings of a special player count from the night on which the event starts. Their earlier ones count nowhere.
- The **error** is the rating minus true skill on that night, minus the regulars' mean of the same difference, as an absolute value. It is on the scale of true skill. So the offset of a closed group counts as error.
- The special players are not part of this reference. But their matches change the ratings of the regulars, and so can shift it.
- The regulars' own offset is left out by this. Everybody starts at 3.5, the mean of true skill is 3.8, and no match inside a pool can correct that.

### How a verdict is made

A league gives one number to a comparison: the mean over its readings. For all scenarios together, one number is the mean over the 11 leagues with the same number, one of each scenario. Repeated readings of a player are not independent, so they never count as separate observations. Each comparison has a 95% t interval over the test leagues that have such a reading, and a wider one that is corrected for the number of comparisons. The verdict looks at the corrected interval, and the first of these that fits is the one given:

- A clear difference: the interval is wholly on one side of 0, and the estimate reaches the bar of that measure.
- A small one: the whole interval lies within the bar on either side of 0.
- **not settled**: neither fits, and the study does not settle which is true.
- **too few leagues**: fewer than 50 leagues have such a reading. There is no interval then.

The intervals leave out the uncertainty of the fitted mappings and of the picked strengths, which come from 100 tuning leagues a world. The bars are our assumptions. A verdict uses the unrounded numbers.

## Does the error fall as the label rises?

The **present label** is the engine's own `reliability()`, without the limit that keeps a player with too few verified matches just below 60. It is cut into seven bins: 0 to below 20, 20 to below 40, 40 to below 60, 60 to below 80, 80 to below 90, 90 to below 100, exactly 100.

Each comparison is the mean error in a bin minus that in the next higher one, in the leagues that have readings in both.

- **falls**: the error is lower in the higher bin, by at least 0.02. This is what a useful label should do.
- **rises**: the error is higher in the higher bin, by at least 0.02.
- **no material difference**: the difference is within 0.02 either way.

| Worlds | Players | falls | rises | no material difference | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- | --- |
| 11 scenarios | regulars | 65 | 0 | 0 | 1 | 0 |
| 11 scenarios | special players | 17 | 4 | 0 | 24 | 9 |
| 5 other assumptions | regulars | 22 | 0 | 1 | 7 | 0 |
| 5 other assumptions | special players | 4 | 0 | 0 | 2 | 0 |
| all | all | 108 | 4 | 1 | 34 | 9 |

![The mean error in each bin of the present label, in every world](error-by-label.png)

### Counts in every world

| World and players | falls | rises | no material difference | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- |
| steady (regulars) | 6 | 0 | 0 | 0 | 0 |
| drift (regulars) | 5 | 0 | 0 | 1 | 0 |
| shock (regulars) | 6 | 0 | 0 | 0 | 0 |
| shock (special players) | 3 | 0 | 0 | 1 | 2 |
| improvers (regulars) | 6 | 0 | 0 | 0 | 0 |
| improvers (special players) | 0 | 1 | 0 | 4 | 1 |
| newcomers (regulars) | 6 | 0 | 0 | 0 | 0 |
| newcomers (special players) | 5 | 0 | 0 | 0 | 1 |
| closed group (regulars) | 6 | 0 | 0 | 0 | 0 |
| closed group (special players) | 0 | 0 | 0 | 6 | 0 |
| fixed pairs (regulars) | 6 | 0 | 0 | 0 | 0 |
| fixed pairs (special players) | 0 | 0 | 0 | 6 | 0 |
| tanking (regulars) | 6 | 0 | 0 | 0 | 0 |
| tanking (special players) | 0 | 3 | 0 | 1 | 2 |
| fabricated (regulars) | 6 | 0 | 0 | 0 | 0 |
| fabricated (special players) | 5 | 0 | 0 | 1 | 0 |
| breaks (regulars) | 6 | 0 | 0 | 0 | 0 |
| breaks (special players) | 0 | 0 | 0 | 4 | 2 |
| self-reporters (regulars) | 6 | 0 | 0 | 0 | 0 |
| self-reporters (special players) | 4 | 0 | 0 | 1 | 1 |
| less noise (regulars) | 5 | 0 | 0 | 1 | 0 |
| more noise (regulars) | 4 | 0 | 1 | 1 | 0 |
| fast drift (regulars) | 1 | 0 | 0 | 5 | 0 |
| wider skill (regulars) | 6 | 0 | 0 | 0 | 0 |
| closed group, same level (regulars) | 6 | 0 | 0 | 0 | 0 |
| closed group, same level (special players) | 4 | 0 | 0 | 2 | 0 |

### Every step

The error in the lower bin minus that in the higher one, and the verdict. `error-steps.csv` has the intervals.

| World | Players | 0 to below 20, then 20 to below 40 | 20 to below 40, then 40 to below 60 | 40 to below 60, then 60 to below 80 | 60 to below 80, then 80 to below 90 | 80 to below 90, then 90 to below 100 | 90 to below 100, then exactly 100 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| steady | regulars | +0.027 falls | +0.035 falls | +0.035 falls | +0.033 falls | +0.027 falls | +0.024 falls |
| drift | regulars | +0.027 falls | +0.030 falls | +0.029 falls | +0.025 falls | +0.022 falls | +0.018 not settled |
| shock | regulars | +0.027 falls | +0.036 falls | +0.034 falls | +0.032 falls | +0.028 falls | +0.022 falls |
| shock | special players | too few leagues | too few leagues | +0.103 falls | +0.021 not settled | +0.054 falls | +0.067 falls |
| improvers | regulars | +0.027 falls | +0.035 falls | +0.034 falls | +0.031 falls | +0.030 falls | +0.024 falls |
| improvers | special players | too few leagues | +0.020 not settled | -0.012 not settled | -0.016 not settled | -0.024 not settled | -0.049 rises |
| newcomers | regulars | +0.026 falls | +0.032 falls | +0.038 falls | +0.029 falls | +0.026 falls | +0.021 falls |
| newcomers | special players | +0.206 falls | +0.161 falls | +0.110 falls | +0.065 falls | +0.032 falls | too few leagues |
| closed group | regulars | +0.024 falls | +0.034 falls | +0.039 falls | +0.031 falls | +0.024 falls | +0.024 falls |
| closed group | special players | +0.001 not settled | 0.000 not settled | +0.010 not settled | +0.005 not settled | +0.012 not settled | +0.008 not settled |
| fixed pairs | regulars | +0.025 falls | +0.033 falls | +0.039 falls | +0.029 falls | +0.026 falls | +0.027 falls |
| fixed pairs | special players | +0.014 not settled | +0.017 not settled | +0.017 not settled | +0.020 not settled | +0.007 not settled | +0.022 not settled |
| tanking | regulars | +0.027 falls | +0.032 falls | +0.024 falls | +0.022 falls | +0.022 falls | +0.025 falls |
| tanking | special players | too few leagues | too few leagues | -0.388 rises | -0.192 rises | -0.136 rises | +0.057 not settled |
| fabricated | regulars | +0.025 falls | +0.035 falls | +0.035 falls | +0.033 falls | +0.027 falls | +0.024 falls |
| fabricated | special players | -0.022 not settled | +0.077 falls | +0.121 falls | +0.067 falls | +0.059 falls | +0.049 falls |
| breaks | regulars | +0.027 falls | +0.035 falls | +0.036 falls | +0.030 falls | +0.026 falls | +0.023 falls |
| breaks | special players | too few leagues | +0.055 not settled | +0.026 not settled | +0.014 not settled | +0.031 not settled | too few leagues |
| self-reporters | regulars | +0.023 falls | +0.028 falls | +0.034 falls | +0.035 falls | +0.027 falls | +0.031 falls |
| self-reporters | special players | +0.021 not settled | +0.038 falls | +0.035 falls | +0.036 falls | +0.029 falls | too few leagues |
| less noise | regulars | +0.045 falls | +0.041 falls | +0.037 falls | +0.027 falls | +0.023 falls | +0.017 not settled |
| more noise | regulars | -0.004 no material difference | +0.020 not settled | +0.036 falls | +0.037 falls | +0.033 falls | +0.031 falls |
| fast drift | regulars | +0.019 not settled | +0.021 falls | +0.016 not settled | +0.018 not settled | +0.012 not settled | +0.008 not settled |
| wider skill | regulars | +0.080 falls | +0.082 falls | +0.057 falls | +0.044 falls | +0.032 falls | +0.028 falls |
| closed group, same level | regulars | +0.025 falls | +0.033 falls | +0.039 falls | +0.029 falls | +0.025 falls | +0.025 falls |
| closed group, same level | special players | +0.024 falls | +0.029 falls | +0.031 falls | +0.026 falls | +0.013 not settled | -0.002 not settled |

## Does a stated error hold in another world?

A **mapping** gives the expected error at each whole value of a label. It is the mean error of the tuning leagues there, made so that it never rises with the label. A label is rounded down to a whole number before a mapping is used.

- **The steady mapping** is fitted on the world in which nothing happens.
- **The pooled mapping** is fitted on all 11 scenarios together, with the readings of all players. So a scenario is not new to it. Only the other assumptions are.

Each comparison is the observed error minus the one that the mapping states, in one bin of the present label.

- **stated error too small**: the ratings are further off than the mapping says, by at least 0.05.
- **stated error too large**: they are closer than the mapping says, by at least 0.05.
- **holds**: the difference is within 0.05 either way.

| Mapping | Worlds | Players | stated error too small | stated error too large | holds | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- | --- | --- |
| steady | 11 scenarios | regulars | 0 | 0 | 75 | 2 | 0 |
| steady | 11 scenarios | special players | 39 | 0 | 1 | 14 | 9 |
| steady | 5 other assumptions | regulars | 14 | 0 | 20 | 1 | 0 |
| steady | 5 other assumptions | special players | 0 | 0 | 3 | 4 | 0 |
| steady | all | all | 53 | 0 | 99 | 21 | 9 |
| pooled | 11 scenarios | regulars | 0 | 0 | 77 | 0 | 0 |
| pooled | 11 scenarios | special players | 34 | 0 | 11 | 9 | 9 |
| pooled | 5 other assumptions | regulars | 10 | 6 | 17 | 2 | 0 |
| pooled | 5 other assumptions | special players | 0 | 0 | 6 | 1 | 0 |
| pooled | all | all | 44 | 6 | 111 | 12 | 9 |

![The observed error minus the one that the pooled mapping states, in every world](stated-errors.png)

### The steady mapping

Counts in every world:

| World and players | stated error too small | stated error too large | holds | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- |
| steady (regulars) | 0 | 0 | 7 | 0 | 0 |
| drift (regulars) | 0 | 0 | 7 | 0 | 0 |
| shock (regulars) | 0 | 0 | 7 | 0 | 0 |
| shock (special players) | 5 | 0 | 0 | 0 | 2 |
| improvers (regulars) | 0 | 0 | 7 | 0 | 0 |
| improvers (special players) | 4 | 0 | 0 | 2 | 1 |
| newcomers (regulars) | 0 | 0 | 7 | 0 | 0 |
| newcomers (special players) | 6 | 0 | 0 | 0 | 1 |
| closed group (regulars) | 0 | 0 | 7 | 0 | 0 |
| closed group (special players) | 7 | 0 | 0 | 0 | 0 |
| fixed pairs (regulars) | 0 | 0 | 7 | 0 | 0 |
| fixed pairs (special players) | 5 | 0 | 1 | 1 | 0 |
| tanking (regulars) | 0 | 0 | 7 | 0 | 0 |
| tanking (special players) | 5 | 0 | 0 | 0 | 2 |
| fabricated (regulars) | 0 | 0 | 7 | 0 | 0 |
| fabricated (special players) | 7 | 0 | 0 | 0 | 0 |
| breaks (regulars) | 0 | 0 | 7 | 0 | 0 |
| breaks (special players) | 0 | 0 | 0 | 5 | 2 |
| self-reporters (regulars) | 0 | 0 | 5 | 2 | 0 |
| self-reporters (special players) | 0 | 0 | 0 | 6 | 1 |
| less noise (regulars) | 0 | 0 | 7 | 0 | 0 |
| more noise (regulars) | 7 | 0 | 0 | 0 | 0 |
| fast drift (regulars) | 4 | 0 | 2 | 1 | 0 |
| wider skill (regulars) | 3 | 0 | 4 | 0 | 0 |
| closed group, same level (regulars) | 0 | 0 | 7 | 0 | 0 |
| closed group, same level (special players) | 0 | 0 | 3 | 4 | 0 |

The observed error minus the stated one in each bin, and the verdict. `stated-errors.csv` has the intervals.

| World | Players | 0 to below 20 | 20 to below 40 | 40 to below 60 | 60 to below 80 | 80 to below 90 | 90 to below 100 | exactly 100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| steady | regulars | +0.001 holds | +0.002 holds | +0.006 holds | +0.007 holds | +0.002 holds | +0.002 holds | -0.001 holds |
| drift | regulars | +0.006 holds | +0.006 holds | +0.016 holds | +0.022 holds | +0.025 holds | +0.030 holds | +0.033 holds |
| shock | regulars | +0.001 holds | +0.001 holds | +0.005 holds | +0.006 holds | +0.003 holds | +0.002 holds | +0.001 holds |
| shock | special players | too few leagues | too few leagues | +0.261 stated error too small | +0.216 stated error too small | +0.223 stated error too small | +0.196 stated error too small | +0.158 stated error too small |
| improvers | regulars | +0.001 holds | +0.001 holds | +0.006 holds | +0.006 holds | +0.004 holds | +0.001 holds | -0.002 holds |
| improvers | special players | too few leagues | +0.033 not settled | +0.040 not settled | +0.085 stated error too small | +0.127 stated error too small | +0.179 stated error too small | +0.244 stated error too small |
| newcomers | regulars | +0.002 holds | +0.002 holds | +0.010 holds | +0.007 holds | +0.005 holds | +0.007 holds | +0.006 holds |
| newcomers | special players | +0.470 stated error too small | +0.291 stated error too small | +0.170 stated error too small | +0.094 stated error too small | +0.057 stated error too small | +0.053 stated error too small | too few leagues |
| closed group | regulars | -0.001 holds | +0.002 holds | +0.008 holds | +0.004 holds | 0.000 holds | +0.004 holds | +0.001 holds |
| closed group | special players | +0.401 stated error too small | +0.428 stated error too small | +0.468 stated error too small | +0.492 stated error too small | +0.515 stated error too small | +0.527 stated error too small | +0.538 stated error too small |
| fixed pairs | regulars | +0.002 holds | +0.004 holds | +0.011 holds | +0.007 holds | +0.006 holds | +0.008 holds | +0.001 holds |
| fixed pairs | special players | +0.021 holds | +0.037 not settled | +0.058 stated error too small | +0.077 stated error too small | +0.085 stated error too small | +0.105 stated error too small | +0.107 stated error too small |
| tanking | regulars | +0.002 holds | +0.002 holds | +0.010 holds | +0.021 holds | +0.026 holds | +0.032 holds | +0.027 holds |
| tanking | special players | too few leagues | too few leagues | +0.357 stated error too small | +0.511 stated error too small | +0.665 stated error too small | +0.820 stated error too small | +0.811 stated error too small |
| fabricated | regulars | +0.002 holds | +0.005 holds | +0.009 holds | +0.009 holds | +0.004 holds | +0.005 holds | +0.002 holds |
| fabricated | special players | +0.233 stated error too small | +0.279 stated error too small | +0.243 stated error too small | +0.157 stated error too small | +0.117 stated error too small | +0.086 stated error too small | +0.059 stated error too small |
| breaks | regulars | +0.001 holds | +0.001 holds | +0.005 holds | +0.004 holds | +0.002 holds | +0.003 holds | +0.001 holds |
| breaks | special players | too few leagues | +0.025 not settled | +0.023 not settled | +0.035 not settled | +0.048 not settled | +0.032 not settled | too few leagues |
| self-reporters | regulars | +0.026 holds | +0.029 holds | +0.041 not settled | +0.042 not settled | +0.035 holds | +0.036 holds | +0.026 holds |
| self-reporters | special players | +0.039 not settled | +0.043 not settled | +0.046 not settled | +0.046 not settled | +0.038 not settled | +0.033 not settled | too few leagues |
| less noise | regulars | -0.018 holds | -0.036 holds | -0.037 holds | -0.039 holds | -0.038 holds | -0.033 holds | -0.029 holds |
| more noise | regulars | +0.050 stated error too small | +0.081 stated error too small | +0.101 stated error too small | +0.101 stated error too small | +0.092 stated error too small | +0.087 stated error too small | +0.077 stated error too small |
| fast drift | regulars | +0.015 holds | +0.023 holds | +0.042 not settled | +0.061 stated error too small | +0.071 stated error too small | +0.087 stated error too small | +0.099 stated error too small |
| wider skill | regulars | +0.156 stated error too small | +0.103 stated error too small | +0.061 stated error too small | +0.039 holds | +0.023 holds | +0.018 holds | +0.011 holds |
| closed group, same level | regulars | -0.001 holds | +0.002 holds | +0.008 holds | +0.004 holds | +0.003 holds | +0.006 holds | +0.002 holds |
| closed group, same level | special players | +0.015 holds | +0.019 holds | +0.029 holds | +0.033 not settled | +0.035 not settled | +0.046 not settled | +0.091 not settled |

### The pooled mapping

Counts in every world:

| World and players | stated error too small | stated error too large | holds | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- |
| steady (regulars) | 0 | 0 | 7 | 0 | 0 |
| drift (regulars) | 0 | 0 | 7 | 0 | 0 |
| shock (regulars) | 0 | 0 | 7 | 0 | 0 |
| shock (special players) | 5 | 0 | 0 | 0 | 2 |
| improvers (regulars) | 0 | 0 | 7 | 0 | 0 |
| improvers (special players) | 4 | 0 | 0 | 2 | 1 |
| newcomers (regulars) | 0 | 0 | 7 | 0 | 0 |
| newcomers (special players) | 4 | 0 | 0 | 2 | 1 |
| closed group (regulars) | 0 | 0 | 7 | 0 | 0 |
| closed group (special players) | 7 | 0 | 0 | 0 | 0 |
| fixed pairs (regulars) | 0 | 0 | 7 | 0 | 0 |
| fixed pairs (special players) | 3 | 0 | 2 | 2 | 0 |
| tanking (regulars) | 0 | 0 | 7 | 0 | 0 |
| tanking (special players) | 5 | 0 | 0 | 0 | 2 |
| fabricated (regulars) | 0 | 0 | 7 | 0 | 0 |
| fabricated (special players) | 6 | 0 | 0 | 1 | 0 |
| breaks (regulars) | 0 | 0 | 7 | 0 | 0 |
| breaks (special players) | 0 | 0 | 3 | 2 | 2 |
| self-reporters (regulars) | 0 | 0 | 7 | 0 | 0 |
| self-reporters (special players) | 0 | 0 | 6 | 0 | 1 |
| less noise (regulars) | 0 | 6 | 0 | 1 | 0 |
| more noise (regulars) | 6 | 0 | 1 | 0 | 0 |
| fast drift (regulars) | 2 | 0 | 4 | 1 | 0 |
| wider skill (regulars) | 2 | 0 | 5 | 0 | 0 |
| closed group, same level (regulars) | 0 | 0 | 7 | 0 | 0 |
| closed group, same level (special players) | 0 | 0 | 6 | 1 | 0 |

The observed error minus the stated one in each bin, and the verdict. `stated-errors.csv` has the intervals.

| World | Players | 0 to below 20 | 20 to below 40 | 40 to below 60 | 60 to below 80 | 80 to below 90 | 90 to below 100 | exactly 100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| steady | regulars | -0.021 holds | -0.019 holds | -0.021 holds | -0.022 holds | -0.027 holds | -0.027 holds | -0.023 holds |
| drift | regulars | -0.017 holds | -0.015 holds | -0.011 holds | -0.007 holds | -0.004 holds | +0.001 holds | +0.011 holds |
| shock | regulars | -0.021 holds | -0.020 holds | -0.022 holds | -0.023 holds | -0.026 holds | -0.027 holds | -0.021 holds |
| shock | special players | too few leagues | too few leagues | +0.234 stated error too small | +0.187 stated error too small | +0.194 stated error too small | +0.167 stated error too small | +0.136 stated error too small |
| improvers | regulars | -0.021 holds | -0.020 holds | -0.021 holds | -0.023 holds | -0.025 holds | -0.028 holds | -0.024 holds |
| improvers | special players | too few leagues | +0.012 not settled | +0.012 not settled | +0.056 stated error too small | +0.099 stated error too small | +0.150 stated error too small | +0.222 stated error too small |
| newcomers | regulars | -0.021 holds | -0.019 holds | -0.017 holds | -0.022 holds | -0.023 holds | -0.022 holds | -0.016 holds |
| newcomers | special players | +0.448 stated error too small | +0.270 stated error too small | +0.143 stated error too small | +0.065 stated error too small | +0.029 not settled | +0.023 not settled | too few leagues |
| closed group | regulars | -0.023 holds | -0.019 holds | -0.019 holds | -0.025 holds | -0.028 holds | -0.025 holds | -0.021 holds |
| closed group | special players | +0.374 stated error too small | +0.407 stated error too small | +0.441 stated error too small | +0.463 stated error too small | +0.487 stated error too small | +0.497 stated error too small | +0.516 stated error too small |
| fixed pairs | regulars | -0.020 holds | -0.017 holds | -0.016 holds | -0.022 holds | -0.023 holds | -0.022 holds | -0.021 holds |
| fixed pairs | special players | -0.002 holds | +0.016 holds | +0.031 not settled | +0.048 not settled | +0.057 stated error too small | +0.076 stated error too small | +0.085 stated error too small |
| tanking | regulars | -0.021 holds | -0.019 holds | -0.017 holds | -0.008 holds | -0.002 holds | +0.003 holds | +0.005 holds |
| tanking | special players | too few leagues | too few leagues | +0.329 stated error too small | +0.482 stated error too small | +0.636 stated error too small | +0.791 stated error too small | +0.789 stated error too small |
| fabricated | regulars | -0.020 holds | -0.016 holds | -0.018 holds | -0.020 holds | -0.025 holds | -0.024 holds | -0.021 holds |
| fabricated | special players | +0.208 stated error too small | +0.258 stated error too small | +0.216 stated error too small | +0.128 stated error too small | +0.089 stated error too small | +0.057 stated error too small | +0.037 not settled |
| breaks | regulars | -0.021 holds | -0.020 holds | -0.022 holds | -0.025 holds | -0.027 holds | -0.026 holds | -0.021 holds |
| breaks | special players | too few leagues | +0.004 not settled | -0.004 holds | +0.006 holds | +0.019 not settled | +0.002 holds | too few leagues |
| self-reporters | regulars | +0.003 holds | +0.008 holds | +0.014 holds | +0.013 holds | +0.007 holds | +0.007 holds | +0.004 holds |
| self-reporters | special players | +0.017 holds | +0.022 holds | +0.019 holds | +0.017 holds | +0.009 holds | +0.003 holds | too few leagues |
| less noise | regulars | -0.040 not settled | -0.057 stated error too large | -0.064 stated error too large | -0.068 stated error too large | -0.067 stated error too large | -0.062 stated error too large | -0.051 stated error too large |
| more noise | regulars | +0.028 holds | +0.060 stated error too small | +0.074 stated error too small | +0.072 stated error too small | +0.064 stated error too small | +0.058 stated error too small | +0.055 stated error too small |
| fast drift | regulars | -0.008 holds | +0.002 holds | +0.015 holds | +0.032 holds | +0.043 not settled | +0.058 stated error too small | +0.077 stated error too small |
| wider skill | regulars | +0.134 stated error too small | +0.082 stated error too small | +0.034 holds | +0.010 holds | -0.005 holds | -0.011 holds | -0.011 holds |
| closed group, same level | regulars | -0.023 holds | -0.019 holds | -0.019 holds | -0.025 holds | -0.025 holds | -0.023 holds | -0.020 holds |
| closed group, same level | special players | -0.012 holds | -0.002 holds | +0.002 holds | +0.004 holds | +0.006 holds | +0.016 holds | +0.069 not settled |

## Does another input tell more?

### The labels

Each label below is worked out beside the engine, and none is given back to it. So all of them belong to the same ratings. A **miss** is the point share of a player's team minus the one that the engine predicted before the match.

| Label | What it is | Strengths | In engine 1.1.0? |
| --- | --- | --- | --- |
| connectivity cap | At most C while the engine's `connected` is false. That is so for a group that never meets the others, and also for a player who is not yet tied to enough others. So the cap also holds most players in their first nights, regulars included. | C = 55, 40, 20 | yes, as an option that is off by default |
| partner concentration | The present label x (1 - r x max(0, (s - 0.25) / 0.75)), where s is the share of the counted matches with the most frequent partner. No change below 5 counted matches. | r = 0.25, 0.50, 0.75 | no, it keeps no match count for each partner |
| self-reported share | The present label x (1 - r x s), where s is the share of the counted matches that are self-reported. | r = 0.25, 0.50, 0.75 | no, but it has the counts |
| faster inactivity | The present formula, with the RD as of the night taken as sqrt(RD^2 + d^2 x days since the player's last counted match), at most 0.8. The engine has d = 0.012. After a night on which the player had a counted match, it equals the present label. So it can only differ while a player has none. | d = 0.02, 0.04, 0.08 | no. openpickleball/engine#196 describes it, closed as not planned |
| leaning misses | The present label x (1 - r x min(1, max(0, (z - 1) / 2))), where z is the absolute sum of the last 20 misses, divided by the root of their sum of squares. No change below 5 misses, or when all are 0. | r = 0.25, 0.50, 0.75 | no, but each miss is in the match result |
| change-point flag | At most C for 10 counted matches after a flag. Two sums start at 0. With x = miss / 0.18, each counted match adds x - 0.25 to one and -x - 0.25 to the other, and neither falls below 0. When one is above 6, both go back to 0 and the player is flagged. | C = 55, 40, 20 | no |
| all together | The label of `faster inactivity` x the factors of `partner concentration`, `self-reported share` and `leaning misses`, and at most the lower of the caps that apply. Each at its middle strength. | one | no |
| RD alone | The RD on that night, from 0 at its maximum to 100. | reference | it has the RD |
| matches | The counted matches, at most 100. | reference | it has the count |

### The measure

The **loss** of a label is the mean squared difference between the error and the one that the label's own pooled mapping gives. A lower loss means that the label tells more about the error. A label that is lower for everybody by one rule gains next to nothing by that, because every label has a mapping of its own.

Each comparison is the loss of the present label, or of a reference, minus that of the other label. So a difference above 0 favours the other label.

- **better**: the loss is lower, by at least 0.002.
- **worse**: the loss is higher, by at least 0.002.
- **no material difference**: the difference is within 0.002 either way.

### How often each verdict came up

These counts are over the labels at all their strengths. The labels are compared with the present one, and the candidates also with each of the two references. The next section has the candidates one by one.

| Compared with | Worlds | Players | better | worse | no material difference | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- | --- | --- |
| the present label | 11 scenarios | regulars | 0 | 0 | 231 | 0 | 0 |
| the present label | 11 scenarios | special players | 25 | 20 | 131 | 13 | 0 |
| the present label | 5 other assumptions | regulars | 0 | 0 | 105 | 0 | 0 |
| the present label | 5 other assumptions | special players | 0 | 3 | 18 | 0 | 0 |
| the present label | all | all | 25 | 23 | 485 | 13 | 0 |
| the present label | all scenarios together | all players | 0 | 0 | 21 | 0 | 0 |
| `RD alone` | 11 scenarios | regulars | 0 | 0 | 209 | 0 | 0 |
| `RD alone` | 11 scenarios | special players | 26 | 15 | 118 | 12 | 0 |
| `RD alone` | 5 other assumptions | regulars | 0 | 0 | 95 | 0 | 0 |
| `RD alone` | 5 other assumptions | special players | 0 | 3 | 16 | 0 | 0 |
| `RD alone` | all | all | 26 | 18 | 438 | 12 | 0 |
| `RD alone` | all scenarios together | all players | 0 | 0 | 19 | 0 | 0 |
| `matches` | 11 scenarios | regulars | 0 | 0 | 209 | 0 | 0 |
| `matches` | 11 scenarios | special players | 45 | 12 | 98 | 16 | 0 |
| `matches` | 5 other assumptions | regulars | 0 | 0 | 95 | 0 | 0 |
| `matches` | 5 other assumptions | special players | 0 | 3 | 16 | 0 | 0 |
| `matches` | all | all | 45 | 15 | 418 | 16 | 0 |
| `matches` | all scenarios together | all players | 0 | 0 | 19 | 0 | 0 |

Compared with the present label, 21 labels in each world:

| World and players | better | worse | no material difference | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- |
| steady (regulars) | 0 | 0 | 21 | 0 | 0 |
| drift (regulars) | 0 | 0 | 21 | 0 | 0 |
| shock (regulars) | 0 | 0 | 21 | 0 | 0 |
| shock (special players) | 0 | 3 | 15 | 3 | 0 |
| improvers (regulars) | 0 | 0 | 21 | 0 | 0 |
| improvers (special players) | 0 | 0 | 20 | 1 | 0 |
| newcomers (regulars) | 0 | 0 | 21 | 0 | 0 |
| newcomers (special players) | 2 | 3 | 14 | 2 | 0 |
| closed group (regulars) | 0 | 0 | 21 | 0 | 0 |
| closed group (special players) | 5 | 7 | 8 | 1 | 0 |
| fixed pairs (regulars) | 0 | 0 | 21 | 0 | 0 |
| fixed pairs (special players) | 3 | 0 | 17 | 1 | 0 |
| tanking (regulars) | 0 | 0 | 21 | 0 | 0 |
| tanking (special players) | 10 | 6 | 3 | 2 | 0 |
| fabricated (regulars) | 0 | 0 | 21 | 0 | 0 |
| fabricated (special players) | 5 | 1 | 13 | 2 | 0 |
| breaks (regulars) | 0 | 0 | 21 | 0 | 0 |
| breaks (special players) | 0 | 0 | 20 | 1 | 0 |
| self-reporters (regulars) | 0 | 0 | 21 | 0 | 0 |
| self-reporters (special players) | 0 | 0 | 21 | 0 | 0 |
| less noise (regulars) | 0 | 0 | 21 | 0 | 0 |
| more noise (regulars) | 0 | 0 | 21 | 0 | 0 |
| fast drift (regulars) | 0 | 0 | 21 | 0 | 0 |
| wider skill (regulars) | 0 | 0 | 21 | 0 | 0 |
| closed group, same level (regulars) | 0 | 0 | 21 | 0 | 0 |
| closed group, same level (special players) | 0 | 3 | 18 | 0 | 0 |

Compared with `RD alone`, 19 labels in each world:

| World and players | better | worse | no material difference | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- |
| steady (regulars) | 0 | 0 | 19 | 0 | 0 |
| drift (regulars) | 0 | 0 | 19 | 0 | 0 |
| shock (regulars) | 0 | 0 | 19 | 0 | 0 |
| shock (special players) | 0 | 3 | 13 | 3 | 0 |
| improvers (regulars) | 0 | 0 | 19 | 0 | 0 |
| improvers (special players) | 0 | 0 | 18 | 1 | 0 |
| newcomers (regulars) | 0 | 0 | 19 | 0 | 0 |
| newcomers (special players) | 2 | 3 | 13 | 1 | 0 |
| closed group (regulars) | 0 | 0 | 19 | 0 | 0 |
| closed group (special players) | 6 | 3 | 8 | 2 | 0 |
| fixed pairs (regulars) | 0 | 0 | 19 | 0 | 0 |
| fixed pairs (special players) | 3 | 0 | 15 | 1 | 0 |
| tanking (regulars) | 0 | 0 | 19 | 0 | 0 |
| tanking (special players) | 10 | 6 | 2 | 1 | 0 |
| fabricated (regulars) | 0 | 0 | 19 | 0 | 0 |
| fabricated (special players) | 5 | 0 | 12 | 2 | 0 |
| breaks (regulars) | 0 | 0 | 19 | 0 | 0 |
| breaks (special players) | 0 | 0 | 18 | 1 | 0 |
| self-reporters (regulars) | 0 | 0 | 19 | 0 | 0 |
| self-reporters (special players) | 0 | 0 | 19 | 0 | 0 |
| less noise (regulars) | 0 | 0 | 19 | 0 | 0 |
| more noise (regulars) | 0 | 0 | 19 | 0 | 0 |
| fast drift (regulars) | 0 | 0 | 19 | 0 | 0 |
| wider skill (regulars) | 0 | 0 | 19 | 0 | 0 |
| closed group, same level (regulars) | 0 | 0 | 19 | 0 | 0 |
| closed group, same level (special players) | 0 | 3 | 16 | 0 | 0 |

Compared with `matches`, 19 labels in each world:

| World and players | better | worse | no material difference | not settled | too few leagues |
| --- | --- | --- | --- | --- | --- |
| steady (regulars) | 0 | 0 | 19 | 0 | 0 |
| drift (regulars) | 0 | 0 | 19 | 0 | 0 |
| shock (regulars) | 0 | 0 | 19 | 0 | 0 |
| shock (special players) | 0 | 3 | 14 | 2 | 0 |
| improvers (regulars) | 0 | 0 | 19 | 0 | 0 |
| improvers (special players) | 0 | 0 | 18 | 1 | 0 |
| newcomers (regulars) | 0 | 0 | 19 | 0 | 0 |
| newcomers (special players) | 2 | 3 | 12 | 2 | 0 |
| closed group (regulars) | 0 | 0 | 19 | 0 | 0 |
| closed group (special players) | 11 | 0 | 3 | 5 | 0 |
| fixed pairs (regulars) | 0 | 0 | 19 | 0 | 0 |
| fixed pairs (special players) | 3 | 0 | 15 | 1 | 0 |
| tanking (regulars) | 0 | 0 | 19 | 0 | 0 |
| tanking (special players) | 10 | 6 | 1 | 2 | 0 |
| fabricated (regulars) | 0 | 0 | 19 | 0 | 0 |
| fabricated (special players) | 19 | 0 | 0 | 0 | 0 |
| breaks (regulars) | 0 | 0 | 19 | 0 | 0 |
| breaks (special players) | 0 | 0 | 18 | 1 | 0 |
| self-reporters (regulars) | 0 | 0 | 19 | 0 | 0 |
| self-reporters (special players) | 0 | 0 | 17 | 2 | 0 |
| less noise (regulars) | 0 | 0 | 19 | 0 | 0 |
| more noise (regulars) | 0 | 0 | 19 | 0 | 0 |
| fast drift (regulars) | 0 | 0 | 19 | 0 | 0 |
| wider skill (regulars) | 0 | 0 | 19 | 0 | 0 |
| closed group, same level (regulars) | 0 | 0 | 19 | 0 | 0 |
| closed group, same level (special players) | 0 | 3 | 16 | 0 | 0 |

## The candidates

Each candidate stands here at one strength: the one with the lowest loss on the tuning leagues of all scenarios. The test leagues had no part in the pick.

- **Adds something in**: the worlds and players for which the candidate was better than the present label, than `RD alone` and than `matches`.
- The next five columns count its verdicts against the present label in all 26 pairs of a world and a kind of player.
- The four after them are single verdicts against the present label. The first of them is over all players of all scenarios.
- **The price for a regular** is in the last two columns: how many counted matches a regular of `steady` needed until the label was `established`, which means at least 60 with at least 3 verified matches. It is the median over all these players.

| Candidate | Adds something in | better | worse | no material difference | not settled | too few leagues | All scenarios together | Regulars of `steady` | Regulars of `improvers` | The improvers | Matches to `established` | Matches to `established`, present label |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| connectivity cap, 20 (picked from 3) | 2 of 26: newcomers (special players); closed group (special players) | 2 | 3 | 21 | 0 | 0 | no material difference | no material difference | no material difference | no material difference | 19 | 19 |
| partner concentration, 0.75 (picked from 3) | 1 of 26: closed group (special players) | 1 | 1 | 23 | 1 | 0 | no material difference | no material difference | no material difference | no material difference | 19 | 19 |
| self-reported share, 0.25 (picked from 3) | 0 of 26 | 0 | 0 | 25 | 1 | 0 | no material difference | no material difference | no material difference | no material difference | 26 | 19 |
| faster inactivity, 0.02 (picked from 3) | 0 of 26 | 0 | 0 | 26 | 0 | 0 | no material difference | no material difference | no material difference | no material difference | 19 | 19 |
| leaning misses, 0.25 (picked from 3) | 2 of 26: tanking (special players); fabricated (special players) | 2 | 0 | 24 | 0 | 0 | no material difference | no material difference | no material difference | no material difference | 20 | 19 |
| change-point flag, 55 (picked from 3) | 1 of 26: tanking (special players) | 1 | 0 | 25 | 0 | 0 | no material difference | no material difference | no material difference | no material difference | 19 | 19 |
| all together | 4 of 26: closed group (special players); fixed pairs (special players); tanking (special players); fabricated (special players) | 4 | 1 | 21 | 0 | 0 | no material difference | no material difference | no material difference | no material difference | not reached | 19 |

For a cap, the price falls on the players whom it holds. Any candidate can cost other players more than it costs a regular of `steady`. `established.csv` has the share of readings that are `established` for each world and kind of player.

`label-comparisons.csv` has every strength with its intervals, and `picked-strengths.csv` the losses that the strengths were picked by.

### The connectivity cap and the offset of a closed group

A closed group never plays anybody else, so nothing in its matches shows how its level compares with that of the pool. Any gain for such a group depends on the offset that we chose. In `closed group` the true skill of the group is drawn with a mean 0.8 lower than the pool's, and in `closed group, same level` with the same mean. This is the connectivity cap at its picked strength (`connectivity cap, 20`) against the present label, with the corrected interval:

| World | Players | Difference in loss | Interval | Verdict |
| --- | --- | --- | --- | --- |
| closed group | special players | +0.08990 | [+0.08127, +0.09852] | better |
| closed group | regulars | -0.00017 | [-0.00031, -0.00004] | no material difference |
| closed group, same level | special players | -0.01371 | [-0.01743, -0.01000] | worse |
| closed group, same level | regulars | -0.00019 | [-0.00033, -0.00005] | no material difference |

Only part of the price stands in the table above, with the candidates: the matches that a regular of `steady` needs. What the cap costs the players of these two worlds is in the share of their readings that are `established`:

| World | Players | Present label | `connectivity cap, 20` |
| --- | --- | --- | --- |
| closed group | special players | 50.4% | 0.0% |
| closed group | regulars | 63.6% | 63.6% |
| closed group, same level | special players | 50.4% | 0.0% |
| closed group, same level | regulars | 63.6% | 63.6% |

## For information

These numbers have no verdict, and nothing should be read into a small difference between two of them. Unless a text says otherwise, a mean or a share is the mean over the test leagues of that of each league. `n/a` means that no league has such a reading.

### The error in each bin of the present label

The mean error:

| World | Players | 0 to below 20 | 20 to below 40 | 40 to below 60 | 60 to below 80 | 80 to below 90 | 90 to below 100 | exactly 100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| steady | regulars | 0.367 | 0.341 | 0.305 | 0.271 | 0.238 | 0.211 | 0.187 |
| drift | regulars | 0.372 | 0.345 | 0.316 | 0.286 | 0.261 | 0.239 | 0.221 |
| shock | regulars | 0.367 | 0.340 | 0.304 | 0.270 | 0.239 | 0.211 | 0.189 |
| shock | special players | 0.689* | 0.497* | 0.555 | 0.476 | 0.458 | 0.404 | 0.346 |
| improvers | regulars | 0.367 | 0.340 | 0.305 | 0.270 | 0.240 | 0.210 | 0.186 |
| improvers | special players | 0.462* | 0.366 | 0.335 | 0.347 | 0.363 | 0.388 | 0.432 |
| newcomers | regulars | 0.367 | 0.341 | 0.309 | 0.271 | 0.241 | 0.215 | 0.194 |
| newcomers | special players | 0.836 | 0.630 | 0.469 | 0.359 | 0.294 | 0.268 | 0.282* |
| closed group | regulars | 0.365 | 0.341 | 0.307 | 0.268 | 0.236 | 0.213 | 0.189 |
| closed group | special players | 0.768 | 0.767 | 0.767 | 0.757 | 0.752 | 0.741 | 0.726 |
| fixed pairs | regulars | 0.368 | 0.342 | 0.310 | 0.271 | 0.242 | 0.216 | 0.189 |
| fixed pairs | special players | 0.389 | 0.375 | 0.357 | 0.341 | 0.321 | 0.314 | 0.295 |
| tanking | regulars | 0.367 | 0.341 | 0.309 | 0.285 | 0.263 | 0.240 | 0.215 |
| tanking | special players | n/a | 0.282* | 0.650 | 0.770 | 0.900 | 1.029 | 0.999 |
| fabricated | regulars | 0.368 | 0.343 | 0.308 | 0.273 | 0.240 | 0.213 | 0.189 |
| fabricated | special players | 0.601 | 0.618 | 0.541 | 0.420 | 0.353 | 0.294 | 0.247 |
| breaks | regulars | 0.367 | 0.340 | 0.305 | 0.268 | 0.238 | 0.212 | 0.189 |
| breaks | special players | 0.411* | 0.360 | 0.320 | 0.300 | 0.286 | 0.250 | 0.168* |
| self-reporters | regulars | 0.391 | 0.368 | 0.340 | 0.306 | 0.271 | 0.244 | 0.214 |
| self-reporters | special players | 0.405 | 0.384 | 0.346 | 0.311 | 0.274 | 0.245 | 0.242* |
| less noise | regulars | 0.348 | 0.303 | 0.262 | 0.225 | 0.198 | 0.175 | 0.159 |
| more noise | regulars | 0.416 | 0.420 | 0.401 | 0.365 | 0.328 | 0.296 | 0.265 |
| fast drift | regulars | 0.381 | 0.362 | 0.341 | 0.325 | 0.307 | 0.295 | 0.287 |
| wider skill | regulars | 0.522 | 0.442 | 0.360 | 0.303 | 0.259 | 0.227 | 0.199 |
| closed group, same level | regulars | 0.365 | 0.341 | 0.307 | 0.268 | 0.239 | 0.214 | 0.190 |
| closed group, same level | special players | 0.382 | 0.358 | 0.328 | 0.297 | 0.271 | 0.260 | 0.279 |

The share of the readings with an error of at most 0.25:

| World | Players | 0 to below 20 | 20 to below 40 | 40 to below 60 | 60 to below 80 | 80 to below 90 | 90 to below 100 | exactly 100 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| steady | regulars | 41.8% | 44.6% | 48.7% | 53.9% | 59.8% | 65.8% | 71.4% |
| drift | regulars | 41.4% | 44.3% | 47.6% | 51.2% | 55.6% | 59.5% | 63.3% |
| shock | regulars | 41.5% | 44.8% | 49.0% | 53.9% | 59.5% | 65.6% | 70.7% |
| shock | special players | 50.0%* | 30.6%* | 23.4% | 25.6% | 27.4% | 30.5% | 37.4% |
| improvers | regulars | 41.5% | 44.9% | 48.9% | 54.1% | 59.6% | 65.5% | 71.6% |
| improvers | special players | 28.7%* | 39.5% | 44.8% | 43.0% | 39.5% | 34.1% | 26.6% |
| newcomers | regulars | 41.8% | 44.6% | 48.3% | 54.0% | 59.8% | 64.8% | 69.6% |
| newcomers | special players | 3.5% | 14.8% | 28.2% | 38.6% | 47.8% | 51.4% | 44.1%* |
| closed group | regulars | 41.0% | 44.4% | 48.2% | 54.3% | 60.2% | 65.4% | 71.2% |
| closed group | special players | 10.9% | 11.0% | 9.5% | 8.1% | 7.4% | 6.2% | 10.2% |
| fixed pairs | regulars | 40.6% | 44.3% | 48.2% | 54.1% | 58.8% | 64.3% | 71.0% |
| fixed pairs | special players | 39.3% | 40.2% | 42.6% | 44.7% | 46.3% | 47.8% | 52.5% |
| tanking | regulars | 41.6% | 44.6% | 48.4% | 51.6% | 55.8% | 59.7% | 64.5% |
| tanking | special players | n/a | 48.7%* | 18.6% | 16.5% | 11.5% | 5.2% | 1.8% |
| fabricated | regulars | 41.4% | 44.1% | 48.2% | 53.7% | 59.8% | 65.1% | 70.4% |
| fabricated | special players | 25.7% | 23.8% | 27.7% | 35.7% | 41.9% | 50.6% | 58.3% |
| breaks | regulars | 41.6% | 44.9% | 48.9% | 54.5% | 60.2% | 65.4% | 70.5% |
| breaks | special players | 33.2%* | 41.6% | 46.3% | 49.7% | 51.2% | 56.2% | 100.0%* |
| self-reporters | regulars | 38.6% | 42.0% | 44.8% | 48.5% | 54.0% | 58.9% | 65.1% |
| self-reporters | special players | 37.1% | 39.7% | 43.8% | 48.5% | 53.9% | 58.5% | 54.7%* |
| less noise | regulars | 43.0% | 48.8% | 55.1% | 62.6% | 68.8% | 74.7% | 79.3% |
| more noise | regulars | 37.3% | 36.7% | 38.1% | 41.3% | 45.7% | 50.3% | 55.2% |
| fast drift | regulars | 40.6% | 42.4% | 44.2% | 45.7% | 48.6% | 49.8% | 50.7% |
| wider skill | regulars | 29.2% | 34.3% | 41.9% | 48.8% | 55.9% | 62.0% | 68.7% |
| closed group, same level | regulars | 41.0% | 44.3% | 48.1% | 54.3% | 59.2% | 64.6% | 70.8% |
| closed group, same level | special players | 39.6% | 42.0% | 46.5% | 49.1% | 53.7% | 55.2% | 52.2% |

`*`: fewer than 50 leagues have a reading in that bin, so its number says little. `error-by-label.csv` has the numbers of readings and leagues, and also the mean absolute difference between rating and true skill without any reference.

### How far the expected error moves with our assumptions

The expected error at some values of the present label, when the mapping is fitted on the tuning leagues of one world alone. A value without a reading takes the error of the next lower one that has a reading, or of the lowest one with a reading.

| Fitted on | 20 | 40 | 60 | 80 | 90 | 100 |
| --- | --- | --- | --- | --- | --- | --- |
| `steady` | 0.348 | 0.316 | 0.284 | 0.248 | 0.221 | 0.188 |
| `drift` | 0.356 | 0.331 | 0.300 | 0.267 | 0.241 | 0.215 |
| `shock` | 0.354 | 0.320 | 0.298 | 0.269 | 0.249 | 0.211 |
| `improvers` | 0.351 | 0.317 | 0.289 | 0.254 | 0.245 | 0.221 |
| `newcomers` | 0.403 | 0.341 | 0.306 | 0.256 | 0.237 | 0.190 |
| `closed group` | 0.453 | 0.439 | 0.432 | 0.367 | 0.321 | 0.197 |
| `fixed pairs` | 0.350 | 0.332 | 0.302 | 0.264 | 0.251 | 0.217 |
| `tanking` | 0.348 | 0.321 | 0.300 | 0.298 | 0.298 | 0.260 |
| `fabricated` | 0.384 | 0.352 | 0.317 | 0.266 | 0.235 | 0.204 |
| `breaks` | 0.351 | 0.318 | 0.278 | 0.249 | 0.216 | 0.181 |
| `self-reporters` | 0.382 | 0.362 | 0.326 | 0.291 | 0.265 | 0.214 |
| `less noise` | 0.320 | 0.277 | 0.240 | 0.215 | 0.182 | 0.157 |
| `more noise` | 0.413 | 0.400 | 0.379 | 0.342 | 0.315 | 0.270 |
| `fast drift` | 0.371 | 0.347 | 0.322 | 0.314 | 0.294 | 0.282 |
| `wider skill` | 0.484 | 0.380 | 0.327 | 0.273 | 0.237 | 0.204 |
| `closed group, same level` | 0.344 | 0.315 | 0.300 | 0.258 | 0.233 | 0.192 |
| all scenarios (pooled) | 0.372 | 0.340 | 0.312 | 0.275 | 0.252 | 0.210 |

### The label that players see

The engine shows at most 59.9 to a player with fewer than 3 verified matches. A self-reported match is not a verified one. A reading is held when this limit makes the shown value lower than the present label.

| World | Players | Readings | Held | Mean error, held | Mean error, not held | Mean error, not held and at least 60 |
| --- | --- | --- | --- | --- | --- | --- |
| steady | regulars | 285,426 | 0.7% | 0.254 | 0.270 | 0.237 |
| drift | regulars | 285,426 | 0.7% | 0.278 | 0.287 | 0.259 |
| shock | regulars | 244,656 | 0.7% | 0.252 | 0.270 | 0.237 |
| shock | special players | 20,800 | 0.7% | 0.416 | 0.432 | 0.427 |
| improvers | regulars | 244,656 | 0.7% | 0.255 | 0.270 | 0.237 |
| improvers | special players | 28,796 | 0.9% | 0.321 | 0.371 | 0.374 |
| newcomers | regulars | 285,426 | 0.7% | 0.269 | 0.272 | 0.239 |
| newcomers | special players | 26,368 | 0.8% | 0.356 | 0.472 | 0.330 |
| closed group | regulars | 285,424 | 0.7% | 0.261 | 0.270 | 0.236 |
| closed group | special players | 81,090 | 0.5% | 0.718 | 0.761 | 0.754 |
| fixed pairs | regulars | 285,441 | 0.7% | 0.267 | 0.272 | 0.239 |
| fixed pairs | special players | 81,402 | 0.5% | 0.300 | 0.341 | 0.325 |
| tanking | regulars | 265,007 | 0.7% | 0.254 | 0.285 | 0.259 |
| tanking | special players | 10,400 | 1.0% | 0.895 | 0.951 | 0.968 |
| fabricated | regulars | 244,656 | 0.7% | 0.258 | 0.272 | 0.239 |
| fabricated | special players | 41,600 | 2.2% | 0.435 | 0.406 | 0.340 |
| breaks | regulars | 244,656 | 0.7% | 0.256 | 0.270 | 0.237 |
| breaks | special players | 25,577 | 1.1% | 0.236 | 0.309 | 0.295 |
| self-reporters | regulars | 203,875 | 0.1% | 0.315 | 0.297 | 0.267 |
| self-reporters | special players | 81,551 | 51.8% | 0.289 | 0.371 | n/a |
| less noise | regulars | 285,426 | 0.7% | 0.203 | 0.231 | 0.197 |
| more noise | regulars | 285,426 | 0.7% | 0.328 | 0.356 | 0.326 |
| fast drift | regulars | 285,426 | 0.7% | 0.312 | 0.325 | 0.309 |
| wider skill | regulars | 285,426 | 0.7% | 0.293 | 0.317 | 0.260 |
| closed group, same level | regulars | 285,424 | 0.7% | 0.260 | 0.271 | 0.238 |
| closed group, same level | special players | 81,090 | 0.5% | 0.298 | 0.317 | 0.284 |

### How many matches a label needs

The counted matches of a regular on the first night with a label of that height: the median over the regulars of all test leagues, and the share of them who got there. A player who never did counts as later than everybody who did. `not reached` means that at most half of them got there.

Every label in `steady`:

| Label | Matches, at least 60 | Got there, at least 60 | Matches, at least 90 | Got there, at least 90 | Matches, `established` | Got there, `established` |
| --- | --- | --- | --- | --- | --- | --- |
| present | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| connectivity cap, 55 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| connectivity cap, 40 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| connectivity cap, 20 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| partner concentration, 0.25 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| partner concentration, 0.50 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| partner concentration, 0.75 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| self-reported share, 0.25 | 26 | 95.5% | not reached | 0.0% | 26 | 95.5% |
| self-reported share, 0.50 | 56 | 54.8% | not reached | 0.0% | 56 | 54.8% |
| self-reported share, 0.75 | not reached | 0.2% | not reached | 0.0% | not reached | 0.2% |
| faster inactivity, 0.02 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| faster inactivity, 0.04 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| faster inactivity, 0.08 | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| leaning misses, 0.25 | 20 | 99.3% | 42 | 72.3% | 20 | 99.1% |
| leaning misses, 0.50 | 20 | 99.0% | 42 | 71.3% | 20 | 98.8% |
| leaning misses, 0.75 | 20 | 98.8% | 42 | 70.9% | 20 | 98.6% |
| change-point flag, 55 | 19 | 99.2% | 41 | 74.4% | 19 | 99.0% |
| change-point flag, 40 | 19 | 99.2% | 41 | 74.4% | 19 | 99.0% |
| change-point flag, 20 | 19 | 99.2% | 41 | 74.4% | 19 | 99.0% |
| all together | not reached | 49.5% | not reached | 0.0% | not reached | 49.5% |
| RD alone | 19 | 99.4% | 41 | 75.6% | 19 | 99.2% |

The present label in every world:

| World | Matches, at least 60 | Got there, at least 60 | Matches, at least 90 | Got there, at least 90 | Matches, `established` | Got there, `established` |
| --- | --- | --- | --- | --- | --- | --- |
| steady | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| drift | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| shock | 19 | 99.4% | 41 | 75.9% | 19 | 99.3% |
| improvers | 19 | 99.4% | 41 | 75.9% | 19 | 99.3% |
| newcomers | 19 | 99.5% | 40 | 76.4% | 19 | 99.3% |
| closed group | 19 | 99.5% | 41 | 75.4% | 19 | 99.2% |
| fixed pairs | 19 | 99.5% | 41 | 76.9% | 19 | 99.2% |
| tanking | 19 | 99.4% | 41 | 75.7% | 19 | 99.3% |
| fabricated | 19 | 99.4% | 41 | 75.9% | 19 | 99.3% |
| breaks | 19 | 99.6% | 41 | 75.6% | 19 | 99.3% |
| self-reporters | 18 | 99.6% | 37 | 81.2% | 18 | 99.6% |
| less noise | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| more noise | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| fast drift | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| wider skill | 19 | 99.4% | 41 | 75.7% | 19 | 99.2% |
| closed group, same level | 19 | 99.5% | 41 | 75.4% | 19 | 99.2% |

How many readings are `established` with the present label, of all readings and of those with an error of at least 0.4:

| World | Players | All readings | Error of at least 0.4 |
| --- | --- | --- | --- |
| steady | regulars | 63.6% | 47.9% |
| drift | regulars | 63.6% | 52.6% |
| shock | regulars | 63.6% | 48.1% |
| shock | special players | 94.4% | 93.7% |
| improvers | regulars | 63.6% | 48.1% |
| improvers | special players | 86.5% | 87.6% |
| newcomers | regulars | 63.7% | 48.7% |
| newcomers | special players | 46.7% | 28.6% |
| closed group | regulars | 63.6% | 47.9% |
| closed group | special players | 50.4% | 51.4% |
| fixed pairs | regulars | 64.1% | 48.6% |
| fixed pairs | special players | 64.4% | 58.4% |
| tanking | regulars | 63.6% | 53.3% |
| tanking | special players | 94.3% | 95.2% |
| fabricated | regulars | 63.6% | 48.3% |
| fabricated | special players | 70.2% | 54.9% |
| breaks | regulars | 63.5% | 47.9% |
| breaks | special players | 64.7% | 62.4% |
| self-reporters | regulars | 67.0% | 54.8% |
| self-reporters | special players | 0.0% | 0.0% |
| less noise | regulars | 63.6% | 40.3% |
| more noise | regulars | 63.6% | 56.3% |
| fast drift | regulars | 63.6% | 58.7% |
| wider skill | regulars | 63.6% | 45.8% |
| closed group, same level | regulars | 63.6% | 47.9% |
| closed group, same level | special players | 50.4% | 40.2% |

`matches-needed.csv` and `established.csv` have every label except `matches`.

### Which way a lean points

A reading leans when z, as in `leaning misses`, is at least 2. The lean points to the error when the results are above the predicted ones and the rating is too low, or the reverse.

| World | Players | Readings that lean | Of these, pointing to the error |
| --- | --- | --- | --- |
| steady | regulars | 9,300 | 39.8% |
| drift | regulars | 10,220 | 46.9% |
| shock | regulars | 8,422 | 39.9% |
| shock | special players | 1,586 | 84.3% |
| improvers | regulars | 8,160 | 40.5% |
| improvers | special players | 1,478 | 71.3% |
| newcomers | regulars | 9,562 | 39.3% |
| newcomers | special players | 3,120 | 72.3% |
| closed group | regulars | 9,264 | 40.9% |
| closed group | special players | 1,921 | 44.0% |
| fixed pairs | regulars | 9,707 | 41.8% |
| fixed pairs | special players | 1,592 | 38.3% |
| tanking | regulars | 8,228 | 35.4% |
| tanking | special players | 4,575 | 5.6% |
| fabricated | regulars | 7,988 | 40.4% |
| fabricated | special players | 5,007 | 7.7% |
| breaks | regulars | 8,055 | 38.9% |
| breaks | special players | 766 | 41.8% |
| self-reporters | regulars | 4,697 | 31.9% |
| self-reporters | special players | 2,035 | 29.6% |
| less noise | regulars | 12,329 | 46.1% |
| more noise | regulars | 6,846 | 33.1% |
| fast drift | regulars | 12,590 | 59.1% |
| wider skill | regulars | 15,199 | 59.4% |
| closed group, same level | regulars | 9,255 | 41.3% |
| closed group, same level | special players | 2,254 | 37.1% |

### Moving one's own label

The leagues with thrown matches and with made-up ones were also played honestly: the same draws, with the thrown matches played normally and nothing made up. The table has the special players' mean label minus that in the honest league, with a plain 95% interval over the leagues. A player without a counted match has a label of 0. In `fabricated`, at most 24 of the 78 made-up matches count (nights 1 to 4 and 14 to 17).

| Label | `tanking`, after night 18 | `tanking`, after night 26 | `fabricated`, after night 5 | `fabricated`, after night 10 | `fabricated`, after night 26 |
| --- | --- | --- | --- | --- | --- |
| present | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.7 [+12.6, +12.8] | +8.4 [+8.3, +8.6] | +2.2 [+2.1, +2.4] |
| connectivity cap, 55 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.7 [+12.6, +12.8] | +8.4 [+8.3, +8.6] | +2.2 [+2.1, +2.4] |
| connectivity cap, 40 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.6 [+12.5, +12.7] | +8.4 [+8.3, +8.5] | +2.2 [+2.1, +2.4] |
| connectivity cap, 20 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +11.7 [+11.5, +11.9] | +8.4 [+8.3, +8.6] | +2.2 [+2.1, +2.4] |
| partner concentration, 0.25 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.7 [+12.6, +12.8] | +8.4 [+8.3, +8.6] | +2.2 [+2.1, +2.4] |
| partner concentration, 0.50 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.7 [+12.6, +12.9] | +8.4 [+8.3, +8.6] | +2.2 [+2.1, +2.4] |
| partner concentration, 0.75 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.8 [+12.6, +12.9] | +8.4 [+8.3, +8.6] | +2.2 [+2.1, +2.4] |
| self-reported share, 0.25 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +8.5 [+8.4, +8.6] | +5.1 [+5.0, +5.2] | -0.2 [-0.3, -0.1] |
| self-reported share, 0.50 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +4.3 [+4.2, +4.4] | +1.8 [+1.7, +1.9] | -2.6 [-2.7, -2.5] |
| self-reported share, 0.75 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +0.1 [0.0, +0.3] | -1.6 [-1.7, -1.4] | -5.0 [-5.1, -4.9] |
| faster inactivity, 0.02 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.7 [+12.6, +12.8] | +8.4 [+8.3, +8.5] | +2.2 [+2.1, +2.3] |
| faster inactivity, 0.04 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.8 [+12.6, +12.9] | +8.3 [+8.1, +8.4] | +2.0 [+1.9, +2.2] |
| faster inactivity, 0.08 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.9 [+12.8, +13.1] | +7.8 [+7.7, +7.9] | +1.8 [+1.7, +1.9] |
| leaning misses, 0.25 | -14.4 [-15.0, -13.9] | -4.6 [-5.1, -4.0] | +10.8 [+10.7, +11.0] | +8.3 [+8.2, +8.5] | +1.9 [+1.7, +2.1] |
| leaning misses, 0.50 | -28.9 [-29.9, -27.8] | -9.1 [-10.3, -8.0] | +9.0 [+8.7, +9.2] | +8.2 [+7.9, +8.5] | +1.5 [+1.1, +2.0] |
| leaning misses, 0.75 | -43.3 [-44.9, -41.7] | -13.7 [-15.4, -12.0] | +7.1 [+6.8, +7.5] | +8.1 [+7.7, +8.5] | +1.2 [+0.6, +1.8] |
| change-point flag, 55 | -26.4 [-27.3, -25.4] | -14.5 [-16.1, -12.9] | +11.7 [+11.5, +11.9] | +6.0 [+5.7, +6.4] | -0.6 [-1.2, +0.1] |
| change-point flag, 40 | -39.6 [-40.9, -38.4] | -20.2 [-22.4, -18.1] | +7.2 [+6.8, +7.6] | +3.7 [+3.0, +4.3] | -1.7 [-2.6, -0.7] |
| change-point flag, 20 | -57.5 [-59.1, -56.0] | -27.9 [-30.8, -25.0] | -2.5 [-3.2, -1.7] | +0.1 [-0.9, +1.1] | -3.2 [-4.5, -1.8] |
| all together | -17.8 [-18.5, -17.1] | -9.2 [-9.9, -8.4] | +2.5 [+2.3, +2.7] | +1.4 [+1.2, +1.6] | -3.3 [-3.6, -3.0] |
| RD alone | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.6 [+12.5, +12.7] | +8.4 [+8.3, +8.5] | +2.2 [+2.1, +2.4] |
| matches | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | +12.0 [+12.0, +12.0] | +12.0 [+12.0, +12.0] | +24.0 [+24.0, +24.0] |

A player who enters made-up matches with the score that the engine expects can erase a lean. That follows from the formula of `leaning misses`, and it was not simulated.

## How to run it

`uv run open-eval study --name reliability --out <folder>`

`--jobs` sets the number of processes, which changes no result. `--compare <folder>` compares every line of the text files with those of a published report.

## Files

- `error-steps.csv`: every comparison of neighbouring bins, with its 95% interval, its corrected interval and its verdict (lower bin minus higher bin).
- `stated-errors.csv`: every comparison with a mapping, with its 95% interval, its corrected interval and its verdict (observed minus stated).
- `label-comparisons.csv`: every comparison of two labels, with its 95% interval, its corrected interval and its verdict (above 0 favours the first).
- `losses.csv`: the mean loss of every label.
- `picked-strengths.csv`: the loss of every label on the tuning leagues, and which strengths were picked.
- `mappings.csv`: every mapping at every whole label.
- `error-by-label.csv`: the error in each bin of the present label.
- `shown-label.csv`: what the limit for few verified matches holds.
- `matches-needed.csv`: how many matches a label needs, for every label except `matches`.
- `established.csv`: how many readings are `established`, for every label except `matches`.
- `leans.csv`: which way a lean points.
- `moved-labels.csv`: how far players moved their own labels.
