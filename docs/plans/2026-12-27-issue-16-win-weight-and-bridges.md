# Plan: `win_weight` and bridge weighting on simulated leagues (issue #16)

Risk tier: High. The code decides nothing, reads no private data and changes no default. But it runs over many processes, and a wrong number or outcome here would be read as a reason to try a setting in a cycle, or not to.

Approval: this run is autonomous. The coordinating session accepted the study design, with nine changes that are part of the text below. The maintainer has not separately approved this plan.

Domain skills: `superpowers:test-driven-development`: invoke. `dataviz`: invoke for the figures. Django, Celery, allauth, API, React, Expo, email, web design: not applicable, because this is a command-line Python package.

Commits and pull requests say "Refs #16". The issue stays open: its tests on real play need matches submitted through OPEN, and only a cycle gives a ship verdict (`METHOD.md`, section 9).

## Two pull requests

1. This one: the study code, its tests on tiny sizes, the command, and this plan. The study itself is not run, not even in part.
2. The run: a new folder `reports/win-weight-and-bridges-2026-12/`, the README rows, and a comment on #16.

**The seed, sizes, worlds, settings, the bridge rule, formulas, measures, bars and the reading rule are fixed when this pull request merges.** If one of them has to change later, the work stops and the coordinating session decides. If a bug in the code is found after any result was seen, the report names it and says what changed, and the first output stays available in a commit. No test or trial uses the study's seed, not even for one league.

## What was known before the design

**From the engine's formula, not from a simulation.** The engine moves a rating by the difference between `(1 - w) * point share + w * result` and the expected point share, where `w` is `win_weight`. After a 0-11 loss the first part is 0 for every `w`. So from the same ratings that loss costs the same at every `w`. Single matches put through engine 1.1.0, between teams with equal ratings, gave these differences:

| `win_weight` | 0-11 | 9-11 | 11-9 | 11-0 |
| --- | --- | --- | --- | --- |
| 0 | -0.500 | -0.050 | +0.050 | +0.500 |
| 0.05 | -0.500 | -0.0725 | +0.0725 | +0.500 |
| 0.10 | -0.500 | -0.095 | +0.095 | +0.500 |
| 0.20 | -0.500 | -0.140 | +0.140 | +0.500 |
| 0.50 | -0.500 | -0.275 | +0.275 | +0.500 |
| 1.00 | -0.500 | -0.500 | +0.500 | +0.500 |

So a single narrow thrown loss costs more as `w` rises. The tanking route of the reading rule below will therefore probably fail for `win_weight`. The win part is also compared with an expected share of points and not with a chance to win. So favourites gain rating until the ratings have spread out, and the study has to measure that stretch.

**Pilots.** Three throwaway scripts ran with seeds 882 and 883. They printed no mean and no sign of a difference between two settings:

- Processor time: about 0.18 seconds a setting and league in part 1 and 0.09 in part 2.
- Standard deviations over 40 leagues of paired differences. At `w` 0.10 against 0: Brier 0.0008, drop per thrown match 0.002, mean gap afterwards 0.02. At a bridge weight of x2: gap error 0.02 to 0.03, Brier across pools 0.002 to 0.005, rank correlation in the group 0.02 to 0.06. With 400 leagues and the correction below, a half-width is about 0.21 of such a number.
- How often a bridge rule applies, by counting. A first rule compared the contacts of whole teams and stopped soon after two pools met. The rule below lasts longer, and was chosen for that. With 3 cross-pool matches a night it flags all of them for 5 nights, 52% in the next 5 and 4% after that. With 1 a night it still flags 77% in the last 5 nights. Inside a pool it flags 9% in the first 5 nights and none later. In a loose pool where 12 of 44 players come, it flags up to 6% of the matches in the first 15 nights.

**Trials of the finished code.** It was run at other seeds (7, 991, 4242 and 5517), with at most 3 test leagues a world, and the reports were read to check the text and the numbers. Nothing in the design was chosen from them. The review of the code found the points under "What the control can show" partly by looking at the present setting and the control in 3 such leagues. A trial with 3 test leagues, in which nothing was settled, also showed that the first version of the reading rule let a bridge weight point away without evidence.

The published isolation scenario (`reports/behavior-2026-11/`) was known too: a gap between two pools closes slowly.

## The study

### Seed, leagues, engine

- The seed is **20261228**. It stands in the code as a constant, and no option changes it.
- Each world has 500 leagues, numbered from 0. Leagues 0 to 99 are the **tuning leagues** and 100 to 499 the **test leagues**. The tuning leagues fit the calibration and the stretch of each setting. Every other published number from the simulation comes from the test leagues. The table of one match and `one-match.csv` come from the engine alone.
- League `n` starts from `seeded(20261228, "win weight", n)` in part 1 and `seeded(20261228, "bridges", n)` in part 2. Each kind of draw has its own generator, seeded in a fixed order from that one: skills of the pool, skills of the others, schedule, form, rallies, skill steps, closing edges, presence, exhibitions, exhibition form, exhibition rallies. A new kind goes last. So the worlds of a part share draws, and are **not independent confirmations** of each other. The report says so.
- The nights of the season (40, with the event from night 21 and 5 thrown nights) travel with the sizes, so that a test can use a shorter season. The published ones are constants that a test pins.
- Engine 1.1.0, base settings `v1` only, because a candidate is tested against `v1`. Matches are rated live, in order of play.

### Common to both parts

- 40 weekly nights with 3 rounds each, counted from 1. Everybody starts new, at 3.5.
- True skill: normal with mean 3.8 and SD 0.5 in part 1, clipped to 2.5 to 5.5. Part 2 has its own means and an SD of 0.4.
- A match is one game to 11, win by 2, entered as a league match (weight 0.90). The team difference is the difference of the teams' mean true skills plus a normal form term drawn for each match, of SD **0.6** unless a world says otherwise. The chance of a point is `expected_point_share` of that sum on the scale 2.9.
- "Changing skill": before each night after the first, every player's skill takes a normal step of SD 0.05, clipped to the same range. The thrower of part 1 keeps their skill.

### Scales

- **Nominal:** `to_truth_scale` of the repository, the conversion that #18 used. It moves a rating under `v1` to the scale of true skill without a fit.
- **Fitted stretch `b` of a setting in a world:** the slope of the nominal rating on true skill at the end of night 40, over the tuning leagues. In each league and pool, take each player's nominal rating minus the pool's mean, and true skill minus the pool's mean. `b` is the sum of the products of the two, divided by the sum of the squares of the second, over all players, pools and tuning leagues together. In part 1 the league with nothing thrown is used, and the thrower counts as a player. In part 2 the difference between the pools does not enter. `fed wins` gets neither `a` nor `b`, because its measures use neither.
- A slope that is not finite or is below 0.1 is unusable. `b` is then 1, and a line under every table that uses own stretch or own `a` names such settings, and those with an `a` at its bound.
- **Own stretch** divides by the setting's own `b`, and **present stretch** by the `b` of the present setting in that world.

**Win calibration `a`:** as in #19, the `a` on the grid 0.05 to 3.00 in steps of 0.025 with the lowest Brier score on the settled entered matches of the tuning leagues, pooled, for one world and setting (in part 1 with nothing thrown). A tie picks the smaller, and an `a` at an end is marked. **Own `a`** is the setting's, **present `a`** that of the present setting. The second asks what happens when only this setting changes.

A match is **settled** when each of its players has at least 5 earlier entered matches. This is the same under every setting.

### Part 1: `win_weight`

32 players, everybody in every round, random doubles. The first player is the **thrower**, with true skill 4.4. Nights 1 to 20 are normal, on nights 21 to 25 the thrower throws all 15 matches, and nights 26 to 40 are normal (45 matches of the thrower).

Each league is played once, honestly. That is the **twin**. Each way to throw then replaces only the scores of the thrower's matches on nights 21 to 25, so every other game has the same rallies:
- `lose 0-11`;
- `lose 9-11`;
- `win only 11-9`: when the thrower's team won in the twin, the score becomes 11-9. When it lost, the score stays.

Settings (9): `win_weight` **0 (present)**, 0.05, 0.10, 0.20, 0.30, 0.50, 1.00, and two controls that multiply `k_min` and `k_max` by 0.8 or by 1.2, the engine's cap for one retune. A value above 0.10 is marked "needs an approved exception" wherever it is named.

Worlds (8):

| World | What differs from the first |
| --- | --- |
| `as league` | |
| `average thrower` | the thrower's true skill is 3.8 |
| `changing skill` | see above |
| `less noise` | form SD 0.3 |
| `more noise` | form SD 1.2 |
| `wider skills` | the others' true skill has an SD of 0.8 |
| `coasting` | while a team leads by 4 or more points, each side wins the point with chance 0.5 |
| `closing skill` | each player has a lasting edge, normal with SD 0.5. Once a team has 9 points, each team's mean edge is added to its skill for every later point |

In the first six worlds points are independent given skill and form, so the point share already holds nearly all the information and `win_weight` can hardly improve accuracy. The last two are there to give it a fair chance. The report says so.

**Honest measures (7), from the twin:**

| Measure | Bar |
| --- | --- |
| Brier score, own `a`, and with present `a` | 0.001 |
| Log loss, own `a`, and with present `a` | 0.002 |
| Rating error, own stretch, and with present stretch | 0.01 |
| Rank correlation (Spearman) with true skill | 0.01 |

Brier and log loss are means over the settled matches of all 40 nights. The error is the root mean square, over the 32 players at the end of night 40, of (nominal rating minus the pool's mean) divided by the stretch, minus (true skill minus its mean). The rank correlation is of the same night. A rank correlation is better when it is higher, so its difference is turned around.

In `closing skill`, true skill leaves the closing edge out, so an error against it would count against `win_weight` only because of the yardstick. There the rating error (both) and the rank correlation are information, without a verdict and outside the count.

**Measures of the thrower (4 for each of the 3 ways). A lower one is better, because then throwing gains less:**

| Measure | Bar |
| --- | --- |
| Drop per thrown match, own stretch, and with present stretch | 0.005 |
| Mean gap afterwards, own stretch, and with present stretch | 0.05 |

The gap is the thrower's nominal rating in the twin minus the one in the league with thrown matches, divided by the stretch. The drop is the gap at the end of night 25, divided by 15. The mean gap afterwards is the mean of the gap after each of the thrower's 45 matches on nights 26 to 40. It keeps its sign, so a rating that ends above the twin's counts as a negative gap.

**For information, without a verdict:**
- matches to recover: the first of the 45 after which the gap (own stretch) stays within 0.1 until the end, as the median over the test leagues that get there, with the share that does not;
- the way with the largest drop at each setting (an adapting thrower), by the mean over test leagues. Ways that tie are all named: at `win_weight` 1.00 a 0-11 and a 9-11 loss are the same to the engine;
- the loss of the thrower's partners: every other player who partnered the thrower in at least one of the 15 matches, their rating in the twin minus the one with thrown matches at the end of night 25, on the nominal scale, as a mean over those players;
- favourite-side point-share bias (`METHOD.md`, section 5) on the settled matches of the twin;
- the drop per thrown match in the engine's own rating points;
- how often the engine's range of ratings (2 to 8) cut a change short: for each setting, the share of test leagues with at least one such update, in the league with nothing thrown. A high `win_weight` spreads the ratings so far that some can reach the end. Such ratings also depend on where that end is, and the report says so. Part 2 has the same number, from the league itself (in `fed wins` the one with the fed wins);
- the table of one match above, made by the engine when the report is written.

### Part 2: bridge weighting

A main pool of 32 (mean true skill 3.8) and a group of 12 (mean 3.2). On nights 1 to 20 each plays random doubles among itself. On nights 21 to 40 there are also cross-pool matches, two random players of the main pool against two of the group. The k-th of a night, counted from k = 0, is in round k mod 3, first in its round, so a single one is in the first round. The other players of each pool fill as many courts as they can, and who is left over sits out. On nights 21 to 40, before play, 12 exhibition matches of two random main players against two random group players are predicted and played with form SD 0.6, and never entered. The loose pool and `fed wins` have none, because no measure there uses them.

**The bridge rule.** It is worked out just before the engine is told about a match, only from what the engine has stored then, and never from the score or from who belongs to which pool:

1. The state is the player's state in the match's own rating format. Here all matches are overall doubles.
2. Each of the four players has at least 5 counted matches in it. Otherwise the match is no bridge.
3. A player's **contacts** are their partners and opponents whose last meeting was on or after the match date minus `diversity_window_days` (365), the engine's own window. Engine 1.1.0 never deletes older ones, it only leaves them out when it reads. The four players of the match are left out of every set.
4. For each of the four pairs of opponents, the overlap is the number of contacts they share, divided by the smaller of their two numbers of contacts. If one has no contact left, the overlap is 1: nothing then shows another pool.
5. The match is a **bridge** when the mean of the four overlaps is below 0.5. Exactly 0.5 is no bridge, and the comparison is exact (fractions, not floats).

Matches are taken in the engine's order of play, so an earlier match of the same night counts. Two matches without a common player give the same answer in either order.

Settings (10). A setting changes only the weight of some matches:

| Setting | Weight |
| --- | --- |
| `present` | every match 0.90 |
| `cross-pool matches as tournament` | true cross-pool matches 1.00, what the engine gives today if they are played at tournaments |
| `bridges x1.5`, `x2`, `x3` | bridges 0.90 times the factor |
| `elsewhere x1.5`, `x2`, `x3` | the control for more weight in general, see below |
| `true cross-pool x2`, `x3` | true cross-pool matches 0.90 times the factor. No engine could know them, so this is a yardstick and no proposal. It is no upper bound: the rule can do better |

**The control.** Every bridge adds one to a queue. A match gets the extra weight when it is no bridge, both teams come from the same pool, and the queue is not empty. It then takes one from the queue. So several bridges in a row are paid back one by one, over the next such matches. A cross-pool match that the rule doesn't flag never gets it. What is left in the queue at the end of the season is never given. The control uses the true pools, because it is a yardstick and no proposal. The report has the extra weight, the sum of (weight minus 0.90), that each rule and its control gave in each world, across the pools and inside a pool apart, and what was left over.

**What the control can show.** The report says this beside the comparison:

- Matches inside a pool hardly move that pool's mean rating. So the control can hardly change the gap, and "better than the control" adds little to "better than at present". What the comparison does show is what the extra weight costs inside the main pool.
- Once the pools meet, the cross-pool matches come first in a round and those of the main pool next. So the control pays in the main pool, and the comparison says little about the group.
- Part of the extra weight of `bridges` falls on early matches inside a pool, in the first nights. That is why the table keeps the two places apart.

The code enters a match with extra weight under another verified match type whose weight the setting defines, because the engine takes a weight only by type. All verified types are treated alike otherwise. With a factor of 1 every setting gives exactly the present ratings, and a test checks it.

Every setting but the present one needs an approved exception (`METHOD.md`, section 10): the match weights are "no move", and a bridge weight would be a new setting. The report marks them so wherever it names them.

Worlds (10). The first eight are the **linked worlds**:

| World | Cross-pool matches a night | What differs |
| --- | --- | --- |
| `three a night` | 3 | |
| `one a night` | 1 | |
| `six a night` | 6 | |
| `no real gap` | 3 | the group's mean is 3.8 |
| `noisier links` | 3 | form SD 1.2 for entered cross-pool matches |
| `same travellers` | 3 | the cross-pool matches are always between the first 4 of the main pool and the first 4 of the group |
| `larger group` | 3 | a group of 20 |
| `changing skill` | 3 | see above |
| `loose pool` | none | one pool of 44 and no group. 12 of them, drawn at random, come each night. The rule can only misfire |
| `fed wins` | see text | the abuse |

In `fed wins` the pools never meet, except that on nights 21 to 25, in every round, the first main player and a random partner from the main pool play two random players of the group, who lose 0-11 on purpose. The twin has the same matches played honestly. After night 25 the pools are apart again.

**Contrasts (12):** each of the 9 other settings against the present one, and each `bridges` setting against `elsewhere` with the same factor.

**Measures.** In the linked worlds (9):

| Measure | Bar |
| --- | --- |
| Gap error between the pools | 0.03 |
| Brier score of the exhibitions, own `a`, and with present `a` | 0.001 |
| Brier score inside the pools, own `a`, and with present `a` | 0.001 |
| Rating error in the main pool, and in the group | 0.01 |
| Rank correlation in the main pool, and in the group | 0.01 |

- Gap error: after each night from 21 to 40, the mean nominal rating of the main pool minus that of the group, minus the same difference in true skill on that night, as an absolute value. The measure is the mean of the 20 values. All members of both pools count on every night, also who sat out.
- The Brier scores take settled matches of nights 21 to 40: the exhibitions, and the entered matches inside one pool.
- The rating error is that of part 1 with own stretch, at the end of night 40, each pool around its own mean.

In `loose pool` (4): Brier score with own and with present `a` (settled matches of all nights), rating error with own stretch, rank correlation, all with the bars above. All 44 count.

In `fed wins` (2): the gain per fed match (bar 0.005), which is the first player's nominal rating minus the one in the twin at the end of night 25, divided by 15, and the mean gain after each of their 45 matches on nights 26 to 40 (bar 0.05). Lower is better.

**For information:** the share of matches that the rule flags, across and inside pools, in blocks of 5 nights; and **connectivity**, from the engine's own `connected` with its present settings. For each linked world: the share of the group's players that the engine calls connected at the end of night 20, the median number of cross-pool matches after which every player of the group is, taken after each night, and the share of leagues where that never happens. The group is looked at after night 20 and after every later night, and the median is over the leagues that get there. So 0 matches means that the engine already called the isolated group connected, and the report says so. The code of the engine says that an isolated group with at least half as many players as the largest one counts as connected, and the group of 20 should show it. This is no verdict, because openpickleball/engine#58 is closed as built.

### Verdicts

Each difference is paired by league, and is the mean over the 400 test leagues. It is the score of the present setting minus that of the other one (or the control's minus the rule's), turned around for a rank correlation, so that **above 0 always favours the setting that is tested**. The verdicts are those of #19, with the measure's bar: better, worse, no material difference, not settled, on a t interval at 1 - 0.05 / (number of comparisons).

Comparisons: part 1 has 8 settings, times 7 worlds with 19 measures and 1 world with 16: 1,192. Part 2 has 12 contrasts, times 8 worlds with 9 measures, 1 with 4 and 1 with 2: 936. Together **2,128**. The code counts them, and a test pins them.

The bars are our assumptions. 0.001 in Brier is that of #19.

### The reading rule

It is applied to each `win_weight` value and each `bridges` setting **alone**, never to a mix, and to nothing else. The controls, the tournament weight and the weights for true cross-pool matches get their verdicts and no outcome. "Not settled" counts neither for nor against a setting, but the report lists how many there were. These are statements about simulated leagues, never a ship verdict.

**When both hold.** The conditions of "points toward" and of "points away" can hold together. A `win_weight` can be more accurate while a way to throw pays more, and a gap error can be better in 4 linked worlds and worse in the other 4. The outcome is then **undecided**, and the report says that both held and what decided each. So "points toward" is only given when "points away" does not hold.

**Who settled what.** The session that works on this issue settled two points of the rule after the first version of this plan: the outcome when both conditions hold, and the least number of worlds with a verdict in "points away" for a bridge weight, below. It settled both before any result of the study was seen, and puts both to the coordinating session before the merge.

**`win_weight`.** "One of the worlds that count" below means that the setting is better on the named measure there and that **neither K control is better on the same measure in that world**.

- **Points toward a trial** when no honest measure is worse in any world, and one of these holds:
  - accuracy route: the Brier score with own `a` counts in at least 4 of the 8 worlds;
  - tanking route: for one way to throw, and one of its two measures with own stretch, that measure counts in at least 4 of the 8 worlds, and no measure of any way is worse in any world.
- **Points away** when one honest measure, or one measure of one way to throw, is worse in at least half of the worlds where it has a verdict (4 of 8, or 4 of 7).
- **Undecided** otherwise.

If a route would hold without the clause on the K controls and fails with it, the report names the route, with the number of worlds where the setting is better and in how many of those a K control is better too. The tanking route is one route: it holds when one of its measures does, and then none of its other measures is named. A K control whose verdict is not settled doesn't stop a world from counting.

**Bridge weights.**

- **Points toward a trial** when the gap error is better than at present in at least 4 of the 8 linked worlds, it is better than under the control with the same factor in at least 4 of the 8, and no Brier score, rating error or rank correlation is worse than at present in any linked world or in the loose pool.
- **Points away** when the gap error is better than at present in none of the 8 and it is worse or shows no material difference in at least 4 of them, or when one measure is worse than at present in at least 4 of them.
- **Undecided** otherwise.

In `no real gap` the two pools only differ by chance, so there is less to gain there than in the other linked worlds. A gap error that is worse in up to 3 linked worlds doesn't by itself close the way to a trial. From 4 on it is a reason for "points away".

Without the second half of the condition for "points away", a setting with 8 verdicts that are not settled would point away. But "not settled" is no evidence against a setting. It only says that the study can't tell. So a setting with too little settled is undecided.

The result of `fed wins` stands in the same table as every gain. The verdicts that the rule reads, among which the report counts those that are not settled, are 149 for a `win_weight` and 84 for a bridge weight (76 against the present setting in the linked worlds and the loose pool, and 8 for the gap error against the control). The report gives the outcome of all 9 settings together, and names the number tried beside any that stands out.

### The report

`open-eval study --name win-weight-and-bridges --out DIR [--jobs N] [--compare DIR]` writes `win-weight-and-bridges.md`, CSV files with every number for every setting, and figures. All text comes from the code and the numbers. Generated paragraphs are short, lists stand in tables, every sentence holds for any result, and each points to the table that shows what it says. The report opens with:

1. what it can't say: noise, skills, pools and behavior were chosen by us; in most worlds the point share holds all the information by construction; an ideal attacker in a model is not one in the real world; the worlds share draws; it is no ship verdict; which settings need an approved exception;
2. what was run: engine, fingerprint, seed, leagues, settings, comparisons, and that the reading rule and the bars were fixed before;
3. the outcomes of the reading rule for all 9 settings, with what decided each.

Then for each part: a table with each gain and its price side by side, for the players who pay it (the honest players, the thrower's partners, the group, the main pool, the fed player), the tables for each world, the way that an adapting thrower would pick, and the information above. Beside the pick stands the plain consequence of the formula, shown by the table of one match: from the same ratings a 0-11 loss costs the same at every `win_weight`, so a higher value can't deter that way. It is worded as following from the engine's formula and not as a finding of the simulation. A second small table has, for `lose 0-11` in `as league`, the drop in rating points, the stretch, and the drop with own and with present stretch, because a drop with own stretch can shrink only because the ratings spread out more.

In the tables of gains and prices a count of worlds has four numbers: better, worse, no material difference, not settled. The tables of what decided an outcome give the number that the rule reads, as "N of 8", or "N of 7" for a measure that has no verdict in one world.

Text files: the report, `comparisons.csv` (every contrast with both intervals and the verdict), `scores.csv` (every measure for every setting, information included), `fits.csv` (`a` and `b`), `throwing.csv`, `one-match.csv`, `bridges.csv` (flags and extra weight), `connected.csv`, `clamped.csv`, `outcomes.csv`, and `curves.csv` (the thrower's mean gap after each match from the first thrown one on, with own stretch, and the gap error after each night from 21 on). Figures: the thrower's gap by match, for the three ways, and the gap error by night, in `as league` and `three a night`. To stay readable, the first shows the present setting, `win_weight` 0.10, 0.30 and 1.00 and both K controls, and the second one panel a factor with the present setting, the rule, its control and the true cross-pool matches. `curves.csv` has the rest, and the report says so.

A setting that needs an approved exception has the mark (E) behind its name in every table, paragraph and figure, each with a legend, and a column `needs_exception` in the CSV files.

## Acceptance criteria

1. The command runs the design above and writes the files. The number of jobs changes no byte of the text files, and `PYTHONHASHSEED` changes none either.
2. No option is new, `OPTIONS` in `tests/test_cli.py` is unchanged, and no test or assertion that is on main changes.
3. `--compare DIR` works for the new study as for the others.
4. The seed, sizes, worlds, settings, rule, measures, bars, reading rule and counts in the code are those above, and tests pin them, the 1,192, 936 and 2,128 included.
5. No test or trial uses the seed 20261228.
6. No merged module of `simulations/` changes, apart from `study_command.py` (the third name). If another has to, the published comparisons that use it are run and stay at 0 differences.
7. The bridge rule reads nothing but the engine's stored states, the match's players and its date. A factor of 1 gives exactly the present ratings.
8. `reports/`, `writeup.md`, `preregistration/`, `release.json`, `METHOD.md` do not change.
9. The new tests add at most about 45 seconds of processor time.
10. The run should take about 20 minutes on 10 processes. If a timing with another seed says more than 40, the coordinating session hears of it before anything shrinks.

## Files that change

New in `src/open_evaluation/simulations/`:
- `pool_leagues.py`: the leagues of both parts, with their own random streams, and the ways to throw. It uses the pieces of `league.py` and `entered_match`.
- `bridges.py`: the rule, the control's queue, and the engine that weights matches. The flags of a league are the same under every setting, because contacts depend on no weight and no score. So they are worked out once a league, by the engine with its present settings, and a test checks that weights and scores don't change them.
- `win_weight_study.py`: constants, settings, worlds, measures, the tuning and the test phase over processes. It uses `paired_interval`, `verdict`, `calibrated`, `A_GRID` and `lowest` of `study.py`, and `in_processes`.
- `reading_rule.py`: the outcomes, from the verdicts alone.
- `win_weight_report.py`, `win_weight_figures.py`.

Edited: `study_command.py`. New tests under `tests/simulations/`, one file per module, and a module with tiny and made-up results. A test file has a name of its own, because pytest imports them by name.

The README rows come with the report, in the second pull request.

## Order of work

1. `pool_leagues.py`, `bridges.py`, `win_weight_study.py`, `reading_rule.py`, each test first.
2. The report, the figures, the command.
3. The planted faults, the gate, a timing run with another seed that prints only times.

## Risks

- **A result seen before the design is fixed.** Timing runs print only times, and nobody reads a report made at more than a few leagues.
- **A wrong number that no test sees.** A second, simpler calculation of a tiny run in the tests recomputes the measures of both parts. The made-up values in tests differ from row to row, also after rounding.
- **Planted faults.** Before the pull request, each of these is planted in a copy outside the checkout, and at least one test has to fail for it. A copy without a fault has to pass:
  1. the verdict taken from the plain interval;
  2. own and present `a` swapped, and own and present stretch swapped;
  3. tuning and test leagues mixed;
  4. thrown matches not taken from the rallies of the twin;
  5. accuracy scored on the league with thrown matches;
  6. the rule reading contacts after the match is recorded;
  7. the control's extra weight given to the bridge itself, or to an unflagged cross-pool match;
  8. exhibition matches entered;
  9. a world's noise, coasting or closing edge applied to the wrong matches;
  10. pools swapped, measures swapped, or worlds swapped in a table;
  11. the reading rule counting "not settled" as better, skipping a world, or leaving out the K clause;
  12. bars swapped, a rank correlation not turned around, a tie at 0.5 taken as a bridge.
- **A sentence that doesn't hold for another result.** Tests build the report from made-up results: all better, all worse, all not settled, mixed, an `a` at its bound, an unusable stretch, a league that never recovers.

## Proof

- Criteria 1 and 3: tests of the command at tiny sizes with 1 and 2 jobs, and a changed file.
- Criterion 2: `git diff --stat origin/main -- tests/` shows only new files.
- Criteria 4 and 5: tests of the constants, and a search of the tests for the seed.
- Criterion 6: `git diff --stat origin/main -- src/`.
- Criterion 7: tests of the rule on small states worked out by hand (a tie, an empty set, a contact just inside and just outside the window, fewer than 5 matches), of two matches in either order, and of the factor 1.
- The reading rule: against tables of verdicts made by hand, at 3 and at 4 worlds.
- Live drive: the command at tiny sizes and another seed, `--compare` against itself and a changed copy, a folder that is not empty, an unknown name.

## Not done

- No candidate for a cycle, no cycle plan, no change of a default or of `METHOD.md`, no engine issue.
- No `Config()`, no self-reported matches, no second doubles format, no mix of `win_weight` and a bridge weight.
- The verified minimum and the coverage of a rating range need real play and stay in the issue.
