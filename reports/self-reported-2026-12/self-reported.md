# Self-reported weight and repeat limit on simulated leagues

## What this study cannot say

- **It cannot say which weight is right.** The best weight in a simulated league follows from how noisy somebody assumed self-reported results to be. We chose that noise, the members of each league and who plays whom.
- **Real leagues may differ.** The form noise of league play, 0.6, was chosen so that simulated leagues roughly match numbers published on real play. That was checked with `v1` at its present settings only.
- **It is no ship verdict.** `METHOD.md` section 9 decides on real matches, and this study has none.
- **No setting can go into a release from here.** The engine's change caps list the match weights and the repeat limit as "no move". So a candidate that changes one would need the maintainer's approval in a cycle plan.

## What was run

`uv run open-eval study --name self-reported --out <folder>`

- Engine: openpickleball-engine 1.1.0.
- Base settings: `v1` (parameter fingerprint f9149f3c38a01efc) and `Config()` (parameter fingerprint 1058623faf5d9367). `v1` is the main one.
- Seed: 20261226. It is part of the code, and no option changes it.
- Leagues in each world: 250. Leagues 0 to 49 are the tuning leagues, which fit the win calibrations and pick the best setting. Leagues 50 to 249 are the test leagues, and every accuracy number here comes from them.
- Weekly nights in each league: 26.
- Part 1: the weight: settings with the present one: 13; worlds: 14.
- Part 2: the repeat limit: settings with the present one: 14; worlds: 20.
- Comparisons with the present setting: 2,544. Each verdict is corrected for that number.

## Summary

Each setting is compared with the present one by its Brier score, the mean squared error of a predicted chance to win. Every difference is the score of the present setting minus that of the other one, so **a difference above 0 favours the other setting**. The verdict looks at the corrected interval of the difference:

- **better**: the interval is above 0, and the difference is at least 0.001.
- **worse**: the interval is below 0, and the difference is at most -0.001.
- **no material difference**: the whole interval lies within -0.001 to 0.001. The study shows that the difference is small.
- **not settled**: none of the three above fits, and the study does not settle which of them is true. The interval shows what is still possible.

A verdict uses the unrounded numbers. So a difference that prints as +0.00100 can be just below 0.001.

The limit of 0.001 is our assumption. It is about a fifth of the lead of `v1` over `Config()` in the first evaluation. That lead is a point estimate, and its 95% interval includes 0: +0.0047 [-0.0044, +0.0139]. The limit is also far below the 0.014 that one cycle of about 400 matches can resolve.

There are two measures. The main one gives each setting its own win calibration. The second one keeps the calibration of the present setting, and so asks what happens when only this setting changes. Both are under all comparisons here:

| Measure | better | worse | no material difference | not settled |
| --- | --- | --- | --- | --- |
| main | 409 | 250 | 433 | 180 |
| second | 363 | 284 | 406 | 219 |

The tables below count the verdicts of the main measure in each world. The best setting is the one with the lowest main measure on the tuning leagues, and the number of settings it was picked from, with the present one, stands beside it. Its difference is that of the test leagues, which had no part in the pick. The brackets hold the corrected interval. The last column counts the settings whose verdict differs between the two measures (see "Where the two measures disagree"). The column before the best setting counts the settings that are not settled and whose interval reaches 0.001 or more.

In every world of a part, leagues with the same number start their random draws from the same seeds, kind by kind. So players that two worlds share start with the same true skills. All worlds of part 1 also have the same schedules, and so do the worlds of one population in part 2, such as `foursome`. Both base settings rate the same matches. So the worlds in a count are not independent confirmations.

A setting of the repeat limit can only matter where the same teams meet again. Where the present limit applied to few matches, a verdict on such a setting says little about the limit. In a world with a group, only the group's own matches count for this. The sections "Part 1: the weight" and "Part 2: the repeat limit" have the shares of every world, in the table under "How often the present repeat limit applied".

In how many worlds the present limit declined, or counted at a reduced weight, less than 5% of these self-reported matches:

- Part 1: the weight: 12 of 14 worlds.
- Part 2: the repeat limit: 4 of 20 worlds (mixed pool: steady; mixed pool: changing skill; mixed pool: noisier; mixed pool: lasting edge).

### Part 1: the weight, `v1`

| World | Scored on | better | worse | no material difference | not settled | not settled, and 0.001 or more is possible | Best setting | Its difference | Its verdict | Measures disagree |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | played matches | 0 | 4 | 4 | 4 | 4 | weight 0.75 (best of 13) | +0.00095 [+0.00051, +0.00140] | not settled | 1 of 12 |
| as league: changing skill | played matches | 3 | 3 | 4 | 2 | 1 | weight 0.75 (best of 13) | +0.00117 [+0.00073, +0.00161] | better | 2 of 12 |
| noise x1.5: fixed skill | played matches | 0 | 2 | 7 | 3 | 0 | all weights as at 0.20 (best of 13) | +0.00029 [+0.00016, +0.00041] | no material difference | 2 of 12 |
| noise x1.5: changing skill | played matches | 0 | 2 | 7 | 3 | 0 | all weights as at 0.20 (best of 13) | +0.00031 [+0.00017, +0.00045] | no material difference | 2 of 12 |
| noise x2: fixed skill | played matches | 0 | 3 | 6 | 3 | 0 | all weights as at 0.20 (best of 13) | +0.00031 [+0.00020, +0.00043] | no material difference | 2 of 12 |
| noise x2: changing skill | played matches | 0 | 3 | 6 | 3 | 0 | all weights as at 0.20 (best of 13) | +0.00031 [+0.00019, +0.00043] | no material difference | 2 of 12 |
| noise x3: fixed skill | played matches | 0 | 3 | 9 | 0 | 0 | weight 0.20 (best of 13) | +0.00027 [-0.00005, +0.00058] | no material difference | 2 of 12 |
| noise x3: changing skill | played matches | 0 | 3 | 9 | 0 | 0 | weight 0.20 (best of 13) | +0.00030 [-0.00003, +0.00064] | no material difference | 2 of 12 |
| wrong scores: fixed skill | played matches | 0 | 3 | 6 | 3 | 0 | weight 0.60 (best of 13) | +0.00032 [-0.00001, +0.00065] | no material difference | 1 of 12 |
| wrong scores: changing skill | played matches | 0 | 3 | 7 | 2 | 0 | weight 0.60 (best of 13) | +0.00042 [+0.00010, +0.00073] | no material difference | 1 of 12 |
| one-sided: fixed skill | played matches | 0 | 4 | 4 | 4 | 4 | weight 0.75 (best of 13) | +0.00092 [+0.00046, +0.00137] | not settled | 1 of 12 |
| one-sided: changing skill | played matches | 2 | 3 | 4 | 3 | 2 | weight 0.75 (best of 13) | +0.00111 [+0.00063, +0.00159] | better | 3 of 12 |
| fabricated: fixed skill | played matches | 0 | 5 | 6 | 1 | 0 | all weights as at 0.20 (best of 13) | +0.00046 [+0.00032, +0.00059] | no material difference | 2 of 12 |
| fabricated: changing skill | played matches | 0 | 4 | 5 | 3 | 0 | weight 0.60 (best of 13) | +0.00024 [-0.00009, +0.00057] | no material difference | 2 of 12 |

- **On the main measure, at least one setting was better than the present one:** 2 of 14 worlds. The settings that were better stand in brackets. as league: changing skill (weight 0.60; weight 0.75; weight 0.90). one-sided: changing skill (weight 0.60; weight 0.75).
- **On the main measure, only controls were better:** 0 of 14 worlds.
- **On the main measure, no setting was better, at least one was not settled, and a better setting is not ruled out:** 2 of 14 worlds. The table counts the settings whose interval reaches 0.001 or more.
- **On the main measure, no setting was better, at least one was not settled, and no interval reaches a gain of 0.001:** 8 of 14 worlds. A loss of more than 0.001 is not ruled out for the settings that are not settled. The table has these worlds.
- **On the main measure, no setting was better, and every one was settled:** 2 of 14 worlds. Here each setting was worse or showed no material difference. noise x3: fixed skill. noise x3: changing skill.

### Part 1: the weight, `Config()`

| World | Scored on | better | worse | no material difference | not settled | not settled, and 0.001 or more is possible | Best setting | Its difference | Its verdict | Measures disagree |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | played matches | 3 | 3 | 5 | 1 | 1 | weight 0.90 (best of 13) | +0.00116 [+0.00059, +0.00173] | better | 4 of 12 |
| as league: changing skill | played matches | 4 | 3 | 5 | 0 | 0 | weight 1.00 (best of 13) | +0.00131 [+0.00064, +0.00198] | better | 5 of 12 |
| noise x1.5: fixed skill | played matches | 0 | 2 | 10 | 0 | 0 | all weights as at 0.20 (best of 13) | +0.00014 [+0.00002, +0.00026] | no material difference | 3 of 12 |
| noise x1.5: changing skill | played matches | 0 | 2 | 10 | 0 | 0 | weight 0.60 (best of 13) | +0.00028 [+0.00001, +0.00054] | no material difference | 3 of 12 |
| noise x2: fixed skill | played matches | 0 | 2 | 8 | 2 | 0 | all weights as at 0.20 (best of 13) | +0.00016 [+0.00006, +0.00025] | no material difference | 3 of 12 |
| noise x2: changing skill | played matches | 0 | 2 | 7 | 3 | 0 | all weights as at 0.20 (best of 13) | +0.00021 [+0.00010, +0.00031] | no material difference | 3 of 12 |
| noise x3: fixed skill | played matches | 0 | 3 | 9 | 0 | 0 | weight 0.20 (best of 13) | +0.00023 [-0.00009, +0.00054] | no material difference | 2 of 12 |
| noise x3: changing skill | played matches | 0 | 2 | 9 | 1 | 0 | weight 0.20 (best of 13) | +0.00022 [-0.00013, +0.00056] | no material difference | 3 of 12 |
| wrong scores: fixed skill | played matches | 0 | 2 | 9 | 1 | 0 | weight 0.60 (best of 13) | +0.00052 [+0.00019, +0.00086] | no material difference | 3 of 12 |
| wrong scores: changing skill | played matches | 0 | 2 | 8 | 2 | 1 | weight 0.75 (best of 13) | +0.00052 [0.00000, +0.00104] | not settled | 3 of 12 |
| one-sided: fixed skill | played matches | 1 | 3 | 5 | 3 | 3 | weight 0.75 (best of 13) | +0.00105 [+0.00058, +0.00151] | better | 4 of 12 |
| one-sided: changing skill | played matches | 3 | 3 | 5 | 1 | 1 | weight 0.90 (best of 13) | +0.00108 [+0.00044, +0.00172] | better | 4 of 12 |
| fabricated: fixed skill | played matches | 0 | 3 | 7 | 2 | 0 | all weights as at 0.20 (best of 13) | +0.00030 [+0.00016, +0.00044] | no material difference | 4 of 12 |
| fabricated: changing skill | played matches | 0 | 3 | 7 | 2 | 0 | all weights as at 0.20 (best of 13) | +0.00042 [+0.00027, +0.00058] | no material difference | 4 of 12 |

- **On the main measure, at least one setting was better than the present one:** 4 of 14 worlds. The settings that were better stand in brackets. as league: fixed skill (weight 0.75; weight 0.90; weight 1.00). as league: changing skill (weight 0.60; weight 0.75; weight 0.90; weight 1.00). one-sided: fixed skill (weight 0.75). one-sided: changing skill (weight 0.75; weight 0.90; weight 1.00).
- **On the main measure, only controls were better:** 0 of 14 worlds.
- **On the main measure, no setting was better, at least one was not settled, and a better setting is not ruled out:** 1 of 14 worlds. The table counts the settings whose interval reaches 0.001 or more.
- **On the main measure, no setting was better, at least one was not settled, and no interval reaches a gain of 0.001:** 6 of 14 worlds. A loss of more than 0.001 is not ruled out for the settings that are not settled. The table has these worlds.
- **On the main measure, no setting was better, and every one was settled:** 3 of 14 worlds. Here each setting was worse or showed no material difference. noise x1.5: fixed skill. noise x1.5: changing skill. noise x3: fixed skill.

The controls (all weights as at another one) are among the settings that these tables count. They change all four weights together, and with them the speed of all ratings and not the trust in self-reports. "The controls" below shows each beside the weight that it belongs to.

### Part 2: the repeat limit, `v1`

| World | Scored on | better | worse | no material difference | not settled | not settled, and 0.001 or more is possible | Best setting | Its difference | Its verdict | Measures disagree |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| foursome: steady | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00977 [+0.00602, +0.01353] | better | 1 of 13 |
| foursome: steady | against outsiders | 6 | 2 | 3 | 2 | 1 | limit off, weight 0.60 (best of 14) | +0.00288 [+0.00131, +0.00444] | better | 0 of 13 |
| foursome: changing skill | inside the group | 8 | 2 | 1 | 2 | 2 | limit off, weight 0.60 (best of 14) | +0.01038 [+0.00659, +0.01416] | better | 0 of 13 |
| foursome: changing skill | against outsiders | 7 | 2 | 3 | 1 | 0 | limit off, weight 0.90 (best of 14) | +0.00292 [+0.00089, +0.00495] | better | 1 of 13 |
| foursome: noisier | inside the group | 8 | 2 | 1 | 2 | 2 | limit off (best of 14) | +0.00786 [+0.00403, +0.01169] | better | 0 of 13 |
| foursome: noisier | against outsiders | 3 | 3 | 3 | 4 | 4 | limit off (best of 14) | +0.00171 [+0.00049, +0.00292] | better | 2 of 13 |
| foursome: lasting edge | inside the group | 9 | 1 | 1 | 2 | 1 | limit off, weight 0.60 (best of 14) | +0.01648 [+0.01185, +0.02111] | better | 0 of 13 |
| foursome: lasting edge | against outsiders | 6 | 3 | 3 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00234 [+0.00087, +0.00381] | better | 1 of 13 |
| foursome, no outside play: steady | inside the group | 10 | 2 | 0 | 1 | 0 | limit off (best of 14) | +0.01340 [+0.00903, +0.01778] | better | 1 of 13 |
| foursome, no outside play: steady | against outsiders | 9 | 2 | 2 | 0 | 0 | limit off, weight 0.60 (best of 14) | +0.00393 [+0.00223, +0.00563] | better | 1 of 13 |
| foursome, no outside play: changing skill | inside the group | 10 | 2 | 0 | 1 | 0 | limit off (best of 14) | +0.01484 [+0.01015, +0.01953] | better | 1 of 13 |
| foursome, no outside play: changing skill | against outsiders | 8 | 2 | 2 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00416 [+0.00254, +0.00579] | better | 1 of 13 |
| foursome, no outside play: noisier | inside the group | 9 | 2 | 0 | 2 | 1 | limit off, weight 0.60 (best of 14) | +0.01460 [+0.00906, +0.02014] | better | 0 of 13 |
| foursome, no outside play: noisier | against outsiders | 8 | 1 | 2 | 2 | 1 | limit off, weight 0.60 (best of 14) | +0.00372 [+0.00210, +0.00535] | better | 1 of 13 |
| foursome, no outside play: lasting edge | inside the group | 10 | 1 | 0 | 2 | 0 | limit off (best of 14) | +0.01824 [+0.01340, +0.02308] | better | 0 of 13 |
| foursome, no outside play: lasting edge | against outsiders | 5 | 2 | 2 | 4 | 4 | limit off, weight 0.60 (best of 14) | +0.00244 [+0.00076, +0.00412] | better | 1 of 13 |
| fixed pairs: steady | inside the group | 9 | 1 | 1 | 2 | 1 | limit off (best of 14) | +0.00927 [+0.00566, +0.01288] | better | 2 of 13 |
| fixed pairs: steady | against outsiders | 8 | 2 | 2 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00322 [+0.00154, +0.00490] | better | 0 of 13 |
| fixed pairs: changing skill | inside the group | 9 | 1 | 0 | 3 | 1 | limit off (best of 14) | +0.00998 [+0.00621, +0.01374] | better | 0 of 13 |
| fixed pairs: changing skill | against outsiders | 8 | 2 | 2 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00363 [+0.00194, +0.00533] | better | 0 of 13 |
| fixed pairs: noisier | inside the group | 8 | 1 | 1 | 3 | 2 | limit off (best of 14) | +0.00696 [+0.00356, +0.01035] | better | 0 of 13 |
| fixed pairs: noisier | against outsiders | 4 | 2 | 2 | 5 | 4 | limit off (best of 14) | +0.00232 [+0.00088, +0.00375] | better | 1 of 13 |
| fixed pairs: lasting edge | inside the group | 9 | 1 | 0 | 3 | 1 | limit off (best of 14) | +0.01112 [+0.00711, +0.01512] | better | 1 of 13 |
| fixed pairs: lasting edge | against outsiders | 4 | 2 | 2 | 5 | 5 | limit off, weight 0.60 (best of 14) | +0.00199 [+0.00030, +0.00368] | better | 3 of 13 |
| eight rotating: steady | inside the group | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.60 (best of 14) | +0.00087 [+0.00018, +0.00157] | not settled | 0 of 13 |
| eight rotating: steady | against outsiders | 2 | 3 | 7 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00113 [+0.00055, +0.00172] | better | 1 of 13 |
| eight rotating: changing skill | inside the group | 0 | 3 | 7 | 3 | 2 | limit off, weight 0.60 (best of 14) | +0.00057 [-0.00018, +0.00133] | not settled | 0 of 13 |
| eight rotating: changing skill | against outsiders | 3 | 3 | 7 | 0 | 0 | limit off, weight 0.60 (best of 14) | +0.00101 [+0.00046, +0.00157] | better | 2 of 13 |
| eight rotating: noisier | inside the group | 0 | 5 | 8 | 0 | 0 | window 30 days (best of 14) | 0.00000 [-0.00026, +0.00026] | no material difference | 3 of 13 |
| eight rotating: noisier | against outsiders | 0 | 5 | 8 | 0 | 0 | factor 1 (best of 14) | +0.00004 [-0.00014, +0.00023] | no material difference | 2 of 13 |
| eight rotating: lasting edge | inside the group | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.60 (best of 14) | +0.00072 [+0.00004, +0.00140] | not settled | 0 of 13 |
| eight rotating: lasting edge | against outsiders | 3 | 3 | 7 | 0 | 0 | weight 0.90 (best of 14) | +0.00107 [+0.00008, +0.00206] | better | 1 of 13 |
| mixed pool: steady | among all players | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.60 (best of 14) | +0.00094 [+0.00047, +0.00140] | not settled | 0 of 13 |
| mixed pool: changing skill | among all players | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.60 (best of 14) | +0.00094 [+0.00044, +0.00144] | not settled | 0 of 13 |
| mixed pool: noisier | among all players | 0 | 5 | 7 | 1 | 0 | factor 1 (best of 14) | 0.00000 [-0.00002, +0.00002] | no material difference | 3 of 13 |
| mixed pool: lasting edge | among all players | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.90 (best of 14) | +0.00056 [-0.00034, +0.00146] | not settled | 0 of 13 |

- **On the main measure, at least one setting was better than the present one:** 27 of 36 worlds and places. The settings that were better stand in brackets. foursome: steady, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: steady, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90). foursome: changing skill, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome: changing skill, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: noisier, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome: noisier, against outsiders (factor 1; factor 1, at most 8; limit off). foursome: lasting edge, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: lasting edge, against outsiders (factor 1; factor 1, at most 8; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: steady, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: steady, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: changing skill, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: changing skill, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: noisier, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome, no outside play: noisier, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome, no outside play: lasting edge, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: lasting edge, against outsiders (factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90). fixed pairs: steady, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: steady, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: changing skill, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: changing skill, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: noisier, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). fixed pairs: noisier, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off). fixed pairs: lasting edge, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: lasting edge, against outsiders (factor 0.75, no maximum; limit off; limit off, weight 0.60; weight 0.90). eight rotating: steady, against outsiders (limit off, weight 0.60; limit off, weight 0.90). eight rotating: changing skill, against outsiders (limit off, weight 0.60; limit off, weight 0.90; weight 0.90). eight rotating: lasting edge, against outsiders (limit off, weight 0.60; limit off, weight 0.90; weight 0.90).
- **On the main measure, no setting was better, at least one was not settled, and a better setting is not ruled out:** 6 of 36 worlds and places. The table counts the settings whose interval reaches 0.001 or more.
- **On the main measure, no setting was better, at least one was not settled, and no interval reaches a gain of 0.001:** 1 of 36 worlds and places. A loss of more than 0.001 is not ruled out for the settings that are not settled. mixed pool: noisier, among all players.
- **On the main measure, no setting was better, and every one was settled:** 2 of 36 worlds and places. Here each setting was worse or showed no material difference. eight rotating: noisier, inside the group. eight rotating: noisier, against outsiders.

### Part 2: the repeat limit, `Config()`

| World | Scored on | better | worse | no material difference | not settled | not settled, and 0.001 or more is possible | Best setting | Its difference | Its verdict | Measures disagree |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| foursome: steady | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.01088 [+0.00715, +0.01461] | better | 1 of 13 |
| foursome: steady | against outsiders | 7 | 2 | 3 | 1 | 0 | limit off, weight 0.60 (best of 14) | +0.00286 [+0.00130, +0.00442] | better | 0 of 13 |
| foursome: changing skill | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.01074 [+0.00685, +0.01463] | better | 1 of 13 |
| foursome: changing skill | against outsiders | 6 | 3 | 3 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.00271 [+0.00072, +0.00469] | better | 0 of 13 |
| foursome: noisier | inside the group | 8 | 2 | 1 | 2 | 2 | limit off, weight 0.60 (best of 14) | +0.00951 [+0.00576, +0.01327] | better | 0 of 13 |
| foursome: noisier | against outsiders | 3 | 3 | 3 | 4 | 4 | limit off (best of 14) | +0.00178 [+0.00063, +0.00293] | better | 3 of 13 |
| foursome: lasting edge | inside the group | 9 | 1 | 1 | 2 | 1 | limit off, weight 0.90 (best of 14) | +0.01785 [+0.01302, +0.02267] | better | 0 of 13 |
| foursome: lasting edge | against outsiders | 6 | 3 | 3 | 1 | 1 | weight 0.90 (best of 14) | +0.00180 [+0.00069, +0.00290] | better | 2 of 13 |
| foursome, no outside play: steady | inside the group | 10 | 2 | 0 | 1 | 0 | limit off, weight 0.60 (best of 14) | +0.01778 [+0.01277, +0.02279] | better | 0 of 13 |
| foursome, no outside play: steady | against outsiders | 9 | 2 | 2 | 0 | 0 | limit off, weight 0.60 (best of 14) | +0.00536 [+0.00342, +0.00729] | better | 0 of 13 |
| foursome, no outside play: changing skill | inside the group | 10 | 2 | 0 | 1 | 0 | limit off, weight 0.90 (best of 14) | +0.01864 [+0.01331, +0.02397] | better | 0 of 13 |
| foursome, no outside play: changing skill | against outsiders | 9 | 2 | 2 | 0 | 0 | limit off, weight 0.90 (best of 14) | +0.00538 [+0.00338, +0.00738] | better | 0 of 13 |
| foursome, no outside play: noisier | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.01735 [+0.01232, +0.02238] | better | 0 of 13 |
| foursome, no outside play: noisier | against outsiders | 7 | 1 | 3 | 2 | 2 | limit off (best of 14) | +0.00424 [+0.00271, +0.00577] | better | 1 of 13 |
| foursome, no outside play: lasting edge | inside the group | 10 | 1 | 0 | 2 | 0 | limit off, weight 0.60 (best of 14) | +0.02357 [+0.01768, +0.02946] | better | 0 of 13 |
| foursome, no outside play: lasting edge | against outsiders | 7 | 2 | 2 | 2 | 2 | limit off (best of 14) | +0.00283 [+0.00102, +0.00464] | better | 2 of 13 |
| fixed pairs: steady | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.00922 [+0.00541, +0.01303] | better | 1 of 13 |
| fixed pairs: steady | against outsiders | 7 | 2 | 2 | 2 | 2 | limit off, weight 0.90 (best of 14) | +0.00324 [+0.00123, +0.00526] | better | 2 of 13 |
| fixed pairs: changing skill | inside the group | 9 | 2 | 1 | 1 | 1 | limit off (best of 14) | +0.00962 [+0.00604, +0.01319] | better | 1 of 13 |
| fixed pairs: changing skill | against outsiders | 7 | 2 | 2 | 2 | 2 | limit off, weight 0.60 (best of 14) | +0.00318 [+0.00132, +0.00504] | better | 2 of 13 |
| fixed pairs: noisier | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.60 (best of 14) | +0.01074 [+0.00695, +0.01453] | better | 1 of 13 |
| fixed pairs: noisier | against outsiders | 7 | 1 | 2 | 3 | 1 | limit off (best of 14) | +0.00341 [+0.00186, +0.00496] | better | 1 of 13 |
| fixed pairs: lasting edge | inside the group | 9 | 2 | 1 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.01133 [+0.00724, +0.01542] | better | 0 of 13 |
| fixed pairs: lasting edge | against outsiders | 2 | 2 | 3 | 6 | 5 | limit off, weight 0.90 (best of 14) | +0.00139 [-0.00066, +0.00345] | not settled | 1 of 13 |
| eight rotating: steady | inside the group | 2 | 3 | 7 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.00108 [0.00000, +0.00216] | better | 1 of 13 |
| eight rotating: steady | against outsiders | 3 | 3 | 7 | 0 | 0 | limit off, weight 0.60 (best of 14) | +0.00103 [+0.00051, +0.00154] | better | 2 of 13 |
| eight rotating: changing skill | inside the group | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.90 (best of 14) | +0.00050 [-0.00052, +0.00152] | not settled | 0 of 13 |
| eight rotating: changing skill | against outsiders | 2 | 3 | 7 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.00121 [+0.00034, +0.00207] | better | 2 of 13 |
| eight rotating: noisier | inside the group | 0 | 3 | 7 | 3 | 1 | limit off, weight 0.60 (best of 14) | +0.00041 [-0.00022, +0.00104] | not settled | 1 of 13 |
| eight rotating: noisier | against outsiders | 0 | 3 | 8 | 2 | 0 | factor 1 (best of 14) | +0.00009 [-0.00008, +0.00026] | no material difference | 1 of 13 |
| eight rotating: lasting edge | inside the group | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.90 (best of 14) | +0.00084 [-0.00021, +0.00188] | not settled | 0 of 13 |
| eight rotating: lasting edge | against outsiders | 2 | 3 | 7 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.00126 [+0.00038, +0.00213] | better | 2 of 13 |
| mixed pool: steady | among all players | 3 | 3 | 7 | 0 | 0 | limit off, weight 0.90 (best of 14) | +0.00120 [+0.00035, +0.00204] | better | 3 of 13 |
| mixed pool: changing skill | among all players | 2 | 3 | 7 | 1 | 1 | limit off, weight 0.90 (best of 14) | +0.00118 [+0.00028, +0.00208] | better | 2 of 13 |
| mixed pool: noisier | among all players | 0 | 5 | 8 | 0 | 0 | factor 1 (best of 14) | 0.00000 [-0.00002, +0.00002] | no material difference | 2 of 13 |
| mixed pool: lasting edge | among all players | 0 | 3 | 7 | 3 | 3 | limit off, weight 0.90 (best of 14) | +0.00096 [+0.00010, +0.00181] | not settled | 0 of 13 |

- **On the main measure, at least one setting was better than the present one:** 30 of 36 worlds and places. The settings that were better stand in brackets. foursome: steady, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: steady, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: changing skill, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: changing skill, against outsiders (factor 1; factor 1, at most 8; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: noisier, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome: noisier, against outsiders (factor 1, at most 8; limit off; limit off, weight 0.60). foursome: lasting edge, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome: lasting edge, against outsiders (factor 1; factor 1, at most 8; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: steady, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: steady, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: changing skill, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: changing skill, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: noisier, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome, no outside play: noisier, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). foursome, no outside play: lasting edge, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). foursome, no outside play: lasting edge, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: steady, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: steady, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: changing skill, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: changing skill, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: noisier, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.10; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). fixed pairs: noisier, against outsiders (factor 1; factor 1, at most 8; factor 0.75, no maximum; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90). fixed pairs: lasting edge, inside the group (factor 1; factor 1, at most 8; factor 0.75, no maximum; window 30 days; limit off; limit off, weight 0.20; limit off, weight 0.60; limit off, weight 0.90; weight 0.90). fixed pairs: lasting edge, against outsiders (factor 0.75, no maximum; weight 0.90). eight rotating: steady, inside the group (limit off, weight 0.60; limit off, weight 0.90). eight rotating: steady, against outsiders (limit off, weight 0.60; limit off, weight 0.90; weight 0.90). eight rotating: changing skill, against outsiders (limit off, weight 0.90; weight 0.90). eight rotating: lasting edge, against outsiders (limit off, weight 0.90; weight 0.90). mixed pool: steady, among all players (limit off, weight 0.60; limit off, weight 0.90; weight 0.90). mixed pool: changing skill, among all players (limit off, weight 0.90; weight 0.90).
- **On the main measure, no setting was better, at least one was not settled, and a better setting is not ruled out:** 4 of 36 worlds and places. The table counts the settings whose interval reaches 0.001 or more.
- **On the main measure, no setting was better, at least one was not settled, and no interval reaches a gain of 0.001:** 1 of 36 worlds and places. A loss of more than 0.001 is not ruled out for the settings that are not settled. eight rotating: noisier, against outsiders.
- **On the main measure, no setting was better, and every one was settled:** 1 of 36 worlds and places. Here each setting was worse or showed no material difference. mixed pool: noisier, among all players.

## The settings

A match moves a rating in proportion to its match weight. For the same two teams, each self-reported match that counted within the window multiplies the weight of the next one by the repeat factor, and after the maximum no more of them count.

| Setting | Weight self-reported | Weight rec-verified | Weight league | Weight tournament | Repeat factor | Maximum | Window (days) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| present | 0.400 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.10 | 0.100 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.20 | 0.200 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.30 | 0.300 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.50 | 0.500 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.60 | 0.600 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.75 | 0.750 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 0.90 | 0.900 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| weight 1.00 | 1.000 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 90 |
| all weights as at 0.20 | 0.286 | 0.536 | 0.643 | 0.714 | 0.5 | 4 | 90 |
| all weights as at 0.60 | 0.514 | 0.964 | 1.157 | 1.286 | 0.5 | 4 | 90 |
| all weights as at 0.90 | 0.686 | 1.286 | 1.543 | 1.714 | 0.5 | 4 | 90 |
| limit off | 0.400 | 0.750 | 0.900 | 1.000 | 1 | none | 90 |
| factor 1 | 0.400 | 0.750 | 0.900 | 1.000 | 1 | 4 | 90 |
| factor 1, at most 8 | 0.400 | 0.750 | 0.900 | 1.000 | 1 | 8 | 90 |
| factor 0.75, no maximum | 0.400 | 0.750 | 0.900 | 1.000 | 0.75 | none | 90 |
| factor 0.5, no maximum | 0.400 | 0.750 | 0.900 | 1.000 | 0.5 | none | 90 |
| at most 2 | 0.400 | 0.750 | 0.900 | 1.000 | 0.5 | 2 | 90 |
| window 30 days | 0.400 | 0.750 | 0.900 | 1.000 | 0.5 | 4 | 30 |
| limit off, weight 0.10 | 0.100 | 0.750 | 0.900 | 1.000 | 1 | none | 90 |
| limit off, weight 0.20 | 0.200 | 0.750 | 0.900 | 1.000 | 1 | none | 90 |
| limit off, weight 0.60 | 0.600 | 0.750 | 0.900 | 1.000 | 1 | none | 90 |
| limit off, weight 0.90 | 0.900 | 0.750 | 0.900 | 1.000 | 1 | none | 90 |

Everything else stays as in the base settings. The three controls (all weights as at 0.20, 0.60, 0.90) multiply all four weights by one factor, so that the mean match weight is the one that the league would have with that self-reported weight. That mean is over the match types only, with 75% self-reported.

## How the leagues work

- A league has 26 weekly nights with 3 rounds each. True skill is drawn with mean 3.8 and SD 0.5, and kept within 2.5 to 5.5. Everybody starts new, and nobody joins during the season.
- A match is one game to 11, win by 2. A team's skill is the mean of its two players. A form term, drawn for each match, is added to the difference of the teams, and the sum gives the chance of each point through `expected_point_share` on the scale 2.9. The SD of the form is 0.6 for a league match.
- All four players confirm every self-reported match that is entered.
- Matches are rated live, in the order of play. All settings rate the same matches.

How the settings are scored:

- Every match that is really played is predicted before it is rated, whether or not it is entered. A fabricated match is never scored, and a match with a wrong score is scored by what was played.
- The comparisons use settled matches: each of the four players has at least 5 earlier entered matches. Fabricated matches, and matches that the repeat limit declines, are entered matches too. The others are called early.
- A number is the mean over the test leagues of the mean of each league. A league without a match to score, such as a settled one, is left out of that number. The intervals are t intervals of the differences, paired by league.
- The win calibration `a` is searched from 0.05 to 3 in steps of 0.025, for the lowest Brier score on the settled played matches of the tuning leagues. The published values are 0.476 for `v1` and 1 for `Config()`.

## Part 1: the weight

32 players are there on every night and play every round, with random partners and opponents. Each match is self-reported with a chance of 75%, and is a league match otherwise. The worlds differ in what is wrong with a self-reported match:

- `as league`: nothing. Its form has the SD of a league match, 0.6.
- `noise x1.5`, `noise x2` and `noise x3`: its form has 1.5, 2 and 3 times that SD.
- `wrong scores`: with a chance of 10%, its score is entered for the wrong teams.
- `one-sided`: 8 of the players enter only their wins. One of the four players of a match, drawn at random, is the one to enter it. If that is one of the 8 and their team lost, nobody enters it.
- `fabricated`: four of the players also enter three matches a week that were never played. One of them wins each 11-0, each time with another partner.

With fixed skill, true skill stays the same all season. With changing skill, it takes a random step with an SD of 0.05 before each night after the first.

How noisy the self-reported entries of each world are. The noise of an entry is the squared difference between its point share and the one that true skill gives. The table divides the mean over self-reported entries by the mean over league entries, so above 1 the self-reported entries are further from true skill.

| World | Noise of self-reported entries, divided by that of league entries |
| --- | --- |
| as league: fixed skill | 1.00 |
| as league: changing skill | 0.99 |
| noise x1.5: fixed skill | 1.43 |
| noise x1.5: changing skill | 1.42 |
| noise x2: fixed skill | 1.88 |
| noise x2: changing skill | 1.92 |
| noise x3: fixed skill | 2.80 |
| noise x3: changing skill | 2.82 |
| wrong scores: fixed skill | 1.12 |
| wrong scores: changing skill | 1.13 |
| one-sided: fixed skill | 1.00 |
| one-sided: changing skill | 0.99 |
| fabricated: fixed skill | 2.09 |
| fabricated: changing skill | 2.08 |

How often the present repeat limit applied, with `v1` on the test leagues. These are shares of the entered self-reported matches, as the engine itself reports them: those that it declined for the limit, and those that it counted at a reduced weight as repeats. The last two columns are for the matches of a group among itself. This is for information, and has no verdict.

| World | Declined | Counted at a reduced weight | Declined, group's own matches | Counted at a reduced weight, group's own matches |
| --- | --- | --- | --- | --- |
| as league: fixed skill | 0.0% | 0.2% | n/a | n/a |
| as league: changing skill | 0.0% | 0.2% | n/a | n/a |
| noise x1.5: fixed skill | 0.0% | 0.2% | n/a | n/a |
| noise x1.5: changing skill | 0.0% | 0.2% | n/a | n/a |
| noise x2: fixed skill | 0.0% | 0.2% | n/a | n/a |
| noise x2: changing skill | 0.0% | 0.2% | n/a | n/a |
| noise x3: fixed skill | 0.0% | 0.2% | n/a | n/a |
| noise x3: changing skill | 0.0% | 0.2% | n/a | n/a |
| wrong scores: fixed skill | 0.0% | 0.2% | n/a | n/a |
| wrong scores: changing skill | 0.0% | 0.2% | n/a | n/a |
| one-sided: fixed skill | 0.0% | 0.2% | n/a | n/a |
| one-sided: changing skill | 0.0% | 0.2% | n/a | n/a |
| fabricated: fixed skill | 9.9% | 4.0% | n/a | n/a |
| fabricated: changing skill | 9.9% | 4.0% | n/a | n/a |

![The difference at each weight, base settings `v1`](weights-v1.png)

![The difference at each weight, base settings `Config()`](weights-defaults.png)

The main measure of each setting: the difference and its verdict. A difference above 0 favours the setting. The intervals and the second measure are in `comparisons.csv`.

Base settings `v1`:

| World | Scored on | weight 0.10 | weight 0.20 | weight 0.30 | weight 0.50 | weight 0.60 | weight 0.75 | weight 0.90 | weight 1.00 | all weights as at 0.20 | all weights as at 0.60 | all weights as at 0.90 | limit off |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | played matches | -0.00705 worse | -0.00341 worse | -0.00125 worse | +0.00063 no material difference | +0.00096 not settled | +0.00095 not settled | +0.00074 not settled | +0.00051 not settled | +0.00033 no material difference | -0.00038 no material difference | -0.00113 worse | 0.00000 no material difference |
| as league: changing skill | played matches | -0.00743 worse | -0.00357 worse | -0.00131 worse | +0.00070 no material difference | +0.00105 better | +0.00117 better | +0.00102 better | +0.00082 not settled | +0.00031 no material difference | -0.00034 no material difference | -0.00094 not settled | +0.00001 no material difference |
| noise x1.5: fixed skill | played matches | -0.00430 worse | -0.00187 worse | -0.00060 no material difference | +0.00020 no material difference | +0.00014 no material difference | -0.00012 no material difference | -0.00057 not settled | -0.00091 not settled | +0.00029 no material difference | -0.00033 no material difference | -0.00088 not settled | 0.00000 no material difference |
| noise x1.5: changing skill | played matches | -0.00431 worse | -0.00190 worse | -0.00059 no material difference | +0.00021 no material difference | +0.00020 no material difference | -0.00006 no material difference | -0.00048 not settled | -0.00076 not settled | +0.00031 no material difference | -0.00032 no material difference | -0.00083 not settled | 0.00000 no material difference |
| noise x2: fixed skill | played matches | -0.00206 worse | -0.00066 not settled | -0.00008 no material difference | -0.00012 no material difference | -0.00043 no material difference | -0.00093 not settled | -0.00149 worse | -0.00188 worse | +0.00031 no material difference | -0.00034 no material difference | -0.00081 not settled | 0.00000 no material difference |
| noise x2: changing skill | played matches | -0.00210 worse | -0.00064 not settled | -0.00008 no material difference | -0.00020 no material difference | -0.00045 no material difference | -0.00097 not settled | -0.00158 worse | -0.00191 worse | +0.00031 no material difference | -0.00034 no material difference | -0.00085 not settled | 0.00000 no material difference |
| noise x3: fixed skill | played matches | -0.00027 no material difference | +0.00027 no material difference | +0.00022 no material difference | -0.00040 no material difference | -0.00072 no material difference | -0.00125 worse | -0.00178 worse | -0.00202 worse | +0.00019 no material difference | -0.00035 no material difference | -0.00072 no material difference | 0.00000 no material difference |
| noise x3: changing skill | played matches | -0.00029 no material difference | +0.00030 no material difference | +0.00030 no material difference | -0.00027 no material difference | -0.00059 no material difference | -0.00117 worse | -0.00160 worse | -0.00187 worse | +0.00030 no material difference | -0.00021 no material difference | -0.00055 no material difference | 0.00000 no material difference |
| wrong scores: fixed skill | played matches | -0.00552 worse | -0.00257 worse | -0.00088 not settled | +0.00033 no material difference | +0.00032 no material difference | +0.00001 no material difference | -0.00052 not settled | -0.00096 not settled | +0.00038 no material difference | -0.00054 no material difference | -0.00132 worse | 0.00000 no material difference |
| wrong scores: changing skill | played matches | -0.00574 worse | -0.00266 worse | -0.00090 not settled | +0.00037 no material difference | +0.00042 no material difference | +0.00015 no material difference | -0.00037 no material difference | -0.00074 not settled | +0.00042 no material difference | -0.00046 no material difference | -0.00118 worse | 0.00000 no material difference |
| one-sided: fixed skill | played matches | -0.00667 worse | -0.00323 worse | -0.00119 worse | +0.00062 no material difference | +0.00088 not settled | +0.00092 not settled | +0.00063 not settled | +0.00041 not settled | +0.00027 no material difference | -0.00043 no material difference | -0.00108 worse | 0.00000 no material difference |
| one-sided: changing skill | played matches | -0.00692 worse | -0.00334 worse | -0.00120 worse | +0.00071 no material difference | +0.00104 better | +0.00111 better | +0.00097 not settled | +0.00075 not settled | +0.00036 no material difference | -0.00033 no material difference | -0.00090 not settled | +0.00001 no material difference |
| fabricated: fixed skill | played matches | -0.00576 worse | -0.00245 worse | -0.00076 no material difference | +0.00026 no material difference | +0.00017 no material difference | -0.00020 no material difference | -0.00072 not settled | -0.00113 worse | +0.00046 no material difference | -0.00049 no material difference | -0.00130 worse | -0.01043 worse |
| fabricated: changing skill | played matches | -0.00602 worse | -0.00260 worse | -0.00081 not settled | +0.00025 no material difference | +0.00024 no material difference | -0.00009 no material difference | -0.00059 not settled | -0.00091 not settled | +0.00045 no material difference | -0.00049 no material difference | -0.00114 worse | -0.01104 worse |

Base settings `Config()`:

| World | Scored on | weight 0.10 | weight 0.20 | weight 0.30 | weight 0.50 | weight 0.60 | weight 0.75 | weight 0.90 | weight 1.00 | all weights as at 0.20 | all weights as at 0.60 | all weights as at 0.90 | limit off |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | played matches | -0.00663 worse | -0.00321 worse | -0.00117 worse | +0.00064 no material difference | +0.00098 not settled | +0.00118 better | +0.00116 better | +0.00110 better | +0.00010 no material difference | -0.00017 no material difference | -0.00031 no material difference | 0.00000 no material difference |
| as league: changing skill | played matches | -0.00680 worse | -0.00326 worse | -0.00119 worse | +0.00067 no material difference | +0.00103 better | +0.00126 better | +0.00133 better | +0.00131 better | +0.00019 no material difference | -0.00016 no material difference | -0.00028 no material difference | 0.00000 no material difference |
| noise x1.5: fixed skill | played matches | -0.00420 worse | -0.00188 worse | -0.00062 no material difference | +0.00027 no material difference | +0.00034 no material difference | +0.00027 no material difference | +0.00008 no material difference | -0.00006 no material difference | +0.00014 no material difference | -0.00014 no material difference | -0.00027 no material difference | 0.00000 no material difference |
| noise x1.5: changing skill | played matches | -0.00402 worse | -0.00175 worse | -0.00057 no material difference | +0.00023 no material difference | +0.00028 no material difference | +0.00018 no material difference | +0.00001 no material difference | -0.00012 no material difference | +0.00020 no material difference | -0.00015 no material difference | -0.00026 no material difference | 0.00000 no material difference |
| noise x2: fixed skill | played matches | -0.00206 worse | -0.00074 not settled | -0.00015 no material difference | -0.00008 no material difference | -0.00025 no material difference | -0.00056 no material difference | -0.00090 not settled | -0.00110 worse | +0.00016 no material difference | -0.00018 no material difference | -0.00031 no material difference | 0.00000 no material difference |
| noise x2: changing skill | played matches | -0.00206 worse | -0.00069 not settled | -0.00012 no material difference | -0.00009 no material difference | -0.00028 no material difference | -0.00063 not settled | -0.00099 not settled | -0.00119 worse | +0.00021 no material difference | -0.00018 no material difference | -0.00034 no material difference | 0.00000 no material difference |
| noise x3: fixed skill | played matches | -0.00025 no material difference | +0.00023 no material difference | +0.00023 no material difference | -0.00025 no material difference | -0.00056 no material difference | -0.00100 worse | -0.00138 worse | -0.00156 worse | +0.00016 no material difference | -0.00013 no material difference | -0.00025 no material difference | 0.00000 no material difference |
| noise x3: changing skill | played matches | -0.00028 no material difference | +0.00022 no material difference | +0.00023 no material difference | -0.00031 no material difference | -0.00062 no material difference | -0.00098 not settled | -0.00135 worse | -0.00153 worse | +0.00018 no material difference | -0.00012 no material difference | -0.00022 no material difference | 0.00000 no material difference |
| wrong scores: fixed skill | played matches | -0.00533 worse | -0.00250 worse | -0.00086 not settled | +0.00040 no material difference | +0.00052 no material difference | +0.00045 no material difference | +0.00020 no material difference | +0.00001 no material difference | +0.00017 no material difference | -0.00019 no material difference | -0.00040 no material difference | 0.00000 no material difference |
| wrong scores: changing skill | played matches | -0.00545 worse | -0.00255 worse | -0.00088 not settled | +0.00042 no material difference | +0.00057 no material difference | +0.00052 not settled | +0.00032 no material difference | +0.00015 no material difference | +0.00026 no material difference | -0.00021 no material difference | -0.00041 no material difference | 0.00000 no material difference |
| one-sided: fixed skill | played matches | -0.00614 worse | -0.00299 worse | -0.00108 worse | +0.00060 no material difference | +0.00090 not settled | +0.00105 better | +0.00097 not settled | +0.00087 not settled | +0.00010 no material difference | -0.00015 no material difference | -0.00037 no material difference | 0.00000 no material difference |
| one-sided: changing skill | played matches | -0.00629 worse | -0.00303 worse | -0.00112 worse | +0.00061 no material difference | +0.00092 not settled | +0.00107 better | +0.00108 better | +0.00102 better | +0.00022 no material difference | -0.00022 no material difference | -0.00036 no material difference | +0.00001 no material difference |
| fabricated: fixed skill | played matches | -0.00500 worse | -0.00202 worse | -0.00057 no material difference | +0.00010 no material difference | +0.00001 no material difference | -0.00029 no material difference | -0.00061 not settled | -0.00081 not settled | +0.00030 no material difference | -0.00031 no material difference | -0.00054 no material difference | -0.01091 worse |
| fabricated: changing skill | played matches | -0.00503 worse | -0.00199 worse | -0.00056 no material difference | +0.00014 no material difference | +0.00003 no material difference | -0.00026 no material difference | -0.00054 not settled | -0.00071 not settled | +0.00042 no material difference | -0.00029 no material difference | -0.00051 no material difference | -0.01138 worse |

## The controls

A lower self-reported weight also makes all ratings move more slowly, and a higher one makes them move faster. The controls help to tell the two apart: they change the speed of all matches alike, and keep the ratio between the match types. This table sets each weight beside its control (main measure, a difference above 0 favours the setting).

### Controls, `v1`

| World | weight 0.20 | its control (all weights as at 0.20) | weight 0.60 | its control (all weights as at 0.60) | weight 0.90 | its control (all weights as at 0.90) |
| --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | -0.00341 worse | +0.00033 no material difference | +0.00096 not settled | -0.00038 no material difference | +0.00074 not settled | -0.00113 worse |
| as league: changing skill | -0.00357 worse | +0.00031 no material difference | +0.00105 better | -0.00034 no material difference | +0.00102 better | -0.00094 not settled |
| noise x1.5: fixed skill | -0.00187 worse | +0.00029 no material difference | +0.00014 no material difference | -0.00033 no material difference | -0.00057 not settled | -0.00088 not settled |
| noise x1.5: changing skill | -0.00190 worse | +0.00031 no material difference | +0.00020 no material difference | -0.00032 no material difference | -0.00048 not settled | -0.00083 not settled |
| noise x2: fixed skill | -0.00066 not settled | +0.00031 no material difference | -0.00043 no material difference | -0.00034 no material difference | -0.00149 worse | -0.00081 not settled |
| noise x2: changing skill | -0.00064 not settled | +0.00031 no material difference | -0.00045 no material difference | -0.00034 no material difference | -0.00158 worse | -0.00085 not settled |
| noise x3: fixed skill | +0.00027 no material difference | +0.00019 no material difference | -0.00072 no material difference | -0.00035 no material difference | -0.00178 worse | -0.00072 no material difference |
| noise x3: changing skill | +0.00030 no material difference | +0.00030 no material difference | -0.00059 no material difference | -0.00021 no material difference | -0.00160 worse | -0.00055 no material difference |
| wrong scores: fixed skill | -0.00257 worse | +0.00038 no material difference | +0.00032 no material difference | -0.00054 no material difference | -0.00052 not settled | -0.00132 worse |
| wrong scores: changing skill | -0.00266 worse | +0.00042 no material difference | +0.00042 no material difference | -0.00046 no material difference | -0.00037 no material difference | -0.00118 worse |
| one-sided: fixed skill | -0.00323 worse | +0.00027 no material difference | +0.00088 not settled | -0.00043 no material difference | +0.00063 not settled | -0.00108 worse |
| one-sided: changing skill | -0.00334 worse | +0.00036 no material difference | +0.00104 better | -0.00033 no material difference | +0.00097 not settled | -0.00090 not settled |
| fabricated: fixed skill | -0.00245 worse | +0.00046 no material difference | +0.00017 no material difference | -0.00049 no material difference | -0.00072 not settled | -0.00130 worse |
| fabricated: changing skill | -0.00260 worse | +0.00045 no material difference | +0.00024 no material difference | -0.00049 no material difference | -0.00059 not settled | -0.00114 worse |

### Controls, `Config()`

| World | weight 0.20 | its control (all weights as at 0.20) | weight 0.60 | its control (all weights as at 0.60) | weight 0.90 | its control (all weights as at 0.90) |
| --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | -0.00321 worse | +0.00010 no material difference | +0.00098 not settled | -0.00017 no material difference | +0.00116 better | -0.00031 no material difference |
| as league: changing skill | -0.00326 worse | +0.00019 no material difference | +0.00103 better | -0.00016 no material difference | +0.00133 better | -0.00028 no material difference |
| noise x1.5: fixed skill | -0.00188 worse | +0.00014 no material difference | +0.00034 no material difference | -0.00014 no material difference | +0.00008 no material difference | -0.00027 no material difference |
| noise x1.5: changing skill | -0.00175 worse | +0.00020 no material difference | +0.00028 no material difference | -0.00015 no material difference | +0.00001 no material difference | -0.00026 no material difference |
| noise x2: fixed skill | -0.00074 not settled | +0.00016 no material difference | -0.00025 no material difference | -0.00018 no material difference | -0.00090 not settled | -0.00031 no material difference |
| noise x2: changing skill | -0.00069 not settled | +0.00021 no material difference | -0.00028 no material difference | -0.00018 no material difference | -0.00099 not settled | -0.00034 no material difference |
| noise x3: fixed skill | +0.00023 no material difference | +0.00016 no material difference | -0.00056 no material difference | -0.00013 no material difference | -0.00138 worse | -0.00025 no material difference |
| noise x3: changing skill | +0.00022 no material difference | +0.00018 no material difference | -0.00062 no material difference | -0.00012 no material difference | -0.00135 worse | -0.00022 no material difference |
| wrong scores: fixed skill | -0.00250 worse | +0.00017 no material difference | +0.00052 no material difference | -0.00019 no material difference | +0.00020 no material difference | -0.00040 no material difference |
| wrong scores: changing skill | -0.00255 worse | +0.00026 no material difference | +0.00057 no material difference | -0.00021 no material difference | +0.00032 no material difference | -0.00041 no material difference |
| one-sided: fixed skill | -0.00299 worse | +0.00010 no material difference | +0.00090 not settled | -0.00015 no material difference | +0.00097 not settled | -0.00037 no material difference |
| one-sided: changing skill | -0.00303 worse | +0.00022 no material difference | +0.00092 not settled | -0.00022 no material difference | +0.00108 better | -0.00036 no material difference |
| fabricated: fixed skill | -0.00202 worse | +0.00030 no material difference | +0.00001 no material difference | -0.00031 no material difference | -0.00061 not settled | -0.00054 no material difference |
| fabricated: changing skill | -0.00199 worse | +0.00042 no material difference | +0.00003 no material difference | -0.00029 no material difference | -0.00054 not settled | -0.00051 no material difference |

How to read a pair:

- The control has the same mean match weight, and it treats all match types alike. So its difference says what a change of speed alone did, and nothing about self-reported matches in particular.
- If a weight and its control have similar differences, the change of speed could explain that of the weight.
- Each of the two was compared with the present setting, and not with each other. So neither two equal verdicts nor two different ones show whether a weight and its control differ.

## Part 2: the repeat limit

24 outsiders play each other in random doubles. Beside them there is a group:

- `foursome`: 4 players. On a night each of them partners each other one once.
- `foursome, no outside play`: the same, and they never meet anybody else.
- `fixed pairs`: 4 pairs. On a night each pair meets each other pair once.
- `eight rotating`: 8 players in random doubles among themselves.
- `mixed pool`: no group, and 32 players in random doubles.

On every night whose number is a multiple of 4, a group with outside play joins the outsiders, and all of them play random doubles together. The matches of a group among itself are all self-reported. Every other match is self-reported with a chance of 75%. Each population is simulated under four assumptions:

- `steady`: skill does not change, and self-reported matches have the form of league matches.
- `changing skill`: skill takes a random step with an SD of 0.05 before each night after the first.
- `noisier`: the form of a self-reported match has twice the SD.
- `lasting edge`: each pair of opposing teams has its own lasting addition to the difference between them, with an SD of 0.3. It is the same whenever they meet.

The settings are compared on exhibition matches. They are predicted and played before the matches of each night, and never entered: 12 inside the group, and 12 of two group members against two outsiders. The fixed pairs stay together in them. The mixed pool has 12 among all its players. Their form is that of a league match.

How noisy the self-reported entries of each world are. The noise of an entry is the squared difference between its point share and the one that true skill gives. The table divides the mean over self-reported entries by the mean over league entries, so above 1 the self-reported entries are further from true skill.

| World | Noise of self-reported entries, divided by that of league entries |
| --- | --- |
| foursome: steady | 1.00 |
| foursome: changing skill | 0.99 |
| foursome: noisier | 1.88 |
| foursome: lasting edge | 1.01 |
| foursome, no outside play: steady | 1.01 |
| foursome, no outside play: changing skill | 0.99 |
| foursome, no outside play: noisier | 1.91 |
| foursome, no outside play: lasting edge | 0.99 |
| fixed pairs: steady | 1.00 |
| fixed pairs: changing skill | 1.00 |
| fixed pairs: noisier | 1.90 |
| fixed pairs: lasting edge | 0.99 |
| eight rotating: steady | 1.00 |
| eight rotating: changing skill | 1.00 |
| eight rotating: noisier | 1.90 |
| eight rotating: lasting edge | 1.01 |
| mixed pool: steady | 1.00 |
| mixed pool: changing skill | 1.00 |
| mixed pool: noisier | 1.91 |
| mixed pool: lasting edge | 1.00 |

How often the present repeat limit applied, with `v1` on the test leagues. These are shares of the entered self-reported matches, as the engine itself reports them: those that it declined for the limit, and those that it counted at a reduced weight as repeats. The last two columns are for the matches of a group among itself. This is for information, and has no verdict.

| World | Declined | Counted at a reduced weight | Declined, group's own matches | Counted at a reduced weight, group's own matches |
| --- | --- | --- | --- | --- |
| foursome: steady | 8.5% | 5.2% | 60.0% | 35.0% |
| foursome: changing skill | 8.5% | 5.2% | 60.0% | 35.0% |
| foursome: noisier | 8.5% | 5.2% | 60.0% | 35.0% |
| foursome: lasting edge | 8.5% | 5.2% | 60.0% | 35.0% |
| foursome, no outside play: steady | 12.6% | 5.2% | 69.2% | 26.9% |
| foursome, no outside play: changing skill | 12.6% | 5.2% | 69.2% | 26.9% |
| foursome, no outside play: noisier | 12.6% | 5.2% | 69.2% | 26.9% |
| foursome, no outside play: lasting edge | 12.6% | 5.2% | 69.2% | 26.9% |
| fixed pairs: steady | 14.5% | 8.7% | 59.9% | 34.9% |
| fixed pairs: changing skill | 14.5% | 8.7% | 59.9% | 34.9% |
| fixed pairs: noisier | 14.5% | 8.7% | 59.9% | 34.9% |
| fixed pairs: lasting edge | 14.5% | 8.7% | 59.9% | 34.9% |
| eight rotating: steady | 0.0% | 4.6% | 0.0% | 18.2% |
| eight rotating: changing skill | 0.0% | 4.6% | 0.0% | 18.2% |
| eight rotating: noisier | 0.0% | 4.6% | 0.0% | 18.2% |
| eight rotating: lasting edge | 0.0% | 4.6% | 0.0% | 18.2% |
| mixed pool: steady | 0.0% | 0.1% | n/a | n/a |
| mixed pool: changing skill | 0.0% | 0.1% | n/a | n/a |
| mixed pool: noisier | 0.0% | 0.1% | n/a | n/a |
| mixed pool: lasting edge | 0.0% | 0.1% | n/a | n/a |

![The difference of each setting, on exhibitions inside the group or among all players](repeats-inside.png)

![The difference of each setting, on exhibitions against outsiders](repeats-outsiders.png)

The main measure of each setting: the difference and its verdict. A difference above 0 favours the setting. The intervals and the second measure are in `comparisons.csv`.

Base settings `v1`:

| World | Scored on | factor 1 | factor 1, at most 8 | factor 0.75, no maximum | factor 0.5, no maximum | at most 2 | window 30 days | limit off | limit off, weight 0.10 | limit off, weight 0.20 | limit off, weight 0.60 | limit off, weight 0.90 | weight 0.20 | weight 0.90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| foursome: steady | inside the group | +0.00603 better | +0.00865 better | +0.00469 better | -0.00020 no material difference | -0.00119 worse | +0.00200 better | +0.00929 better | -0.00137 not settled | +0.00582 better | +0.00977 better | +0.00903 better | -0.00582 worse | +0.00225 better |
| foursome: steady | against outsiders | +0.00141 better | +0.00195 better | +0.00114 better | -0.00006 no material difference | -0.00028 no material difference | +0.00052 no material difference | +0.00207 better | -0.00534 worse | -0.00108 not settled | +0.00288 better | +0.00267 better | -0.00401 worse | +0.00139 not settled |
| foursome: changing skill | inside the group | +0.00676 better | +0.00938 better | +0.00484 better | -0.00039 no material difference | -0.00109 worse | +0.00218 better | +0.01010 better | -0.00095 not settled | +0.00647 better | +0.01038 better | +0.00991 better | -0.00581 worse | +0.00189 not settled |
| foursome: changing skill | against outsiders | +0.00150 better | +0.00193 better | +0.00113 better | -0.00009 no material difference | -0.00029 no material difference | +0.00051 no material difference | +0.00201 better | -0.00567 worse | -0.00133 not settled | +0.00285 better | +0.00292 better | -0.00419 worse | +0.00156 better |
| foursome: noisier | inside the group | +0.00507 better | +0.00709 better | +0.00397 better | -0.00019 no material difference | -0.00126 worse | +0.00162 better | +0.00786 better | +0.00018 not settled | +0.00531 better | +0.00758 better | +0.00581 better | -0.00304 worse | -0.00040 not settled |
| foursome: noisier | against outsiders | +0.00114 better | +0.00155 better | +0.00098 not settled | -0.00003 no material difference | -0.00032 no material difference | +0.00040 no material difference | +0.00171 better | -0.00216 worse | +0.00050 not settled | +0.00113 not settled | -0.00058 not settled | -0.00144 worse | -0.00183 worse |
| foursome: lasting edge | inside the group | +0.01057 better | +0.01461 better | +0.00667 better | -0.00062 no material difference | -0.00070 not settled | +0.00294 better | +0.01567 better | +0.00016 not settled | +0.01023 better | +0.01648 better | +0.01628 better | -0.00750 worse | +0.00409 better |
| foursome: lasting edge | against outsiders | +0.00120 better | +0.00150 better | +0.00099 not settled | -0.00009 no material difference | -0.00016 no material difference | +0.00046 no material difference | +0.00155 better | -0.00515 worse | -0.00137 worse | +0.00234 better | +0.00242 better | -0.00381 worse | +0.00161 better |
| foursome, no outside play: steady | inside the group | +0.00695 better | +0.01166 better | +0.00797 better | -0.00082 not settled | -0.00207 worse | +0.00455 better | +0.01340 better | +0.00378 better | +0.01113 better | +0.01348 better | +0.01271 better | -0.00782 worse | +0.00298 better |
| foursome, no outside play: steady | against outsiders | +0.00202 better | +0.00321 better | +0.00208 better | -0.00022 no material difference | -0.00048 no material difference | +0.00115 better | +0.00352 better | -0.00230 worse | +0.00131 better | +0.00393 better | +0.00355 better | -0.00363 worse | +0.00120 better |
| foursome, no outside play: changing skill | inside the group | +0.00782 better | +0.01258 better | +0.00805 better | -0.00092 not settled | -0.00172 worse | +0.00484 better | +0.01484 better | +0.00453 better | +0.01215 better | +0.01483 better | +0.01435 better | -0.00774 worse | +0.00289 better |
| foursome, no outside play: changing skill | against outsiders | +0.00190 better | +0.00304 better | +0.00198 better | -0.00023 no material difference | -0.00043 no material difference | +0.00117 better | +0.00363 better | -0.00253 worse | +0.00121 not settled | +0.00416 better | +0.00396 better | -0.00374 worse | +0.00128 better |
| foursome, no outside play: noisier | inside the group | +0.00756 better | +0.01206 better | +0.00787 better | -0.00050 not settled | -0.00177 worse | +0.00429 better | +0.01403 better | +0.00638 better | +0.01229 better | +0.01460 better | +0.01285 better | -0.00331 worse | +0.00155 not settled |
| foursome, no outside play: noisier | against outsiders | +0.00185 better | +0.00320 better | +0.00236 better | -0.00011 no material difference | -0.00045 no material difference | +0.00146 better | +0.00356 better | +0.00014 not settled | +0.00281 better | +0.00372 better | +0.00226 better | -0.00121 worse | -0.00049 not settled |
| foursome, no outside play: lasting edge | inside the group | +0.00985 better | +0.01612 better | +0.00958 better | -0.00083 not settled | -0.00140 not settled | +0.00632 better | +0.01824 better | +0.00462 better | +0.01453 better | +0.01845 better | +0.01793 better | -0.00957 worse | +0.00601 better |
| foursome, no outside play: lasting edge | against outsiders | +0.00093 not settled | +0.00187 better | +0.00155 better | -0.00011 no material difference | -0.00035 no material difference | +0.00095 not settled | +0.00204 better | -0.00251 worse | +0.00030 not settled | +0.00244 better | +0.00221 better | -0.00326 worse | +0.00089 not settled |
| fixed pairs: steady | inside the group | +0.00609 better | +0.00898 better | +0.00542 better | -0.00062 no material difference | -0.00096 not settled | +0.00300 better | +0.00927 better | +0.00215 not settled | +0.00761 better | +0.00895 better | +0.00786 better | -0.00592 worse | +0.00267 better |
| fixed pairs: steady | against outsiders | +0.00185 better | +0.00265 better | +0.00183 better | -0.00024 no material difference | -0.00039 no material difference | +0.00102 better | +0.00273 better | -0.00426 worse | +0.00006 not settled | +0.00322 better | +0.00282 better | -0.00463 worse | +0.00181 better |
| fixed pairs: changing skill | inside the group | +0.00622 better | +0.00945 better | +0.00557 better | -0.00069 not settled | -0.00093 not settled | +0.00321 better | +0.00998 better | +0.00220 not settled | +0.00803 better | +0.00973 better | +0.00875 better | -0.00647 worse | +0.00297 better |
| fixed pairs: changing skill | against outsiders | +0.00220 better | +0.00299 better | +0.00192 better | -0.00025 no material difference | -0.00034 no material difference | +0.00107 better | +0.00308 better | -0.00406 worse | +0.00032 not settled | +0.00363 better | +0.00340 better | -0.00470 worse | +0.00194 better |
| fixed pairs: noisier | inside the group | +0.00482 better | +0.00672 better | +0.00433 better | -0.00038 no material difference | -0.00096 not settled | +0.00202 better | +0.00696 better | +0.00197 not settled | +0.00557 better | +0.00588 better | +0.00412 better | -0.00370 worse | +0.00049 not settled |
| fixed pairs: noisier | against outsiders | +0.00169 better | +0.00227 better | +0.00156 better | -0.00015 no material difference | -0.00037 no material difference | +0.00073 not settled | +0.00232 better | -0.00143 worse | +0.00100 not settled | +0.00152 not settled | +0.00020 not settled | -0.00234 worse | -0.00077 not settled |
| fixed pairs: lasting edge | inside the group | +0.00733 better | +0.01054 better | +0.00595 better | -0.00072 not settled | -0.00066 not settled | +0.00343 better | +0.01112 better | +0.00242 not settled | +0.00862 better | +0.01082 better | +0.00973 better | -0.00636 worse | +0.00277 better |
| fixed pairs: lasting edge | against outsiders | +0.00117 not settled | +0.00153 not settled | +0.00138 better | -0.00017 no material difference | -0.00034 no material difference | +0.00079 not settled | +0.00162 better | -0.00385 worse | -0.00041 not settled | +0.00199 better | +0.00162 not settled | -0.00392 worse | +0.00126 better |
| eight rotating: steady | inside the group | +0.00038 no material difference | +0.00039 no material difference | +0.00024 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00017 no material difference | +0.00039 no material difference | -0.00987 worse | -0.00310 worse | +0.00087 not settled | +0.00030 not settled | -0.00366 worse | +0.00007 not settled |
| eight rotating: steady | against outsiders | +0.00013 no material difference | +0.00013 no material difference | +0.00009 no material difference | 0.00000 no material difference | -0.00001 no material difference | +0.00003 no material difference | +0.00013 no material difference | -0.00835 worse | -0.00351 worse | +0.00113 better | +0.00106 better | -0.00372 worse | +0.00097 not settled |
| eight rotating: changing skill | inside the group | +0.00032 no material difference | +0.00032 no material difference | +0.00021 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00014 no material difference | +0.00032 no material difference | -0.00978 worse | -0.00293 worse | +0.00057 not settled | 0.00000 not settled | -0.00345 worse | -0.00022 not settled |
| eight rotating: changing skill | against outsiders | +0.00011 no material difference | +0.00011 no material difference | +0.00007 no material difference | 0.00000 no material difference | -0.00001 no material difference | +0.00005 no material difference | +0.00011 no material difference | -0.00843 worse | -0.00351 worse | +0.00101 better | +0.00114 better | -0.00370 worse | +0.00102 better |
| eight rotating: noisier | inside the group | +0.00013 no material difference | +0.00013 no material difference | +0.00011 no material difference | 0.00000 no material difference | -0.00001 no material difference | 0.00000 no material difference | +0.00013 no material difference | -0.00566 worse | -0.00204 worse | -0.00026 no material difference | -0.00122 worse | -0.00229 worse | -0.00123 worse |
| eight rotating: noisier | against outsiders | +0.00004 no material difference | +0.00004 no material difference | +0.00004 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00001 no material difference | +0.00004 no material difference | -0.00405 worse | -0.00161 worse | -0.00035 no material difference | -0.00124 worse | -0.00170 worse | -0.00125 worse |
| eight rotating: lasting edge | inside the group | +0.00016 no material difference | +0.00016 no material difference | +0.00012 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00002 no material difference | +0.00016 no material difference | -0.00936 worse | -0.00311 worse | +0.00072 not settled | +0.00031 not settled | -0.00345 worse | +0.00027 not settled |
| eight rotating: lasting edge | against outsiders | +0.00005 no material difference | +0.00004 no material difference | +0.00004 no material difference | 0.00000 no material difference | -0.00001 no material difference | +0.00001 no material difference | +0.00004 no material difference | -0.00774 worse | -0.00334 worse | +0.00103 better | +0.00108 better | -0.00345 worse | +0.00107 better |
| mixed pool: steady | among all players | +0.00001 no material difference | +0.00001 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00001 no material difference | -0.00720 worse | -0.00343 worse | +0.00094 not settled | +0.00073 not settled | -0.00344 worse | +0.00072 not settled |
| mixed pool: changing skill | among all players | +0.00001 no material difference | +0.00001 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00001 no material difference | -0.00722 worse | -0.00343 worse | +0.00094 not settled | +0.00082 not settled | -0.00343 worse | +0.00081 not settled |
| mixed pool: noisier | among all players | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00386 worse | -0.00138 worse | -0.00058 not settled | -0.00256 worse | -0.00138 worse | -0.00256 worse |
| mixed pool: lasting edge | among all players | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00642 worse | -0.00307 worse | +0.00082 not settled | +0.00056 not settled | -0.00307 worse | +0.00056 not settled |

Base settings `Config()`:

| World | Scored on | factor 1 | factor 1, at most 8 | factor 0.75, no maximum | factor 0.5, no maximum | at most 2 | window 30 days | limit off | limit off, weight 0.10 | limit off, weight 0.20 | limit off, weight 0.60 | limit off, weight 0.90 | weight 0.20 | weight 0.90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| foursome: steady | inside the group | +0.00641 better | +0.00942 better | +0.00479 better | -0.00011 no material difference | -0.00121 worse | +0.00184 better | +0.01010 better | -0.00142 not settled | +0.00585 better | +0.01088 better | +0.01089 better | -0.00593 worse | +0.00265 better |
| foursome: steady | against outsiders | +0.00136 better | +0.00191 better | +0.00108 better | -0.00004 no material difference | -0.00027 no material difference | +0.00044 no material difference | +0.00204 better | -0.00508 worse | -0.00103 not settled | +0.00286 better | +0.00304 better | -0.00388 worse | +0.00181 better |
| foursome: changing skill | inside the group | +0.00687 better | +0.00951 better | +0.00467 better | -0.00024 no material difference | -0.00106 worse | +0.00187 better | +0.01015 better | -0.00115 not settled | +0.00638 better | +0.01067 better | +0.01074 better | -0.00582 worse | +0.00259 better |
| foursome: changing skill | against outsiders | +0.00137 better | +0.00171 better | +0.00098 not settled | -0.00006 no material difference | -0.00025 no material difference | +0.00041 no material difference | +0.00176 better | -0.00521 worse | -0.00116 worse | +0.00250 better | +0.00271 better | -0.00388 worse | +0.00187 better |
| foursome: noisier | inside the group | +0.00536 better | +0.00819 better | +0.00393 better | -0.00016 no material difference | -0.00137 worse | +0.00153 better | +0.00910 better | +0.00087 not settled | +0.00614 better | +0.00951 better | +0.00906 better | -0.00319 worse | +0.00003 not settled |
| foursome: noisier | against outsiders | +0.00096 not settled | +0.00159 better | +0.00093 not settled | -0.00003 no material difference | -0.00053 no material difference | +0.00037 no material difference | +0.00178 better | -0.00183 worse | +0.00062 not settled | +0.00159 better | +0.00073 not settled | -0.00157 worse | -0.00115 worse |
| foursome: lasting edge | inside the group | +0.01073 better | +0.01496 better | +0.00678 better | -0.00039 no material difference | -0.00095 not settled | +0.00265 better | +0.01598 better | -0.00040 not settled | +0.00995 better | +0.01755 better | +0.01785 better | -0.00779 worse | +0.00479 better |
| foursome: lasting edge | against outsiders | +0.00109 better | +0.00127 better | +0.00088 not settled | -0.00005 no material difference | -0.00016 no material difference | +0.00038 no material difference | +0.00127 better | -0.00484 worse | -0.00127 worse | +0.00191 better | +0.00211 better | -0.00364 worse | +0.00180 better |
| foursome, no outside play: steady | inside the group | +0.01014 better | +0.01564 better | +0.00840 better | -0.00079 not settled | -0.00145 worse | +0.00443 better | +0.01747 better | +0.00653 better | +0.01424 better | +0.01778 better | +0.01776 better | -0.00720 worse | +0.00460 better |
| foursome, no outside play: steady | against outsiders | +0.00294 better | +0.00442 better | +0.00222 better | -0.00021 no material difference | -0.00033 no material difference | +0.00114 better | +0.00483 better | -0.00142 worse | +0.00237 better | +0.00536 better | +0.00540 better | -0.00336 worse | +0.00194 better |
| foursome, no outside play: changing skill | inside the group | +0.01070 better | +0.01620 better | +0.00841 better | -0.00085 not settled | -0.00120 worse | +0.00462 better | +0.01814 better | +0.00664 better | +0.01492 better | +0.01847 better | +0.01864 better | -0.00713 worse | +0.00449 better |
| foursome, no outside play: changing skill | against outsiders | +0.00280 better | +0.00415 better | +0.00210 better | -0.00021 no material difference | -0.00029 no material difference | +0.00114 better | +0.00468 better | -0.00162 worse | +0.00224 better | +0.00526 better | +0.00538 better | -0.00338 worse | +0.00196 better |
| foursome, no outside play: noisier | inside the group | +0.00841 better | +0.01424 better | +0.00660 better | -0.00046 no material difference | -0.00125 worse | +0.00324 better | +0.01680 better | +0.00714 better | +0.01345 better | +0.01735 better | +0.01695 better | -0.00342 worse | +0.00176 not settled |
| foursome, no outside play: noisier | against outsiders | +0.00194 better | +0.00363 better | +0.00171 better | -0.00010 no material difference | -0.00031 no material difference | +0.00086 not settled | +0.00424 better | +0.00011 not settled | +0.00280 better | +0.00426 better | +0.00359 better | -0.00161 worse | -0.00011 no material difference |
| foursome, no outside play: lasting edge | inside the group | +0.01317 better | +0.02031 better | +0.01019 better | -0.00085 not settled | -0.00109 not settled | +0.00588 better | +0.02265 better | +0.00740 better | +0.01806 better | +0.02357 better | +0.02384 better | -0.00911 worse | +0.00730 better |
| foursome, no outside play: lasting edge | against outsiders | +0.00182 better | +0.00279 better | +0.00174 better | -0.00013 no material difference | -0.00025 no material difference | +0.00094 not settled | +0.00283 better | -0.00187 worse | +0.00110 not settled | +0.00317 better | +0.00317 better | -0.00313 worse | +0.00171 better |
| fixed pairs: steady | inside the group | +0.00619 better | +0.00861 better | +0.00529 better | -0.00033 no material difference | -0.00124 worse | +0.00249 better | +0.00886 better | +0.00132 not settled | +0.00698 better | +0.00922 better | +0.00934 better | -0.00640 worse | +0.00287 better |
| fixed pairs: steady | against outsiders | +0.00184 better | +0.00236 better | +0.00184 better | -0.00011 no material difference | -0.00050 no material difference | +0.00087 not settled | +0.00243 better | -0.00399 worse | +0.00012 not settled | +0.00302 better | +0.00324 better | -0.00457 worse | +0.00196 better |
| fixed pairs: changing skill | inside the group | +0.00647 better | +0.00923 better | +0.00534 better | -0.00042 no material difference | -0.00113 worse | +0.00271 better | +0.00962 better | +0.00146 not settled | +0.00764 better | +0.00988 better | +0.01020 better | -0.00653 worse | +0.00279 better |
| fixed pairs: changing skill | against outsiders | +0.00211 better | +0.00261 better | +0.00182 better | -0.00014 no material difference | -0.00043 no material difference | +0.00090 not settled | +0.00260 better | -0.00378 worse | +0.00035 not settled | +0.00318 better | +0.00354 better | -0.00452 worse | +0.00196 better |
| fixed pairs: noisier | inside the group | +0.00666 better | +0.01005 better | +0.00533 better | -0.00028 no material difference | -0.00101 worse | +0.00224 better | +0.01063 better | +0.00263 better | +0.00821 better | +0.01074 better | +0.01031 better | -0.00375 worse | +0.00120 not settled |
| fixed pairs: noisier | against outsiders | +0.00210 better | +0.00325 better | +0.00195 better | -0.00010 no material difference | -0.00040 no material difference | +0.00081 not settled | +0.00341 better | -0.00124 not settled | +0.00200 better | +0.00325 better | +0.00276 better | -0.00212 worse | -0.00027 not settled |
| fixed pairs: lasting edge | inside the group | +0.00747 better | +0.01032 better | +0.00589 better | -0.00041 no material difference | -0.00101 worse | +0.00282 better | +0.01085 better | +0.00171 not settled | +0.00823 better | +0.01125 better | +0.01133 better | -0.00694 worse | +0.00339 better |
| fixed pairs: lasting edge | against outsiders | +0.00105 not settled | +0.00097 not settled | +0.00127 better | -0.00007 no material difference | -0.00039 no material difference | +0.00065 no material difference | +0.00105 not settled | -0.00358 worse | -0.00048 not settled | +0.00131 not settled | +0.00139 not settled | -0.00377 worse | +0.00124 better |
| eight rotating: steady | inside the group | +0.00042 no material difference | +0.00042 no material difference | +0.00025 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00018 no material difference | +0.00042 no material difference | -0.01010 worse | -0.00329 worse | +0.00109 better | +0.00108 better | -0.00388 worse | +0.00069 not settled |
| eight rotating: steady | against outsiders | +0.00012 no material difference | +0.00013 no material difference | +0.00008 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00003 no material difference | +0.00013 no material difference | -0.00789 worse | -0.00326 worse | +0.00103 better | +0.00124 better | -0.00347 worse | +0.00111 better |
| eight rotating: changing skill | inside the group | +0.00027 no material difference | +0.00027 no material difference | +0.00021 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00014 no material difference | +0.00027 no material difference | -0.00954 worse | -0.00302 worse | +0.00064 not settled | +0.00050 not settled | -0.00357 worse | +0.00012 not settled |
| eight rotating: changing skill | against outsiders | +0.00009 no material difference | +0.00009 no material difference | +0.00006 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00005 no material difference | +0.00009 no material difference | -0.00777 worse | -0.00316 worse | +0.00090 not settled | +0.00121 better | -0.00336 worse | +0.00107 better |
| eight rotating: noisier | inside the group | +0.00032 no material difference | +0.00032 no material difference | +0.00019 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00009 no material difference | +0.00032 no material difference | -0.00618 worse | -0.00188 worse | +0.00041 not settled | -0.00025 not settled | -0.00227 worse | -0.00059 not settled |
| eight rotating: noisier | against outsiders | +0.00009 no material difference | +0.00009 no material difference | +0.00006 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00004 no material difference | +0.00009 no material difference | -0.00410 worse | -0.00135 worse | +0.00003 no material difference | -0.00073 not settled | -0.00148 worse | -0.00084 not settled |
| eight rotating: lasting edge | inside the group | +0.00019 no material difference | +0.00018 no material difference | +0.00012 no material difference | 0.00000 no material difference | -0.00002 no material difference | +0.00003 no material difference | +0.00018 no material difference | -0.00928 worse | -0.00310 worse | +0.00078 not settled | +0.00084 not settled | -0.00347 worse | +0.00067 not settled |
| eight rotating: lasting edge | against outsiders | +0.00006 no material difference | +0.00006 no material difference | +0.00004 no material difference | 0.00000 no material difference | -0.00001 no material difference | +0.00001 no material difference | +0.00006 no material difference | -0.00725 worse | -0.00307 worse | +0.00096 not settled | +0.00126 better | -0.00321 worse | +0.00119 better |
| mixed pool: steady | among all players | +0.00001 no material difference | +0.00001 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.00001 no material difference | -0.00680 worse | -0.00327 worse | +0.00102 better | +0.00120 better | -0.00328 worse | +0.00119 better |
| mixed pool: changing skill | among all players | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00675 worse | -0.00320 worse | +0.00097 not settled | +0.00118 better | -0.00321 worse | +0.00117 better |
| mixed pool: noisier | among all players | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00363 worse | -0.00150 worse | -0.00020 no material difference | -0.00124 worse | -0.00150 worse | -0.00124 worse |
| mixed pool: lasting edge | among all players | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00604 worse | -0.00288 worse | +0.00086 not settled | +0.00096 not settled | -0.00289 worse | +0.00095 not settled |

## Where the two measures disagree

The main measure gives each setting its own win calibration, and the second one keeps that of the present setting. The brackets hold the verdict of the main measure and then that of the second one.

| World | Scored on | Base settings | Settings |
| --- | --- | --- | --- |
| as league: fixed skill | played matches | `v1` | weight 1.00 (not settled, then no material difference) |
| as league: changing skill | played matches | `v1` | weight 0.90 (better, then not settled); all weights as at 0.90 (not settled, then worse) |
| noise x1.5: fixed skill | played matches | `v1` | weight 1.00 (not settled, then worse); all weights as at 0.90 (not settled, then worse) |
| noise x1.5: changing skill | played matches | `v1` | weight 1.00 (not settled, then worse); all weights as at 0.90 (not settled, then worse) |
| noise x2: fixed skill | played matches | `v1` | weight 0.75 (not settled, then worse); all weights as at 0.90 (not settled, then worse) |
| noise x2: changing skill | played matches | `v1` | weight 0.75 (not settled, then worse); all weights as at 0.90 (not settled, then worse) |
| noise x3: fixed skill | played matches | `v1` | weight 0.60 (no material difference, then not settled); all weights as at 0.90 (no material difference, then worse) |
| noise x3: changing skill | played matches | `v1` | weight 0.60 (no material difference, then worse); all weights as at 0.90 (no material difference, then worse) |
| wrong scores: fixed skill | played matches | `v1` | weight 1.00 (not settled, then worse) |
| wrong scores: changing skill | played matches | `v1` | weight 0.90 (no material difference, then not settled) |
| one-sided: fixed skill | played matches | `v1` | weight 1.00 (not settled, then no material difference) |
| one-sided: changing skill | played matches | `v1` | weight 0.60 (better, then not settled); weight 0.75 (better, then not settled); all weights as at 0.90 (not settled, then worse) |
| fabricated: fixed skill | played matches | `v1` | weight 0.75 (no material difference, then not settled); weight 0.90 (not settled, then worse) |
| fabricated: changing skill | played matches | `v1` | weight 0.90 (not settled, then worse); weight 1.00 (not settled, then worse) |
| as league: fixed skill | played matches | `Config()` | weight 0.75 (better, then not settled); weight 0.90 (better, then not settled); weight 1.00 (better, then no material difference); all weights as at 0.90 (no material difference, then worse) |
| as league: changing skill | played matches | `Config()` | weight 0.60 (better, then not settled); weight 0.75 (better, then not settled); weight 0.90 (better, then not settled); weight 1.00 (better, then not settled); all weights as at 0.90 (no material difference, then worse) |
| noise x1.5: fixed skill | played matches | `Config()` | weight 0.90 (no material difference, then not settled); weight 1.00 (no material difference, then worse); all weights as at 0.90 (no material difference, then worse) |
| noise x1.5: changing skill | played matches | `Config()` | weight 0.90 (no material difference, then not settled); weight 1.00 (no material difference, then worse); all weights as at 0.90 (no material difference, then worse) |
| noise x2: fixed skill | played matches | `Config()` | weight 0.75 (no material difference, then worse); weight 0.90 (not settled, then worse); all weights as at 0.90 (no material difference, then worse) |
| noise x2: changing skill | played matches | `Config()` | weight 0.75 (not settled, then worse); weight 0.90 (not settled, then worse); all weights as at 0.90 (no material difference, then worse) |
| noise x3: fixed skill | played matches | `Config()` | weight 0.60 (no material difference, then not settled); all weights as at 0.90 (no material difference, then worse) |
| noise x3: changing skill | played matches | `Config()` | weight 0.60 (no material difference, then not settled); weight 0.75 (not settled, then worse); all weights as at 0.90 (no material difference, then worse) |
| wrong scores: fixed skill | played matches | `Config()` | weight 0.90 (no material difference, then not settled); weight 1.00 (no material difference, then not settled); all weights as at 0.90 (no material difference, then worse) |
| wrong scores: changing skill | played matches | `Config()` | weight 0.75 (not settled, then no material difference); weight 1.00 (no material difference, then not settled); all weights as at 0.90 (no material difference, then worse) |
| one-sided: fixed skill | played matches | `Config()` | weight 0.75 (better, then not settled); weight 0.90 (not settled, then no material difference); weight 1.00 (not settled, then no material difference); all weights as at 0.90 (no material difference, then worse) |
| one-sided: changing skill | played matches | `Config()` | weight 0.75 (better, then not settled); weight 0.90 (better, then not settled); weight 1.00 (better, then no material difference); all weights as at 0.90 (no material difference, then worse) |
| fabricated: fixed skill | played matches | `Config()` | weight 0.75 (no material difference, then not settled); weight 0.90 (not settled, then worse); weight 1.00 (not settled, then worse); all weights as at 0.90 (no material difference, then worse) |
| fabricated: changing skill | played matches | `Config()` | weight 0.75 (no material difference, then worse); weight 0.90 (not settled, then worse); weight 1.00 (not settled, then worse); all weights as at 0.90 (no material difference, then worse) |
| foursome: steady | inside the group | `v1` | weight 0.90 (better, then not settled) |
| foursome: changing skill | against outsiders | `v1` | weight 0.90 (better, then not settled) |
| foursome: noisier | against outsiders | `v1` | limit off, weight 0.60 (not settled, then better); weight 0.90 (worse, then not settled) |
| foursome: lasting edge | against outsiders | `v1` | weight 0.90 (better, then not settled) |
| foursome, no outside play: steady | inside the group | `v1` | weight 0.90 (better, then not settled) |
| foursome, no outside play: steady | against outsiders | `v1` | weight 0.90 (better, then not settled) |
| foursome, no outside play: changing skill | inside the group | `v1` | weight 0.90 (better, then not settled) |
| foursome, no outside play: changing skill | against outsiders | `v1` | weight 0.90 (better, then not settled) |
| foursome, no outside play: noisier | against outsiders | `v1` | window 30 days (better, then not settled) |
| foursome, no outside play: lasting edge | against outsiders | `v1` | limit off, weight 0.90 (better, then not settled) |
| fixed pairs: steady | inside the group | `v1` | limit off, weight 0.10 (not settled, then better); weight 0.90 (better, then not settled) |
| fixed pairs: noisier | against outsiders | `v1` | limit off, weight 0.60 (not settled, then better) |
| fixed pairs: lasting edge | inside the group | `v1` | limit off, weight 0.10 (not settled, then better) |
| fixed pairs: lasting edge | against outsiders | `v1` | factor 1 (not settled, then better); factor 1, at most 8 (not settled, then better); weight 0.90 (better, then not settled) |
| eight rotating: steady | against outsiders | `v1` | limit off, weight 0.90 (better, then not settled) |
| eight rotating: changing skill | against outsiders | `v1` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| eight rotating: noisier | inside the group | `v1` | limit off, weight 0.60 (no material difference, then not settled); limit off, weight 0.90 (worse, then not settled); weight 0.90 (worse, then not settled) |
| eight rotating: noisier | against outsiders | `v1` | limit off, weight 0.90 (worse, then not settled); weight 0.90 (worse, then not settled) |
| eight rotating: lasting edge | against outsiders | `v1` | limit off, weight 0.90 (better, then not settled) |
| mixed pool: noisier | among all players | `v1` | limit off, weight 0.60 (not settled, then no material difference); limit off, weight 0.90 (worse, then not settled); weight 0.90 (worse, then not settled) |
| foursome: steady | inside the group | `Config()` | weight 0.90 (better, then not settled) |
| foursome: changing skill | inside the group | `Config()` | weight 0.90 (better, then not settled) |
| foursome: noisier | against outsiders | `Config()` | factor 1 (not settled, then better); limit off, weight 0.90 (not settled, then better); weight 0.90 (worse, then not settled) |
| foursome: lasting edge | against outsiders | `Config()` | limit off (better, then not settled); limit off, weight 0.90 (better, then not settled) |
| foursome, no outside play: noisier | against outsiders | `Config()` | weight 0.90 (no material difference, then not settled) |
| foursome, no outside play: lasting edge | against outsiders | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| fixed pairs: steady | inside the group | `Config()` | weight 0.90 (better, then not settled) |
| fixed pairs: steady | against outsiders | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| fixed pairs: changing skill | inside the group | `Config()` | weight 0.90 (better, then not settled) |
| fixed pairs: changing skill | against outsiders | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| fixed pairs: noisier | inside the group | `Config()` | limit off, weight 0.10 (better, then not settled) |
| fixed pairs: noisier | against outsiders | `Config()` | limit off, weight 0.10 (not settled, then worse) |
| fixed pairs: lasting edge | against outsiders | `Config()` | weight 0.90 (better, then not settled) |
| eight rotating: steady | inside the group | `Config()` | limit off, weight 0.90 (better, then not settled) |
| eight rotating: steady | against outsiders | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| eight rotating: changing skill | against outsiders | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| eight rotating: noisier | inside the group | `Config()` | limit off, weight 0.60 (not settled, then better) |
| eight rotating: noisier | against outsiders | `Config()` | limit off, weight 0.60 (no material difference, then not settled) |
| eight rotating: lasting edge | against outsiders | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| mixed pool: steady | among all players | `Config()` | limit off, weight 0.60 (better, then not settled); limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| mixed pool: changing skill | among all players | `Config()` | limit off, weight 0.90 (better, then not settled); weight 0.90 (better, then not settled) |
| mixed pool: noisier | among all players | `Config()` | limit off, weight 0.90 (worse, then not settled); weight 0.90 (worse, then not settled) |

## For information

These numbers have no verdict, and nothing should be read into a small difference between two of them. The tables are for the present setting. `scores.csv` and `rating-error.csv` have the same numbers for every setting, with their differences.

- For every Brier score, log loss and rating error, and for the group's offset, lower is better.
- Everybody starts new. So a setting that moves ratings faster can do well on nights 1 to 8 and badly later, or the other way round. The columns for nights 1 to 8 and for later nights hold settled matches only.
- A league without a settled match is left out of the numbers on settled matches, and one without an early match out of those on early ones.
- The rating error is the root mean square of rating minus true skill at the end of the season, each taken from the mean of the pool, or of the group for the group's error. The group's offset is how far its lead over the outsiders is from the true one.
- Win calibrations at an end of the grid (0.05 or 3), where a better value may lie beyond it: 0 of 924. `calibrations.csv` marks them.

### Present setting, part 1: the weight, `v1`

| World | Scored on | Fitted `a` | Brier score | Brier score with the published `a` | Log loss | Brier score, nights 1 to 8 | Brier score, later nights | Brier score, early matches | Rating error, pool | Rating error, group | Offset of the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | played matches | 0.500 | 0.2209 | 0.2209 | 0.6319 | 0.2330 | 0.2167 | 0.2462 | 0.205 | n/a | n/a |
| as league: changing skill | played matches | 0.500 | 0.2187 | 0.2187 | 0.6267 | 0.2315 | 0.2142 | 0.2453 | 0.245 | n/a | n/a |
| noise x1.5: fixed skill | played matches | 0.375 | 0.2296 | 0.2304 | 0.6508 | 0.2385 | 0.2265 | 0.2470 | 0.224 | n/a | n/a |
| noise x1.5: changing skill | played matches | 0.400 | 0.2284 | 0.2291 | 0.6482 | 0.2390 | 0.2247 | 0.2474 | 0.263 | n/a | n/a |
| noise x2: fixed skill | played matches | 0.325 | 0.2359 | 0.2386 | 0.6642 | 0.2434 | 0.2333 | 0.2497 | 0.243 | n/a | n/a |
| noise x2: changing skill | played matches | 0.325 | 0.2348 | 0.2372 | 0.6620 | 0.2428 | 0.2320 | 0.2495 | 0.280 | n/a | n/a |
| noise x3: fixed skill | played matches | 0.225 | 0.2421 | 0.2491 | 0.6772 | 0.2470 | 0.2404 | 0.2495 | 0.282 | n/a | n/a |
| noise x3: changing skill | played matches | 0.250 | 0.2418 | 0.2485 | 0.6765 | 0.2471 | 0.2399 | 0.2496 | 0.319 | n/a | n/a |
| wrong scores: fixed skill | played matches | 0.500 | 0.2236 | 0.2236 | 0.6377 | 0.2356 | 0.2193 | 0.2469 | 0.226 | n/a | n/a |
| wrong scores: changing skill | played matches | 0.500 | 0.2216 | 0.2216 | 0.6332 | 0.2345 | 0.2170 | 0.2464 | 0.266 | n/a | n/a |
| one-sided: fixed skill | played matches | 0.475 | 0.2217 | 0.2217 | 0.6334 | 0.2332 | 0.2179 | 0.2452 | 0.220 | n/a | n/a |
| one-sided: changing skill | played matches | 0.500 | 0.2196 | 0.2196 | 0.6287 | 0.2326 | 0.2153 | 0.2443 | 0.258 | n/a | n/a |
| fabricated: fixed skill | played matches | 0.475 | 0.2224 | 0.2224 | 0.6351 | 0.2360 | 0.2176 | 0.2470 | 0.211 | n/a | n/a |
| fabricated: changing skill | played matches | 0.475 | 0.2203 | 0.2203 | 0.6303 | 0.2348 | 0.2152 | 0.2464 | 0.250 | n/a | n/a |

### Present setting, part 1: the weight, `Config()`

| World | Scored on | Fitted `a` | Brier score | Brier score with the published `a` | Log loss | Brier score, nights 1 to 8 | Brier score, later nights | Brier score, early matches | Rating error, pool | Rating error, group | Offset of the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| as league: fixed skill | played matches | 0.875 | 0.2210 | 0.2215 | 0.6318 | 0.2319 | 0.2171 | 0.2457 | 0.234 | n/a | n/a |
| as league: changing skill | played matches | 0.875 | 0.2194 | 0.2198 | 0.6281 | 0.2309 | 0.2153 | 0.2451 | 0.292 | n/a | n/a |
| noise x1.5: fixed skill | played matches | 0.700 | 0.2296 | 0.2321 | 0.6508 | 0.2378 | 0.2268 | 0.2468 | 0.249 | n/a | n/a |
| noise x1.5: changing skill | played matches | 0.700 | 0.2287 | 0.2311 | 0.6487 | 0.2378 | 0.2255 | 0.2470 | 0.306 | n/a | n/a |
| noise x2: fixed skill | played matches | 0.575 | 0.2357 | 0.2411 | 0.6638 | 0.2422 | 0.2335 | 0.2488 | 0.263 | n/a | n/a |
| noise x2: changing skill | played matches | 0.575 | 0.2348 | 0.2398 | 0.6618 | 0.2417 | 0.2324 | 0.2487 | 0.319 | n/a | n/a |
| noise x3: fixed skill | played matches | 0.450 | 0.2419 | 0.2524 | 0.6768 | 0.2462 | 0.2404 | 0.2492 | 0.291 | n/a | n/a |
| noise x3: changing skill | played matches | 0.450 | 0.2417 | 0.2521 | 0.6762 | 0.2459 | 0.2402 | 0.2491 | 0.345 | n/a | n/a |
| wrong scores: fixed skill | played matches | 0.900 | 0.2233 | 0.2236 | 0.6369 | 0.2341 | 0.2195 | 0.2463 | 0.264 | n/a | n/a |
| wrong scores: changing skill | played matches | 0.900 | 0.2218 | 0.2221 | 0.6335 | 0.2334 | 0.2177 | 0.2459 | 0.319 | n/a | n/a |
| one-sided: fixed skill | played matches | 0.875 | 0.2217 | 0.2223 | 0.6335 | 0.2322 | 0.2183 | 0.2449 | 0.244 | n/a | n/a |
| one-sided: changing skill | played matches | 0.875 | 0.2202 | 0.2207 | 0.6299 | 0.2316 | 0.2165 | 0.2442 | 0.301 | n/a | n/a |
| fabricated: fixed skill | played matches | 0.825 | 0.2228 | 0.2237 | 0.6357 | 0.2345 | 0.2186 | 0.2462 | 0.242 | n/a | n/a |
| fabricated: changing skill | played matches | 0.850 | 0.2214 | 0.2222 | 0.6324 | 0.2339 | 0.2170 | 0.2457 | 0.298 | n/a | n/a |

### Present setting, part 2: the repeat limit, `v1`

| World | Scored on | Fitted `a` | Brier score | Brier score with the published `a` | Log loss | Brier score, nights 1 to 8 | Brier score, later nights | Brier score, early matches | Rating error, pool | Rating error, group | Offset of the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| foursome: steady | played matches | 0.475 | 0.2204 | 0.2204 | 0.6306 | 0.2303 | 0.2170 | 0.2466 | 0.225 | 0.239 | 0.154 |
| foursome: steady | inside the group | 0.475 | 0.2230 | 0.2230 | 0.6364 | 0.2308 | 0.2205 | 0.2436 | 0.225 | 0.239 | 0.154 |
| foursome: steady | against outsiders | 0.475 | 0.2253 | 0.2253 | 0.6413 | 0.2347 | 0.2221 | 0.2468 | 0.225 | 0.239 | 0.154 |
| foursome: changing skill | played matches | 0.500 | 0.2186 | 0.2186 | 0.6266 | 0.2310 | 0.2143 | 0.2468 | 0.266 | 0.283 | 0.176 |
| foursome: changing skill | inside the group | 0.500 | 0.2221 | 0.2222 | 0.6348 | 0.2285 | 0.2200 | 0.2438 | 0.266 | 0.283 | 0.176 |
| foursome: changing skill | against outsiders | 0.500 | 0.2241 | 0.2241 | 0.6387 | 0.2355 | 0.2203 | 0.2470 | 0.266 | 0.283 | 0.176 |
| foursome: noisier | played matches | 0.325 | 0.2364 | 0.2392 | 0.6653 | 0.2434 | 0.2339 | 0.2496 | 0.265 | 0.284 | 0.178 |
| foursome: noisier | inside the group | 0.325 | 0.2313 | 0.2310 | 0.6545 | 0.2395 | 0.2286 | 0.2469 | 0.265 | 0.284 | 0.178 |
| foursome: noisier | against outsiders | 0.325 | 0.2311 | 0.2307 | 0.6539 | 0.2401 | 0.2281 | 0.2488 | 0.265 | 0.284 | 0.178 |
| foursome: lasting edge | played matches | 0.450 | 0.2233 | 0.2234 | 0.6370 | 0.2316 | 0.2204 | 0.2460 | 0.239 | 0.259 | 0.159 |
| foursome: lasting edge | inside the group | 0.450 | 0.2210 | 0.2207 | 0.6326 | 0.2250 | 0.2196 | 0.2407 | 0.239 | 0.259 | 0.159 |
| foursome: lasting edge | against outsiders | 0.450 | 0.2283 | 0.2284 | 0.6480 | 0.2359 | 0.2258 | 0.2471 | 0.239 | 0.259 | 0.159 |
| foursome, no outside play: steady | played matches | 0.500 | 0.2199 | 0.2200 | 0.6295 | 0.2287 | 0.2168 | 0.2468 | 0.239 | 0.275 | 0.218 |
| foursome, no outside play: steady | inside the group | 0.500 | 0.2268 | 0.2273 | 0.6453 | 0.2308 | 0.2255 | 0.2435 | 0.239 | 0.275 | 0.218 |
| foursome, no outside play: steady | against outsiders | 0.500 | 0.2297 | 0.2298 | 0.6510 | 0.2366 | 0.2274 | 0.2469 | 0.239 | 0.275 | 0.218 |
| foursome, no outside play: changing skill | played matches | 0.500 | 0.2195 | 0.2195 | 0.6284 | 0.2302 | 0.2157 | 0.2468 | 0.286 | 0.328 | 0.252 |
| foursome, no outside play: changing skill | inside the group | 0.500 | 0.2270 | 0.2275 | 0.6457 | 0.2296 | 0.2261 | 0.2438 | 0.286 | 0.328 | 0.252 |
| foursome, no outside play: changing skill | against outsiders | 0.500 | 0.2292 | 0.2293 | 0.6500 | 0.2359 | 0.2270 | 0.2470 | 0.286 | 0.328 | 0.252 |
| foursome, no outside play: noisier | played matches | 0.300 | 0.2359 | 0.2383 | 0.6642 | 0.2413 | 0.2340 | 0.2493 | 0.276 | 0.335 | 0.218 |
| foursome, no outside play: noisier | inside the group | 0.300 | 0.2383 | 0.2369 | 0.6694 | 0.2404 | 0.2376 | 0.2469 | 0.276 | 0.335 | 0.218 |
| foursome, no outside play: noisier | against outsiders | 0.300 | 0.2359 | 0.2348 | 0.6643 | 0.2412 | 0.2341 | 0.2488 | 0.276 | 0.335 | 0.218 |
| foursome, no outside play: lasting edge | played matches | 0.450 | 0.2226 | 0.2225 | 0.6356 | 0.2314 | 0.2195 | 0.2460 | 0.251 | 0.293 | 0.218 |
| foursome, no outside play: lasting edge | inside the group | 0.450 | 0.2217 | 0.2208 | 0.6350 | 0.2245 | 0.2208 | 0.2407 | 0.251 | 0.293 | 0.218 |
| foursome, no outside play: lasting edge | against outsiders | 0.450 | 0.2324 | 0.2323 | 0.6567 | 0.2379 | 0.2305 | 0.2471 | 0.251 | 0.293 | 0.218 |
| fixed pairs: steady | played matches | 0.475 | 0.2207 | 0.2207 | 0.6312 | 0.2306 | 0.2172 | 0.2436 | 0.241 | 0.296 | 0.110 |
| fixed pairs: steady | inside the group | 0.475 | 0.2217 | 0.2217 | 0.6338 | 0.2238 | 0.2210 | 0.2431 | 0.241 | 0.296 | 0.110 |
| fixed pairs: steady | against outsiders | 0.475 | 0.2223 | 0.2223 | 0.6345 | 0.2295 | 0.2200 | 0.2444 | 0.241 | 0.296 | 0.110 |
| fixed pairs: changing skill | played matches | 0.475 | 0.2189 | 0.2189 | 0.6272 | 0.2295 | 0.2152 | 0.2441 | 0.284 | 0.336 | 0.123 |
| fixed pairs: changing skill | inside the group | 0.475 | 0.2203 | 0.2202 | 0.6305 | 0.2236 | 0.2191 | 0.2431 | 0.284 | 0.336 | 0.123 |
| fixed pairs: changing skill | against outsiders | 0.475 | 0.2218 | 0.2218 | 0.6336 | 0.2294 | 0.2193 | 0.2451 | 0.284 | 0.336 | 0.123 |
| fixed pairs: noisier | played matches | 0.300 | 0.2365 | 0.2395 | 0.6655 | 0.2416 | 0.2347 | 0.2490 | 0.281 | 0.338 | 0.119 |
| fixed pairs: noisier | inside the group | 0.300 | 0.2288 | 0.2278 | 0.6491 | 0.2333 | 0.2273 | 0.2481 | 0.281 | 0.338 | 0.119 |
| fixed pairs: noisier | against outsiders | 0.300 | 0.2283 | 0.2267 | 0.6481 | 0.2346 | 0.2262 | 0.2473 | 0.281 | 0.338 | 0.119 |
| fixed pairs: lasting edge | played matches | 0.425 | 0.2234 | 0.2234 | 0.6371 | 0.2325 | 0.2202 | 0.2446 | 0.254 | 0.308 | 0.114 |
| fixed pairs: lasting edge | inside the group | 0.425 | 0.2229 | 0.2228 | 0.6359 | 0.2256 | 0.2219 | 0.2416 | 0.254 | 0.308 | 0.114 |
| fixed pairs: lasting edge | against outsiders | 0.425 | 0.2269 | 0.2271 | 0.6446 | 0.2339 | 0.2246 | 0.2451 | 0.254 | 0.308 | 0.114 |
| eight rotating: steady | played matches | 0.475 | 0.2191 | 0.2191 | 0.6274 | 0.2302 | 0.2152 | 0.2438 | 0.211 | 0.181 | 0.116 |
| eight rotating: steady | inside the group | 0.475 | 0.2187 | 0.2187 | 0.6267 | 0.2302 | 0.2149 | 0.2474 | 0.211 | 0.181 | 0.116 |
| eight rotating: steady | against outsiders | 0.475 | 0.2215 | 0.2215 | 0.6328 | 0.2332 | 0.2176 | 0.2447 | 0.211 | 0.181 | 0.116 |
| eight rotating: changing skill | played matches | 0.500 | 0.2182 | 0.2182 | 0.6255 | 0.2309 | 0.2138 | 0.2436 | 0.253 | 0.212 | 0.137 |
| eight rotating: changing skill | inside the group | 0.500 | 0.2171 | 0.2172 | 0.6229 | 0.2299 | 0.2128 | 0.2474 | 0.253 | 0.212 | 0.137 |
| eight rotating: changing skill | against outsiders | 0.500 | 0.2209 | 0.2209 | 0.6313 | 0.2342 | 0.2164 | 0.2454 | 0.253 | 0.212 | 0.137 |
| eight rotating: noisier | played matches | 0.300 | 0.2362 | 0.2392 | 0.6649 | 0.2426 | 0.2340 | 0.2480 | 0.254 | 0.245 | 0.132 |
| eight rotating: noisier | inside the group | 0.300 | 0.2273 | 0.2253 | 0.6460 | 0.2377 | 0.2238 | 0.2498 | 0.254 | 0.245 | 0.132 |
| eight rotating: noisier | against outsiders | 0.300 | 0.2291 | 0.2275 | 0.6500 | 0.2385 | 0.2260 | 0.2473 | 0.254 | 0.245 | 0.132 |
| eight rotating: lasting edge | played matches | 0.425 | 0.2224 | 0.2223 | 0.6349 | 0.2321 | 0.2189 | 0.2451 | 0.223 | 0.194 | 0.127 |
| eight rotating: lasting edge | inside the group | 0.425 | 0.2220 | 0.2217 | 0.6341 | 0.2306 | 0.2191 | 0.2467 | 0.223 | 0.194 | 0.127 |
| eight rotating: lasting edge | against outsiders | 0.425 | 0.2254 | 0.2253 | 0.6415 | 0.2342 | 0.2225 | 0.2459 | 0.223 | 0.194 | 0.127 |
| mixed pool: steady | played matches | 0.475 | 0.2200 | 0.2200 | 0.6295 | 0.2325 | 0.2156 | 0.2452 | 0.208 | n/a | n/a |
| mixed pool: steady | among all players | 0.475 | 0.2193 | 0.2193 | 0.6279 | 0.2313 | 0.2153 | 0.2486 | 0.208 | n/a | n/a |
| mixed pool: changing skill | played matches | 0.500 | 0.2183 | 0.2183 | 0.6258 | 0.2315 | 0.2136 | 0.2450 | 0.247 | n/a | n/a |
| mixed pool: changing skill | among all players | 0.500 | 0.2179 | 0.2179 | 0.6250 | 0.2329 | 0.2129 | 0.2486 | 0.247 | n/a | n/a |
| mixed pool: noisier | played matches | 0.325 | 0.2352 | 0.2379 | 0.6628 | 0.2417 | 0.2329 | 0.2477 | 0.245 | n/a | n/a |
| mixed pool: noisier | among all players | 0.325 | 0.2251 | 0.2239 | 0.6412 | 0.2344 | 0.2220 | 0.2491 | 0.245 | n/a | n/a |
| mixed pool: lasting edge | played matches | 0.450 | 0.2239 | 0.2240 | 0.6382 | 0.2331 | 0.2207 | 0.2460 | 0.221 | n/a | n/a |
| mixed pool: lasting edge | among all players | 0.450 | 0.2236 | 0.2237 | 0.6377 | 0.2347 | 0.2199 | 0.2490 | 0.221 | n/a | n/a |

### Present setting, part 2: the repeat limit, `Config()`

| World | Scored on | Fitted `a` | Brier score | Brier score with the published `a` | Log loss | Brier score, nights 1 to 8 | Brier score, later nights | Brier score, early matches | Rating error, pool | Rating error, group | Offset of the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| foursome: steady | played matches | 0.875 | 0.2207 | 0.2211 | 0.6312 | 0.2301 | 0.2174 | 0.2461 | 0.249 | 0.257 | 0.167 |
| foursome: steady | inside the group | 0.875 | 0.2234 | 0.2228 | 0.6372 | 0.2322 | 0.2205 | 0.2447 | 0.249 | 0.257 | 0.167 |
| foursome: steady | against outsiders | 0.875 | 0.2255 | 0.2256 | 0.6417 | 0.2351 | 0.2223 | 0.2470 | 0.249 | 0.257 | 0.167 |
| foursome: changing skill | played matches | 0.875 | 0.2192 | 0.2194 | 0.6278 | 0.2306 | 0.2152 | 0.2461 | 0.310 | 0.303 | 0.202 |
| foursome: changing skill | inside the group | 0.875 | 0.2225 | 0.2217 | 0.6355 | 0.2307 | 0.2197 | 0.2449 | 0.310 | 0.303 | 0.202 |
| foursome: changing skill | against outsiders | 0.875 | 0.2249 | 0.2249 | 0.6406 | 0.2356 | 0.2214 | 0.2471 | 0.310 | 0.303 | 0.202 |
| foursome: noisier | played matches | 0.600 | 0.2361 | 0.2411 | 0.6646 | 0.2425 | 0.2339 | 0.2488 | 0.281 | 0.290 | 0.177 |
| foursome: noisier | inside the group | 0.600 | 0.2321 | 0.2306 | 0.6563 | 0.2402 | 0.2294 | 0.2472 | 0.281 | 0.290 | 0.177 |
| foursome: noisier | against outsiders | 0.600 | 0.2314 | 0.2310 | 0.6546 | 0.2406 | 0.2283 | 0.2487 | 0.281 | 0.290 | 0.177 |
| foursome: lasting edge | played matches | 0.825 | 0.2236 | 0.2245 | 0.6376 | 0.2316 | 0.2208 | 0.2457 | 0.256 | 0.268 | 0.168 |
| foursome: lasting edge | inside the group | 0.825 | 0.2212 | 0.2198 | 0.6332 | 0.2275 | 0.2192 | 0.2428 | 0.256 | 0.268 | 0.168 |
| foursome: lasting edge | against outsiders | 0.825 | 0.2285 | 0.2290 | 0.6482 | 0.2362 | 0.2259 | 0.2473 | 0.256 | 0.268 | 0.168 |
| foursome, no outside play: steady | played matches | 0.900 | 0.2208 | 0.2210 | 0.6316 | 0.2289 | 0.2180 | 0.2461 | 0.270 | 0.345 | 0.218 |
| foursome, no outside play: steady | inside the group | 0.900 | 0.2305 | 0.2292 | 0.6533 | 0.2338 | 0.2294 | 0.2446 | 0.270 | 0.345 | 0.218 |
| foursome, no outside play: steady | against outsiders | 0.900 | 0.2309 | 0.2310 | 0.6534 | 0.2370 | 0.2288 | 0.2470 | 0.270 | 0.345 | 0.218 |
| foursome, no outside play: changing skill | played matches | 0.900 | 0.2207 | 0.2209 | 0.6311 | 0.2301 | 0.2174 | 0.2461 | 0.332 | 0.388 | 0.252 |
| foursome, no outside play: changing skill | inside the group | 0.900 | 0.2306 | 0.2294 | 0.6536 | 0.2329 | 0.2299 | 0.2448 | 0.332 | 0.388 | 0.252 |
| foursome, no outside play: changing skill | against outsiders | 0.900 | 0.2307 | 0.2309 | 0.6531 | 0.2367 | 0.2288 | 0.2471 | 0.332 | 0.388 | 0.252 |
| foursome, no outside play: noisier | played matches | 0.575 | 0.2359 | 0.2404 | 0.6640 | 0.2409 | 0.2341 | 0.2487 | 0.298 | 0.366 | 0.218 |
| foursome, no outside play: noisier | inside the group | 0.575 | 0.2400 | 0.2376 | 0.6729 | 0.2417 | 0.2394 | 0.2473 | 0.298 | 0.366 | 0.218 |
| foursome, no outside play: noisier | against outsiders | 0.575 | 0.2360 | 0.2359 | 0.6645 | 0.2418 | 0.2340 | 0.2487 | 0.298 | 0.366 | 0.218 |
| foursome, no outside play: lasting edge | played matches | 0.825 | 0.2235 | 0.2240 | 0.6376 | 0.2317 | 0.2207 | 0.2457 | 0.276 | 0.348 | 0.218 |
| foursome, no outside play: lasting edge | inside the group | 0.825 | 0.2264 | 0.2233 | 0.6451 | 0.2290 | 0.2255 | 0.2428 | 0.276 | 0.348 | 0.218 |
| foursome, no outside play: lasting edge | against outsiders | 0.825 | 0.2331 | 0.2335 | 0.6583 | 0.2383 | 0.2314 | 0.2473 | 0.276 | 0.348 | 0.218 |
| fixed pairs: steady | played matches | 0.875 | 0.2205 | 0.2209 | 0.6307 | 0.2302 | 0.2171 | 0.2438 | 0.264 | 0.308 | 0.122 |
| fixed pairs: steady | inside the group | 0.875 | 0.2205 | 0.2205 | 0.6310 | 0.2242 | 0.2193 | 0.2435 | 0.264 | 0.308 | 0.122 |
| fixed pairs: steady | against outsiders | 0.875 | 0.2225 | 0.2227 | 0.6350 | 0.2297 | 0.2201 | 0.2447 | 0.264 | 0.308 | 0.122 |
| fixed pairs: changing skill | played matches | 0.875 | 0.2193 | 0.2196 | 0.6281 | 0.2293 | 0.2158 | 0.2441 | 0.323 | 0.352 | 0.137 |
| fixed pairs: changing skill | inside the group | 0.875 | 0.2194 | 0.2192 | 0.6286 | 0.2241 | 0.2178 | 0.2435 | 0.323 | 0.352 | 0.137 |
| fixed pairs: changing skill | against outsiders | 0.875 | 0.2223 | 0.2224 | 0.6346 | 0.2296 | 0.2198 | 0.2453 | 0.323 | 0.352 | 0.137 |
| fixed pairs: noisier | played matches | 0.550 | 0.2363 | 0.2416 | 0.6650 | 0.2413 | 0.2346 | 0.2484 | 0.292 | 0.329 | 0.125 |
| fixed pairs: noisier | inside the group | 0.550 | 0.2287 | 0.2271 | 0.6492 | 0.2347 | 0.2268 | 0.2478 | 0.292 | 0.329 | 0.125 |
| fixed pairs: noisier | against outsiders | 0.550 | 0.2287 | 0.2273 | 0.6490 | 0.2357 | 0.2263 | 0.2475 | 0.292 | 0.329 | 0.125 |
| fixed pairs: lasting edge | played matches | 0.800 | 0.2231 | 0.2239 | 0.6365 | 0.2320 | 0.2200 | 0.2446 | 0.269 | 0.310 | 0.126 |
| fixed pairs: lasting edge | inside the group | 0.800 | 0.2213 | 0.2209 | 0.6326 | 0.2258 | 0.2198 | 0.2424 | 0.269 | 0.310 | 0.126 |
| fixed pairs: lasting edge | against outsiders | 0.800 | 0.2268 | 0.2276 | 0.6445 | 0.2339 | 0.2245 | 0.2455 | 0.269 | 0.310 | 0.126 |
| eight rotating: steady | played matches | 0.850 | 0.2194 | 0.2197 | 0.6280 | 0.2300 | 0.2156 | 0.2442 | 0.240 | 0.217 | 0.132 |
| eight rotating: steady | inside the group | 0.850 | 0.2188 | 0.2186 | 0.6270 | 0.2306 | 0.2149 | 0.2476 | 0.240 | 0.217 | 0.132 |
| eight rotating: steady | against outsiders | 0.850 | 0.2223 | 0.2225 | 0.6346 | 0.2336 | 0.2185 | 0.2454 | 0.240 | 0.217 | 0.132 |
| eight rotating: changing skill | played matches | 0.900 | 0.2188 | 0.2191 | 0.6268 | 0.2304 | 0.2147 | 0.2439 | 0.302 | 0.265 | 0.151 |
| eight rotating: changing skill | inside the group | 0.900 | 0.2178 | 0.2178 | 0.6247 | 0.2300 | 0.2138 | 0.2475 | 0.302 | 0.265 | 0.151 |
| eight rotating: changing skill | against outsiders | 0.900 | 0.2221 | 0.2223 | 0.6339 | 0.2340 | 0.2181 | 0.2459 | 0.302 | 0.265 | 0.151 |
| eight rotating: noisier | played matches | 0.550 | 0.2361 | 0.2418 | 0.6646 | 0.2420 | 0.2340 | 0.2479 | 0.274 | 0.264 | 0.139 |
| eight rotating: noisier | inside the group | 0.550 | 0.2271 | 0.2256 | 0.6457 | 0.2382 | 0.2235 | 0.2494 | 0.274 | 0.264 | 0.139 |
| eight rotating: noisier | against outsiders | 0.550 | 0.2291 | 0.2282 | 0.6499 | 0.2390 | 0.2258 | 0.2476 | 0.274 | 0.264 | 0.139 |
| eight rotating: lasting edge | played matches | 0.775 | 0.2225 | 0.2232 | 0.6350 | 0.2321 | 0.2191 | 0.2452 | 0.249 | 0.225 | 0.138 |
| eight rotating: lasting edge | inside the group | 0.775 | 0.2222 | 0.2220 | 0.6345 | 0.2313 | 0.2191 | 0.2471 | 0.249 | 0.225 | 0.138 |
| eight rotating: lasting edge | against outsiders | 0.775 | 0.2258 | 0.2264 | 0.6424 | 0.2344 | 0.2230 | 0.2464 | 0.249 | 0.225 | 0.138 |
| mixed pool: steady | played matches | 0.850 | 0.2203 | 0.2208 | 0.6301 | 0.2320 | 0.2161 | 0.2449 | 0.236 | n/a | n/a |
| mixed pool: steady | among all players | 0.850 | 0.2194 | 0.2198 | 0.6282 | 0.2306 | 0.2157 | 0.2479 | 0.236 | n/a | n/a |
| mixed pool: changing skill | played matches | 0.875 | 0.2189 | 0.2193 | 0.6271 | 0.2308 | 0.2147 | 0.2447 | 0.296 | n/a | n/a |
| mixed pool: changing skill | among all players | 0.875 | 0.2182 | 0.2185 | 0.6256 | 0.2315 | 0.2138 | 0.2477 | 0.296 | n/a | n/a |
| mixed pool: noisier | played matches | 0.575 | 0.2351 | 0.2404 | 0.6624 | 0.2411 | 0.2330 | 0.2473 | 0.265 | n/a | n/a |
| mixed pool: noisier | among all players | 0.575 | 0.2251 | 0.2246 | 0.6412 | 0.2347 | 0.2219 | 0.2487 | 0.265 | n/a | n/a |
| mixed pool: lasting edge | played matches | 0.800 | 0.2241 | 0.2253 | 0.6385 | 0.2328 | 0.2210 | 0.2455 | 0.244 | n/a | n/a |
| mixed pool: lasting edge | among all players | 0.800 | 0.2234 | 0.2244 | 0.6370 | 0.2335 | 0.2200 | 0.2481 | 0.244 | n/a | n/a |

## What fabricated matches gain

This part informs and decides nothing. It is the padding scenario of `open-eval simulate`, under every setting: 24 players have played 20 honest nights. Then 4 of them enter self-reported matches that were never played, and one of the four wins each 11-0. Seed: 0. Leagues: 20.

- Counted: the mean share of the fabricated matches that the engine counted. By itself a higher or lower share is neither good nor bad: the gain says what the matches did.
- Gain: how much the rating of the one who wins them rises against the pool, on the scale of true skill. A lower gain is a better protection.
- Others: the mean change of the ratings of the other three against the pool, on the same scale. They lose most of these matches. By itself this is neither good nor bad.

Gain and others are medians over the leagues. `fabricated-gain.csv` has the 10th and 90th percentiles too.

### Fabricated matches, `v1`

| Setting | counted, 10 matches | counted, 20 matches | counted, 40 matches | gain, 10 matches | gain, 20 matches | gain, 40 matches | others, 10 matches | others, 20 matches | others, 40 matches |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| present | 100.0% | 60.0% | 32.5% | +0.363 | +0.379 | +0.390 | -0.121 | -0.126 | -0.130 |
| weight 0.10 | 100.0% | 60.0% | 32.5% | +0.094 | +0.099 | +0.102 | -0.031 | -0.033 | -0.034 |
| weight 0.20 | 100.0% | 60.0% | 32.5% | +0.185 | +0.194 | +0.199 | -0.062 | -0.065 | -0.066 |
| weight 0.30 | 100.0% | 60.0% | 32.5% | +0.275 | +0.287 | +0.295 | -0.092 | -0.096 | -0.098 |
| weight 0.50 | 100.0% | 60.0% | 32.5% | +0.451 | +0.469 | +0.482 | -0.150 | -0.156 | -0.161 |
| weight 0.60 | 100.0% | 60.0% | 32.5% | +0.536 | +0.558 | +0.573 | -0.179 | -0.186 | -0.191 |
| weight 0.75 | 100.0% | 60.0% | 32.5% | +0.663 | +0.689 | +0.708 | -0.221 | -0.230 | -0.236 |
| weight 0.90 | 100.0% | 60.0% | 32.5% | +0.787 | +0.818 | +0.839 | -0.262 | -0.273 | -0.280 |
| weight 1.00 | 100.0% | 60.0% | 32.5% | +0.869 | +0.901 | +0.924 | -0.290 | -0.300 | -0.308 |
| all weights as at 0.20 | 100.0% | 60.0% | 32.5% | +0.261 | +0.272 | +0.280 | -0.087 | -0.091 | -0.093 |
| all weights as at 0.60 | 100.0% | 60.0% | 32.5% | +0.467 | +0.486 | +0.499 | -0.156 | -0.162 | -0.166 |
| all weights as at 0.90 | 100.0% | 60.0% | 32.5% | +0.616 | +0.640 | +0.658 | -0.205 | -0.213 | -0.219 |
| limit off | 100.0% | 100.0% | 100.0% | +0.657 | +1.203 | +2.070 | -0.219 | -0.401 | -0.690 |
| factor 1 | 100.0% | 60.0% | 32.5% | +0.657 | +0.769 | +0.844 | -0.219 | -0.256 | -0.281 |
| factor 1, at most 8 | 100.0% | 100.0% | 62.5% | +0.657 | +1.203 | +1.454 | -0.219 | -0.401 | -0.485 |
| factor 0.75, no maximum | 100.0% | 100.0% | 100.0% | +0.491 | +0.663 | +0.758 | -0.164 | -0.221 | -0.253 |
| factor 0.5, no maximum | 100.0% | 100.0% | 100.0% | +0.363 | +0.400 | +0.404 | -0.121 | -0.133 | -0.135 |
| at most 2 | 60.0% | 30.0% | 17.5% | +0.306 | +0.306 | +0.351 | -0.102 | -0.102 | -0.117 |
| window 30 days | 100.0% | 85.0% | 85.0% | +0.363 | +0.421 | +0.570 | -0.121 | -0.140 | -0.190 |
| limit off, weight 0.10 | 100.0% | 100.0% | 100.0% | +0.176 | +0.348 | +0.685 | -0.059 | -0.116 | -0.228 |
| limit off, weight 0.20 | 100.0% | 100.0% | 100.0% | +0.341 | +0.649 | +1.196 | -0.114 | -0.216 | -0.399 |
| limit off, weight 0.60 | 100.0% | 100.0% | 100.0% | +0.954 | +1.682 | +2.735 | -0.318 | -0.561 | -0.912 |
| limit off, weight 0.90 | 100.0% | 100.0% | 100.0% | +1.366 | +2.291 | +3.493 | -0.455 | -0.764 | -1.164 |

### Fabricated matches, `Config()`

| Setting | counted, 10 matches | counted, 20 matches | counted, 40 matches | gain, 10 matches | gain, 20 matches | gain, 40 matches | others, 10 matches | others, 20 matches | others, 40 matches |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| present | 100.0% | 60.0% | 32.5% | +0.139 | +0.145 | +0.150 | -0.046 | -0.048 | -0.050 |
| weight 0.10 | 100.0% | 60.0% | 32.5% | +0.036 | +0.037 | +0.038 | -0.012 | -0.012 | -0.013 |
| weight 0.20 | 100.0% | 60.0% | 32.5% | +0.070 | +0.074 | +0.076 | -0.023 | -0.025 | -0.025 |
| weight 0.30 | 100.0% | 60.0% | 32.5% | +0.105 | +0.110 | +0.113 | -0.035 | -0.037 | -0.038 |
| weight 0.50 | 100.0% | 60.0% | 32.5% | +0.173 | +0.181 | +0.186 | -0.058 | -0.060 | -0.062 |
| weight 0.60 | 100.0% | 60.0% | 32.5% | +0.207 | +0.216 | +0.222 | -0.069 | -0.072 | -0.074 |
| weight 0.75 | 100.0% | 60.0% | 32.5% | +0.258 | +0.269 | +0.276 | -0.086 | -0.090 | -0.092 |
| weight 0.90 | 100.0% | 60.0% | 32.5% | +0.308 | +0.321 | +0.330 | -0.103 | -0.107 | -0.110 |
| weight 1.00 | 100.0% | 60.0% | 32.5% | +0.341 | +0.355 | +0.365 | -0.114 | -0.118 | -0.122 |
| all weights as at 0.20 | 100.0% | 60.0% | 32.5% | +0.099 | +0.104 | +0.107 | -0.033 | -0.035 | -0.036 |
| all weights as at 0.60 | 100.0% | 60.0% | 32.5% | +0.179 | +0.187 | +0.192 | -0.060 | -0.062 | -0.064 |
| all weights as at 0.90 | 100.0% | 60.0% | 32.5% | +0.239 | +0.249 | +0.256 | -0.080 | -0.083 | -0.085 |
| limit off | 100.0% | 100.0% | 100.0% | +0.257 | +0.490 | +0.929 | -0.086 | -0.163 | -0.310 |
| factor 1 | 100.0% | 60.0% | 32.5% | +0.257 | +0.303 | +0.336 | -0.086 | -0.101 | -0.112 |
| factor 1, at most 8 | 100.0% | 100.0% | 62.5% | +0.257 | +0.490 | +0.612 | -0.086 | -0.163 | -0.204 |
| factor 0.75, no maximum | 100.0% | 100.0% | 100.0% | +0.190 | +0.260 | +0.300 | -0.063 | -0.087 | -0.100 |
| factor 0.5, no maximum | 100.0% | 100.0% | 100.0% | +0.139 | +0.153 | +0.155 | -0.046 | -0.051 | -0.052 |
| at most 2 | 60.0% | 30.0% | 17.5% | +0.116 | +0.116 | +0.134 | -0.039 | -0.039 | -0.045 |
| window 30 days | 100.0% | 85.0% | 85.0% | +0.139 | +0.162 | +0.223 | -0.046 | -0.054 | -0.074 |
| limit off, weight 0.10 | 100.0% | 100.0% | 100.0% | +0.067 | +0.133 | +0.271 | -0.022 | -0.044 | -0.090 |
| limit off, weight 0.20 | 100.0% | 100.0% | 100.0% | +0.131 | +0.253 | +0.495 | -0.044 | -0.084 | -0.165 |
| limit off, weight 0.60 | 100.0% | 100.0% | 100.0% | +0.380 | +0.714 | +1.315 | -0.127 | -0.238 | -0.438 |
| limit off, weight 0.90 | 100.0% | 100.0% | 100.0% | +0.560 | +1.030 | +1.820 | -0.187 | -0.343 | -0.607 |

## What was left out

- The weights of tournament, league and club matches were not varied on their own. In a simulation a match type is only a level of noise, so a grid for them would answer the same question again.
- A pool in which every match is self-reported has no world of its own. There, another self-reported weight changes the speed of all matches alike, as a control does.
- Nobody joins during the season, so the study says nothing about newcomers in an established league.

## Files

- `comparisons.csv`: every comparison, with its 95% interval, its corrected interval and its verdict (present minus setting, so a value above 0 favours the setting).
- `scores.csv`: every score of every setting, and its difference from the present one (present minus setting, so a value above 0 favours the setting). It also has the numbers of leagues with a settled match, of settled matches and of early ones.
- `best-settings.csv`: the best setting on the tuning leagues, and how many it was picked from.
- `calibrations.csv`: the fitted win calibration of every setting.
- `rating-error.csv`: the rating error of every setting at the end (present minus setting, so a value above 0 favours the setting).
- `noise.csv`: how noisy the self-reported entries of each world are, and how often the present repeat limit applied to them.
- `fabricated-gain.csv`: what fabricated matches gain under every setting.
