# How often the fit of the team weight is right, on simulated leagues

## The outcome

`fit-team-weight` fits how much the weaker player of a doubles team counts, and offers a value for a cycle plan when the fit is clearly above 0.5. This study asks how often it does so where the true weight is 0.5, so by mistake.

**No simulated result is a reason to choose a candidate or a weight for real play.**

The bar: no world and size may have a rate of false alarms whose 95% interval lies wholly above 5%.

**The bar fails.** The whole interval of the measured rate is above the bar in:

| World | Matches | Values offered | Rate |
| --- | --- | --- | --- |
| `compressed weak end` | 6,400 | 33 of 200 | 16.5% [12.0%, 22.3%] |

This can also be bad luck. If every cell had a true rate of exactly 5%, the bar would fail with a chance between 16% and 57%.

What follows, as it was fixed before the study was run: the maintainer is asked, and the bar is not changed. Until the maintainer has decided, `fit-team-weight` offers no value for a plan, and says so.

## What this study cannot say

- **Every number describes leagues that we made up.** We chose the worlds, the noise and the skills.
- **Seven worlds are not all worlds.** A real league can differ in a way that none of them has.
- **There is one true weight for all teams.** Real teams may differ in it.
- **Every league has 120 players, one place and one format.**
- **Only `v1` was studied.**
- **The sizes are nested.** A larger size holds the matches of the smaller ones, so the sizes are not separate confirmations.
- **The largest size is larger than real data can be.** In such a league, 6,400 matches take longer than the 18 months that an export may hold.
- **The best weight need not be the true one.** The fit looks for the weight that predicts best from estimated ratings. Where noise hides which partner is weaker, that weight can lie closer to 0.5 than the true one. So at 0.58 and 2/3 a mean that is too low, or a low coverage, can come from that and need not be a fault of the interval.
- **The intervals are not corrected** for the number of cells. There are 105 cells, each a world, a true weight and a size, and the bar for false alarms reads 35 of them. Each has several intervals.
- **The bars are our assumptions.**
- **It is no ship verdict, and no reason to choose a weight.** Only a cycle on real matches gives a verdict (`METHOD.md`, section 9).

## What was run

- Engine: openpickleball-engine 1.1.0, settings `v1` (parameter fingerprint f9149f3c38a01efc).
- Seed: 20261229. It is part of the code, and no option changes it.
- Leagues: 200 in each world with each true weight, so 4,200 leagues. Each is independent of every other.
- True weights of the weaker player: 0.50, 0.58 and 2/3. At 0.50 both partners count the same, as in the engine.
- Sizes: 400, 800, 1,600, 3,200 and 6,400 matches that can be scored, so matches in which every player has 5 earlier ones. The matches before that are in the ledger too.
- The fit and the rule that offers a value are those of `fit-team-weight`. It reads the two-way interval, which resamples dates and players. The date interval resamples only dates, and is here for information.
- The unrounded ends of the intervals decide every reading.
- The seed, the sizes, the worlds, the true weights, the bars and the rules were fixed before the study was run.

### What all worlds have in common

- 120 players, who all start new at 3.5. Two league nights a week, with 4 rounds on 10 courts. In each round 20 teams play, and the others sit out.
- True skill is normal with mean 3.8 and SD 0.6, unless a world says otherwise. It is always kept within 2 to 6.
- The strength of a team is `w * weaker + (1 - w) * stronger`, from the true skills and the true weight `w`.
- A form term, normal with SD 0.6, is drawn for each match and added to the difference of the two strengths, unless a world says otherwise. The sum gives the chance of each point through `expected_point_share` on the scale 2.9.
- A match is one game to 11, win by 2, entered as a league match.

### The worlds

| World | What differs from the first |
| --- | --- |
| `random partners, wide skills` | nothing. New partners are drawn in every round |
| `random partners, narrow skills` | the SD of true skill is 0.3 |
| `mostly fixed partners` | 96 of the 120 players are in 48 pairs, drawn at random. In each round each pair stays together with a chance of 0.9. The players of a pair that splits join the other 24 for that round, and these all draw new partners. 20 of the 60 teams play in it |
| `skewed skills` | true skill is 3.0 plus a gamma draw with shape 2 and scale 0.4: many weaker players and a long tail of strong ones |
| `changing skill` | before each night after the first, the skill of every player takes a normal step with SD 0.03 |
| `uneven noise` | no form for the team. Each player has a form of their own in each match, and that of a team is the mean of its partners' form. Its SD is 1.2 for a true skill of 3.0 or less, 0.4 for 4.6 or more, and on a straight line between. That is more noise on average than in the first world, and by the formula it compresses the ratings of the weaker players only slightly |
| `compressed weak end` | the difference of the two strengths is multiplied by a factor before form is added: 0.5 when the mean true skill of the four players is 3.4 or less, 1 when it is 4.2 or more, and on a straight line between. So skills count for less in play at a lower level, which by the formula brings the ratings of the weaker players closer together than their skills |

`mostly fixed partners`, `skewed skills` and `compressed weak end` are the look-alikes. They are there because the command warns of what they have.

In `compressed weak end` the factor changes neither who is stronger nor how the strength of a team comes about, so the true weight is still defined. By the formula alone, two partners 0.68 apart around 3.8, who play with others at the mean, have ratings that stand for a weight of about 0.535 where the truth is 0.50. That is a rough first-order value, and no result of a run.

The size of the factor is our choice, and it decides how hard this world is.

The engine's model knows of no form, so every world breaks what it assumes. `uneven noise`, `changing skill` and `compressed weak end` do so further.

## Summary

The first rows say how often the rule offers a value where there is nothing to find. The others say at which sizes it finds a weight that is there.

| Question | Answer |
| --- | --- |
| 0.50: the highest rate of a false alarm for one fit | 16.5% [12.0%, 22.3%] in `compressed weak end` at 6,400 |
| 0.50: the highest rate of a false alarm for five looks | 17.0% [12.4%, 22.8%] in `compressed weak end` |
| 0.58 | usually missed at 400, 800, 1,600, 3,200 and 6,400 matches |
| 2/3 | usually missed at 400, 800, 1,600 and 3,200 matches; neither at 6,400 matches |

"Usually found" means that the 95% interval of the rate lies wholly above 80% in at least 5 of the 7 worlds, and "usually missed" that it lies wholly below 50% in at least 5. Everything else is "neither".

### Bias at 6,400 matches

In each cell of this table the mean of the fits is too high or too low, so it is still there at 6,400 matches.

| World | True weight | Leagues | Mean | Reading |
| --- | --- | --- | --- | --- |
| `random partners, wide skills` | 2/3 | 200 | -0.038 [-0.041, -0.035] | too low |
| `random partners, narrow skills` | 0.58 | 200 | -0.047 [-0.052, -0.042] | too low |
| `random partners, narrow skills` | 2/3 | 200 | -0.090 [-0.095, -0.084] | too low |
| `mostly fixed partners` | 2/3 | 200 | -0.054 [-0.059, -0.049] | too low |
| `skewed skills` | 0.58 | 200 | -0.041 [-0.044, -0.038] | too low |
| `skewed skills` | 2/3 | 200 | -0.062 [-0.066, -0.059] | too low |
| `changing skill` | 2/3 | 200 | -0.038 [-0.041, -0.035] | too low |
| `uneven noise` | 2/3 | 200 | -0.048 [-0.052, -0.044] | too low |
| `compressed weak end` | 0.50 | 200 | +0.084 [+0.081, +0.088] | too high |
| `compressed weak end` | 0.58 | 200 | +0.056 [+0.052, +0.060] | too high |

## False alarms

How often a value was offered at a true weight of 0.50, for each number of matches. The brackets hold the 95% Wilson interval, over all leagues of the cell. A league without a fit counts as one in which nothing was offered.

| World | 400 | 800 | 1,600 | 3,200 | 6,400 |
| --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `random partners, narrow skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `mostly fixed partners` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `skewed skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `changing skill` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `uneven noise` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `compressed weak end` | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] | 16.5% [12.0%, 22.3%] fails |

A cell "fails" when its whole interval is above 5%. With 200 leagues that takes 17 false alarms.

### What the bar can and cannot see

- These chances were worked out from the binomial distribution, for 200 leagues in each cell. They do not depend on any result.
- **Failing by bad luck.** A cell with a true rate of exactly 5% fails with a chance of 2.4%. If all 35 cells had exactly 5%, the bar would fail with a chance between 16% and 57%. The first is for sizes that rise and fall together, and the second for cells that are all independent.
- **Missing a high rate.** A cell with a true rate of 8% fails with a chance of 43%, one of 10% with 79%, and one of 12% with 95%.

### The figure

![How often a value was offered, by the number of matches](offered-values.png)

The first panel has a scale of its own, because its rates are to be compared with the line at 5%.

## Repeated looks

Someone who fits again whenever there are more matches has more chances to be offered a value by mistake. These are exactly five looks, each at double the matches of the one before. A league counts when at least one of them offers a value. The true weight is 0.50, and there is no bar for this.

Someone who also looks in between has this rate or a higher one.

The last two columns show the same rates if the date interval decided. They show what the choice of the two-way interval changes.

| World | One fit, highest | Five looks | One fit, highest, date interval | Five looks, date interval |
| --- | --- | --- | --- | --- |
| `random partners, wide skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 4.5% [2.4%, 8.3%] | 10.5% [7.0%, 15.5%] |
| `random partners, narrow skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 2.5% [1.1%, 5.7%] | 5.5% [3.1%, 9.6%] |
| `mostly fixed partners` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 5.0% [2.7%, 9.0%] | 10.0% [6.6%, 14.9%] |
| `skewed skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] | 1.0% [0.3%, 3.6%] |
| `changing skill` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 5.0% [2.7%, 9.0%] | 8.5% [5.4%, 13.2%] |
| `uneven noise` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 5.0% [2.7%, 9.0%] | 10.0% [6.6%, 14.9%] |
| `compressed weak end` | 16.5% [12.0%, 22.3%] | 17.0% [12.4%, 22.8%] | 92.5% [88.0%, 95.4%] | 93.5% [89.2%, 96.2%] |

## Finding a weight that is there

How often a value was offered where the true weight is above 0.5, for each number of matches. An offer counts whether or not its value is near the true weight.

### True weight 0.58

| World | 400 | 800 | 1,600 | 3,200 | 6,400 |
| --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 9.0% [5.8%, 13.8%] |
| `random partners, narrow skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] |
| `mostly fixed partners` | 0.5% [0.1%, 2.8%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] |
| `skewed skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] |
| `changing skill` | 1.0% [0.3%, 3.6%] | 0.5% [0.1%, 2.8%] | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 14.0% [9.9%, 19.5%] |
| `uneven noise` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 0.5% [0.1%, 2.8%] | 1.5% [0.5%, 4.3%] |
| `compressed weak end` | 0.5% [0.1%, 2.8%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] | 18.0% [13.3%, 23.9%] | 72.0% [65.4%, 77.8%] |

| Matches | Worlds above 80% | Worlds below 50% | Reading |
| --- | --- | --- | --- |
| 400 | 0 of 7 | 7 of 7 | usually missed |
| 800 | 0 of 7 | 7 of 7 | usually missed |
| 1,600 | 0 of 7 | 7 of 7 | usually missed |
| 3,200 | 0 of 7 | 7 of 7 | usually missed |
| 6,400 | 0 of 7 | 6 of 7 | usually missed |

### True weight 2/3

| World | 400 | 800 | 1,600 | 3,200 | 6,400 |
| --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 1.0% [0.3%, 3.6%] | 0.5% [0.1%, 2.8%] | 11.0% [7.4%, 16.1%] | 45.5% [38.7%, 52.4%] | 92.0% [87.4%, 95.0%] |
| `random partners, narrow skills` | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] |
| `mostly fixed partners` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 1.0% [0.3%, 3.6%] | 3.5% [1.7%, 7.0%] | 15.0% [10.7%, 20.6%] |
| `skewed skills` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 5.5% [3.1%, 9.6%] | 50.5% [43.6%, 57.4%] |
| `changing skill` | 0.5% [0.1%, 2.8%] | 1.5% [0.5%, 4.3%] | 7.5% [4.6%, 12.0%] | 41.0% [34.4%, 47.9%] | 98.0% [95.0%, 99.2%] |
| `uneven noise` | 0.0% [0.0%, 1.9%] | 0.0% [0.0%, 1.9%] | 0.5% [0.1%, 2.8%] | 11.5% [7.8%, 16.7%] | 58.5% [51.6%, 65.1%] |
| `compressed weak end` | 0.0% [0.0%, 1.9%] | 2.0% [0.8%, 5.0%] | 7.0% [4.2%, 11.4%] | 63.0% [56.1%, 69.4%] | 98.5% [95.7%, 99.5%] |

| Matches | Worlds above 80% | Worlds below 50% | Reading |
| --- | --- | --- | --- |
| 400 | 0 of 7 | 7 of 7 | usually missed |
| 800 | 0 of 7 | 7 of 7 | usually missed |
| 1,600 | 0 of 7 | 7 of 7 | usually missed |
| 3,200 | 0 of 7 | 5 of 7 | usually missed |
| 6,400 | 3 of 7 | 2 of 7 | neither |

A world counts as above or below when its whole interval is.

## How far the fit is off

The mean of the fit minus the true weight, over all leagues with a fit, with its 95% t interval. Beside it stands the same mean for the offered values alone.

**The offered values are selected.** At a small size only a high fit can be offered, so their mean can be too high where that of all fits is not. At a true weight of 0.50, every offered value is above 0.5 by the rule itself. So wherever they have a mean there, it is above the truth, also for a perfect fit.

**Leagues without a fit are left out.** Those whose best weight is an end of the grid are the most extreme. So leaving them out can move a mean toward the middle and change the coverage.

**The best weight need not be the true one.** The fit looks for the weight that predicts best from estimated ratings. Where noise hides which partner is weaker, that weight can lie closer to 0.5 than the true one. So at 0.58 and 2/3 a mean that is too low, or a low coverage, can come from that and need not be a fault of the interval.

- "too high" or "too low": the whole interval is more than 0.02 above or below 0.
- "small": the whole interval is within 0.02 of 0.
- "not settled": anything else, also when fewer than 20 leagues have a value.

The 0.02 is a quarter of the way from 0.50 to 0.58, and is our assumption.

### Bias at a true weight of 0.50

| World | Matches | Fits | Mean of the fits | SD of the fits | Offered | Mean of the offered |
| --- | --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 400 | 200 | +0.003 [-0.010, +0.015] small | 0.090 | 0 | n/a |
| `random partners, wide skills` | 800 | 200 | +0.001 [-0.007, +0.010] small | 0.061 | 0 | n/a |
| `random partners, wide skills` | 1,600 | 200 | -0.001 [-0.007, +0.005] small | 0.040 | 0 | n/a |
| `random partners, wide skills` | 3,200 | 200 | -0.001 [-0.005, +0.003] small | 0.029 | 0 | n/a |
| `random partners, wide skills` | 6,400 | 200 | +0.001 [-0.002, +0.003] small | 0.021 | 0 | n/a |
| `random partners, narrow skills` | 400 | 200 | -0.020 [-0.041, +0.001] not settled | 0.151 | 0 | n/a |
| `random partners, narrow skills` | 800 | 200 | -0.010 [-0.026, +0.005] not settled | 0.109 | 0 | n/a |
| `random partners, narrow skills` | 1,600 | 200 | -0.002 [-0.012, +0.008] small | 0.072 | 0 | n/a |
| `random partners, narrow skills` | 3,200 | 200 | -0.005 [-0.011, +0.002] small | 0.044 | 0 | n/a |
| `random partners, narrow skills` | 6,400 | 200 | -0.001 [-0.005, +0.004] small | 0.031 | 0 | n/a |
| `mostly fixed partners` | 400 | 197 | +0.004 [-0.018, +0.026] not settled | 0.154 | 0 | n/a |
| `mostly fixed partners` | 800 | 199 | -0.002 [-0.018, +0.013] small | 0.111 | 0 | n/a |
| `mostly fixed partners` | 1,600 | 200 | -0.002 [-0.014, +0.010] small | 0.086 | 0 | n/a |
| `mostly fixed partners` | 3,200 | 200 | -0.001 [-0.008, +0.007] small | 0.053 | 0 | n/a |
| `mostly fixed partners` | 6,400 | 200 | -0.001 [-0.006, +0.005] small | 0.038 | 0 | n/a |
| `skewed skills` | 400 | 199 | -0.077 [-0.090, -0.063] too low | 0.096 | 0 | n/a |
| `skewed skills` | 800 | 200 | -0.071 [-0.081, -0.061] too low | 0.072 | 0 | n/a |
| `skewed skills` | 1,600 | 200 | -0.052 [-0.059, -0.046] too low | 0.048 | 0 | n/a |
| `skewed skills` | 3,200 | 200 | -0.034 [-0.038, -0.029] too low | 0.033 | 0 | n/a |
| `skewed skills` | 6,400 | 200 | -0.021 [-0.024, -0.018] not settled | 0.022 | 0 | n/a |
| `changing skill` | 400 | 200 | +0.004 [-0.008, +0.016] small | 0.089 | 0 | n/a |
| `changing skill` | 800 | 200 | -0.001 [-0.009, +0.007] small | 0.057 | 0 | n/a |
| `changing skill` | 1,600 | 200 | -0.001 [-0.006, +0.005] small | 0.039 | 0 | n/a |
| `changing skill` | 3,200 | 200 | -0.003 [-0.008, +0.001] small | 0.029 | 0 | n/a |
| `changing skill` | 6,400 | 200 | -0.002 [-0.005, 0.000] small | 0.019 | 0 | n/a |
| `uneven noise` | 400 | 200 | -0.002 [-0.016, +0.012] small | 0.103 | 0 | n/a |
| `uneven noise` | 800 | 200 | -0.003 [-0.013, +0.008] small | 0.073 | 0 | n/a |
| `uneven noise` | 1,600 | 200 | +0.005 [-0.002, +0.011] small | 0.048 | 0 | n/a |
| `uneven noise` | 3,200 | 200 | +0.004 [-0.001, +0.008] small | 0.032 | 0 | n/a |
| `uneven noise` | 6,400 | 200 | +0.006 [+0.003, +0.009] small | 0.023 | 0 | n/a |
| `compressed weak end` | 400 | 200 | +0.023 [+0.006, +0.039] not settled | 0.118 | 0 | n/a |
| `compressed weak end` | 800 | 200 | +0.037 [+0.026, +0.049] too high | 0.081 | 1 | +0.250 [n/a] not settled |
| `compressed weak end` | 1,600 | 200 | +0.054 [+0.047, +0.062] too high | 0.051 | 0 | n/a |
| `compressed weak end` | 3,200 | 200 | +0.071 [+0.066, +0.076] too high | 0.035 | 2 | +0.160 [+0.160, +0.160] not settled |
| `compressed weak end` | 6,400 | 200 | +0.084 [+0.081, +0.088] too high | 0.025 | 33 | +0.119 [+0.114, +0.124] too high |

### Bias at a true weight of 0.58

| World | Matches | Fits | Mean of the fits | SD of the fits | Offered | Mean of the offered |
| --- | --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 400 | 200 | -0.032 [-0.044, -0.020] not settled | 0.088 | 0 | n/a |
| `random partners, wide skills` | 800 | 200 | -0.029 [-0.037, -0.022] too low | 0.055 | 0 | n/a |
| `random partners, wide skills` | 1,600 | 200 | -0.025 [-0.030, -0.019] not settled | 0.040 | 0 | n/a |
| `random partners, wide skills` | 3,200 | 200 | -0.022 [-0.026, -0.018] not settled | 0.030 | 1 | +0.060 [n/a] not settled |
| `random partners, wide skills` | 6,400 | 200 | -0.019 [-0.022, -0.017] not settled | 0.021 | 18 | +0.015 [+0.010, +0.020] not settled |
| `random partners, narrow skills` | 400 | 200 | -0.060 [-0.082, -0.039] too low | 0.154 | 0 | n/a |
| `random partners, narrow skills` | 800 | 200 | -0.051 [-0.065, -0.037] too low | 0.099 | 0 | n/a |
| `random partners, narrow skills` | 1,600 | 200 | -0.047 [-0.057, -0.037] too low | 0.071 | 0 | n/a |
| `random partners, narrow skills` | 3,200 | 200 | -0.050 [-0.057, -0.043] too low | 0.050 | 0 | n/a |
| `random partners, narrow skills` | 6,400 | 200 | -0.047 [-0.052, -0.042] too low | 0.036 | 0 | n/a |
| `mostly fixed partners` | 400 | 200 | -0.056 [-0.076, -0.036] too low | 0.141 | 1 | +0.320 [n/a] not settled |
| `mostly fixed partners` | 800 | 200 | -0.046 [-0.060, -0.032] too low | 0.101 | 0 | n/a |
| `mostly fixed partners` | 1,600 | 200 | -0.039 [-0.050, -0.028] too low | 0.079 | 2 | +0.210 [-0.044, +0.464] not settled |
| `mostly fixed partners` | 3,200 | 200 | -0.035 [-0.043, -0.027] too low | 0.056 | 0 | n/a |
| `mostly fixed partners` | 6,400 | 200 | -0.025 [-0.031, -0.020] not settled | 0.041 | 2 | +0.090 [+0.090, +0.090] not settled |
| `skewed skills` | 400 | 200 | -0.117 [-0.131, -0.102] too low | 0.102 | 0 | n/a |
| `skewed skills` | 800 | 200 | -0.097 [-0.108, -0.087] too low | 0.075 | 0 | n/a |
| `skewed skills` | 1,600 | 200 | -0.079 [-0.086, -0.072] too low | 0.050 | 0 | n/a |
| `skewed skills` | 3,200 | 200 | -0.055 [-0.060, -0.050] too low | 0.033 | 0 | n/a |
| `skewed skills` | 6,400 | 200 | -0.041 [-0.044, -0.038] too low | 0.024 | 1 | +0.020 [n/a] not settled |
| `changing skill` | 400 | 200 | -0.030 [-0.043, -0.017] not settled | 0.095 | 2 | +0.215 [+0.024, +0.406] not settled |
| `changing skill` | 800 | 200 | -0.024 [-0.033, -0.016] not settled | 0.062 | 1 | +0.160 [n/a] not settled |
| `changing skill` | 1,600 | 200 | -0.018 [-0.024, -0.012] not settled | 0.043 | 0 | n/a |
| `changing skill` | 3,200 | 200 | -0.021 [-0.025, -0.017] not settled | 0.030 | 1 | +0.040 [n/a] not settled |
| `changing skill` | 6,400 | 200 | -0.017 [-0.020, -0.014] not settled | 0.022 | 28 | +0.014 [+0.009, +0.018] small |
| `uneven noise` | 400 | 200 | -0.052 [-0.067, -0.038] too low | 0.106 | 0 | n/a |
| `uneven noise` | 800 | 200 | -0.036 [-0.047, -0.026] too low | 0.075 | 0 | n/a |
| `uneven noise` | 1,600 | 200 | -0.030 [-0.037, -0.023] too low | 0.051 | 1 | +0.110 [n/a] not settled |
| `uneven noise` | 3,200 | 200 | -0.026 [-0.031, -0.021] too low | 0.035 | 1 | +0.080 [n/a] not settled |
| `uneven noise` | 6,400 | 200 | -0.021 [-0.025, -0.018] not settled | 0.024 | 3 | +0.030 [+0.005, +0.055] not settled |
| `compressed weak end` | 400 | 200 | -0.037 [-0.053, -0.021] too low | 0.116 | 1 | +0.170 [n/a] not settled |
| `compressed weak end` | 800 | 200 | -0.010 [-0.020, +0.001] not settled | 0.078 | 0 | n/a |
| `compressed weak end` | 1,600 | 200 | +0.017 [+0.009, +0.024] not settled | 0.053 | 2 | +0.100 [+0.100, +0.100] not settled |
| `compressed weak end` | 3,200 | 200 | +0.039 [+0.034, +0.044] too high | 0.035 | 36 | +0.084 [+0.079, +0.089] too high |
| `compressed weak end` | 6,400 | 200 | +0.056 [+0.052, +0.060] too high | 0.025 | 144 | +0.067 [+0.064, +0.070] too high |

### Bias at a true weight of 2/3

| World | Matches | Fits | Mean of the fits | SD of the fits | Offered | Mean of the offered |
| --- | --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 400 | 200 | -0.060 [-0.073, -0.047] too low | 0.091 | 2 | +0.143 [-0.238, +0.525] not settled |
| `random partners, wide skills` | 800 | 200 | -0.052 [-0.061, -0.043] too low | 0.062 | 1 | +0.053 [n/a] not settled |
| `random partners, wide skills` | 1,600 | 200 | -0.048 [-0.054, -0.042] too low | 0.042 | 22 | +0.011 [0.000, +0.021] not settled |
| `random partners, wide skills` | 3,200 | 200 | -0.043 [-0.047, -0.039] too low | 0.029 | 91 | -0.019 [-0.023, -0.016] not settled |
| `random partners, wide skills` | 6,400 | 200 | -0.038 [-0.041, -0.035] too low | 0.021 | 184 | -0.034 [-0.037, -0.031] too low |
| `random partners, narrow skills` | 400 | 200 | -0.128 [-0.150, -0.107] too low | 0.155 | 0 | n/a |
| `random partners, narrow skills` | 800 | 200 | -0.123 [-0.139, -0.107] too low | 0.115 | 1 | +0.233 [n/a] not settled |
| `random partners, narrow skills` | 1,600 | 200 | -0.114 [-0.125, -0.103] too low | 0.079 | 0 | n/a |
| `random partners, narrow skills` | 3,200 | 200 | -0.103 [-0.111, -0.095] too low | 0.056 | 0 | n/a |
| `random partners, narrow skills` | 6,400 | 200 | -0.090 [-0.095, -0.084] too low | 0.039 | 2 | -0.002 [-0.192, +0.189] not settled |
| `mostly fixed partners` | 400 | 198 | -0.081 [-0.101, -0.061] too low | 0.141 | 0 | n/a |
| `mostly fixed partners` | 800 | 199 | -0.072 [-0.085, -0.058] too low | 0.098 | 0 | n/a |
| `mostly fixed partners` | 1,600 | 200 | -0.071 [-0.081, -0.061] too low | 0.073 | 2 | +0.083 [-0.171, +0.337] not settled |
| `mostly fixed partners` | 3,200 | 200 | -0.061 [-0.069, -0.054] too low | 0.055 | 7 | +0.025 [+0.007, +0.043] not settled |
| `mostly fixed partners` | 6,400 | 200 | -0.054 [-0.059, -0.049] too low | 0.038 | 30 | 0.000 [-0.006, +0.006] small |
| `skewed skills` | 400 | 200 | -0.160 [-0.173, -0.146] too low | 0.097 | 0 | n/a |
| `skewed skills` | 800 | 200 | -0.130 [-0.140, -0.121] too low | 0.067 | 0 | n/a |
| `skewed skills` | 1,600 | 200 | -0.105 [-0.112, -0.098] too low | 0.049 | 1 | +0.013 [n/a] not settled |
| `skewed skills` | 3,200 | 200 | -0.080 [-0.085, -0.076] too low | 0.033 | 11 | -0.016 [-0.024, -0.007] not settled |
| `skewed skills` | 6,400 | 200 | -0.062 [-0.066, -0.059] too low | 0.023 | 101 | -0.047 [-0.050, -0.043] too low |
| `changing skill` | 400 | 200 | -0.065 [-0.077, -0.052] too low | 0.092 | 1 | +0.203 [n/a] not settled |
| `changing skill` | 800 | 200 | -0.054 [-0.064, -0.045] too low | 0.065 | 3 | +0.083 [+0.083, +0.083] not settled |
| `changing skill` | 1,600 | 200 | -0.051 [-0.058, -0.045] too low | 0.044 | 15 | +0.017 [+0.002, +0.031] not settled |
| `changing skill` | 3,200 | 200 | -0.044 [-0.048, -0.040] too low | 0.030 | 82 | -0.019 [-0.024, -0.015] not settled |
| `changing skill` | 6,400 | 200 | -0.038 [-0.041, -0.035] too low | 0.020 | 196 | -0.037 [-0.040, -0.034] too low |
| `uneven noise` | 400 | 200 | -0.093 [-0.109, -0.077] too low | 0.115 | 0 | n/a |
| `uneven noise` | 800 | 200 | -0.080 [-0.091, -0.069] too low | 0.078 | 0 | n/a |
| `uneven noise` | 1,600 | 200 | -0.069 [-0.076, -0.061] too low | 0.052 | 1 | +0.063 [n/a] not settled |
| `uneven noise` | 3,200 | 200 | -0.058 [-0.063, -0.053] too low | 0.037 | 23 | -0.001 [-0.009, +0.006] small |
| `uneven noise` | 6,400 | 200 | -0.048 [-0.052, -0.044] too low | 0.027 | 117 | -0.030 [-0.033, -0.027] too low |
| `compressed weak end` | 400 | 200 | -0.084 [-0.100, -0.068] too low | 0.115 | 0 | n/a |
| `compressed weak end` | 800 | 200 | -0.048 [-0.059, -0.037] too low | 0.077 | 4 | +0.106 [+0.082, +0.130] not settled |
| `compressed weak end` | 1,600 | 200 | -0.022 [-0.029, -0.015] not settled | 0.052 | 14 | +0.060 [+0.042, +0.078] not settled |
| `compressed weak end` | 3,200 | 200 | +0.003 [-0.003, +0.008] small | 0.036 | 126 | +0.022 [+0.017, +0.027] not settled |
| `compressed weak end` | 6,400 | 200 | +0.022 [+0.018, +0.025] not settled | 0.024 | 197 | +0.022 [+0.019, +0.026] not settled |

## How often an interval has the true weight in it

A 95% interval should have it in 95% of the leagues. The rate is among the leagues that have an interval, so not over all leagues.

The words are "covers less than 95%" or "covers more than 95%" when the whole interval of the rate is below or above 95%, and "not told apart from 95%" otherwise.

### Coverage at a true weight of 0.50

| World | Matches | Intervals | Two-way | Date |
| --- | --- | --- | --- | --- |
| `random partners, wide skills` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 92.5% [88.0%, 95.4%] not told apart from 95% |
| `random partners, wide skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 93.5% [89.2%, 96.2%] not told apart from 95% |
| `random partners, wide skills` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 94.5% [90.4%, 96.9%] not told apart from 95% |
| `random partners, wide skills` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 94.5% [90.4%, 96.9%] not told apart from 95% |
| `random partners, wide skills` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 97.0% [93.6%, 98.6%] not told apart from 95% |
| `random partners, narrow skills` | 400 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 90.0% [85.1%, 93.4%] covers less than 95% |
| `random partners, narrow skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 94.0% [89.8%, 96.5%] not told apart from 95% |
| `random partners, narrow skills` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 96.0% [92.3%, 98.0%] not told apart from 95% |
| `random partners, narrow skills` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 98.5% [95.7%, 99.5%] covers more than 95% |
| `random partners, narrow skills` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 97.0% [93.6%, 98.6%] not told apart from 95% |
| `mostly fixed partners` | 400 | 197 | 100.0% [98.1%, 100.0%] covers more than 95% | 89.8% [84.8%, 93.3%] covers less than 95% |
| `mostly fixed partners` | 800 | 199 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.0% [86.2%, 94.2%] covers less than 95% |
| `mostly fixed partners` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.5% [86.8%, 94.6%] covers less than 95% |
| `mostly fixed partners` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 96.5% [93.0%, 98.3%] not told apart from 95% |
| `mostly fixed partners` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 94.0% [89.8%, 96.5%] not told apart from 95% |
| `skewed skills` | 400 | 199 | 99.5% [97.2%, 99.9%] covers more than 95% | 85.4% [79.9%, 89.7%] covers less than 95% |
| `skewed skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 82.5% [76.6%, 87.1%] covers less than 95% |
| `skewed skills` | 1,600 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 83.5% [77.7%, 88.0%] covers less than 95% |
| `skewed skills` | 3,200 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 84.5% [78.8%, 88.9%] covers less than 95% |
| `skewed skills` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 86.5% [81.1%, 90.6%] covers less than 95% |
| `changing skill` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.5% [86.8%, 94.6%] covers less than 95% |
| `changing skill` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 95.0% [91.0%, 97.3%] not told apart from 95% |
| `changing skill` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 95.5% [91.7%, 97.6%] not told apart from 95% |
| `changing skill` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 94.0% [89.8%, 96.5%] not told apart from 95% |
| `changing skill` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 97.0% [93.6%, 98.6%] not told apart from 95% |
| `uneven noise` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 90.0% [85.1%, 93.4%] covers less than 95% |
| `uneven noise` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 96.0% [92.3%, 98.0%] not told apart from 95% |
| `uneven noise` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 97.0% [93.6%, 98.6%] not told apart from 95% |
| `uneven noise` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 97.5% [94.3%, 98.9%] not told apart from 95% |
| `uneven noise` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 96.0% [92.3%, 98.0%] not told apart from 95% |
| `compressed weak end` | 400 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 86.0% [80.5%, 90.1%] covers less than 95% |
| `compressed weak end` | 800 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 89.0% [83.9%, 92.6%] covers less than 95% |
| `compressed weak end` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 83.5% [77.7%, 88.0%] covers less than 95% |
| `compressed weak end` | 3,200 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 51.5% [44.6%, 58.3%] covers less than 95% |
| `compressed weak end` | 6,400 | 200 | 83.5% [77.7%, 88.0%] covers less than 95% | 7.5% [4.6%, 12.0%] covers less than 95% |

### Coverage at a true weight of 0.58

| World | Matches | Intervals | Two-way | Date |
| --- | --- | --- | --- | --- |
| `random partners, wide skills` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 90.0% [85.1%, 93.4%] covers less than 95% |
| `random partners, wide skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 93.0% [88.6%, 95.8%] not told apart from 95% |
| `random partners, wide skills` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 92.5% [88.0%, 95.4%] not told apart from 95% |
| `random partners, wide skills` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 87.5% [82.2%, 91.4%] covers less than 95% |
| `random partners, wide skills` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 84.0% [78.3%, 88.4%] covers less than 95% |
| `random partners, narrow skills` | 400 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 85.0% [79.4%, 89.3%] covers less than 95% |
| `random partners, narrow skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 92.0% [87.4%, 95.0%] not told apart from 95% |
| `random partners, narrow skills` | 1,600 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 88.5% [83.3%, 92.2%] covers less than 95% |
| `random partners, narrow skills` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 85.0% [79.4%, 89.3%] covers less than 95% |
| `random partners, narrow skills` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 75.0% [68.6%, 80.5%] covers less than 95% |
| `mostly fixed partners` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 86.5% [81.1%, 90.6%] covers less than 95% |
| `mostly fixed partners` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 92.5% [88.0%, 95.4%] not told apart from 95% |
| `mostly fixed partners` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 87.5% [82.2%, 91.4%] covers less than 95% |
| `mostly fixed partners` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 87.0% [81.6%, 91.0%] covers less than 95% |
| `mostly fixed partners` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 88.0% [82.8%, 91.8%] covers less than 95% |
| `skewed skills` | 400 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 76.5% [70.2%, 81.8%] covers less than 95% |
| `skewed skills` | 800 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 72.5% [65.9%, 78.2%] covers less than 95% |
| `skewed skills` | 1,600 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 66.5% [59.7%, 72.7%] covers less than 95% |
| `skewed skills` | 3,200 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 66.0% [59.2%, 72.2%] covers less than 95% |
| `skewed skills` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 61.0% [54.1%, 67.5%] covers less than 95% |
| `changing skill` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 88.5% [83.3%, 92.2%] covers less than 95% |
| `changing skill` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 90.0% [85.1%, 93.4%] covers less than 95% |
| `changing skill` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.0% [86.2%, 94.2%] covers less than 95% |
| `changing skill` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 89.0% [83.9%, 92.6%] covers less than 95% |
| `changing skill` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 81.5% [75.5%, 86.3%] covers less than 95% |
| `uneven noise` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 89.0% [83.9%, 92.6%] covers less than 95% |
| `uneven noise` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 89.0% [83.9%, 92.6%] covers less than 95% |
| `uneven noise` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.0% [86.2%, 94.2%] covers less than 95% |
| `uneven noise` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.0% [86.2%, 94.2%] covers less than 95% |
| `uneven noise` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.0% [86.2%, 94.2%] covers less than 95% |
| `compressed weak end` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.5% [86.8%, 94.6%] covers less than 95% |
| `compressed weak end` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 94.5% [90.4%, 96.9%] not told apart from 95% |
| `compressed weak end` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 90.0% [85.1%, 93.4%] covers less than 95% |
| `compressed weak end` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 77.5% [71.2%, 82.7%] covers less than 95% |
| `compressed weak end` | 6,400 | 200 | 95.5% [91.7%, 97.6%] not told apart from 95% | 40.0% [33.5%, 46.9%] covers less than 95% |

### Coverage at a true weight of 2/3

| World | Matches | Intervals | Two-way | Date |
| --- | --- | --- | --- | --- |
| `random partners, wide skills` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 85.0% [79.4%, 89.3%] covers less than 95% |
| `random partners, wide skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 82.5% [76.6%, 87.1%] covers less than 95% |
| `random partners, wide skills` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 80.5% [74.5%, 85.4%] covers less than 95% |
| `random partners, wide skills` | 3,200 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 69.5% [62.8%, 75.5%] covers less than 95% |
| `random partners, wide skills` | 6,400 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 57.5% [50.6%, 64.1%] covers less than 95% |
| `random partners, narrow skills` | 400 | 200 | 98.0% [95.0%, 99.2%] not told apart from 95% | 79.5% [73.4%, 84.5%] covers less than 95% |
| `random partners, narrow skills` | 800 | 200 | 98.5% [95.7%, 99.5%] covers more than 95% | 77.0% [70.7%, 82.3%] covers less than 95% |
| `random partners, narrow skills` | 1,600 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 71.5% [64.9%, 77.3%] covers less than 95% |
| `random partners, narrow skills` | 3,200 | 200 | 98.5% [95.7%, 99.5%] covers more than 95% | 51.5% [44.6%, 58.3%] covers less than 95% |
| `random partners, narrow skills` | 6,400 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 35.0% [28.7%, 41.8%] covers less than 95% |
| `mostly fixed partners` | 400 | 198 | 100.0% [98.1%, 100.0%] covers more than 95% | 84.8% [79.2%, 89.2%] covers less than 95% |
| `mostly fixed partners` | 800 | 199 | 100.0% [98.1%, 100.0%] covers more than 95% | 89.4% [84.4%, 93.0%] covers less than 95% |
| `mostly fixed partners` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 83.5% [77.7%, 88.0%] covers less than 95% |
| `mostly fixed partners` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 72.0% [65.4%, 77.8%] covers less than 95% |
| `mostly fixed partners` | 6,400 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 67.0% [60.2%, 73.1%] covers less than 95% |
| `skewed skills` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 63.5% [56.6%, 69.9%] covers less than 95% |
| `skewed skills` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 54.5% [47.6%, 61.3%] covers less than 95% |
| `skewed skills` | 1,600 | 200 | 98.0% [95.0%, 99.2%] not told apart from 95% | 44.0% [37.3%, 50.9%] covers less than 95% |
| `skewed skills` | 3,200 | 200 | 98.5% [95.7%, 99.5%] covers more than 95% | 35.5% [29.2%, 42.3%] covers less than 95% |
| `skewed skills` | 6,400 | 200 | 92.0% [87.4%, 95.0%] not told apart from 95% | 27.0% [21.3%, 33.5%] covers less than 95% |
| `changing skill` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 81.5% [75.5%, 86.3%] covers less than 95% |
| `changing skill` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 79.0% [72.8%, 84.1%] covers less than 95% |
| `changing skill` | 1,600 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 79.0% [72.8%, 84.1%] covers less than 95% |
| `changing skill` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 67.0% [60.2%, 73.1%] covers less than 95% |
| `changing skill` | 6,400 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 58.5% [51.6%, 65.1%] covers less than 95% |
| `uneven noise` | 400 | 200 | 99.5% [97.2%, 99.9%] covers more than 95% | 80.5% [74.5%, 85.4%] covers less than 95% |
| `uneven noise` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 79.0% [72.8%, 84.1%] covers less than 95% |
| `uneven noise` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 73.5% [67.0%, 79.1%] covers less than 95% |
| `uneven noise` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 69.5% [62.8%, 75.5%] covers less than 95% |
| `uneven noise` | 6,400 | 200 | 99.0% [96.4%, 99.7%] covers more than 95% | 52.5% [45.6%, 59.3%] covers less than 95% |
| `compressed weak end` | 400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 82.5% [76.6%, 87.1%] covers less than 95% |
| `compressed weak end` | 800 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 91.0% [86.2%, 94.2%] covers less than 95% |
| `compressed weak end` | 1,600 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 93.0% [88.6%, 95.8%] not told apart from 95% |
| `compressed weak end` | 3,200 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 95.0% [91.0%, 97.3%] not told apart from 95% |
| `compressed weak end` | 6,400 | 200 | 100.0% [98.1%, 100.0%] covers more than 95% | 87.5% [82.2%, 91.4%] covers less than 95% |

## Leagues without a fit

A league has no fit when the losses point to no weight, or when the best weight is an end of the grid. It counts as one without an offer in every rate of an offer. The means and the coverage leave it out.

Those whose best weight is an end of the grid are the most extreme. So leaving them out can move a mean toward the middle and change the coverage.

A world, true weight and size that is not in the table has no such league.

| World | True weight | Matches | Without a fit | Too few matches | Losses that point to no weight | Best weight at an end of the grid |
| --- | --- | --- | --- | --- | --- | --- |
| `mostly fixed partners` | 0.50 | 400 | 3 of 200 | 0 | 0 | 3 |
| `mostly fixed partners` | 0.50 | 800 | 1 of 200 | 0 | 0 | 1 |
| `mostly fixed partners` | 2/3 | 400 | 2 of 200 | 0 | 0 | 2 |
| `mostly fixed partners` | 2/3 | 800 | 1 of 200 | 0 | 0 | 1 |
| `skewed skills` | 0.50 | 400 | 1 of 200 | 0 | 0 | 1 |

## How compressed the ratings are

Compressed ratings are one of the look-alikes. The table has the slope of the ratings under `v1` on the true skill of that night: first among the weaker half of the players by true skill, then among the stronger half. It is the mean over the leagues.

The ratings are first moved to the scale of true skill, by a known factor and without a fit: a difference of 1 rating point under `v1` is 2.9 there.

1 means that the ratings are as far apart as the true skills, and less than 1 that they are closer together. Everybody starts at the same rating, so all ratings start out compressed.

In `compressed weak end` skills count for less among weaker players by construction.

| World | True weight | 400 | 800 | 1,600 | 3,200 | 6,400 |
| --- | --- | --- | --- | --- | --- | --- |
| `random partners, wide skills` | 0.50 | 0.83 / 0.81 | 0.89 / 0.90 | 0.96 / 0.97 | 1.01 / 1.02 | 1.04 / 1.04 |
| `random partners, wide skills` | 0.58 | 0.92 / 0.72 | 0.99 / 0.80 | 1.06 / 0.86 | 1.13 / 0.91 | 1.16 / 0.92 |
| `random partners, wide skills` | 2/3 | 1.01 / 0.63 | 1.10 / 0.69 | 1.19 / 0.75 | 1.26 / 0.78 | 1.27 / 0.80 |
| `random partners, narrow skills` | 0.50 | 0.88 / 0.86 | 0.96 / 0.94 | 1.03 / 0.98 | 1.02 / 1.04 | 1.06 / 1.02 |
| `random partners, narrow skills` | 0.58 | 0.94 / 0.78 | 1.01 / 0.84 | 1.09 / 0.90 | 1.14 / 0.95 | 1.15 / 0.95 |
| `random partners, narrow skills` | 2/3 | 1.07 / 0.67 | 1.15 / 0.75 | 1.21 / 0.78 | 1.24 / 0.80 | 1.27 / 0.83 |
| `mostly fixed partners` | 0.50 | 0.61 / 0.61 | 0.65 / 0.66 | 0.70 / 0.70 | 0.75 / 0.75 | 0.82 / 0.83 |
| `mostly fixed partners` | 0.58 | 0.67 / 0.55 | 0.72 / 0.59 | 0.77 / 0.63 | 0.83 / 0.68 | 0.91 / 0.74 |
| `mostly fixed partners` | 2/3 | 0.74 / 0.49 | 0.80 / 0.52 | 0.86 / 0.56 | 0.92 / 0.60 | 1.00 / 0.65 |
| `skewed skills` | 0.50 | 0.83 / 0.82 | 0.89 / 0.89 | 0.96 / 0.96 | 1.04 / 1.02 | 1.05 / 1.04 |
| `skewed skills` | 0.58 | 0.90 / 0.72 | 0.98 / 0.78 | 1.05 / 0.84 | 1.13 / 0.89 | 1.13 / 0.92 |
| `skewed skills` | 2/3 | 0.99 / 0.63 | 1.06 / 0.68 | 1.15 / 0.73 | 1.21 / 0.76 | 1.23 / 0.78 |
| `changing skill` | 0.50 | 0.80 / 0.80 | 0.86 / 0.86 | 0.92 / 0.93 | 0.95 / 0.97 | 0.98 / 0.97 |
| `changing skill` | 0.58 | 0.90 / 0.71 | 0.97 / 0.77 | 1.02 / 0.81 | 1.06 / 0.85 | 1.07 / 0.86 |
| `changing skill` | 2/3 | 0.99 / 0.63 | 1.07 / 0.67 | 1.13 / 0.71 | 1.17 / 0.73 | 1.20 / 0.76 |
| `uneven noise` | 0.50 | 0.76 / 0.81 | 0.83 / 0.88 | 0.89 / 0.93 | 0.95 / 1.00 | 0.97 / 1.01 |
| `uneven noise` | 0.58 | 0.83 / 0.73 | 0.92 / 0.79 | 1.01 / 0.84 | 1.05 / 0.88 | 1.07 / 0.89 |
| `uneven noise` | 2/3 | 0.95 / 0.62 | 1.02 / 0.67 | 1.10 / 0.73 | 1.16 / 0.76 | 1.17 / 0.79 |
| `compressed weak end` | 0.50 | 0.50 / 0.75 | 0.54 / 0.82 | 0.57 / 0.89 | 0.60 / 0.93 | 0.62 / 0.95 |
| `compressed weak end` | 0.58 | 0.55 / 0.69 | 0.61 / 0.75 | 0.65 / 0.81 | 0.68 / 0.85 | 0.69 / 0.85 |
| `compressed weak end` | 2/3 | 0.61 / 0.61 | 0.67 / 0.66 | 0.72 / 0.71 | 0.77 / 0.73 | 0.76 / 0.74 |

## How to run it

`uv run open-eval study --name team-weight --out <folder>`

`--jobs` sets the number of processes, which changes no result. `--compare <folder>` compares every line of the text files with those of a published report.

## Files

- `offers.csv`: every rate of an offer, by question: a for false alarms, b for repeated looks (with `any` for the matches) and c for a weight that is there. `interval` is the one that decides.
- `bias.csv`: every mean of the fits and of the offered values minus the true weight.
- `coverage.csv`: how often each interval has the true weight in it.
- `no-fit.csv`: the leagues without a fit, by reason.
- `stretch.csv`: the mean slope of the ratings on true skill, for each half.
- `leagues.csv`: one row for each league and size, from which every other number can be worked out again. `reason` says why no value was offered.
