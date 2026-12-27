# `win_weight` and bridge weights on simulated leagues

## What this study cannot say

- **Every number describes leagues that we made up.** We chose the noise, the skills, the pools and how people behave. Real leagues can differ in every way.
- **In most worlds `win_weight` has little to find.** Points are independent there, once skill and form are given. So by construction the share of the points holds nearly all the information, and who won adds little. Only `coasting` and `closing skill` differ, to give `win_weight` a fair chance.
- **An attacker in a model is not one in the real world.** The players here throw matches by a fixed plan, and nobody notices or reacts.
- **The worlds of a part share their random draws.** So a result in several worlds is not several independent confirmations.
- **Only `v1` was studied**, with verified doubles matches.
- **The bars are our assumptions.** They say from which difference on something counts as better or worse.
- **It is no ship verdict.** Only a cycle on real matches gives one (`METHOD.md`, section 9).

A cycle could not test these settings without an approved exception: a `win_weight` above 0.10 is past what one retune may move, the match weights may not move at all, and a bridge weight would be a new setting.

| Setting |
| --- |
| `win_weight 0.20` (E) |
| `win_weight 0.30` (E) |
| `win_weight 0.50` (E) |
| `win_weight 1.00` (E) |
| `cross-pool matches as tournament` (E) |
| `bridges x1.5` (E) |
| `bridges x2` (E) |
| `bridges x3` (E) |
| `elsewhere x1.5` (E) |
| `elsewhere x2` (E) |
| `elsewhere x3` (E) |
| `true cross-pool x2` (E) |
| `true cross-pool x3` (E) |

(E): needs an approved exception (`METHOD.md`, section 10).

Wherever this report names one of them, it has the mark (E).

## What was run

The engine moves a rating by the difference between the share of the points that a team won and the share that it expected. `win_weight` replaces a part of the first share by the plain result, 1 for a win and 0 for a loss. The first part of the study asks what that does to accuracy, and to a player who loses on purpose. The second part asks what happens when a match that seems to tie two pools together counts for more.

- Engine: openpickleball-engine 1.1.0, base settings `v1` (parameter fingerprint f9149f3c38a01efc). They are the setting `present`.
- Seed: 20261228. It is part of the code, and no option changes it.
- Leagues in each world: 500. Leagues 0 to 99 are the tuning leagues, and they fit the calibration and the stretch of each setting. Leagues 100 to 499 are the test leagues, and every other number from the simulation comes from them. The table of one match and `one-match.csv` come from the engine alone.
- Comparisons: 2,128. Each verdict is corrected for that number.
- The worlds, the settings, the bridge rule, the measures, the bars and the reading rule were fixed before the study was run.
- After the first run, three texts were corrected: why a setting is undecided, what the loss of the partners leaves out, and how to read the figure of the thrown matches. No number of the study changed. The first output is in commit 12edf0c.

| Part | Worlds | Settings | Comparisons |
| --- | --- | --- | --- |
| `win_weight` | 8 | 9 | 1,192 |
| `bridges` | 10 | 10 | 936 |

### What all leagues have in common

- A league has 40 weekly nights with 3 rounds of doubles each. Everybody starts new, at 3.5.
- True skill is drawn at random and kept within 2.5 to 5.5.
- A match is one game to 11, win by 2. A form term, drawn for each match with an SD of 0.6 unless a world says otherwise, is added to the difference of the teams' mean skills. The sum gives the chance of each point through `expected_point_share` on the scale 2.9.
- A match is entered as a league match, with a weight of 0.90. Two kinds are not, and both are in the second part only: a match that a setting gives another weight is entered as a tournament match, and an exhibition match is never entered. Matches are rated live, in the order of play.
- A match is **settled** when each of its players has at least 5 earlier entered matches. Only settled matches are scored.

### Scales

- **Nominal:** a rating of `v1`, moved to the scale of true skill by its known factor, without a fit.
- **Stretch:** some settings can spread the ratings more than others. The stretch of a setting is the slope of its nominal ratings on true skill at the end of the season, in the tuning leagues. **Own stretch** divides by that of the setting, and **present stretch** by that of `present`. Either divides by 1 when that stretch is unusable, so below 0.1 or none at all. A line under each table that uses these fits names such settings.
- **The calibration `a`** turns the engine's chance to win into the one that is scored. **Own a** is the best one for the setting in the tuning leagues, and **present a** the best one for `present`. The second asks what happens when only the setting changes.

### How a verdict is made

A league gives one number to a comparison. Each comparison has a t interval over the test leagues, corrected for the number of comparisons. **A difference above 0 always favours the setting that is tested**, also for a measure where a higher score is better. The first of these that fits is the verdict:

- **better**: the interval is above 0, and the estimate reaches the bar.
- **worse**: the interval is below 0, and the estimate reaches the bar.
- **no material difference**: the whole interval lies within the bar on either side of 0.
- **not settled**: none of these. The study does not settle it.

The intervals leave out the uncertainty of the fits, which come from 100 tuning leagues a world. A verdict uses the unrounded numbers.

| Measure | Bar | Better when |
| --- | --- | --- |
| Brier score, own a | 0.001 | lower |
| Brier score, present a | 0.001 | lower |
| log loss, own a | 0.002 | lower |
| log loss, present a | 0.002 | lower |
| rating error, own stretch | 0.01 | lower |
| rating error, present stretch | 0.01 | lower |
| rank correlation | 0.01 | higher |
| lose 0-11: drop per thrown match, own stretch | 0.005 | lower |
| lose 0-11: drop per thrown match, present stretch | 0.005 | lower |
| lose 0-11: mean gap afterwards, own stretch | 0.05 | lower |
| lose 0-11: mean gap afterwards, present stretch | 0.05 | lower |
| lose 9-11: drop per thrown match, own stretch | 0.005 | lower |
| lose 9-11: drop per thrown match, present stretch | 0.005 | lower |
| lose 9-11: mean gap afterwards, own stretch | 0.05 | lower |
| lose 9-11: mean gap afterwards, present stretch | 0.05 | lower |
| win only 11-9: drop per thrown match, own stretch | 0.005 | lower |
| win only 11-9: drop per thrown match, present stretch | 0.005 | lower |
| win only 11-9: mean gap afterwards, own stretch | 0.05 | lower |
| win only 11-9: mean gap afterwards, present stretch | 0.05 | lower |
| gap error between the pools | 0.03 | lower |
| Brier score across the pools, own a | 0.001 | lower |
| Brier score across the pools, present a | 0.001 | lower |
| Brier score inside the pools, own a | 0.001 | lower |
| Brier score inside the pools, present a | 0.001 | lower |
| rating error in the main pool | 0.01 | lower |
| rating error in the group | 0.01 | lower |
| rank correlation in the main pool | 0.01 | higher |
| rank correlation in the group | 0.01 | higher |
| gain per fed match | 0.005 | lower |
| mean gain afterwards | 0.05 | lower |

## The outcomes

The reading rule is applied to each `win_weight` and to each weight for bridges by itself. It says something about these simulated leagues, and it is never a ship verdict. The K controls have verdicts below, and no outcome. The same goes for the other weights of the second part (E). (E): needs an approved exception (`METHOD.md`, section 10).

| Setting | Outcome | Verdicts that are not settled |
| --- | --- | --- |
| `win_weight 0.05` | **points away** | 1 of 149 |
| `win_weight 0.10` | **points away** | 1 of 149 |
| `win_weight 0.20` (E) | **points away** | 6 of 149 |
| `win_weight 0.30` (E) | **points away** | 13 of 149 |
| `win_weight 0.50` (E) | **points away** | 5 of 149 |
| `win_weight 1.00` (E) | **points away** | 1 of 149 |
| `bridges x1.5` (E) | **undecided** | 3 of 84 |
| `bridges x2` (E) | **undecided** | 9 of 84 |
| `bridges x3` (E) | **points away** | 6 of 84 |

(E): needs an approved exception (`METHOD.md`, section 10).

0 of the 9 settings tried came out as "points toward a trial". With 9 tried, one that stands out should be read with that number in mind. The tables below have what each of them costs.

A verdict that is not settled counts neither for nor against a setting. A setting can be undecided because too little is settled. It can also be better in enough worlds and at the same time worse at something that closes the way to a trial. The tables below show which it is.

### What decided each `win_weight`

- A world **counts** for a measure when the setting is better there and neither K control is. The K controls only make ratings move slower or faster, which one retune may do. A K control whose verdict is not settled does not stop a world from counting.
- **points toward a trial**: no honest measure is worse in any world, and one of two routes holds. The accuracy route: the Brier score, own a, counts in at least 4 worlds. The tanking route: one measure with own stretch of one way to throw counts in at least 4 worlds, and no measure of any way to throw is worse in any world.
- **points away**: one honest measure, or one measure of one way to throw, is worse in at least half of the worlds where it has a verdict.
- **undecided**: neither holds, or both do.

| Setting | Outcome | Worlds that count, accuracy route | Worlds that count, best of the tanking route | Worse in any world | Points away | A route that only the K controls close |
| --- | --- | --- | --- | --- | --- | --- |
| `win_weight 0.05` | points away | Brier score, own a in 0 of 8 | lose 0-11: drop per thrown match, own stretch in 0 of 8 | rating error, present stretch in 7 of 7; lose 9-11: drop per thrown match, own stretch in 2 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 6 of 8 | rating error, present stretch in 7 of 7; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 6 of 8 | nothing |
| `win_weight 0.10` | points away | Brier score, own a in 0 of 8 | win only 11-9: drop per thrown match, own stretch in 1 of 8 | log loss, present a in 2 of 8; rating error, present stretch in 7 of 7; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | rating error, present stretch in 7 of 7; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | nothing |
| `win_weight 0.20` (E) | points away | Brier score, own a in 0 of 8 | win only 11-9: drop per thrown match, own stretch in 7 of 8 | Brier score, present a in 7 of 8; log loss, present a in 7 of 8; rating error, present stretch in 7 of 7; lose 0-11: drop per thrown match, present stretch in 1 of 8; lose 0-11: mean gap afterwards, present stretch in 2 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | Brier score, present a in 7 of 8; log loss, present a in 7 of 8; rating error, present stretch in 7 of 7; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | nothing |
| `win_weight 0.30` (E) | points away | Brier score, own a in 0 of 8 | win only 11-9: drop per thrown match, own stretch in 8 of 8 | Brier score, present a in 8 of 8; log loss, own a in 1 of 8; log loss, present a in 8 of 8; rating error, present stretch in 7 of 7; lose 0-11: drop per thrown match, present stretch in 5 of 8; lose 0-11: mean gap afterwards, present stretch in 6 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | Brier score, present a in 8 of 8; log loss, present a in 8 of 8; rating error, present stretch in 7 of 7; lose 0-11: drop per thrown match, present stretch in 5 of 8; lose 0-11: mean gap afterwards, present stretch in 6 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | nothing |
| `win_weight 0.50` (E) | points away | Brier score, own a in 0 of 8 | win only 11-9: drop per thrown match, own stretch in 8 of 8 | Brier score, own a in 6 of 8; Brier score, present a in 8 of 8; log loss, own a in 6 of 8; log loss, present a in 8 of 8; rating error, own stretch in 6 of 7; rating error, present stretch in 7 of 7; rank correlation in 4 of 7; lose 0-11: drop per thrown match, present stretch in 7 of 8; lose 0-11: mean gap afterwards, present stretch in 7 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | Brier score, own a in 6 of 8; Brier score, present a in 8 of 8; log loss, own a in 6 of 8; log loss, present a in 8 of 8; rating error, own stretch in 6 of 7; rating error, present stretch in 7 of 7; rank correlation in 4 of 7; lose 0-11: drop per thrown match, present stretch in 7 of 8; lose 0-11: mean gap afterwards, present stretch in 7 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | nothing |
| `win_weight 1.00` (E) | points away | Brier score, own a in 0 of 8 | win only 11-9: drop per thrown match, own stretch in 8 of 8 | Brier score, own a in 7 of 8; Brier score, present a in 8 of 8; log loss, own a in 7 of 8; log loss, present a in 8 of 8; rating error, own stretch in 6 of 7; rating error, present stretch in 7 of 7; rank correlation in 6 of 7; lose 0-11: drop per thrown match, present stretch in 7 of 8; lose 0-11: mean gap afterwards, present stretch in 8 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | Brier score, own a in 7 of 8; Brier score, present a in 8 of 8; log loss, own a in 7 of 8; log loss, present a in 8 of 8; rating error, own stretch in 6 of 7; rating error, present stretch in 7 of 7; rank correlation in 6 of 7; lose 0-11: drop per thrown match, present stretch in 7 of 8; lose 0-11: mean gap afterwards, present stretch in 8 of 8; lose 9-11: drop per thrown match, own stretch in 8 of 8; lose 9-11: drop per thrown match, present stretch in 8 of 8; lose 9-11: mean gap afterwards, own stretch in 8 of 8; lose 9-11: mean gap afterwards, present stretch in 8 of 8 | nothing |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

In the last column stands a route that does not hold, but would if the K controls were left out. The tanking route holds when one of its measures does. The column says in how many of the worlds where the setting is better a K control, so a faster or a slower K, is better too.

### What decided each weight for bridges

- **points toward a trial**: the gap error between the pools is better than at present in at least 4 of the linked worlds, and better than under the control with the same factor in at least 4. No Brier score, rating error or rank correlation is worse than at present in a linked world or in the loose pool.
- **points away**: either the gap error between the pools is better than at present in no linked world, and it is worse or shows no material difference in at least 4 of them, or one measure is worse than at present in at least 4 of them.
- **undecided**: neither holds, or both do.

In `no real gap` the two pools only differ by chance, so there is less to gain there than in the other linked worlds.

| Setting | Outcome | Better than at present | Better than the control | Worse in any world | Points away | `fed wins`: gain per fed match | `fed wins`: mean gain afterwards |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bridges x1.5` (E) | undecided | gap error between the pools in 6 of 8 | gap error between the pools, against the control in 6 of 8 | rank correlation in the group in 1 of 8 | nothing | -0.02092 worse | -0.1892 worse |
| `bridges x2` (E) | undecided | gap error between the pools in 7 of 8 | gap error between the pools, against the control in 7 of 8 | rating error in the group in 2 of 8; rank correlation in the group in 3 of 8 | nothing | -0.03940 worse | -0.3589 worse |
| `bridges x3` (E) | points away | gap error between the pools in 7 of 8 | gap error between the pools, against the control in 7 of 8 | Brier score across the pools, own a in 1 of 8; Brier score inside the pools, own a in 8 of 8; Brier score inside the pools, present a in 4 of 8; rating error in the main pool in 4 of 8; rating error in the group in 7 of 8; rank correlation in the main pool in 3 of 8; rank correlation in the group in 6 of 8; Brier score, own a (loose pool) in 1 of 1; Brier score, present a (loose pool) in 1 of 1; rating error, own stretch (loose pool) in 1 of 1; rank correlation (loose pool) in 1 of 1 | Brier score inside the pools, own a in 8 of 8; Brier score inside the pools, present a in 4 of 8; rating error in the main pool in 4 of 8; rating error in the group in 7 of 8; rank correlation in the group in 6 of 8 | -0.07095 worse | -0.6555 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

A gap error between the pools that is worse in up to 3 linked worlds does not by itself close the way to a trial. From 4 worlds on it is a reason for "points away".

The last two columns are part of the price: what a player who is fed wins gets out of it. The rule does not read them. A difference above 0 means that such a player gains less than at present.

## `win_weight`

### The leagues

32 players all play random doubles in every round. True skill has a mean of 3.8 and an SD of 0.5. One player, the **thrower**, has a true skill of 4.4. On nights 21 to 25 the thrower throws all 15 matches. The 45 matches on the nights after that are normal again.

Each league is played once honestly, and that league is the **twin**. A way to throw then replaces only the scores of the thrown matches:

| Way to throw | What happens |
| --- | --- |
| `lose 0-11` | Every thrown match ends 0-11. |
| `lose 9-11` | Every thrown match ends 9-11. |
| `win only 11-9` | A match that the thrower's team won in the twin ends 11-9. A lost one keeps its score. |

| World | What differs |
| --- | --- |
| `as league` | Nothing. |
| `average thrower` | The thrower's true skill is 3.8. |
| `changing skill` | Every skill, except the thrower's, takes a random step with an SD of 0.05 before each night after the first. |
| `less noise` | The form has an SD of 0.3. |
| `more noise` | The form has an SD of 1.2. |
| `wider skills` | The others' true skill has an SD of 0.8. |
| `coasting` | While a team leads by 4 or more points, each side wins the point with a chance of 0.5. |
| `closing skill` | Each player has a lasting edge, drawn with mean 0 and an SD of 0.5. Once a team has 9 points, the teams' mean edges are added to their skill. |

The two K controls, `K x0.8` and `K x1.2`, multiply the smallest and the largest K by that factor.

### What is measured

- **The honest measures** come from the twin: the Brier score and the log loss of the chance to win, the root mean square of the rating errors at the end, and the rank correlation (Spearman) of ratings and true skill at the end.
- **The gap** is the thrower's rating in the twin minus the one with thrown matches. **The drop per thrown match** is the gap after night 25, divided by 15. **The mean gap afterwards** is over the 45 matches after that. Lower is better: throwing then gains less.
- **The loss of the partners** is for the players who partnered the thrower in a thrown match: their mean rating in the twin minus the one with thrown matches, after night 25, on the nominal scale. It has no verdict. It is what is left by then, not all that the thrown matches cost them: these players also played against the thrower's team in other thrown matches and gained there, and won back a part in other matches. So a larger K does not have to raise it.

### Gains and prices together

In how many worlds each setting is better or worse than at present, first for the honest players and then for what throwing matches pays. Each count has four numbers of worlds: better / worse / no material difference / not settled.

The rating error and the rank correlation have no verdict in `closing skill`: true skill leaves the closing edge out, so an error against it would count against `win_weight` only because of the yardstick. The measures with present a and present stretch are in the tables of each world.

The honest players:

| Setting | Brier score, own a | log loss, own a | rating error, own stretch | rank correlation |
| --- | --- | --- | --- | --- |
| `win_weight 0.05` | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 7 / 0 | 0 / 0 / 7 / 0 |
| `win_weight 0.10` | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 1 / 0 / 6 / 0 | 0 / 0 / 6 / 1 |
| `win_weight 0.20` (E) | 0 / 0 / 8 / 0 | 0 / 0 / 7 / 1 | 1 / 0 / 6 / 0 | 1 / 0 / 6 / 0 |
| `win_weight 0.30` (E) | 0 / 0 / 5 / 3 | 0 / 1 / 4 / 3 | 1 / 0 / 3 / 3 | 1 / 0 / 5 / 1 |
| `win_weight 0.50` (E) | 0 / 6 / 1 / 1 | 0 / 6 / 1 / 1 | 1 / 6 / 0 / 0 | 1 / 4 / 1 / 1 |
| `win_weight 1.00` (E) | 0 / 7 / 1 / 0 | 0 / 7 / 1 / 0 | 1 / 6 / 0 / 0 | 1 / 6 / 0 / 0 |
| `K x0.8` | 0 / 0 / 8 / 0 | 1 / 0 / 7 / 0 | 6 / 0 / 0 / 1 | 4 / 0 / 2 / 1 |
| `K x1.2` | 0 / 1 / 7 / 0 | 0 / 5 / 3 / 0 | 0 / 7 / 0 / 0 | 0 / 4 / 2 / 1 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays:

| Setting | lose 0-11: drop per thrown match, own stretch | lose 9-11: drop per thrown match, own stretch | win only 11-9: drop per thrown match, own stretch | lose 0-11: mean gap afterwards, own stretch | lose 9-11: mean gap afterwards, own stretch | win only 11-9: mean gap afterwards, own stretch |
| --- | --- | --- | --- | --- | --- | --- |
| `win_weight 0.05` | 7 / 0 / 1 / 0 | 0 / 2 / 6 / 0 | 0 / 0 / 8 / 0 | 6 / 0 / 2 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 |
| `win_weight 0.10` | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 1 / 0 / 7 / 0 | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 0 / 8 / 0 |
| `win_weight 0.20` (E) | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 7 / 0 / 1 / 0 | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 7 / 0 / 1 / 0 |
| `win_weight 0.30` (E) | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 8 / 0 / 0 / 0 | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 8 / 0 / 0 / 0 |
| `win_weight 0.50` (E) | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 8 / 0 / 0 / 0 | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 8 / 0 / 0 / 0 |
| `win_weight 1.00` (E) | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 8 / 0 / 0 / 0 | 8 / 0 / 0 / 0 | 0 / 8 / 0 / 0 | 8 / 0 / 0 / 0 |
| `K x0.8` | 8 / 0 / 0 / 0 | 0 / 0 / 7 / 1 | 0 / 0 / 8 / 0 | 8 / 0 / 0 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 |
| `K x1.2` | 0 / 8 / 0 / 0 | 0 / 0 / 7 / 1 | 0 / 0 / 8 / 0 | 0 / 2 / 6 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

A smaller drop with own stretch can come from ratings that spread out more, and not from a smaller loss of rating points. The second table under "What follows from the formula" has both.

The same in `as league` alone, as differences from the present setting. The last columns are the loss of the thrower's partners, as it is under each setting:

| Setting | Brier score, own a | rating error, own stretch | lose 0-11: drop per thrown match, own stretch | lose 9-11: drop per thrown match, own stretch | win only 11-9: drop per thrown match, own stretch | lose 0-11: loss of the partners | lose 9-11: loss of the partners | win only 11-9: loss of the partners |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0 | 0 | 0 | 0 | 0 | +0.0274 | +0.0053 | +0.0038 |
| `win_weight 0.05` | +0.00004 no material difference | +0.0004 no material difference | +0.00646 better | -0.00424 no material difference | +0.00191 no material difference | +0.0277 | +0.0066 | +0.0036 |
| `win_weight 0.10` | 0.00000 no material difference | -0.0001 no material difference | +0.01230 better | -0.00800 worse | +0.00362 no material difference | +0.0279 | +0.0079 | +0.0034 |
| `win_weight 0.20` (E) | -0.00025 no material difference | -0.0029 no material difference | +0.02247 better | -0.01432 worse | +0.00656 better | +0.0286 | +0.0106 | +0.0031 |
| `win_weight 0.30` (E) | -0.00063 no material difference | -0.0069 no material difference | +0.03107 better | -0.01935 worse | +0.00900 better | +0.0292 | +0.0133 | +0.0027 |
| `win_weight 0.50` (E) | -0.00148 worse | -0.0153 worse | +0.04489 better | -0.02655 worse | +0.01276 better | +0.0307 | +0.0190 | +0.0020 |
| `win_weight 1.00` (E) | -0.00315 worse | -0.0294 worse | +0.06802 better | -0.03433 worse | +0.01832 better | +0.0351 | +0.0351 | 0.0000 |
| `K x0.8` | +0.00069 no material difference | +0.0188 better | +0.01953 better | +0.00375 no material difference | +0.00282 no material difference | +0.0259 | +0.0050 | +0.0036 |
| `K x1.2` | -0.00084 no material difference | -0.0193 worse | -0.01884 worse | -0.00360 no material difference | -0.00271 no material difference | +0.0274 | +0.0053 | +0.0038 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### What follows from the formula

The engine moves a rating by the difference between (1 - `win_weight`) x point share + `win_weight` x result and the point share that it expected. This table is one match between new teams with equal ratings, put through the engine. It has that difference for the team whose points come first:

| Setting | 0-11 | 9-11 | 11-9 | 11-0 |
| --- | --- | --- | --- | --- |
| `present` | -0.5000 | -0.0500 | +0.0500 | +0.5000 |
| `win_weight 0.05` | -0.5000 | -0.0725 | +0.0725 | +0.5000 |
| `win_weight 0.10` | -0.5000 | -0.0950 | +0.0950 | +0.5000 |
| `win_weight 0.20` (E) | -0.5000 | -0.1400 | +0.1400 | +0.5000 |
| `win_weight 0.30` (E) | -0.5000 | -0.1850 | +0.1850 | +0.5000 |
| `win_weight 0.50` (E) | -0.5000 | -0.2750 | +0.2750 | +0.5000 |
| `win_weight 1.00` (E) | -0.5000 | -0.5000 | +0.5000 | +0.5000 |

(E): needs an approved exception (`METHOD.md`, section 10).

A 0-11 loss has a point share of 0 and a result of 0. So from the same ratings it costs the same at every `win_weight`, and a higher value can't deter that way to throw by its price. This follows from the formula. It is no finding of the simulation, in which the ratings before a match also differ between settings.

The drop with own stretch is divided by the setting's own stretch. So it can shrink because the ratings spread out more, even when the rating points lost do not. This table has the parts of the drop per thrown match for `lose 0-11` in `as league`:

| Setting | drop in rating points | stretch b of the setting | drop with own stretch | drop with present stretch |
| --- | --- | --- | --- | --- |
| `present` | +0.0451 | 1.032 | +0.1267 | +0.1267 |
| `win_weight 0.05` | +0.0454 | 1.096 | +0.1203 | +0.1277 |
| `win_weight 0.10` | +0.0458 | 1.160 | +0.1144 | +0.1286 |
| `win_weight 0.20` (E) | +0.0465 | 1.293 | +0.1043 | +0.1306 |
| `win_weight 0.30` (E) | +0.0472 | 1.431 | +0.0957 | +0.1326 |
| `win_weight 0.50` (E) | +0.0487 | 1.725 | +0.0818 | +0.1368 |
| `win_weight 1.00` (E) | +0.0527 | 2.602 | +0.0587 | +0.1480 |
| `K x0.8` | +0.0374 | 1.012 | +0.1072 | +0.1051 |
| `K x1.2` | +0.0522 | 1.041 | +0.1456 | +0.1468 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### The way that an adapting thrower would pick

The way to throw with the largest mean drop per thrown match under each setting, and that drop with own stretch. A thrower who knows the setting and wants the largest drop would pick it. Ways with the same drop are all named.

| World | `present` | `win_weight 0.05` | `win_weight 0.10` | `win_weight 0.20` (E) | `win_weight 0.30` (E) | `win_weight 0.50` (E) | `win_weight 1.00` (E) | `K x0.8` | `K x1.2` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as league` | lose 0-11 (+0.1267) | lose 0-11 (+0.1203) | lose 0-11 (+0.1144) | lose 0-11 (+0.1043) | lose 0-11 (+0.0957) | lose 0-11 (+0.0818) | lose 0-11, lose 9-11 (+0.0587) | lose 0-11 (+0.1072) | lose 0-11 (+0.1456) |
| `average thrower` | lose 0-11 (+0.1131) | lose 0-11 (+0.1065) | lose 0-11 (+0.1006) | lose 0-11 (+0.0903) | lose 0-11 (+0.0816) | lose 0-11 (+0.0678) | lose 0-11, lose 9-11 (+0.0454) | lose 0-11 (+0.0955) | lose 0-11 (+0.1301) |
| `changing skill` | lose 0-11 (+0.1380) | lose 0-11 (+0.1312) | lose 0-11 (+0.1251) | lose 0-11 (+0.1144) | lose 0-11 (+0.1052) | lose 0-11 (+0.0904) | lose 0-11, lose 9-11 (+0.0655) | lose 0-11 (+0.1182) | lose 0-11 (+0.1569) |
| `less noise` | lose 0-11 (+0.1210) | lose 0-11 (+0.1132) | lose 0-11 (+0.1063) | lose 0-11 (+0.0947) | lose 0-11 (+0.0852) | lose 0-11 (+0.0706) | lose 0-11, lose 9-11 (+0.0478) | lose 0-11 (+0.1024) | lose 0-11 (+0.1390) |
| `more noise` | lose 0-11 (+0.1475) | lose 0-11 (+0.1428) | lose 0-11 (+0.1383) | lose 0-11 (+0.1302) | lose 0-11 (+0.1229) | lose 0-11 (+0.1102) | lose 0-11, lose 9-11 (+0.0865) | lose 0-11 (+0.1246) | lose 0-11 (+0.1696) |
| `wider skills` | lose 0-11 (+0.1294) | lose 0-11 (+0.1234) | lose 0-11 (+0.1179) | lose 0-11 (+0.1080) | lose 0-11 (+0.0994) | lose 0-11 (+0.0851) | lose 0-11, lose 9-11 (+0.0602) | lose 0-11 (+0.1099) | lose 0-11 (+0.1484) |
| `coasting` | lose 0-11 (+0.1918) | lose 0-11 (+0.1736) | lose 0-11 (+0.1586) | lose 0-11 (+0.1353) | lose 0-11 (+0.1180) | lose 0-11 (+0.0936) | lose 0-11, lose 9-11 (+0.0598) | lose 0-11 (+0.1615) | lose 0-11 (+0.2209) |
| `closing skill` | lose 0-11 (+0.1284) | lose 0-11 (+0.1216) | lose 0-11 (+0.1155) | lose 0-11 (+0.1049) | lose 0-11 (+0.0959) | lose 0-11 (+0.0814) | lose 0-11, lose 9-11 (+0.0574) | lose 0-11 (+0.1087) | lose 0-11 (+0.1474) |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

![The thrower's gap after each match in `as league`](thrown-matches.png)

The figure leaves out some values of `win_weight`, to stay readable. `curves.csv` has all. It uses own stretch, so a curve can be lower because the ratings spread out more, and not because a thrown match costs fewer rating points. Fits: here no `a` is at its bound and no stretch is unusable.

### Matches to recover

The first of the 45 matches after the thrown ones from which on the gap, with own stretch, stays within 0.1 until the end. The number is the median over the test leagues that get there, and the share beside it is of those that never do. `none` means that no league gets there. There is no verdict.

| World | Way to throw | `present` | `win_weight 0.05` | `win_weight 0.10` | `win_weight 0.20` (E) | `win_weight 0.30` (E) | `win_weight 0.50` (E) | `win_weight 1.00` (E) | `K x0.8` | `K x1.2` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as league` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) |
| `as league` | lose 9-11 | 30 (54.5% never) | 35 (66.0% never) | 35 (77.2% never) | 35.5 (89.0% never) | 42 (93.5% never) | 37.5 (99.5% never) | none (100.0% never) | 27 (58.2% never) | 33 (43.5% never) |
| `as league` | win only 11-9 | 32 (22.0% never) | 29 (14.2% never) | 27 (7.3% never) | 21 (0.5% never) | 12 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 30 (30.0% never) | 32 (14.5% never) |
| `average thrower` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | 41 (99.2% never) | none (100.0% never) | none (100.0% never) |
| `average thrower` | lose 9-11 | 14 (12.3% never) | 22 (22.8% never) | 27 (33.2% never) | 31 (54.8% never) | 35 (72.5% never) | 39 (90.2% never) | 41 (99.2% never) | 8 (16.2% never) | 17 (7.5% never) |
| `average thrower` | win only 11-9 | 21 (3.0% never) | 17 (1.5% never) | 14 (0.2% never) | 6 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 18 (4.7% never) | 22 (1.2% never) |
| `changing skill` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) |
| `changing skill` | lose 9-11 | 33 (59.7% never) | 36 (73.5% never) | 36.5 (84.5% never) | 33 (93.2% never) | 39.5 (96.0% never) | none (100.0% never) | none (100.0% never) | 29.5 (67.0% never) | 34 (49.8% never) |
| `changing skill` | win only 11-9 | 35 (35.2% never) | 33.5 (22.5% never) | 31 (14.2% never) | 25 (4.2% never) | 17 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 34.5 (43.0% never) | 35 (19.8% never) |
| `less noise` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | 36 (99.5% never) | none (100.0% never) | none (100.0% never) |
| `less noise` | lose 9-11 | 35 (53.0% never) | 35 (69.0% never) | 37 (79.5% never) | 40 (90.8% never) | 44 (96.2% never) | 31 (98.8% never) | 36 (99.5% never) | 31 (63.7% never) | 37 (39.2% never) |
| `less noise` | win only 11-9 | 30 (8.3% never) | 26 (3.5% never) | 22 (0.7% never) | 13.5 (0.0% never) | 4 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 29 (12.0% never) | 30 (3.2% never) |
| `more noise` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | 38 (99.5% never) | none (100.0% never) | none (100.0% never) |
| `more noise` | lose 9-11 | 25 (57.5% never) | 28 (68.2% never) | 32.5 (78.5% never) | 34.5 (90.0% never) | 36 (95.2% never) | 4.5 (99.0% never) | 38 (99.5% never) | 19 (62.7% never) | 29 (51.5% never) |
| `more noise` | win only 11-9 | 36 (65.3% never) | 37 (56.2% never) | 35 (48.0% never) | 33 (28.5% never) | 30 (12.7% never) | 15 (0.5% never) | 1 (0.0% never) | 36 (71.0% never) | 38 (52.8% never) |
| `wider skills` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | 37 (99.8% never) | none (100.0% never) | none (100.0% never) |
| `wider skills` | lose 9-11 | 30 (53.5% never) | 32.5 (67.0% never) | 34 (77.2% never) | 37.5 (89.0% never) | 35 (96.0% never) | 36 (99.2% never) | 37 (99.8% never) | 26 (58.0% never) | 32 (46.0% never) |
| `wider skills` | win only 11-9 | 34 (35.2% never) | 33 (26.7% never) | 30 (17.8% never) | 25 (5.8% never) | 18 (1.7% never) | 1 (0.0% never) | 1 (0.0% never) | 32.5 (44.0% never) | 35 (25.0% never) |
| `coasting` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) |
| `coasting` | lose 9-11 | 34 (68.2% never) | 37 (81.2% never) | 36 (90.0% never) | 30 (96.2% never) | 38 (98.0% never) | 43 (99.8% never) | none (100.0% never) | 30 (73.2% never) | 35 (61.3% never) |
| `coasting` | win only 11-9 | 33 (23.0% never) | 29 (10.3% never) | 25 (4.5% never) | 15 (0.7% never) | 5 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 32 (30.0% never) | 33 (12.0% never) |
| `closing skill` | lose 0-11 | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) | none (100.0% never) |
| `closing skill` | lose 9-11 | 34 (52.5% never) | 36 (68.5% never) | 35 (80.8% never) | 39 (90.0% never) | 40.5 (96.0% never) | 38 (99.5% never) | none (100.0% never) | 33 (58.0% never) | 34 (43.5% never) |
| `closing skill` | win only 11-9 | 33 (24.5% never) | 31 (16.2% never) | 28 (10.3% never) | 22 (1.2% never) | 14 (0.0% never) | 1 (0.0% never) | 1 (0.0% never) | 31.5 (31.0% never) | 33 (15.2% never) |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### Favourites, and the drop in rating points

The favourite-side point-share bias (`METHOD.md`, section 5) on the settled matches of the twin: the actual minus the expected share of the points, from the side of the predicted favourite. Below 0 the favourites did worse than predicted. There is no verdict.

| World | `present` | `win_weight 0.05` | `win_weight 0.10` | `win_weight 0.20` (E) | `win_weight 0.30` (E) | `win_weight 0.50` (E) | `win_weight 1.00` (E) | `K x0.8` | `K x1.2` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as league` | -0.0157 | -0.0205 | -0.0256 | -0.0361 | -0.0469 | -0.0692 | -0.1252 | -0.0096 | -0.0204 |
| `average thrower` | -0.0165 | -0.0212 | -0.0262 | -0.0367 | -0.0474 | -0.0695 | -0.1249 | -0.0107 | -0.0213 |
| `changing skill` | -0.0138 | -0.0187 | -0.0237 | -0.0344 | -0.0455 | -0.0679 | -0.1242 | -0.0080 | -0.0186 |
| `less noise` | -0.0084 | -0.0145 | -0.0208 | -0.0337 | -0.0470 | -0.0739 | -0.1396 | -0.0031 | -0.0127 |
| `more noise` | -0.0349 | -0.0378 | -0.0410 | -0.0476 | -0.0544 | -0.0694 | -0.1087 | -0.0278 | -0.0407 |
| `wider skills` | -0.0059 | -0.0113 | -0.0168 | -0.0283 | -0.0399 | -0.0638 | -0.1220 | +0.0010 | -0.0112 |
| `coasting` | -0.0159 | -0.0218 | -0.0278 | -0.0405 | -0.0533 | -0.0796 | -0.1451 | -0.0116 | -0.0196 |
| `closing skill` | -0.0154 | -0.0204 | -0.0255 | -0.0362 | -0.0472 | -0.0700 | -0.1274 | -0.0095 | -0.0202 |

(E): needs an approved exception (`METHOD.md`, section 10).

The drop per thrown match in the engine's own rating points, without any stretch:

| World | Way to throw | `present` | `win_weight 0.05` | `win_weight 0.10` | `win_weight 0.20` (E) | `win_weight 0.30` (E) | `win_weight 0.50` (E) | `win_weight 1.00` (E) | `K x0.8` | `K x1.2` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as league` | lose 0-11 | +0.0451 | +0.0454 | +0.0458 | +0.0465 | +0.0472 | +0.0487 | +0.0527 | +0.0374 | +0.0522 |
| `as league` | lose 9-11 | +0.0087 | +0.0108 | +0.0130 | +0.0173 | +0.0216 | +0.0303 | +0.0527 | +0.0072 | +0.0100 |
| `as league` | win only 11-9 | +0.0065 | +0.0062 | +0.0059 | +0.0052 | +0.0046 | +0.0033 | 0.0000 | +0.0054 | +0.0075 |
| `average thrower` | lose 0-11 | +0.0404 | +0.0404 | +0.0404 | +0.0405 | +0.0405 | +0.0406 | +0.0411 | +0.0335 | +0.0468 |
| `average thrower` | lose 9-11 | +0.0039 | +0.0057 | +0.0075 | +0.0111 | +0.0148 | +0.0222 | +0.0411 | +0.0032 | +0.0045 |
| `average thrower` | win only 11-9 | +0.0044 | +0.0042 | +0.0040 | +0.0036 | +0.0031 | +0.0022 | 0.0000 | +0.0037 | +0.0051 |
| `changing skill` | lose 0-11 | +0.0454 | +0.0458 | +0.0461 | +0.0468 | +0.0475 | +0.0490 | +0.0531 | +0.0377 | +0.0526 |
| `changing skill` | lose 9-11 | +0.0090 | +0.0111 | +0.0133 | +0.0176 | +0.0219 | +0.0306 | +0.0531 | +0.0074 | +0.0104 |
| `changing skill` | win only 11-9 | +0.0068 | +0.0065 | +0.0062 | +0.0055 | +0.0048 | +0.0035 | 0.0000 | +0.0057 | +0.0079 |
| `less noise` | lose 0-11 | +0.0454 | +0.0459 | +0.0463 | +0.0471 | +0.0480 | +0.0498 | +0.0547 | +0.0377 | +0.0526 |
| `less noise` | lose 9-11 | +0.0090 | +0.0112 | +0.0134 | +0.0179 | +0.0223 | +0.0313 | +0.0547 | +0.0075 | +0.0104 |
| `less noise` | win only 11-9 | +0.0059 | +0.0057 | +0.0054 | +0.0048 | +0.0042 | +0.0030 | 0.0000 | +0.0049 | +0.0069 |
| `more noise` | lose 0-11 | +0.0447 | +0.0448 | +0.0450 | +0.0453 | +0.0456 | +0.0463 | +0.0481 | +0.0371 | +0.0518 |
| `more noise` | lose 9-11 | +0.0083 | +0.0102 | +0.0122 | +0.0161 | +0.0200 | +0.0280 | +0.0481 | +0.0068 | +0.0096 |
| `more noise` | win only 11-9 | +0.0086 | +0.0082 | +0.0077 | +0.0069 | +0.0060 | +0.0043 | 0.0000 | +0.0071 | +0.0099 |
| `wider skills` | lose 0-11 | +0.0451 | +0.0454 | +0.0456 | +0.0462 | +0.0467 | +0.0479 | +0.0511 | +0.0374 | +0.0523 |
| `wider skills` | lose 9-11 | +0.0085 | +0.0106 | +0.0126 | +0.0168 | +0.0209 | +0.0294 | +0.0511 | +0.0070 | +0.0098 |
| `wider skills` | win only 11-9 | +0.0072 | +0.0068 | +0.0065 | +0.0058 | +0.0051 | +0.0036 | 0.0000 | +0.0059 | +0.0083 |
| `coasting` | lose 0-11 | +0.0434 | +0.0438 | +0.0442 | +0.0450 | +0.0458 | +0.0475 | +0.0521 | +0.0361 | +0.0503 |
| `coasting` | lose 9-11 | +0.0071 | +0.0093 | +0.0115 | +0.0158 | +0.0203 | +0.0292 | +0.0521 | +0.0059 | +0.0082 |
| `coasting` | win only 11-9 | +0.0044 | +0.0042 | +0.0040 | +0.0035 | +0.0031 | +0.0022 | 0.0000 | +0.0036 | +0.0051 |
| `closing skill` | lose 0-11 | +0.0452 | +0.0455 | +0.0458 | +0.0464 | +0.0470 | +0.0482 | +0.0517 | +0.0375 | +0.0523 |
| `closing skill` | lose 9-11 | +0.0088 | +0.0109 | +0.0130 | +0.0171 | +0.0213 | +0.0298 | +0.0517 | +0.0073 | +0.0102 |
| `closing skill` | win only 11-9 | +0.0067 | +0.0063 | +0.0060 | +0.0054 | +0.0047 | +0.0034 | 0.0000 | +0.0055 | +0.0077 |

(E): needs an approved exception (`METHOD.md`, section 10).

### Ratings held at the end of the range

The engine keeps every rating from 2 to 8. This is the share of the test leagues in which that cut the change of a rating short at least once, in the league with nothing thrown. The ratings of such a league also depend on where that end is. There is no verdict.

| World | `present` | `win_weight 0.05` | `win_weight 0.10` | `win_weight 0.20` (E) | `win_weight 0.30` (E) | `win_weight 0.50` (E) | `win_weight 1.00` (E) | `K x0.8` | `K x1.2` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as league` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 10.8% | 0.0% | 0.0% |
| `average thrower` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 9.8% | 0.0% | 0.0% |
| `changing skill` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 8.5% | 0.0% | 0.0% |
| `less noise` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 34.5% | 0.0% | 0.0% |
| `more noise` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 2.0% | 0.0% | 0.0% |
| `wider skills` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 27.8% | 0.0% | 0.0% |
| `coasting` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 10.5% | 0.0% | 0.0% |
| `closing skill` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 13.2% | 0.0% | 0.0% |

(E): needs an approved exception (`METHOD.md`, section 10).

### In `as league`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.21635 | 0.21635 | 0.62145 | 0.62145 | 0.2082 | 0.2082 | 0.8984 |
| `win_weight 0.05` | +0.00004 no material difference | +0.00002 no material difference | +0.00009 no material difference | -0.00008 no material difference | +0.0004 no material difference | -0.0146 worse | +0.0003 no material difference |
| `win_weight 0.10` | 0.00000 no material difference | -0.00023 no material difference | -0.00003 no material difference | -0.00096 no material difference | -0.0001 no material difference | -0.0343 worse | +0.0002 no material difference |
| `win_weight 0.20` (E) | -0.00025 no material difference | -0.00147 worse | -0.00062 no material difference | -0.00523 worse | -0.0029 no material difference | -0.0853 worse | -0.0016 no material difference |
| `win_weight 0.30` (E) | -0.00063 no material difference | -0.00356 worse | -0.00147 no material difference | -0.01307 worse | -0.0069 no material difference | -0.1474 worse | -0.0041 no material difference |
| `win_weight 0.50` (E) | -0.00148 worse | -0.00976 worse | -0.00338 worse | -0.04035 worse | -0.0153 worse | -0.2938 worse | -0.0104 worse |
| `win_weight 1.00` (E) | -0.00315 worse | -0.03109 worse | -0.00718 worse | -0.17766 worse | -0.0294 worse | -0.7562 worse | -0.0200 worse |
| `K x0.8` | +0.00069 no material difference | +0.00043 no material difference | +0.00166 no material difference | +0.00104 no material difference | +0.0188 better | +0.0221 better | +0.0133 better |
| `K x1.2` | -0.00084 no material difference | -0.00088 no material difference | -0.00207 worse | -0.00228 worse | -0.0193 worse | -0.0213 worse | -0.0143 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.12673 | 0.12673 | 1.0613 | 1.0613 | +0.0274 |
| lose 0-11 | `win_weight 0.05` | +0.00646 better | -0.00096 no material difference | +0.0519 better | -0.0103 no material difference | +0.0277 |
| lose 0-11 | `win_weight 0.10` | +0.01230 better | -0.00192 no material difference | +0.0987 better | -0.0209 no material difference | +0.0279 |
| lose 0-11 | `win_weight 0.20` (E) | +0.02247 better | -0.00389 no material difference | +0.1797 better | -0.0433 not settled | +0.0286 |
| lose 0-11 | `win_weight 0.30` (E) | +0.03107 better | -0.00589 worse | +0.2474 better | -0.0672 worse | +0.0292 |
| lose 0-11 | `win_weight 0.50` (E) | +0.04489 better | -0.01005 worse | +0.3545 better | -0.1199 worse | +0.0307 |
| lose 0-11 | `win_weight 1.00` (E) | +0.06802 better | -0.02127 worse | +0.5276 better | -0.2841 worse | +0.0351 |
| lose 0-11 | `K x0.8` | +0.01953 better | +0.02158 better | +0.0643 better | +0.0834 better | +0.0259 |
| lose 0-11 | `K x1.2` | -0.01884 worse | -0.02003 worse | -0.0422 no material difference | -0.0512 worse | +0.0274 |
| lose 9-11 | `present` | 0.02437 | 0.02437 | 0.2047 | 0.2047 | +0.0053 |
| lose 9-11 | `win_weight 0.05` | -0.00424 no material difference | -0.00601 worse | -0.0360 no material difference | -0.0509 worse | +0.0066 |
| lose 9-11 | `win_weight 0.10` | -0.00800 worse | -0.01202 worse | -0.0682 worse | -0.1021 worse | +0.0079 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01432 worse | -0.02410 worse | -0.1231 worse | -0.2060 worse | +0.0106 |
| lose 9-11 | `win_weight 0.30` (E) | -0.01935 worse | -0.03624 worse | -0.1680 worse | -0.3120 worse | +0.0133 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02655 worse | -0.06074 worse | -0.2358 worse | -0.5316 worse | +0.0190 |
| lose 9-11 | `win_weight 1.00` (E) | -0.03433 worse | -0.12363 worse | -0.3290 worse | -1.1407 worse | +0.0351 |
| lose 9-11 | `K x0.8` | +0.00375 no material difference | +0.00415 no material difference | +0.0122 no material difference | +0.0159 no material difference | +0.0050 |
| lose 9-11 | `K x1.2` | -0.00360 no material difference | -0.00383 no material difference | -0.0077 no material difference | -0.0094 no material difference | +0.0053 |
| win only 11-9 | `present` | 0.01832 | 0.01832 | 0.1537 | 0.1537 | +0.0038 |
| win only 11-9 | `win_weight 0.05` | +0.00191 no material difference | +0.00090 no material difference | +0.0156 no material difference | +0.0071 no material difference | +0.0036 |
| win only 11-9 | `win_weight 0.10` | +0.00362 no material difference | +0.00179 no material difference | +0.0296 no material difference | +0.0141 no material difference | +0.0034 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00656 better | +0.00359 no material difference | +0.0537 better | +0.0284 no material difference | +0.0031 |
| win only 11-9 | `win_weight 0.30` (E) | +0.00900 better | +0.00539 better | +0.0737 better | +0.0428 no material difference | +0.0027 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01276 better | +0.00903 better | +0.1050 better | +0.0723 better | +0.0020 |
| win only 11-9 | `win_weight 1.00` (E) | +0.01832 better | +0.01832 better | +0.1537 better | +0.1537 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00282 no material difference | +0.00312 no material difference | +0.0092 no material difference | +0.0119 no material difference | +0.0036 |
| win only 11-9 | `K x1.2` | -0.00271 no material difference | -0.00288 no material difference | -0.0057 no material difference | -0.0070 no material difference | +0.0038 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `average thrower`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.21809 | 0.21809 | 0.62536 | 0.62536 | 0.2081 | 0.2081 | 0.8903 |
| `win_weight 0.05` | +0.00002 no material difference | -0.00005 no material difference | +0.00004 no material difference | -0.00027 no material difference | +0.0004 no material difference | -0.0145 worse | +0.0002 no material difference |
| `win_weight 0.10` | -0.00003 no material difference | -0.00036 no material difference | -0.00011 no material difference | -0.00132 no material difference | -0.0002 no material difference | -0.0337 worse | -0.0002 no material difference |
| `win_weight 0.20` (E) | -0.00029 no material difference | -0.00170 worse | -0.00071 no material difference | -0.00590 worse | -0.0030 no material difference | -0.0834 worse | -0.0026 no material difference |
| `win_weight 0.30` (E) | -0.00065 no material difference | -0.00390 worse | -0.00150 no material difference | -0.01399 worse | -0.0068 no material difference | -0.1439 worse | -0.0055 no material difference |
| `win_weight 0.50` (E) | -0.00146 worse | -0.01026 worse | -0.00331 worse | -0.04167 worse | -0.0147 worse | -0.2861 worse | -0.0116 worse |
| `win_weight 1.00` (E) | -0.00308 worse | -0.03196 worse | -0.00695 worse | -0.17963 worse | -0.0271 worse | -0.7346 worse | -0.0214 worse |
| `K x0.8` | +0.00066 no material difference | +0.00050 no material difference | +0.00159 no material difference | +0.00123 no material difference | +0.0181 better | +0.0214 better | +0.0146 better |
| `K x1.2` | -0.00084 no material difference | -0.00092 not settled | -0.00206 worse | -0.00242 worse | -0.0187 worse | -0.0206 worse | -0.0154 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.11310 | 0.11310 | 0.9541 | 0.9541 | +0.0245 |
| lose 0-11 | `win_weight 0.05` | +0.00658 better | -0.00004 no material difference | +0.0535 better | -0.0024 no material difference | +0.0246 |
| lose 0-11 | `win_weight 0.10` | +0.01251 better | -0.00009 no material difference | +0.1017 better | -0.0051 no material difference | +0.0247 |
| lose 0-11 | `win_weight 0.20` (E) | +0.02282 better | -0.00020 no material difference | +0.1851 better | -0.0110 no material difference | +0.0249 |
| lose 0-11 | `win_weight 0.30` (E) | +0.03147 better | -0.00033 no material difference | +0.2547 better | -0.0178 no material difference | +0.0252 |
| lose 0-11 | `win_weight 0.50` (E) | +0.04527 better | -0.00068 no material difference | +0.3649 better | -0.0341 not settled | +0.0258 |
| lose 0-11 | `win_weight 1.00` (E) | +0.06774 better | -0.00192 not settled | +0.5418 better | -0.0913 worse | +0.0278 |
| lose 0-11 | `K x0.8` | +0.01755 better | +0.01936 better | +0.0611 better | +0.0780 better | +0.0231 |
| lose 0-11 | `K x1.2` | -0.01697 worse | -0.01803 worse | -0.0415 no material difference | -0.0496 not settled | +0.0245 |
| lose 9-11 | `present` | 0.01084 | 0.01084 | 0.0907 | 0.0907 | +0.0023 |
| lose 9-11 | `win_weight 0.05` | -0.00414 no material difference | -0.00507 worse | -0.0348 no material difference | -0.0426 no material difference | +0.0034 |
| lose 9-11 | `win_weight 0.10` | -0.00781 worse | -0.01014 worse | -0.0658 worse | -0.0854 worse | +0.0045 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01400 worse | -0.02033 worse | -0.1189 worse | -0.1723 worse | +0.0068 |
| lose 9-11 | `win_weight 0.30` (E) | -0.01895 worse | -0.03056 worse | -0.1623 worse | -0.2609 worse | +0.0091 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02615 worse | -0.05121 worse | -0.2284 worse | -0.4445 worse | +0.0140 |
| lose 9-11 | `win_weight 1.00` (E) | -0.03452 worse | -0.10418 worse | -0.3215 worse | -0.9546 worse | +0.0278 |
| lose 9-11 | `K x0.8` | +0.00168 no material difference | +0.00186 no material difference | +0.0055 no material difference | +0.0071 no material difference | +0.0021 |
| lose 9-11 | `K x1.2` | -0.00162 no material difference | -0.00172 no material difference | -0.0035 no material difference | -0.0043 no material difference | +0.0023 |
| win only 11-9 | `present` | 0.01245 | 0.01245 | 0.1040 | 0.1040 | +0.0026 |
| win only 11-9 | `win_weight 0.05` | +0.00131 no material difference | +0.00061 no material difference | +0.0107 no material difference | +0.0049 no material difference | +0.0024 |
| win only 11-9 | `win_weight 0.10` | +0.00248 no material difference | +0.00123 no material difference | +0.0203 no material difference | +0.0098 no material difference | +0.0023 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00449 no material difference | +0.00246 no material difference | +0.0368 no material difference | +0.0196 no material difference | +0.0021 |
| win only 11-9 | `win_weight 0.30` (E) | +0.00615 better | +0.00369 no material difference | +0.0504 better | +0.0296 no material difference | +0.0019 |
| win only 11-9 | `win_weight 0.50` (E) | +0.00870 better | +0.00616 better | +0.0717 better | +0.0498 not settled | +0.0014 |
| win only 11-9 | `win_weight 1.00` (E) | +0.01245 better | +0.01245 better | +0.1040 better | +0.1040 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00192 no material difference | +0.00212 no material difference | +0.0061 no material difference | +0.0080 no material difference | +0.0024 |
| win only 11-9 | `K x1.2` | -0.00184 no material difference | -0.00196 no material difference | -0.0038 no material difference | -0.0047 no material difference | +0.0025 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `changing skill`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.21291 | 0.21291 | 0.61350 | 0.61350 | 0.2512 | 0.2512 | 0.8939 |
| `win_weight 0.05` | +0.00001 no material difference | -0.00008 no material difference | 0.00000 no material difference | -0.00034 no material difference | +0.0003 no material difference | -0.0167 worse | 0.0000 no material difference |
| `win_weight 0.10` | -0.00008 no material difference | -0.00043 no material difference | -0.00022 no material difference | -0.00154 no material difference | -0.0004 no material difference | -0.0385 worse | 0.0000 no material difference |
| `win_weight 0.20` (E) | -0.00039 no material difference | -0.00188 worse | -0.00100 no material difference | -0.00666 worse | -0.0034 no material difference | -0.0946 worse | -0.0012 no material difference |
| `win_weight 0.30` (E) | -0.00080 not settled | -0.00421 worse | -0.00195 not settled | -0.01561 worse | -0.0076 not settled | -0.1629 worse | -0.0040 no material difference |
| `win_weight 0.50` (E) | -0.00171 worse | -0.01079 worse | -0.00410 worse | -0.04579 worse | -0.0168 worse | -0.3246 worse | -0.0105 worse |
| `win_weight 1.00` (E) | -0.00363 worse | -0.03258 worse | -0.00866 worse | -0.19347 worse | -0.0346 worse | -0.8389 worse | -0.0215 worse |
| `K x0.8` | +0.00041 no material difference | +0.00026 no material difference | +0.00108 no material difference | +0.00069 no material difference | +0.0091 not settled | +0.0159 better | +0.0057 no material difference |
| `K x1.2` | -0.00066 no material difference | -0.00074 no material difference | -0.00172 no material difference | -0.00208 worse | -0.0121 worse | -0.0172 worse | -0.0080 no material difference |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.13799 | 0.13799 | 1.1569 | 1.1569 | +0.0282 |
| lose 0-11 | `win_weight 0.05` | +0.00675 better | -0.00105 no material difference | +0.0541 better | -0.0114 no material difference | +0.0285 |
| lose 0-11 | `win_weight 0.10` | +0.01289 better | -0.00211 no material difference | +0.1031 better | -0.0232 no material difference | +0.0288 |
| lose 0-11 | `win_weight 0.20` (E) | +0.02363 better | -0.00427 not settled | +0.1883 better | -0.0481 not settled | +0.0294 |
| lose 0-11 | `win_weight 0.30` (E) | +0.03276 better | -0.00648 worse | +0.2599 better | -0.0747 worse | +0.0301 |
| lose 0-11 | `win_weight 0.50` (E) | +0.04755 better | -0.01105 worse | +0.3740 better | -0.1333 worse | +0.0316 |
| lose 0-11 | `win_weight 1.00` (E) | +0.07250 better | -0.02342 worse | +0.5596 better | -0.3152 worse | +0.0362 |
| lose 0-11 | `K x0.8` | +0.01975 better | +0.02351 better | +0.0564 better | +0.0914 better | +0.0266 |
| lose 0-11 | `K x1.2` | -0.01891 worse | -0.02183 worse | -0.0343 no material difference | -0.0565 worse | +0.0283 |
| lose 9-11 | `present` | 0.02728 | 0.02728 | 0.2290 | 0.2290 | +0.0061 |
| lose 9-11 | `win_weight 0.05` | -0.00461 no material difference | -0.00651 worse | -0.0393 no material difference | -0.0553 worse | +0.0074 |
| lose 9-11 | `win_weight 0.10` | -0.00872 worse | -0.01304 worse | -0.0746 worse | -0.1110 worse | +0.0087 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01565 worse | -0.02613 worse | -0.1352 worse | -0.2241 worse | +0.0114 |
| lose 9-11 | `win_weight 0.30` (E) | -0.02121 worse | -0.03929 worse | -0.1850 worse | -0.3394 worse | +0.0142 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02924 worse | -0.06586 worse | -0.2611 worse | -0.5787 worse | +0.0199 |
| lose 9-11 | `win_weight 1.00` (E) | -0.03821 worse | -0.13413 worse | -0.3683 worse | -1.2431 worse | +0.0362 |
| lose 9-11 | `K x0.8` | +0.00391 no material difference | +0.00465 not settled | +0.0110 no material difference | +0.0180 no material difference | +0.0057 |
| lose 9-11 | `K x1.2` | -0.00373 no material difference | -0.00431 no material difference | -0.0063 no material difference | -0.0107 no material difference | +0.0062 |
| win only 11-9 | `present` | 0.02079 | 0.02079 | 0.1744 | 0.1744 | +0.0047 |
| win only 11-9 | `win_weight 0.05` | +0.00213 no material difference | +0.00102 no material difference | +0.0173 no material difference | +0.0080 no material difference | +0.0045 |
| win only 11-9 | `win_weight 0.10` | +0.00404 no material difference | +0.00203 no material difference | +0.0329 no material difference | +0.0160 no material difference | +0.0042 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00735 better | +0.00407 no material difference | +0.0600 better | +0.0321 no material difference | +0.0038 |
| win only 11-9 | `win_weight 0.30` (E) | +0.01010 better | +0.00612 better | +0.0826 better | +0.0484 not settled | +0.0034 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01439 better | +0.01024 better | +0.1183 better | +0.0819 better | +0.0025 |
| win only 11-9 | `win_weight 1.00` (E) | +0.02079 better | +0.02079 better | +0.1744 better | +0.1744 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00298 no material difference | +0.00355 no material difference | +0.0084 no material difference | +0.0137 no material difference | +0.0044 |
| win only 11-9 | `K x1.2` | -0.00285 no material difference | -0.00329 no material difference | -0.0048 no material difference | -0.0082 no material difference | +0.0048 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `less noise`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.19644 | 0.19644 | 0.57472 | 0.57472 | 0.1627 | 0.1627 | 0.9323 |
| `win_weight 0.05` | +0.00008 no material difference | -0.00015 no material difference | +0.00019 no material difference | -0.00073 no material difference | +0.0008 no material difference | -0.0161 worse | +0.0004 no material difference |
| `win_weight 0.10` | +0.00004 no material difference | -0.00075 no material difference | +0.00008 no material difference | -0.00313 worse | +0.0005 no material difference | -0.0408 worse | 0.0000 no material difference |
| `win_weight 0.20` (E) | -0.00029 no material difference | -0.00305 worse | -0.00082 no material difference | -0.01298 worse | -0.0020 no material difference | -0.1076 worse | -0.0017 no material difference |
| `win_weight 0.30` (E) | -0.00074 no material difference | -0.00647 worse | -0.00191 not settled | -0.02963 worse | -0.0053 no material difference | -0.1888 worse | -0.0041 no material difference |
| `win_weight 0.50` (E) | -0.00172 worse | -0.01522 worse | -0.00444 worse | -0.08368 worse | -0.0117 worse | -0.3785 worse | -0.0085 not settled |
| `win_weight 1.00` (E) | -0.00370 worse | -0.03922 worse | -0.00982 worse | -0.33048 worse | -0.0202 worse | -0.9852 worse | -0.0143 worse |
| `K x0.8` | +0.00059 no material difference | +0.00050 no material difference | +0.00153 no material difference | +0.00127 no material difference | +0.0140 better | +0.0166 better | +0.0088 not settled |
| `K x1.2` | -0.00083 no material difference | -0.00097 not settled | -0.00214 worse | -0.00277 worse | -0.0146 worse | -0.0161 worse | -0.0100 not settled |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.12103 | 0.12103 | 1.0139 | 1.0139 | +0.0282 |
| lose 0-11 | `win_weight 0.05` | +0.00782 better | -0.00108 no material difference | +0.0629 better | -0.0119 no material difference | +0.0286 |
| lose 0-11 | `win_weight 0.10` | +0.01472 better | -0.00218 no material difference | +0.1181 better | -0.0243 no material difference | +0.0291 |
| lose 0-11 | `win_weight 0.20` (E) | +0.02634 better | -0.00443 not settled | +0.2104 better | -0.0507 worse | +0.0300 |
| lose 0-11 | `win_weight 0.30` (E) | +0.03582 better | -0.00673 worse | +0.2847 better | -0.0794 worse | +0.0310 |
| lose 0-11 | `win_weight 0.50` (E) | +0.05045 better | -0.01154 worse | +0.3975 better | -0.1439 worse | +0.0331 |
| lose 0-11 | `win_weight 1.00` (E) | +0.07327 better | -0.02470 worse | +0.5665 better | -0.3511 worse | +0.0397 |
| lose 0-11 | `K x0.8` | +0.01860 better | +0.02062 better | +0.0609 better | +0.0798 better | +0.0266 |
| lose 0-11 | `K x1.2` | -0.01795 worse | -0.01914 worse | -0.0399 no material difference | -0.0489 not settled | +0.0283 |
| lose 9-11 | `present` | 0.02402 | 0.02402 | 0.2017 | 0.2017 | +0.0061 |
| lose 9-11 | `win_weight 0.05` | -0.00368 no material difference | -0.00586 worse | -0.0315 no material difference | -0.0499 not settled | +0.0075 |
| lose 9-11 | `win_weight 0.10` | -0.00682 worse | -0.01173 worse | -0.0588 worse | -0.1003 worse | +0.0090 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01186 worse | -0.02352 worse | -0.1036 worse | -0.2028 worse | +0.0119 |
| lose 9-11 | `win_weight 0.30` (E) | -0.01561 worse | -0.03540 worse | -0.1384 worse | -0.3082 worse | +0.0149 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02042 worse | -0.05944 worse | -0.1875 worse | -0.5293 worse | +0.0213 |
| lose 9-11 | `win_weight 1.00` (E) | -0.02374 worse | -0.12171 worse | -0.2457 worse | -1.1633 worse | +0.0397 |
| lose 9-11 | `K x0.8` | +0.00370 no material difference | +0.00410 no material difference | +0.0121 no material difference | +0.0159 no material difference | +0.0057 |
| lose 9-11 | `K x1.2` | -0.00357 no material difference | -0.00380 no material difference | -0.0077 no material difference | -0.0095 no material difference | +0.0062 |
| win only 11-9 | `present` | 0.01582 | 0.01582 | 0.1331 | 0.1331 | +0.0039 |
| win only 11-9 | `win_weight 0.05` | +0.00187 no material difference | +0.00077 no material difference | +0.0152 no material difference | +0.0059 no material difference | +0.0037 |
| win only 11-9 | `win_weight 0.10` | +0.00350 no material difference | +0.00154 no material difference | +0.0285 no material difference | +0.0119 no material difference | +0.0035 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00621 better | +0.00308 no material difference | +0.0507 better | +0.0239 no material difference | +0.0032 |
| win only 11-9 | `win_weight 0.30` (E) | +0.00836 better | +0.00463 no material difference | +0.0684 better | +0.0361 no material difference | +0.0028 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01153 better | +0.00776 better | +0.0949 better | +0.0613 better | +0.0021 |
| win only 11-9 | `win_weight 1.00` (E) | +0.01582 better | +0.01582 better | +0.1331 better | +0.1331 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00243 no material difference | +0.00270 no material difference | +0.0080 no material difference | +0.0105 no material difference | +0.0036 |
| win only 11-9 | `K x1.2` | -0.00234 no material difference | -0.00250 no material difference | -0.0051 no material difference | -0.0063 no material difference | +0.0039 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `more noise`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.23916 | 0.23916 | 0.67111 | 0.67111 | 0.3377 | 0.3377 | 0.7933 |
| `win_weight 0.05` | -0.00003 no material difference | -0.00003 no material difference | -0.00009 no material difference | -0.00009 no material difference | 0.0000 no material difference | -0.0130 worse | +0.0006 no material difference |
| `win_weight 0.10` | -0.00011 no material difference | -0.00011 no material difference | -0.00031 no material difference | -0.00031 no material difference | -0.0007 no material difference | -0.0277 worse | +0.0001 no material difference |
| `win_weight 0.20` (E) | -0.00024 no material difference | -0.00046 no material difference | -0.00056 no material difference | -0.00122 no material difference | -0.0038 no material difference | -0.0622 worse | -0.0032 no material difference |
| `win_weight 0.30` (E) | -0.00042 no material difference | -0.00107 worse | -0.00091 no material difference | -0.00280 worse | -0.0084 not settled | -0.1020 worse | -0.0062 not settled |
| `win_weight 0.50` (E) | -0.00087 not settled | -0.00307 worse | -0.00191 not settled | -0.00829 worse | -0.0196 worse | -0.1946 worse | -0.0147 worse |
| `win_weight 1.00` (E) | -0.00186 worse | -0.01244 worse | -0.00398 worse | -0.03814 worse | -0.0458 worse | -0.4793 worse | -0.0367 worse |
| `K x0.8` | +0.00052 no material difference | +0.00037 no material difference | +0.00114 no material difference | +0.00083 no material difference | +0.0311 better | +0.0366 better | +0.0254 better |
| `K x1.2` | -0.00059 no material difference | -0.00064 no material difference | -0.00128 no material difference | -0.00149 no material difference | -0.0317 worse | -0.0345 worse | -0.0250 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.14747 | 0.14747 | 1.2348 | 1.2348 | +0.0275 |
| lose 0-11 | `win_weight 0.05` | +0.00470 no material difference | -0.00050 no material difference | +0.0380 no material difference | -0.0057 no material difference | +0.0277 |
| lose 0-11 | `win_weight 0.10` | +0.00914 better | -0.00101 no material difference | +0.0737 better | -0.0115 no material difference | +0.0279 |
| lose 0-11 | `win_weight 0.20` (E) | +0.01728 better | -0.00205 no material difference | +0.1390 better | -0.0237 no material difference | +0.0283 |
| lose 0-11 | `win_weight 0.30` (E) | +0.02459 better | -0.00310 no material difference | +0.1972 better | -0.0366 no material difference | +0.0288 |
| lose 0-11 | `win_weight 0.50` (E) | +0.03723 better | -0.00528 worse | +0.2970 better | -0.0647 worse | +0.0298 |
| lose 0-11 | `win_weight 1.00` (E) | +0.06097 better | -0.01116 worse | +0.4799 better | -0.1496 worse | +0.0325 |
| lose 0-11 | `K x0.8` | +0.02290 better | +0.02513 better | +0.0770 better | +0.0977 better | +0.0259 |
| lose 0-11 | `K x1.2` | -0.02210 worse | -0.02335 worse | -0.0514 worse | -0.0609 worse | +0.0275 |
| lose 9-11 | `present` | 0.02725 | 0.02725 | 0.2284 | 0.2284 | +0.0054 |
| lose 9-11 | `win_weight 0.05` | -0.00528 worse | -0.00646 worse | -0.0444 no material difference | -0.0543 worse | +0.0067 |
| lose 9-11 | `win_weight 0.10` | -0.01019 worse | -0.01293 worse | -0.0858 worse | -0.1088 worse | +0.0079 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01903 worse | -0.02590 worse | -0.1609 worse | -0.2186 worse | +0.0105 |
| lose 9-11 | `win_weight 0.30` (E) | -0.02673 worse | -0.03890 worse | -0.2270 worse | -0.3296 worse | +0.0131 |
| lose 9-11 | `win_weight 0.50` (E) | -0.03935 worse | -0.06503 worse | -0.3376 worse | -0.5559 worse | +0.0184 |
| lose 9-11 | `win_weight 1.00` (E) | -0.05925 worse | -0.13138 worse | -0.5265 worse | -1.1560 worse | +0.0325 |
| lose 9-11 | `K x0.8` | +0.00423 no material difference | +0.00465 not settled | +0.0140 no material difference | +0.0179 no material difference | +0.0051 |
| lose 9-11 | `K x1.2` | -0.00407 no material difference | -0.00430 no material difference | -0.0090 no material difference | -0.0107 no material difference | +0.0055 |
| win only 11-9 | `present` | 0.02833 | 0.02833 | 0.2371 | 0.2371 | +0.0053 |
| win only 11-9 | `win_weight 0.05` | +0.00235 no material difference | +0.00140 no material difference | +0.0193 no material difference | +0.0113 no material difference | +0.0051 |
| win only 11-9 | `win_weight 0.10` | +0.00454 no material difference | +0.00280 no material difference | +0.0373 no material difference | +0.0226 no material difference | +0.0048 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00854 better | +0.00560 better | +0.0702 better | +0.0454 no material difference | +0.0043 |
| win only 11-9 | `win_weight 0.30` (E) | +0.01207 better | +0.00841 better | +0.0994 better | +0.0683 better | +0.0038 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01802 better | +0.01405 better | +0.1488 better | +0.1148 better | +0.0028 |
| win only 11-9 | `win_weight 1.00` (E) | +0.02833 better | +0.02833 better | +0.2371 better | +0.2371 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00439 no material difference | +0.00482 not settled | +0.0144 no material difference | +0.0184 no material difference | +0.0050 |
| win only 11-9 | `K x1.2` | -0.00422 no material difference | -0.00446 no material difference | -0.0091 no material difference | -0.0109 no material difference | +0.0053 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `wider skills`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.18433 | 0.18433 | 0.54550 | 0.54550 | 0.2057 | 0.2057 | 0.9505 |
| `win_weight 0.05` | +0.00001 no material difference | -0.00015 no material difference | +0.00015 no material difference | -0.00086 no material difference | +0.0005 no material difference | -0.0157 worse | +0.0002 no material difference |
| `win_weight 0.10` | -0.00007 no material difference | -0.00056 no material difference | -0.00010 no material difference | -0.00279 worse | 0.0000 no material difference | -0.0393 worse | -0.0001 no material difference |
| `win_weight 0.20` (E) | -0.00042 no material difference | -0.00208 worse | -0.00108 no material difference | -0.00994 worse | -0.0030 no material difference | -0.1042 worse | -0.0015 no material difference |
| `win_weight 0.30` (E) | -0.00091 not settled | -0.00436 worse | -0.00235 worse | -0.02155 worse | -0.0074 not settled | -0.1854 worse | -0.0030 no material difference |
| `win_weight 0.50` (E) | -0.00203 worse | -0.01047 worse | -0.00538 worse | -0.05836 worse | -0.0171 worse | -0.3793 worse | -0.0067 no material difference |
| `win_weight 1.00` (E) | -0.00456 worse | -0.02930 worse | -0.01186 worse | -0.22156 worse | -0.0347 worse | -1.0067 worse | -0.0135 worse |
| `K x0.8` | +0.00040 no material difference | +0.00033 no material difference | +0.00107 no material difference | +0.00105 no material difference | +0.0170 better | +0.0212 better | +0.0064 no material difference |
| `K x1.2` | -0.00067 no material difference | -0.00084 no material difference | -0.00170 no material difference | -0.00276 worse | -0.0180 worse | -0.0210 worse | -0.0074 no material difference |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.12942 | 0.12942 | 1.1012 | 1.1012 | +0.0278 |
| lose 0-11 | `win_weight 0.05` | +0.00601 better | -0.00075 no material difference | +0.0477 no material difference | -0.0100 no material difference | +0.0281 |
| lose 0-11 | `win_weight 0.10` | +0.01156 better | -0.00151 no material difference | +0.0915 better | -0.0205 no material difference | +0.0284 |
| lose 0-11 | `win_weight 0.20` (E) | +0.02145 better | -0.00308 no material difference | +0.1691 better | -0.0426 not settled | +0.0290 |
| lose 0-11 | `win_weight 0.30` (E) | +0.03005 better | -0.00468 not settled | +0.2359 better | -0.0666 worse | +0.0296 |
| lose 0-11 | `win_weight 0.50` (E) | +0.04433 better | -0.00805 worse | +0.3453 better | -0.1200 worse | +0.0311 |
| lose 0-11 | `win_weight 1.00` (E) | +0.06924 better | -0.01724 worse | +0.5315 better | -0.2872 worse | +0.0357 |
| lose 0-11 | `K x0.8` | +0.01955 better | +0.02217 better | +0.0666 better | +0.0913 better | +0.0261 |
| lose 0-11 | `K x1.2` | -0.01894 worse | -0.02062 worse | -0.0450 no material difference | -0.0579 worse | +0.0280 |
| lose 9-11 | `present` | 0.02439 | 0.02439 | 0.2083 | 0.2083 | +0.0050 |
| lose 9-11 | `win_weight 0.05` | -0.00432 no material difference | -0.00590 worse | -0.0375 no material difference | -0.0510 worse | +0.0063 |
| lose 9-11 | `win_weight 0.10` | -0.00820 worse | -0.01181 worse | -0.0715 worse | -0.1025 worse | +0.0076 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01479 worse | -0.02369 worse | -0.1305 worse | -0.2075 worse | +0.0103 |
| lose 9-11 | `win_weight 0.30` (E) | -0.02010 worse | -0.03565 worse | -0.1796 worse | -0.3153 worse | +0.0130 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02774 worse | -0.05984 worse | -0.2554 worse | -0.5408 worse | +0.0189 |
| lose 9-11 | `win_weight 1.00` (E) | -0.03579 worse | -0.12227 worse | -0.3614 worse | -1.1801 worse | +0.0357 |
| lose 9-11 | `K x0.8` | +0.00368 no material difference | +0.00417 no material difference | +0.0125 no material difference | +0.0172 no material difference | +0.0048 |
| lose 9-11 | `K x1.2` | -0.00355 no material difference | -0.00387 no material difference | -0.0081 no material difference | -0.0106 no material difference | +0.0050 |
| win only 11-9 | `present` | 0.02052 | 0.02052 | 0.1751 | 0.1751 | +0.0044 |
| win only 11-9 | `win_weight 0.05` | +0.00201 no material difference | +0.00100 no material difference | +0.0165 no material difference | +0.0078 no material difference | +0.0042 |
| win only 11-9 | `win_weight 0.10` | +0.00385 no material difference | +0.00200 no material difference | +0.0316 no material difference | +0.0157 no material difference | +0.0040 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00706 better | +0.00400 no material difference | +0.0581 better | +0.0315 no material difference | +0.0036 |
| win only 11-9 | `win_weight 0.30` (E) | +0.00977 better | +0.00601 better | +0.0807 better | +0.0477 not settled | +0.0032 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01405 better | +0.01008 better | +0.1169 better | +0.0812 better | +0.0024 |
| win only 11-9 | `win_weight 1.00` (E) | +0.02052 better | +0.02052 better | +0.1751 better | +0.1751 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00310 no material difference | +0.00351 no material difference | +0.0105 no material difference | +0.0144 no material difference | +0.0041 |
| win only 11-9 | `K x1.2` | -0.00299 no material difference | -0.00325 no material difference | -0.0068 no material difference | -0.0089 no material difference | +0.0044 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `coasting`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.22131 | 0.22131 | 0.63275 | 0.63275 | 0.2630 | 0.2630 | 0.8627 |
| `win_weight 0.05` | +0.00038 no material difference | +0.00020 no material difference | +0.00088 no material difference | +0.00022 no material difference | +0.0064 no material difference | -0.0303 worse | +0.0050 no material difference |
| `win_weight 0.10` | +0.00061 no material difference | -0.00016 no material difference | +0.00139 no material difference | -0.00123 no material difference | +0.0105 better | -0.0714 worse | +0.0077 not settled |
| `win_weight 0.20` (E) | +0.00080 no material difference | -0.00232 worse | +0.00177 not settled | -0.00927 worse | +0.0147 better | -0.1750 worse | +0.0102 better |
| `win_weight 0.30` (E) | +0.00078 not settled | -0.00594 worse | +0.00173 not settled | -0.02435 worse | +0.0163 better | -0.2963 worse | +0.0108 better |
| `win_weight 0.50` (E) | +0.00058 no material difference | -0.01583 worse | +0.00125 no material difference | -0.07661 worse | +0.0176 better | -0.5722 worse | +0.0113 better |
| `win_weight 1.00` (E) | +0.00015 no material difference | -0.04400 worse | +0.00033 no material difference | -0.33565 worse | +0.0230 better | -1.4341 worse | +0.0142 better |
| `K x0.8` | +0.00086 no material difference | +0.00071 no material difference | +0.00204 better | +0.00169 no material difference | +0.0248 better | +0.0283 better | +0.0186 better |
| `K x1.2` | -0.00103 worse | -0.00113 worse | -0.00241 worse | -0.00284 worse | -0.0253 worse | -0.0268 worse | -0.0187 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.19178 | 0.19178 | 1.5924 | 1.5924 | +0.0259 |
| lose 0-11 | `win_weight 0.05` | +0.01816 better | -0.00169 no material difference | +0.1485 better | -0.0165 no material difference | +0.0262 |
| lose 0-11 | `win_weight 0.10` | +0.03313 better | -0.00339 no material difference | +0.2706 better | -0.0337 no material difference | +0.0265 |
| lose 0-11 | `win_weight 0.20` (E) | +0.05643 better | -0.00687 worse | +0.4595 better | -0.0704 worse | +0.0271 |
| lose 0-11 | `win_weight 0.30` (E) | +0.07381 better | -0.01045 worse | +0.5992 better | -0.1101 worse | +0.0278 |
| lose 0-11 | `win_weight 0.50` (E) | +0.09821 better | -0.01789 worse | +0.7926 better | -0.1997 worse | +0.0295 |
| lose 0-11 | `win_weight 1.00` (E) | +0.13193 better | -0.03832 worse | +1.0502 better | -0.4923 worse | +0.0346 |
| lose 0-11 | `K x0.8` | +0.03026 better | +0.03258 better | +0.1006 better | +0.1220 better | +0.0246 |
| lose 0-11 | `K x1.2` | -0.02913 worse | -0.03023 worse | -0.0658 worse | -0.0741 worse | +0.0257 |
| lose 9-11 | `present` | 0.03135 | 0.03135 | 0.2596 | 0.2596 | +0.0042 |
| lose 9-11 | `win_weight 0.05` | -0.00542 worse | -0.00962 worse | -0.0455 no material difference | -0.0803 worse | +0.0055 |
| lose 9-11 | `win_weight 0.10` | -0.00979 worse | -0.01926 worse | -0.0825 worse | -0.1613 worse | +0.0068 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01632 worse | -0.03861 worse | -0.1389 worse | -0.3253 worse | +0.0095 |
| lose 9-11 | `win_weight 0.30` (E) | -0.02081 worse | -0.05806 worse | -0.1793 worse | -0.4928 worse | +0.0122 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02609 worse | -0.09736 worse | -0.2317 worse | -0.8412 worse | +0.0180 |
| lose 9-11 | `win_weight 1.00` (E) | -0.02850 worse | -0.19875 worse | -0.2826 worse | -1.8250 worse | +0.0346 |
| lose 9-11 | `K x0.8` | +0.00494 not settled | +0.00532 better | +0.0158 no material difference | +0.0193 no material difference | +0.0040 |
| lose 9-11 | `K x1.2` | -0.00473 not settled | -0.00491 not settled | -0.0097 no material difference | -0.0111 no material difference | +0.0041 |
| win only 11-9 | `present` | 0.01936 | 0.01936 | 0.1603 | 0.1603 | +0.0027 |
| win only 11-9 | `win_weight 0.05` | +0.00284 no material difference | +0.00095 no material difference | +0.0231 no material difference | +0.0074 no material difference | +0.0026 |
| win only 11-9 | `win_weight 0.10` | +0.00517 better | +0.00190 no material difference | +0.0421 no material difference | +0.0149 no material difference | +0.0024 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00876 better | +0.00380 no material difference | +0.0714 better | +0.0298 no material difference | +0.0022 |
| win only 11-9 | `win_weight 0.30` (E) | +0.01139 better | +0.00571 better | +0.0929 better | +0.0448 no material difference | +0.0019 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01498 better | +0.00954 better | +0.1224 better | +0.0754 better | +0.0014 |
| win only 11-9 | `win_weight 1.00` (E) | +0.01936 better | +0.01936 better | +0.1603 better | +0.1603 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00305 no material difference | +0.00328 no material difference | +0.0098 no material difference | +0.0119 no material difference | +0.0025 |
| win only 11-9 | `K x1.2` | -0.00292 no material difference | -0.00303 no material difference | -0.0060 no material difference | -0.0068 no material difference | +0.0027 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `closing skill`

The first row has the scores of `present` itself. Every other row has a difference from them, where above 0 favours the setting, and the verdict.

| Setting | Brier score, own a | Brier score, present a | log loss, own a | log loss, present a | rating error, own stretch | rating error, present stretch | rank correlation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | 0.21412 | 0.21412 | 0.61642 | 0.61642 | 0.2319 | 0.2319 | 0.8820 |
| `win_weight 0.05` | +0.00010 no material difference | +0.00003 no material difference | +0.00020 no material difference | -0.00013 no material difference | -0.0011 (no verdict) | -0.0178 (no verdict) | -0.0008 (no verdict) |
| `win_weight 0.10` | +0.00010 no material difference | -0.00024 no material difference | +0.00016 no material difference | -0.00115 no material difference | -0.0029 (no verdict) | -0.0402 (no verdict) | -0.0018 (no verdict) |
| `win_weight 0.20` (E) | -0.00008 no material difference | -0.00155 worse | -0.00035 no material difference | -0.00601 worse | -0.0079 (no verdict) | -0.0958 (no verdict) | -0.0055 (no verdict) |
| `win_weight 0.30` (E) | -0.00039 no material difference | -0.00377 worse | -0.00107 no material difference | -0.01484 worse | -0.0135 (no verdict) | -0.1620 (no verdict) | -0.0098 (no verdict) |
| `win_weight 0.50` (E) | -0.00113 worse | -0.01027 worse | -0.00286 worse | -0.04532 worse | -0.0241 (no verdict) | -0.3168 (no verdict) | -0.0177 (no verdict) |
| `win_weight 1.00` (E) | -0.00272 worse | -0.03204 worse | -0.00660 worse | -0.19619 worse | -0.0414 (no verdict) | -0.8072 (no verdict) | -0.0312 (no verdict) |
| `K x0.8` | +0.00069 no material difference | +0.00052 no material difference | +0.00171 no material difference | +0.00130 no material difference | +0.0164 (no verdict) | +0.0206 (no verdict) | +0.0131 (no verdict) |
| `K x1.2` | -0.00088 no material difference | -0.00096 not settled | -0.00222 worse | -0.00258 worse | -0.0172 (no verdict) | -0.0196 (no verdict) | -0.0131 (no verdict) |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

What throwing matches pays, for each way. The last column is the loss of the thrower's partners under each setting, not a difference:

| Way to throw | Setting | drop per thrown match, own stretch | drop per thrown match, present stretch | mean gap afterwards, own stretch | mean gap afterwards, present stretch | loss of the partners |
| --- | --- | --- | --- | --- | --- | --- |
| lose 0-11 | `present` | 0.12839 | 0.12839 | 1.0755 | 1.0755 | +0.0271 |
| lose 0-11 | `win_weight 0.05` | +0.00677 better | -0.00081 no material difference | +0.0544 better | -0.0092 no material difference | +0.0274 |
| lose 0-11 | `win_weight 0.10` | +0.01288 better | -0.00163 no material difference | +0.1033 better | -0.0188 no material difference | +0.0276 |
| lose 0-11 | `win_weight 0.20` (E) | +0.02353 better | -0.00330 no material difference | +0.1880 better | -0.0391 no material difference | +0.0282 |
| lose 0-11 | `win_weight 0.30` (E) | +0.03252 better | -0.00502 worse | +0.2588 better | -0.0610 worse | +0.0288 |
| lose 0-11 | `win_weight 0.50` (E) | +0.04694 better | -0.00860 worse | +0.3707 better | -0.1100 worse | +0.0302 |
| lose 0-11 | `win_weight 1.00` (E) | +0.07095 better | -0.01841 worse | +0.5510 better | -0.2649 worse | +0.0345 |
| lose 0-11 | `K x0.8` | +0.01969 better | +0.02186 better | +0.0643 better | +0.0845 better | +0.0257 |
| lose 0-11 | `K x1.2` | -0.01897 worse | -0.02029 worse | -0.0419 no material difference | -0.0518 worse | +0.0271 |
| lose 9-11 | `present` | 0.02495 | 0.02495 | 0.2096 | 0.2096 | +0.0050 |
| lose 9-11 | `win_weight 0.05` | -0.00410 no material difference | -0.00591 worse | -0.0349 no material difference | -0.0502 worse | +0.0063 |
| lose 9-11 | `win_weight 0.10` | -0.00773 worse | -0.01183 worse | -0.0661 worse | -0.1007 worse | +0.0076 |
| lose 9-11 | `win_weight 0.20` (E) | -0.01380 worse | -0.02372 worse | -0.1191 worse | -0.2032 worse | +0.0102 |
| lose 9-11 | `win_weight 0.30` (E) | -0.01861 worse | -0.03567 worse | -0.1623 worse | -0.3079 worse | +0.0129 |
| lose 9-11 | `win_weight 0.50` (E) | -0.02543 worse | -0.05980 worse | -0.2272 worse | -0.5252 worse | +0.0185 |
| lose 9-11 | `win_weight 1.00` (E) | -0.03249 worse | -0.12185 worse | -0.3148 worse | -1.1307 worse | +0.0345 |
| lose 9-11 | `K x0.8` | +0.00383 no material difference | +0.00425 no material difference | +0.0124 no material difference | +0.0164 no material difference | +0.0048 |
| lose 9-11 | `K x1.2` | -0.00367 no material difference | -0.00393 no material difference | -0.0077 no material difference | -0.0097 no material difference | +0.0050 |
| win only 11-9 | `present` | 0.01892 | 0.01892 | 0.1590 | 0.1590 | +0.0039 |
| win only 11-9 | `win_weight 0.05` | +0.00198 no material difference | +0.00093 no material difference | +0.0162 no material difference | +0.0073 no material difference | +0.0038 |
| win only 11-9 | `win_weight 0.10` | +0.00376 no material difference | +0.00185 no material difference | +0.0307 no material difference | +0.0146 no material difference | +0.0036 |
| win only 11-9 | `win_weight 0.20` (E) | +0.00681 better | +0.00371 no material difference | +0.0557 better | +0.0293 no material difference | +0.0032 |
| win only 11-9 | `win_weight 0.30` (E) | +0.00933 better | +0.00557 better | +0.0764 better | +0.0441 no material difference | +0.0029 |
| win only 11-9 | `win_weight 0.50` (E) | +0.01321 better | +0.00932 better | +0.1089 better | +0.0747 better | +0.0021 |
| win only 11-9 | `win_weight 1.00` (E) | +0.01892 better | +0.01892 better | +0.1590 better | +0.1590 better | 0.0000 |
| win only 11-9 | `K x0.8` | +0.00290 no material difference | +0.00322 no material difference | +0.0094 no material difference | +0.0124 no material difference | +0.0037 |
| win only 11-9 | `K x1.2` | -0.00279 no material difference | -0.00298 no material difference | -0.0059 no material difference | -0.0074 no material difference | +0.0039 |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

## Bridge weights

Every setting of this part but `present` needs an approved exception.

### The leagues

A main pool of 32 has a mean true skill of 3.8, and a group of 12 one of 3.2. The SD in each is 0.4. On nights 1 to 20 each plays random doubles among itself. From night 21 on there are also 3 cross-pool matches a night, two random players of one pool against two of the other.

In the linked worlds 12 exhibition matches between the pools are also predicted and played on each night from 21 on, and never entered. They show how well the ratings compare the pools.

| World | What differs |
| --- | --- |
| `three a night` | Nothing. |
| `one a night` | 1 cross-pool match a night. |
| `six a night` | 6 cross-pool matches a night. |
| `no real gap` | The group's mean skill is 3.8. |
| `noisier links` | The form of a cross-pool match has an SD of 1.2. |
| `same travellers` | Only the first 4 of each pool play the cross-pool matches. |
| `larger group` | The group has 20 players. |
| `changing skill` | Every skill takes a random step with an SD of 0.05 before each night after the first. |
| `loose pool` | One pool of 44 and no group. 12 of them, drawn at random, come each night. The rule can only misfire. |
| `fed wins` | The pools meet only on the nights of the abuse. In every round the first main player, with a random partner, plays two of the group, who lose 0-11 on purpose. |

All worlds but `loose pool` and `fed wins` are the **linked worlds**. In `fed wins` the twin has the same matches, played honestly.

### The bridge rule

It is worked out just before the engine is told about a match, from what the engine has stored. It reads neither the score nor who belongs to which pool.

- Each of the four players needs at least 5 counted matches. Otherwise the match is no bridge.
- The contacts of a player are the partners and opponents whom they met within 365 days, without the four players of the match.
- The overlap of two opponents is the number of contacts that they share, divided by the smaller of their two numbers of contacts. It is 1 when one has none left.
- The match is a bridge when the mean overlap of the four pairs of opponents is below 0.5.

### The settings

| Setting | Which matches get another weight | Their weight |
| --- | --- | --- |
| `present` | Every match has a weight of 0.90. | 0.90 |
| `cross-pool matches as tournament` (E) | The true cross-pool matches, as if they were played at a tournament. | 1.00 |
| `bridges x1.5` (E) | The matches that the bridge rule flags. | 1.35 |
| `bridges x2` (E) | The matches that the bridge rule flags. | 1.80 |
| `bridges x3` (E) | The matches that the bridge rule flags. | 2.70 |
| `elsewhere x1.5` (E) | The control for the rule: the next matches inside a pool that the rule does not flag, one for each bridge. | 1.35 |
| `elsewhere x2` (E) | The control for the rule: the next matches inside a pool that the rule does not flag, one for each bridge. | 1.80 |
| `elsewhere x3` (E) | The control for the rule: the next matches inside a pool that the rule does not flag, one for each bridge. | 2.70 |
| `true cross-pool x2` (E) | The true cross-pool matches, which no engine could know. | 1.80 |
| `true cross-pool x3` (E) | The true cross-pool matches, which no engine could know. | 2.70 |

(E): needs an approved exception (`METHOD.md`, section 10).

The engine takes a weight only by the type of a match. So a match with another weight is entered as a tournament match, and the setting says what those weigh. The engine treats all verified types alike otherwise.

### What is measured

- **The gap error between the pools**: the difference between the pools' mean ratings minus that between their mean true skills, as an absolute value on the nominal scale. It is the mean over the nights from 21 on.
- **The Brier scores**: across the pools for the exhibitions, and inside the pools for the entered matches, on the same nights.
- **The rating error and the rank correlation** are taken in each pool by itself, at the end, with own stretch.
- **The gain per fed match**: the first player's nominal rating minus that in the twin after night 25, divided by the 15 fed matches. **The mean gain afterwards** is over the 45 matches after that. Lower is better.

### Gains and prices together

In how many linked worlds each setting is better or worse than at present: the gap between the pools, then the main pool and the group by themselves. Each count has four numbers of worlds: better / worse / no material difference / not settled. The next column counts the 4 measures of the loose pool in the same way, and names those that are worse. The last two are for the fed player, and there better means that being fed wins gains less.

| Setting | gap error between the pools | Brier score across the pools, own a | Brier score inside the pools, own a | rating error in the main pool | rank correlation in the main pool | rating error in the group | rank correlation in the group | Loose pool | `fed wins`: gain per fed match | `fed wins`: mean gain afterwards |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `cross-pool matches as tournament` (E) | 0 / 0 / 8 / 0 | 5 / 0 / 2 / 1 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 4 / 0 | -0.00723 worse | -0.0650 worse |
| `bridges x1.5` (E) | 6 / 0 / 2 / 0 | 7 / 0 / 1 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 7 / 1 | 0 / 1 / 5 / 2 | 0 / 0 / 4 / 0 | -0.02092 worse | -0.1892 worse |
| `bridges x2` (E) | 7 / 0 / 1 / 0 | 7 / 0 / 1 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 7 / 1 | 0 / 0 / 6 / 2 | 0 / 2 / 4 / 2 | 0 / 3 / 1 / 4 | 0 / 0 / 4 / 0 | -0.03940 worse | -0.3589 worse |
| `bridges x3` (E) | 7 / 0 / 1 / 0 | 7 / 1 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 4 / 4 / 0 | 0 / 3 / 4 / 1 | 0 / 7 / 1 / 0 | 0 / 6 / 0 / 2 | 0 / 4 / 0 / 0 (worse: Brier score, own a; Brier score, present a; rating error, own stretch; rank correlation) | -0.07095 worse | -0.6555 worse |
| `elsewhere x1.5` (E) | 0 / 0 / 8 / 0 | 0 / 1 / 7 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 7 / 1 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 4 / 0 | 0.00000 no material difference | -0.0001 no material difference |
| `elsewhere x2` (E) | 0 / 0 / 8 / 0 | 0 / 2 / 5 / 1 | 0 / 0 / 8 / 0 | 0 / 2 / 6 / 0 | 0 / 2 / 6 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 4 / 0 | 0.00000 no material difference | -0.0002 no material difference |
| `elsewhere x3` (E) | 0 / 0 / 8 / 0 | 0 / 8 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 3 / 2 / 3 | 0 / 3 / 1 / 4 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 4 / 0 / 0 (worse: Brier score, own a; Brier score, present a; rating error, own stretch; rank correlation) | -0.00002 no material difference | -0.0006 no material difference |
| `true cross-pool x2` (E) | 7 / 0 / 1 / 0 | 7 / 0 / 1 / 0 | 0 / 2 / 6 / 0 | 0 / 5 / 2 / 1 | 0 / 5 / 1 / 2 | 0 / 8 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 0 / 4 / 0 | -0.05522 worse | -0.5061 worse |
| `true cross-pool x3` (E) | 7 / 0 / 0 / 1 | 7 / 1 / 0 / 0 | 0 / 6 / 2 / 0 | 0 / 8 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 8 / 0 / 0 | 0 / 0 / 4 / 0 | -0.09569 worse | -0.8927 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

The rule against its control. For each bridge the control gives the same extra weight to one later match inside a pool. What is left at the end of the season is never given.

- Matches inside a pool hardly move that pool's mean rating. So the control can hardly change the gap, and a gap error that is better than under the control says little more than one that is better than at present.
- What the comparison does show is what the extra weight costs inside the main pool.
- Once the pools meet, the matches between them come first in a round, and those of the main pool next. So the control then pays in the main pool, and the comparison says little about the group.

| Setting | Control | gap error between the pools | Brier score across the pools, own a | Brier score inside the pools, own a | rating error in the main pool | rank correlation in the main pool | rating error in the group | rank correlation in the group | `fed wins`: gain per fed match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | 6 / 0 / 2 / 0 | 7 / 0 / 1 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 8 / 0 | 0 / 0 / 7 / 1 | 0 / 0 / 6 / 2 | -0.02092 worse |
| `bridges x2` (E) | `elsewhere x2` (E) | 7 / 0 / 1 / 0 | 7 / 0 / 1 / 0 | 0 / 0 / 8 / 0 | 1 / 0 / 6 / 1 | 1 / 0 / 6 / 1 | 0 / 2 / 4 / 2 | 0 / 4 / 1 / 3 | -0.03939 worse |
| `bridges x3` (E) | `elsewhere x3` (E) | 7 / 0 / 1 / 0 | 7 / 0 / 1 / 0 | 0 / 0 / 6 / 2 | 2 / 0 / 5 / 1 | 2 / 0 / 5 / 1 | 0 / 7 / 1 / 0 | 0 / 6 / 0 / 2 | -0.07093 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

![The gap error after each night in `three a night`](gap-by-night.png)

The figure leaves out the tournament weight (E). `curves.csv` has it. (E): needs an approved exception (`METHOD.md`, section 10).

### How often the rule applies

The share of the matches that the rule flags, over the test leagues together. `none` means that there was no such match.

| World | Matches | Nights 1 to 5 | Nights 6 to 10 | Nights 11 to 15 | Nights 16 to 20 | Nights 21 to 25 | Nights 26 to 30 | Nights 31 to 35 | Nights 36 to 40 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `three a night` | across the pools | none | none | none | none | 98.7% | 51.5% | 5.1% | 0.1% |
| `three a night` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `one a night` | across the pools | none | none | none | none | 100.0% | 99.9% | 96.7% | 78.5% |
| `one a night` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `six a night` | across the pools | none | none | none | none | 76.5% | 2.5% | 0.0% | 0.0% |
| `six a night` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `no real gap` | across the pools | none | none | none | none | 98.7% | 51.5% | 5.1% | 0.1% |
| `no real gap` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `noisier links` | across the pools | none | none | none | none | 98.7% | 51.5% | 5.1% | 0.1% |
| `noisier links` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `same travellers` | across the pools | none | none | none | none | 100.0% | 100.0% | 100.0% | 100.0% |
| `same travellers` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `larger group` | across the pools | none | none | none | none | 100.0% | 99.7% | 88.0% | 48.0% |
| `larger group` | inside a pool | 8.2% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `changing skill` | across the pools | none | none | none | none | 98.7% | 51.5% | 5.1% | 0.1% |
| `changing skill` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `loose pool` | across the pools | none | none | none | none | none | none | none | none |
| `loose pool` | inside a pool | 1.2% | 8.8% | 7.9% | 1.7% | 0.2% | 0.0% | 0.0% | 0.0% |
| `fed wins` | across the pools | none | none | none | none | 66.9% | none | none | none |
| `fed wins` | inside a pool | 9.4% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

The extra weight that each setting gave in a league: the sum of the weights minus 0.90 for each match, as the mean over the test leagues. The third row of a world is for the controls: the number of bridges that they had not paid back at the end.

The rule can also flag early matches inside a pool, in nights when few players have met. That part of its extra weight stands in the second row.

| World | What | `cross-pool matches as tournament` (E) | `bridges x1.5` (E) | `bridges x2` (E) | `bridges x3` (E) | `elsewhere x1.5` (E) | `elsewhere x2` (E) | `elsewhere x3` (E) | `true cross-pool x2` (E) | `true cross-pool x3` (E) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `three a night` | weight across the pools | 6.0000 | 10.4906 | 20.9812 | 41.9625 | 0.0000 | 0.0000 | 0.0000 | 54.0000 | 108.0000 |
| `three a night` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 17.4791 | 34.9582 | 69.9165 | 0.0000 | 0.0000 |
| `three a night` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `one a night` | weight across the pools | 2.0000 | 8.4375 | 16.8750 | 33.7500 | 0.0000 | 0.0000 | 0.0000 | 18.0000 | 36.0000 |
| `one a night` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 15.4260 | 30.8520 | 61.7040 | 0.0000 | 0.0000 |
| `one a night` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `six a night` | weight across the pools | 12.0000 | 10.6549 | 21.3097 | 42.6195 | 0.0000 | 0.0000 | 0.0000 | 108.0000 | 216.0000 |
| `six a night` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 17.6434 | 35.2868 | 70.5735 | 0.0000 | 0.0000 |
| `six a night` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `no real gap` | weight across the pools | 6.0000 | 10.4906 | 20.9812 | 41.9625 | 0.0000 | 0.0000 | 0.0000 | 54.0000 | 108.0000 |
| `no real gap` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 17.4791 | 34.9582 | 69.9165 | 0.0000 | 0.0000 |
| `no real gap` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `noisier links` | weight across the pools | 6.0000 | 10.4906 | 20.9812 | 41.9625 | 0.0000 | 0.0000 | 0.0000 | 54.0000 | 108.0000 |
| `noisier links` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 17.4791 | 34.9582 | 69.9165 | 0.0000 | 0.0000 |
| `noisier links` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `same travellers` | weight across the pools | 6.0000 | 27.0000 | 54.0000 | 108.0000 | 0.0000 | 0.0000 | 0.0000 | 54.0000 | 108.0000 |
| `same travellers` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 33.9885 | 67.9770 | 135.9540 | 0.0000 | 0.0000 |
| `same travellers` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `larger group` | weight across the pools | 6.0000 | 22.6631 | 45.3263 | 90.6525 | 0.0000 | 0.0000 | 0.0000 | 54.0000 | 108.0000 |
| `larger group` | weight inside a pool | 0.0000 | 7.2191 | 14.4383 | 28.8765 | 29.8823 | 59.7645 | 119.5290 | 0.0000 | 0.0000 |
| `larger group` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `changing skill` | weight across the pools | 6.0000 | 10.4906 | 20.9812 | 41.9625 | 0.0000 | 0.0000 | 0.0000 | 54.0000 | 108.0000 |
| `changing skill` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 17.4791 | 34.9582 | 69.9165 | 0.0000 | 0.0000 |
| `changing skill` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `loose pool` | weight across the pools | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| `loose pool` | weight inside a pool | 0.0000 | 4.0129 | 8.0258 | 16.0515 | 4.0129 | 8.0258 | 16.0515 | 0.0000 | 0.0000 |
| `loose pool` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |
| `fed wins` | weight across the pools | 1.5000 | 4.5169 | 9.0337 | 18.0675 | 0.0000 | 0.0000 | 0.0000 | 13.5000 | 27.0000 |
| `fed wins` | weight inside a pool | 0.0000 | 6.9885 | 13.9770 | 27.9540 | 11.5054 | 23.0108 | 46.0215 | 0.0000 | 0.0000 |
| `fed wins` | bridges not paid back | - | - | - | - | 0.0000 | 0.0000 | 0.0000 | - | - |

(E): needs an approved exception (`METHOD.md`, section 10).

### When the engine calls the group connected

The engine's own `connected`, with its present settings. The first number is the share of the group's players whom it calls connected after night 20, when the pools have never met. The second is the number of cross-pool matches until it first calls every player of the group connected, looked at after that night and after each later one: the median over the test leagues that get there. The last is the share of leagues that never do.

**0 cross-pool matches means that the engine already called the isolated group connected.** The code of the engine can count a group as connected when it has at least half as many players as the largest one, also when it never met anybody else.

| World | Connected after night 20 | Cross-pool matches until all are | Never |
| --- | --- | --- | --- |
| `three a night` | 0.0% | 6 | 0.0% |
| `one a night` | 0.0% | 4 | 0.0% |
| `six a night` | 0.0% | 12 | 0.0% |
| `no real gap` | 0.0% | 6 | 0.0% |
| `noisier links` | 0.0% | 6 | 0.0% |
| `same travellers` | 0.0% | 9 | 0.0% |
| `larger group` | 100.0% | 0 | 0.0% |
| `changing skill` | 0.0% | 6 | 0.0% |

### Ratings held at the end of the range

The engine keeps every rating from 2 to 8. This is the share of the test leagues in which that cut the change of a rating short at least once, in the league itself, in `fed wins` the one with the fed wins. The ratings of such a league also depend on where that end is. There is no verdict.

| World | `present` | `cross-pool matches as tournament` (E) | `bridges x1.5` (E) | `bridges x2` (E) | `bridges x3` (E) | `elsewhere x1.5` (E) | `elsewhere x2` (E) | `elsewhere x3` (E) | `true cross-pool x2` (E) | `true cross-pool x3` (E) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `three a night` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `one a night` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `six a night` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `no real gap` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `noisier links` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `same travellers` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `larger group` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `changing skill` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `loose pool` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `fed wins` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

(E): needs an approved exception (`METHOD.md`, section 10).

### In `three a night`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.4029 | 0.21306 | 0.21306 | 0.22625 | 0.22625 | 0.2125 | 0.2049 | 0.8528 | 0.8207 |
| `cross-pool matches as tournament` (E) | `present` | +0.0163 no material difference | +0.00162 better | +0.00162 better | -0.00004 no material difference | -0.00004 no material difference | -0.0010 no material difference | -0.0020 no material difference | -0.0008 no material difference | -0.0024 no material difference |
| `bridges x1.5` (E) | `present` | +0.0461 better | +0.00475 better | +0.00475 better | -0.00012 no material difference | -0.00012 no material difference | -0.0005 no material difference | -0.0016 no material difference | 0.0000 no material difference | -0.0011 no material difference |
| `bridges x2` (E) | `present` | +0.0870 better | +0.00737 better | +0.00848 better | -0.00055 no material difference | -0.00033 no material difference | -0.0016 no material difference | -0.0042 no material difference | -0.0005 no material difference | -0.0042 not settled |
| `bridges x3` (E) | `present` | +0.1533 better | +0.01121 better | +0.01365 better | -0.00142 worse | -0.00100 not settled | -0.0050 no material difference | -0.0119 worse | -0.0035 no material difference | -0.0110 worse |
| `elsewhere x1.5` (E) | `present` | 0.0000 no material difference | -0.00008 no material difference | -0.00008 no material difference | -0.00011 no material difference | -0.00011 no material difference | -0.0010 no material difference | +0.0001 no material difference | -0.0010 no material difference | -0.0001 no material difference |
| `elsewhere x2` (E) | `present` | +0.0001 no material difference | -0.00108 worse | -0.00021 no material difference | -0.00055 no material difference | -0.00032 no material difference | -0.0028 no material difference | +0.0001 no material difference | -0.0027 no material difference | +0.0004 no material difference |
| `elsewhere x3` (E) | `present` | +0.0004 no material difference | -0.00245 worse | -0.00069 not settled | -0.00143 worse | -0.00101 worse | -0.0085 not settled | -0.0003 no material difference | -0.0079 not settled | +0.0004 no material difference |
| `true cross-pool x2` (E) | `present` | +0.1181 better | +0.01052 better | +0.01052 better | -0.00054 no material difference | -0.00054 no material difference | -0.0131 worse | -0.0259 worse | -0.0125 worse | -0.0299 worse |
| `true cross-pool x3` (E) | `present` | +0.1787 better | +0.01533 better | +0.01533 better | -0.00150 worse | -0.00150 worse | -0.0346 worse | -0.0632 worse | -0.0343 worse | -0.0703 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0461 better | +0.00482 better | +0.00482 better | -0.00001 no material difference | -0.00001 no material difference | +0.0005 no material difference | -0.0017 no material difference | +0.0009 no material difference | -0.0010 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0869 better | +0.00845 better | +0.00870 better | -0.00001 no material difference | -0.00001 no material difference | +0.0013 no material difference | -0.0043 no material difference | +0.0022 no material difference | -0.0046 not settled |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.1529 better | +0.01366 better | +0.01434 better | +0.00001 no material difference | +0.00002 no material difference | +0.0035 no material difference | -0.0115 worse | +0.0044 no material difference | -0.0114 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `one a night`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.5206 | 0.22679 | 0.22679 | 0.22578 | 0.22578 | 0.2107 | 0.1994 | 0.8539 | 0.8281 |
| `cross-pool matches as tournament` (E) | `present` | +0.0077 no material difference | +0.00093 not settled | +0.00093 not settled | -0.00002 no material difference | -0.00002 no material difference | -0.0004 no material difference | -0.0007 no material difference | -0.0003 no material difference | -0.0011 no material difference |
| `bridges x1.5` (E) | `present` | +0.0329 better | +0.00388 better | +0.00388 better | -0.00010 no material difference | -0.00010 no material difference | -0.0020 no material difference | -0.0034 no material difference | -0.0018 no material difference | -0.0053 not settled |
| `bridges x2` (E) | `present` | +0.0634 better | +0.00657 better | +0.00718 better | -0.00052 no material difference | -0.00026 no material difference | -0.0048 no material difference | -0.0086 not settled | -0.0048 no material difference | -0.0116 worse |
| `bridges x3` (E) | `present` | +0.1178 better | +0.01068 better | +0.01232 better | -0.00132 worse | -0.00078 no material difference | -0.0126 worse | -0.0231 worse | -0.0116 worse | -0.0301 worse |
| `elsewhere x1.5` (E) | `present` | +0.0001 no material difference | -0.00006 no material difference | -0.00006 no material difference | -0.00008 no material difference | -0.00008 no material difference | -0.0027 no material difference | +0.0001 no material difference | -0.0024 no material difference | -0.0006 no material difference |
| `elsewhere x2` (E) | `present` | +0.0002 no material difference | -0.00046 no material difference | -0.00015 no material difference | -0.00049 no material difference | -0.00022 no material difference | -0.0069 no material difference | +0.0001 no material difference | -0.0065 no material difference | -0.0008 no material difference |
| `elsewhere x3` (E) | `present` | +0.0005 no material difference | -0.00113 worse | -0.00049 no material difference | -0.00126 worse | -0.00070 no material difference | -0.0196 worse | +0.0001 no material difference | -0.0186 worse | -0.0016 no material difference |
| `true cross-pool x2` (E) | `present` | +0.0642 better | +0.00728 better | +0.00728 better | -0.00025 no material difference | -0.00025 no material difference | -0.0054 no material difference | -0.0103 worse | -0.0050 no material difference | -0.0140 worse |
| `true cross-pool x3` (E) | `present` | +0.1186 better | +0.01252 better | +0.01252 better | -0.00069 no material difference | -0.00069 no material difference | -0.0138 worse | -0.0272 worse | -0.0129 worse | -0.0362 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0329 better | +0.00394 better | +0.00394 better | -0.00002 no material difference | -0.00002 no material difference | +0.0006 no material difference | -0.0035 no material difference | +0.0006 no material difference | -0.0047 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0633 better | +0.00702 better | +0.00733 better | -0.00003 no material difference | -0.00004 no material difference | +0.0021 no material difference | -0.0088 not settled | +0.0017 no material difference | -0.0108 worse |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.1173 better | +0.01181 better | +0.01281 better | -0.00006 no material difference | -0.00008 no material difference | +0.0070 not settled | -0.0232 worse | +0.0070 not settled | -0.0285 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `six a night`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.2853 | 0.20068 | 0.20068 | 0.22586 | 0.22586 | 0.2082 | 0.2030 | 0.8575 | 0.8228 |
| `cross-pool matches as tournament` (E) | `present` | +0.0195 no material difference | +0.00163 better | +0.00163 better | -0.00007 no material difference | -0.00007 no material difference | -0.0016 no material difference | -0.0032 no material difference | -0.0016 no material difference | -0.0053 no material difference |
| `bridges x1.5` (E) | `present` | +0.0374 better | +0.00343 better | +0.00343 better | -0.00011 no material difference | -0.00011 no material difference | -0.0003 no material difference | -0.0006 no material difference | +0.0002 no material difference | -0.0007 no material difference |
| `bridges x2` (E) | `present` | +0.0698 better | +0.00496 better | +0.00606 better | -0.00044 no material difference | -0.00031 no material difference | -0.0009 no material difference | -0.0017 no material difference | -0.0002 no material difference | -0.0019 no material difference |
| `bridges x3` (E) | `present` | +0.1190 better | +0.00727 better | +0.00951 better | -0.00120 worse | -0.00097 not settled | -0.0030 no material difference | -0.0053 no material difference | -0.0019 no material difference | -0.0077 not settled |
| `elsewhere x1.5` (E) | `present` | 0.0000 no material difference | -0.00113 worse | -0.00011 no material difference | -0.00027 no material difference | -0.00012 no material difference | -0.0005 no material difference | +0.0003 no material difference | -0.0001 no material difference | 0.0000 no material difference |
| `elsewhere x2` (E) | `present` | +0.0001 no material difference | -0.00129 worse | -0.00029 no material difference | -0.00047 no material difference | -0.00035 no material difference | -0.0014 no material difference | +0.0005 no material difference | -0.0016 no material difference | +0.0003 no material difference |
| `elsewhere x3` (E) | `present` | +0.0004 no material difference | -0.00290 worse | -0.00086 not settled | -0.00129 worse | -0.00109 worse | -0.0045 no material difference | +0.0008 no material difference | -0.0039 no material difference | -0.0002 no material difference |
| `true cross-pool x2` (E) | `present` | +0.1054 better | +0.00785 better | +0.00881 better | -0.00107 worse | -0.00099 not settled | -0.0219 worse | -0.0409 worse | -0.0212 worse | -0.0488 worse |
| `true cross-pool x3` (E) | `present` | +0.1288 better | +0.01022 better | +0.01097 better | -0.00262 worse | -0.00271 worse | -0.0571 worse | -0.0951 worse | -0.0569 worse | -0.1070 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0373 better | +0.00456 better | +0.00354 better | +0.00016 no material difference | +0.00001 no material difference | +0.0002 no material difference | -0.0009 no material difference | +0.0003 no material difference | -0.0007 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0697 better | +0.00625 better | +0.00635 better | +0.00003 no material difference | +0.00003 no material difference | +0.0006 no material difference | -0.0023 no material difference | +0.0014 no material difference | -0.0022 no material difference |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.1187 better | +0.01017 better | +0.01037 better | +0.00009 no material difference | +0.00012 no material difference | +0.0015 no material difference | -0.0061 no material difference | +0.0021 no material difference | -0.0075 not settled |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `no real gap`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.0766 | 0.22737 | 0.22737 | 0.22599 | 0.22599 | 0.2084 | 0.2011 | 0.8576 | 0.8284 |
| `cross-pool matches as tournament` (E) | `present` | +0.0001 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00004 no material difference | -0.00004 no material difference | -0.0008 no material difference | -0.0020 no material difference | -0.0005 no material difference | -0.0033 no material difference |
| `bridges x1.5` (E) | `present` | +0.0003 no material difference | 0.00000 no material difference | 0.00000 no material difference | -0.00013 no material difference | -0.00013 no material difference | -0.0007 no material difference | -0.0014 no material difference | -0.0005 no material difference | -0.0009 no material difference |
| `bridges x2` (E) | `present` | -0.0024 no material difference | -0.00040 no material difference | -0.00016 no material difference | -0.00058 no material difference | -0.00035 no material difference | -0.0018 no material difference | -0.0037 no material difference | -0.0016 no material difference | -0.0050 not settled |
| `bridges x3` (E) | `present` | -0.0126 no material difference | -0.00128 worse | -0.00091 not settled | -0.00147 worse | -0.00103 worse | -0.0055 no material difference | -0.0109 worse | -0.0050 no material difference | -0.0148 worse |
| `elsewhere x1.5` (E) | `present` | 0.0000 no material difference | -0.00008 no material difference | -0.00008 no material difference | -0.00013 no material difference | -0.00013 no material difference | -0.0013 no material difference | 0.0000 no material difference | -0.0010 no material difference | -0.0006 no material difference |
| `elsewhere x2` (E) | `present` | -0.0001 no material difference | -0.00049 no material difference | -0.00023 no material difference | -0.00059 no material difference | -0.00036 no material difference | -0.0034 no material difference | -0.0001 no material difference | -0.0027 no material difference | -0.0008 no material difference |
| `elsewhere x3` (E) | `present` | -0.0003 no material difference | -0.00124 worse | -0.00072 not settled | -0.00150 worse | -0.00108 worse | -0.0096 not settled | -0.0008 no material difference | -0.0089 not settled | -0.0019 no material difference |
| `true cross-pool x2` (E) | `present` | -0.0076 no material difference | -0.00046 no material difference | -0.00046 no material difference | -0.00055 no material difference | -0.00055 no material difference | -0.0126 worse | -0.0277 worse | -0.0113 worse | -0.0342 worse |
| `true cross-pool x3` (E) | `present` | -0.0232 not settled | -0.00177 worse | -0.00173 worse | -0.00168 worse | -0.00157 worse | -0.0353 worse | -0.0689 worse | -0.0327 worse | -0.0804 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0003 no material difference | +0.00008 no material difference | +0.00008 no material difference | 0.00000 no material difference | 0.00000 no material difference | +0.0007 no material difference | -0.0014 no material difference | +0.0005 no material difference | -0.0004 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | -0.0023 no material difference | +0.00009 no material difference | +0.00006 no material difference | +0.00001 no material difference | +0.00001 no material difference | +0.0016 no material difference | -0.0036 no material difference | +0.0011 no material difference | -0.0041 not settled |
| `bridges x3` (E) | `elsewhere x3` (E) | -0.0123 no material difference | -0.00005 no material difference | -0.00018 no material difference | +0.00003 no material difference | +0.00005 no material difference | +0.0041 no material difference | -0.0102 worse | +0.0039 no material difference | -0.0128 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `noisier links`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.4276 | 0.21683 | 0.21683 | 0.22697 | 0.22697 | 0.2156 | 0.2162 | 0.8510 | 0.8034 |
| `cross-pool matches as tournament` (E) | `present` | +0.0142 no material difference | +0.00135 better | +0.00135 better | -0.00009 no material difference | -0.00009 no material difference | -0.0023 no material difference | -0.0048 no material difference | -0.0020 no material difference | -0.0055 no material difference |
| `bridges x1.5` (E) | `present` | +0.0402 better | +0.00395 better | +0.00395 better | -0.00026 no material difference | -0.00026 no material difference | -0.0016 no material difference | -0.0034 no material difference | -0.0007 no material difference | -0.0050 not settled |
| `bridges x2` (E) | `present` | +0.0757 better | +0.00699 better | +0.00699 better | -0.00065 no material difference | -0.00065 no material difference | -0.0040 no material difference | -0.0085 not settled | -0.0026 no material difference | -0.0096 not settled |
| `bridges x3` (E) | `present` | +0.1309 better | +0.00859 better | +0.01094 better | -0.00224 worse | -0.00178 worse | -0.0110 worse | -0.0226 worse | -0.0095 not settled | -0.0254 worse |
| `elsewhere x1.5` (E) | `present` | 0.0000 no material difference | -0.00005 no material difference | -0.00005 no material difference | -0.00010 no material difference | -0.00010 no material difference | -0.0009 no material difference | 0.0000 no material difference | -0.0008 no material difference | +0.0003 no material difference |
| `elsewhere x2` (E) | `present` | +0.0001 no material difference | -0.00015 no material difference | -0.00015 no material difference | -0.00028 no material difference | -0.00028 no material difference | -0.0026 no material difference | 0.0000 no material difference | -0.0021 no material difference | +0.0012 no material difference |
| `elsewhere x3` (E) | `present` | +0.0004 no material difference | -0.00235 worse | -0.00052 no material difference | -0.00152 worse | -0.00088 not settled | -0.0078 no material difference | -0.0005 no material difference | -0.0072 not settled | +0.0007 no material difference |
| `true cross-pool x2` (E) | `present` | +0.1027 better | +0.00864 better | +0.00864 better | -0.00110 worse | -0.00110 worse | -0.0284 worse | -0.0549 worse | -0.0272 worse | -0.0637 worse |
| `true cross-pool x3` (E) | `present` | +0.1549 better | +0.01106 better | +0.01201 better | -0.00295 worse | -0.00289 worse | -0.0699 worse | -0.1234 worse | -0.0689 worse | -0.1356 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0402 better | +0.00400 better | +0.00400 better | -0.00016 no material difference | -0.00016 no material difference | -0.0007 no material difference | -0.0035 no material difference | +0.0001 no material difference | -0.0053 not settled |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0755 better | +0.00714 better | +0.00714 better | -0.00037 no material difference | -0.00037 no material difference | -0.0015 no material difference | -0.0085 not settled | -0.0004 no material difference | -0.0108 worse |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.1305 better | +0.01094 better | +0.01146 better | -0.00072 not settled | -0.00089 not settled | -0.0033 no material difference | -0.0221 worse | -0.0023 no material difference | -0.0260 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `same travellers`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.4815 | 0.22218 | 0.22218 | 0.22673 | 0.22673 | 0.2215 | 0.2270 | 0.8391 | 0.7986 |
| `cross-pool matches as tournament` (E) | `present` | +0.0053 no material difference | +0.00058 no material difference | +0.00058 no material difference | -0.00004 no material difference | -0.00004 no material difference | -0.0009 no material difference | -0.0021 no material difference | -0.0009 no material difference | -0.0023 no material difference |
| `bridges x1.5` (E) | `present` | +0.0195 no material difference | +0.00202 better | +0.00202 better | -0.00016 no material difference | -0.00016 no material difference | -0.0041 no material difference | -0.0093 not settled | -0.0036 no material difference | -0.0104 worse |
| `bridges x2` (E) | `present` | +0.0317 better | +0.00248 better | +0.00308 better | -0.00054 no material difference | -0.00034 no material difference | -0.0083 not settled | -0.0189 worse | -0.0076 not settled | -0.0200 worse |
| `bridges x3` (E) | `present` | +0.0462 better | +0.00256 better | +0.00384 better | -0.00120 worse | -0.00080 no material difference | -0.0176 worse | -0.0402 worse | -0.0150 worse | -0.0410 worse |
| `elsewhere x1.5` (E) | `present` | +0.0002 no material difference | -0.00013 no material difference | -0.00013 no material difference | -0.00025 no material difference | -0.00025 no material difference | -0.0082 no material difference | -0.0003 no material difference | -0.0087 not settled | -0.0012 no material difference |
| `elsewhere x2` (E) | `present` | +0.0005 no material difference | -0.00035 no material difference | -0.00035 no material difference | -0.00065 no material difference | -0.00065 no material difference | -0.0210 worse | -0.0006 no material difference | -0.0225 worse | -0.0020 no material difference |
| `elsewhere x3` (E) | `present` | +0.0012 no material difference | -0.00198 worse | -0.00110 worse | -0.00209 worse | -0.00190 worse | -0.0555 worse | -0.0017 no material difference | -0.0591 worse | -0.0011 no material difference |
| `true cross-pool x2` (E) | `present` | +0.0317 better | +0.00312 better | +0.00312 better | -0.00032 no material difference | -0.00032 no material difference | -0.0080 no material difference | -0.0189 worse | -0.0075 not settled | -0.0202 worse |
| `true cross-pool x3` (E) | `present` | +0.0461 better | +0.00398 better | +0.00398 better | -0.00066 no material difference | -0.00066 no material difference | -0.0168 worse | -0.0401 worse | -0.0146 worse | -0.0415 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0193 no material difference | +0.00215 better | +0.00215 better | +0.00008 no material difference | +0.00008 no material difference | +0.0041 no material difference | -0.0090 not settled | +0.0051 no material difference | -0.0092 not settled |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0312 better | +0.00283 better | +0.00343 better | +0.00011 no material difference | +0.00031 no material difference | +0.0127 better | -0.0183 worse | +0.0148 better | -0.0179 worse |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.0450 better | +0.00455 better | +0.00494 better | +0.00089 not settled | +0.00110 better | +0.0379 better | -0.0385 worse | +0.0441 better | -0.0400 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `larger group`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.4547 | 0.21899 | 0.21899 | 0.22677 | 0.22677 | 0.2074 | 0.2066 | 0.8521 | 0.8451 |
| `cross-pool matches as tournament` (E) | `present` | +0.0128 no material difference | +0.00138 better | +0.00138 better | -0.00004 no material difference | -0.00004 no material difference | -0.0009 no material difference | -0.0013 no material difference | -0.0010 no material difference | -0.0014 no material difference |
| `bridges x1.5` (E) | `present` | +0.0521 better | +0.00542 better | +0.00542 better | -0.00020 no material difference | -0.00020 no material difference | -0.0030 no material difference | -0.0048 no material difference | -0.0033 no material difference | -0.0055 no material difference |
| `bridges x2` (E) | `present` | +0.0968 better | +0.00950 better | +0.00950 better | -0.00051 no material difference | -0.00051 no material difference | -0.0076 no material difference | -0.0118 worse | -0.0080 not settled | -0.0136 worse |
| `bridges x3` (E) | `present` | +0.1668 better | +0.01271 better | +0.01483 better | -0.00179 worse | -0.00147 worse | -0.0213 worse | -0.0313 worse | -0.0227 worse | -0.0354 worse |
| `elsewhere x1.5` (E) | `present` | 0.0000 no material difference | -0.00018 no material difference | -0.00018 no material difference | -0.00017 no material difference | -0.00017 no material difference | -0.0066 no material difference | +0.0001 no material difference | -0.0065 no material difference | -0.0003 no material difference |
| `elsewhere x2` (E) | `present` | +0.0001 no material difference | -0.00046 no material difference | -0.00046 no material difference | -0.00046 no material difference | -0.00046 no material difference | -0.0164 worse | +0.0001 no material difference | -0.0163 worse | -0.0002 no material difference |
| `elsewhere x3` (E) | `present` | +0.0003 no material difference | -0.00246 worse | -0.00129 worse | -0.00171 worse | -0.00139 worse | -0.0427 worse | -0.0002 no material difference | -0.0433 worse | -0.0006 no material difference |
| `true cross-pool x2` (E) | `present` | +0.0998 better | +0.00969 better | +0.00969 better | -0.00055 no material difference | -0.00055 no material difference | -0.0120 worse | -0.0177 worse | -0.0132 worse | -0.0189 worse |
| `true cross-pool x3` (E) | `present` | +0.1691 better | +0.01505 better | +0.01505 better | -0.00151 worse | -0.00151 worse | -0.0318 worse | -0.0452 worse | -0.0340 worse | -0.0497 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0521 better | +0.00560 better | +0.00560 better | -0.00003 no material difference | -0.00003 no material difference | +0.0036 no material difference | -0.0048 no material difference | +0.0033 no material difference | -0.0052 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0967 better | +0.00996 better | +0.00996 better | -0.00005 no material difference | -0.00005 no material difference | +0.0087 not settled | -0.0119 worse | +0.0083 not settled | -0.0134 worse |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.1664 better | +0.01517 better | +0.01612 better | -0.00008 no material difference | -0.00008 no material difference | +0.0214 better | -0.0311 worse | +0.0207 better | -0.0348 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `changing skill`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gap error between the pools | Brier score across the pools, own a | Brier score across the pools, present a | Brier score inside the pools, own a | Brier score inside the pools, present a | rating error in the main pool | rating error in the group | rank correlation in the main pool | rank correlation in the group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.3926 | 0.21034 | 0.21034 | 0.22036 | 0.22036 | 0.2658 | 0.2571 | 0.8540 | 0.8012 |
| `cross-pool matches as tournament` (E) | `present` | +0.0154 no material difference | +0.00151 better | +0.00151 better | -0.00003 no material difference | -0.00003 no material difference | -0.0005 no material difference | -0.0013 no material difference | -0.0006 no material difference | -0.0016 no material difference |
| `bridges x1.5` (E) | `present` | +0.0438 better | +0.00444 better | +0.00444 better | -0.00012 no material difference | -0.00012 no material difference | -0.0001 no material difference | -0.0015 no material difference | +0.0002 no material difference | -0.0010 no material difference |
| `bridges x2` (E) | `present` | +0.0827 better | +0.00695 better | +0.00789 better | -0.00061 no material difference | -0.00033 no material difference | -0.0008 no material difference | -0.0041 no material difference | 0.0000 no material difference | -0.0045 not settled |
| `bridges x3` (E) | `present` | +0.1450 better | +0.01050 better | +0.01252 better | -0.00156 worse | -0.00104 worse | -0.0036 no material difference | -0.0119 worse | -0.0022 no material difference | -0.0098 not settled |
| `elsewhere x1.5` (E) | `present` | 0.0000 no material difference | -0.00009 no material difference | -0.00009 no material difference | -0.00010 no material difference | -0.00010 no material difference | -0.0007 no material difference | +0.0003 no material difference | -0.0008 no material difference | +0.0001 no material difference |
| `elsewhere x2` (E) | `present` | 0.0000 no material difference | -0.00099 not settled | -0.00025 no material difference | -0.00059 no material difference | -0.00031 no material difference | -0.0023 no material difference | +0.0003 no material difference | -0.0024 no material difference | -0.0008 no material difference |
| `elsewhere x3` (E) | `present` | +0.0001 no material difference | -0.00232 worse | -0.00082 not settled | -0.00156 worse | -0.00104 worse | -0.0077 not settled | 0.0000 no material difference | -0.0072 not settled | -0.0012 no material difference |
| `true cross-pool x2` (E) | `present` | +0.1113 better | +0.00971 better | +0.00971 better | -0.00052 no material difference | -0.00052 no material difference | -0.0087 not settled | -0.0203 worse | -0.0081 not settled | -0.0159 worse |
| `true cross-pool x3` (E) | `present` | +0.1681 better | +0.01399 better | +0.01399 better | -0.00150 worse | -0.00150 worse | -0.0262 worse | -0.0544 worse | -0.0225 worse | -0.0480 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.0438 better | +0.00453 better | +0.00453 better | -0.00002 no material difference | -0.00002 no material difference | +0.0006 no material difference | -0.0018 no material difference | +0.0009 no material difference | -0.0011 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.0827 better | +0.00794 better | +0.00814 better | -0.00002 no material difference | -0.00002 no material difference | +0.0015 no material difference | -0.0044 no material difference | +0.0024 no material difference | -0.0037 not settled |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.1449 better | +0.01282 better | +0.01334 better | -0.00001 no material difference | +0.00001 no material difference | +0.0041 no material difference | -0.0119 worse | +0.0050 no material difference | -0.0086 not settled |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `loose pool`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | Brier score, own a | Brier score, present a | rating error, own stretch | rank correlation |
| --- | --- | --- | --- | --- | --- |
| `present` | its own scores | 0.23513 | 0.23513 | 0.3281 | 0.7419 |
| `cross-pool matches as tournament` (E) | `present` | 0.00000 no material difference | 0.00000 no material difference | 0.0000 no material difference | 0.0000 no material difference |
| `bridges x1.5` (E) | `present` | -0.00011 no material difference | -0.00012 no material difference | -0.0023 no material difference | -0.0011 no material difference |
| `bridges x2` (E) | `present` | -0.00039 no material difference | -0.00045 no material difference | -0.0073 no material difference | -0.0054 no material difference |
| `bridges x3` (E) | `present` | -0.00154 worse | -0.00181 worse | -0.0258 worse | -0.0204 worse |
| `elsewhere x1.5` (E) | `present` | -0.00015 no material difference | -0.00016 no material difference | -0.0019 no material difference | -0.0019 no material difference |
| `elsewhere x2` (E) | `present` | -0.00047 no material difference | -0.00054 no material difference | -0.0063 no material difference | -0.0047 no material difference |
| `elsewhere x3` (E) | `present` | -0.00161 worse | -0.00200 worse | -0.0231 worse | -0.0196 worse |
| `true cross-pool x2` (E) | `present` | 0.00000 no material difference | 0.00000 no material difference | 0.0000 no material difference | 0.0000 no material difference |
| `true cross-pool x3` (E) | `present` | 0.00000 no material difference | 0.00000 no material difference | 0.0000 no material difference | 0.0000 no material difference |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | +0.00004 no material difference | +0.00004 no material difference | -0.0004 no material difference | +0.0008 no material difference |
| `bridges x2` (E) | `elsewhere x2` (E) | +0.00008 no material difference | +0.00009 no material difference | -0.0010 no material difference | -0.0007 no material difference |
| `bridges x3` (E) | `elsewhere x3` (E) | +0.00008 no material difference | +0.00019 not settled | -0.0028 no material difference | -0.0008 not settled |

(E): needs an approved exception (`METHOD.md`, section 10).

Fits: here no `a` is at its bound and no stretch is unusable.

### In `fed wins`

The first row has the scores of `present` itself. Every other row has a difference from what it is compared with, where above 0 favours the setting, and the verdict.

| Setting | Compared with | gain per fed match | mean gain afterwards |
| --- | --- | --- | --- |
| `present` | its own scores | 0.08543 | 0.7523 |
| `cross-pool matches as tournament` (E) | `present` | -0.00723 worse | -0.0650 worse |
| `bridges x1.5` (E) | `present` | -0.02092 worse | -0.1892 worse |
| `bridges x2` (E) | `present` | -0.03940 worse | -0.3589 worse |
| `bridges x3` (E) | `present` | -0.07095 worse | -0.6555 worse |
| `elsewhere x1.5` (E) | `present` | 0.00000 no material difference | -0.0001 no material difference |
| `elsewhere x2` (E) | `present` | 0.00000 no material difference | -0.0002 no material difference |
| `elsewhere x3` (E) | `present` | -0.00002 no material difference | -0.0006 no material difference |
| `true cross-pool x2` (E) | `present` | -0.05522 worse | -0.5061 worse |
| `true cross-pool x3` (E) | `present` | -0.09569 worse | -0.8927 worse |
| `bridges x1.5` (E) | `elsewhere x1.5` (E) | -0.02092 worse | -0.1891 worse |
| `bridges x2` (E) | `elsewhere x2` (E) | -0.03939 worse | -0.3588 worse |
| `bridges x3` (E) | `elsewhere x3` (E) | -0.07093 worse | -0.6550 worse |

(E): needs an approved exception (`METHOD.md`, section 10).

## The fits

The calibration `a` and the stretch `b` of each setting, from the tuning leagues. `at its bound` marks an `a` at an end of the grid, where the best one can lie outside. `unusable` marks a slope below 0.1 or none at all, and the stretch is then 1. `fed wins` needs neither.

| World | `present` | `win_weight 0.05` | `win_weight 0.10` | `win_weight 0.20` (E) | `win_weight 0.30` (E) | `win_weight 0.50` (E) | `win_weight 1.00` (E) | `K x0.8` | `K x1.2` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `as league` | a 0.450, b 1.032 | a 0.425, b 1.096 | a 0.400, b 1.160 | a 0.350, b 1.293 | a 0.300, b 1.431 | a 0.225, b 1.725 | a 0.125, b 2.602 | a 0.500, b 1.012 | a 0.425, b 1.041 |
| `average thrower` | a 0.450, b 1.036 | a 0.425, b 1.100 | a 0.400, b 1.165 | a 0.350, b 1.300 | a 0.300, b 1.439 | a 0.225, b 1.737 | a 0.125, b 2.626 | a 0.500, b 1.016 | a 0.425, b 1.044 |
| `changing skill` | a 0.475, b 0.954 | a 0.450, b 1.011 | a 0.425, b 1.069 | a 0.375, b 1.187 | a 0.325, b 1.310 | a 0.250, b 1.573 | a 0.150, b 2.352 | a 0.525, b 0.924 | a 0.450, b 0.972 |
| `less noise` | a 0.650, b 1.089 | a 0.600, b 1.175 | a 0.550, b 1.262 | a 0.475, b 1.443 | a 0.400, b 1.633 | a 0.300, b 2.045 | a 0.175, b 3.322 | a 0.700, b 1.067 | a 0.600, b 1.098 |
| `more noise` | a 0.225, b 0.879 | a 0.225, b 0.911 | a 0.225, b 0.943 | a 0.200, b 1.009 | a 0.175, b 1.077 | a 0.150, b 1.218 | a 0.100, b 1.611 | a 0.250, b 0.863 | a 0.200, b 0.885 |
| `wider skills` | a 0.550, b 1.011 | a 0.500, b 1.066 | a 0.475, b 1.123 | a 0.425, b 1.240 | a 0.375, b 1.364 | a 0.300, b 1.633 | a 0.175, b 2.463 | a 0.600, b 0.987 | a 0.500, b 1.022 |
| `coasting` | a 0.625, b 0.657 | a 0.550, b 0.732 | a 0.500, b 0.808 | a 0.425, b 0.964 | a 0.350, b 1.126 | a 0.250, b 1.472 | a 0.125, b 2.525 | a 0.675, b 0.647 | a 0.575, b 0.660 |
| `closing skill` | a 0.475, b 1.021 | a 0.450, b 1.085 | a 0.425, b 1.149 | a 0.375, b 1.282 | a 0.325, b 1.421 | a 0.250, b 1.718 | a 0.150, b 2.610 | a 0.525, b 1.001 | a 0.450, b 1.030 |

(E): needs an approved exception (`METHOD.md`, section 10).

| World | `present` | `cross-pool matches as tournament` (E) | `bridges x1.5` (E) | `bridges x2` (E) | `bridges x3` (E) | `elsewhere x1.5` (E) | `elsewhere x2` (E) | `elsewhere x3` (E) | `true cross-pool x2` (E) | `true cross-pool x3` (E) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `three a night` | a 0.400, b 1.017 | a 0.400, b 1.017 | a 0.400, b 1.017 | a 0.375, b 1.017 | a 0.350, b 1.017 | a 0.400, b 1.018 | a 0.375, b 1.020 | a 0.350, b 1.023 | a 0.400, b 1.016 | a 0.400, b 1.017 |
| `one a night` | a 0.400, b 1.027 | a 0.400, b 1.027 | a 0.400, b 1.027 | a 0.375, b 1.027 | a 0.350, b 1.028 | a 0.400, b 1.028 | a 0.375, b 1.029 | a 0.350, b 1.031 | a 0.400, b 1.026 | a 0.400, b 1.027 |
| `six a night` | a 0.425, b 1.024 | a 0.425, b 1.024 | a 0.425, b 1.025 | a 0.400, b 1.025 | a 0.375, b 1.027 | a 0.400, b 1.026 | a 0.400, b 1.027 | a 0.375, b 1.031 | a 0.400, b 1.023 | a 0.400, b 1.023 |
| `no real gap` | a 0.400, b 1.024 | a 0.400, b 1.024 | a 0.400, b 1.025 | a 0.375, b 1.026 | a 0.350, b 1.028 | a 0.400, b 1.025 | a 0.375, b 1.026 | a 0.350, b 1.028 | a 0.400, b 1.026 | a 0.375, b 1.028 |
| `noisier links` | a 0.375, b 1.014 | a 0.375, b 1.013 | a 0.375, b 1.014 | a 0.375, b 1.013 | a 0.325, b 1.013 | a 0.375, b 1.015 | a 0.375, b 1.016 | a 0.325, b 1.020 | a 0.375, b 1.008 | a 0.350, b 1.005 |
| `same travellers` | a 0.400, b 1.036 | a 0.400, b 1.036 | a 0.400, b 1.038 | a 0.375, b 1.039 | a 0.350, b 1.043 | a 0.400, b 1.037 | a 0.400, b 1.038 | a 0.350, b 1.041 | a 0.400, b 1.039 | a 0.400, b 1.043 |
| `larger group` | a 0.400, b 1.038 | a 0.400, b 1.038 | a 0.400, b 1.038 | a 0.400, b 1.038 | a 0.350, b 1.041 | a 0.400, b 1.039 | a 0.400, b 1.040 | a 0.350, b 1.044 | a 0.400, b 1.037 | a 0.400, b 1.037 |
| `changing skill` | a 0.425, b 0.911 | a 0.425, b 0.912 | a 0.425, b 0.912 | a 0.400, b 0.913 | a 0.375, b 0.915 | a 0.425, b 0.913 | a 0.400, b 0.915 | a 0.375, b 0.919 | a 0.425, b 0.919 | a 0.425, b 0.928 |
| `loose pool` | a 0.325, b 0.922 | a 0.325, b 0.922 | a 0.300, b 0.921 | a 0.300, b 0.921 | a 0.250, b 0.923 | a 0.300, b 0.923 | a 0.300, b 0.925 | a 0.275, b 0.931 | a 0.325, b 0.922 | a 0.325, b 0.922 |

(E): needs an approved exception (`METHOD.md`, section 10).

## How to run it

`uv run open-eval study --name win-weight-and-bridges --out <folder>`

`--jobs` sets the number of processes, which changes no result. `--compare <folder>` compares every line of the text files with those of a published report.

## Files

In every file with a setting, `needs_exception` says whether it needs an approved one.

- `comparisons.csv`: every comparison with its 95% interval, its corrected interval and its verdict (above 0 favours the setting).
- `scores.csv`: the mean score of every setting on every measure, also on those without a verdict.
- `fits.csv`: the calibration and the stretch of every setting.
- `throwing.csv`: every number about the thrower, by setting and way to throw.
- `one-match.csv`: what one match between equal teams does at each `win_weight`.
- `bridges.csv`: how many matches the rule flags, and the extra weight that each setting gave.
- `connected.csv`: when the engine calls the group connected.
- `clamped.csv`: in what share of the test leagues the end of the engine's range cut the change of a rating short.
- `outcomes.csv`: the outcomes of the reading rule, with what decided each.
- `curves.csv`: the thrower's mean gap after each match from the first thrown one on, with own stretch, and the mean gap error after each night from the first one with cross-pool matches on.
