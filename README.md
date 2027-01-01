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

## Reliability on simulated leagues

[This study](reports/reliability-2026-12/reliability.md) asks whether a higher reliability, the number from 0 to 100 beside a rating, means a more accurate rating. **Every number in it comes from leagues that we made up**, with noise, skill changes and behavior that we chose. So it is no promise to a player, and it can't say what a reliability of 90 means in a real league. It has no real match, and it recommends no change.

In a simulated league we know each player's true skill. The error here is how far a rating is from it, after taking away what the ordinary players of the same league are off by on average. So it leaves out an error that a whole league shares. Reliability is taken here without the engine's limit for players with too few verified matches. There are 16 made-up worlds, with 400 test leagues each. In 10 of them something happens to a few players, or they do something. The worlds share players and draws, so they don't confirm each other independently.

- **Ordinary players: the error fell as reliability rose.** In the world where nothing happens, the mean error was 0.37 at a reliability below 20 and 0.19 at 100. We cut reliability into seven bands. Over all 16 worlds, the error fell by at least 0.02 in 87 of 96 steps from one band to the next. In 8 the study did not settle it, in 1 there was no material difference, and in none did it rise by 0.02 or more.
- **Some players: a high reliability did not mean a small error.** The mean error of a group that only plays itself, and was made 0.8 weaker than the rest, was 0.77 at a reliability below 20 and still 0.73 at 100, and the study settled none of the six steps between them. For players who threw matches it rose, from 0.65 in the band from 40 to 60 to 1.03 in the band from 90 to 100, and was 1.00 at 100. For players who really improved it was 0.34 in the band from 40 to 60 and 0.43 at 100, but most of the steps between are not settled. For newcomers far from the starting rating it did fall, from 0.84 below 20 to 0.27 in the band from 90 to 100.
- **An expected error for each reliability depends on the league.** We fitted one on 11 of the worlds together. For ordinary players in those worlds, the real error was within 0.05 of it in all 77 checks. For the other players there, it was larger than stated by at least 0.05 in 34 of 63 checks. It was within 0.05 in 11, not settled in 9, and 9 had too few leagues. In the four worlds with other noise or other skills, it held in only 10 of 28 checks for ordinary players. It was too small in 10, too large in 6 and not settled in 2.
- **Other inputs.** We tried six more inputs to reliability, each at three strengths, and all of them together. Over all players of the 11 worlds, none made a material difference. The same holds for ordinary players in each of the 16 worlds, and for using only the number of matches in place of reliability. But the number of matches alone was worse for the weaker closed group and for players with made-up matches, and is not settled for players who threw matches. Some inputs helped for a few kinds of players, at a price.

This table has each input at the strength that did best on other leagues. Only the last row differs: it combines all six at their middle strength, not at the strengths above it. "Better" and "worse" say how well the changed reliability tells the error of these players, compared with the present one. The price is how often a player counts as established, which means a reliability of at least 60 with at least 3 verified matches. It is the share of player-nights with the present reliability and with the changed one. "Ordinary players" are those of the world where nothing happens.

| Input | Better for | Worse for | Price for ordinary players | Price for the players it costs most |
| --- | --- | --- | --- | --- |
| A cap of 20 without enough ties to other players (the engine has it, off by default) | the weaker closed group, newcomers | a closed group as strong as the rest, players whose skill drops suddenly, players who throw matches | 63.6% to 63.6% | both closed groups: 50.4% to 0% |
| Mostly the same partner | the weaker closed group | players who throw matches | 63.6% to 63.6% | fixed pairs: 64.4% to 0%; both closed groups: 50.4% to 46.5% |
| Results that keep missing the predictions in one direction | players who throw matches, players with made-up matches | none | 63.6% to 62.5% | newcomers: 46.7% to 41.4%; players who throw matches: 94.3% to 89.8% |
| A sudden change in results | players who throw matches | none | 63.6% to 58.1%, and to 44.4% in the world with more noise | players who throw matches: 94.3% to 23.7%; players with made-up matches: 70.2% to 43.6% |
| Share of self-reported matches | none | none | 63.6% to 48.9% | players who take a break: 64.7% to 31.4% |
| Time away from play | none | none | 63.6% to 63.4% | players who take a break: 64.7% to 61.4% |
| All of them together, each at its middle strength | the weaker closed group, fixed pairs, players who throw matches, players with made-up matches | newcomers | 63.6% to 10.3%. More than half were never established in 26 weeks | players who throw matches: 94.3% to 3.5%; players whose skill drops suddenly: 94.4% to 15.4%; players who really improve: 86.5% to 12.8%; players with made-up matches: 70.2% to 2.6%; fixed pairs: 64.4% to 0%; players who take a break: 64.7% to 1.4%; both closed groups: 50.4% to 0%; newcomers: 46.7% to 2.4% |

For all other kinds of players, each input made no material difference, except in two cases that are not settled: the same partner for fixed pairs, and self-reported matches for players who throw matches. The gain of the cap depends on how much weaker we made the closed group. The result on time away depends on how much we let skill change during a break.

## `win_weight` and bridge weights on simulated leagues

[This study](reports/win-weight-and-bridges-2026-12/win-weight-and-bridges.md) tries two ideas for the engine. The first is `win_weight`, which makes the plain result of a match count for more and the score for less. It is meant to make losing on purpose pay less. The second gives extra weight to a "bridge", a match between players from groups that rarely meet. It is meant to put separate groups on the same scale sooner. **Every number comes from leagues that we made up**, with noise and behavior that we assumed. So it says nothing certain about real play, it is no ship verdict, and it picks no candidate.

There are 8 made-up worlds for the first idea and 10 for the second, with 400 test leagues each. The worlds of a part share random draws, so they don't confirm each other independently. Below, a world only counts as better or worse when the difference reaches a bar that we chose, and when chance is an unlikely reason for it, also after 2,128 comparisons.

The rule for reading the results was fixed before the run. A setting "points toward a trial" when it is better in at least 4 worlds and makes nothing worse that the rule looks at. It "points away" when one thing is worse in at least half of the worlds. Otherwise it is "undecided". **None of the 9 settings tried points toward a trial.** Settings marked (E) could only be tested in a cycle with an approved exception.

| Setting | Outcome |
| --- | --- |
| `win_weight` 0.05, `win_weight` 0.10 | points away |
| `win_weight` 0.20 (E), 0.30 (E), 0.50 (E) and 1.00 (E) | points away |
| Bridges count 1.5 times (E), bridges count 2 times (E) | undecided |
| Bridges count 3 times (E) | points away |

**`win_weight`: these leagues give no reason to try it.**

- **It did not predict better by enough to count.** With a win calibration fitted for each setting, no value had a better Brier score in any of 8 worlds. At 0.50 (E) it was worse in 6 of 8, and at 1.00 (E) in 7 of 8. With the present calibration kept, it was worse in 7 of 8 at 0.20 (E) and in 8 of 8 at every higher value. In 6 of the worlds this was to be expected, because there the points hold nearly all the information. The other two were made to give `win_weight` a fair chance. The gain was at most 0.0008 in one of them and 0.0001 in the other, below our bar of 0.001.
- **Its rating errors were smaller in one world.** That is with each setting's own spread of the ratings, in the world where teams ease off when they are far ahead: better in 1 of 7 worlds at every value from 0.10 on. At 0.50 (E) and 1.00 (E) they were worse in the other 6.
- **It does not make a 0-11 loss cost less.** From the same ratings, the engine's formula makes that loss cost the same at every `win_weight`. In the simulation a thrown 0-11 lowered the engine's rating by 0.040 to 0.045 per match at present and by 0.040 to 0.046 at 0.10, over the 8 worlds. After dividing by how far each setting spreads the ratings, the drop was smaller, in 8 of 8 worlds at 0.10. That comes from the wider spread. Before the division it was smaller in 0 of 8 at every value, and larger in 5 of 8 at 0.30 (E) and in 7 of 8 at 0.50 (E) and 1.00 (E).
- **It makes a close thrown loss pay more.** Losing 9-11 on purpose lowered the rating more in 8 of 8 worlds at every value from 0.10 on, also after that division. At 0.05 it did in 8 of 8 before the division and in 2 of 8 after it.
- **Winning by only 11-9 on purpose pays less, but hardly at small values.** After the division that was so in 0 of 8 worlds at 0.05, 1 of 8 at 0.10 and 7 of 8 at 0.20 (E). Before it, in 0, 0 and 1 of 8.
- **At 0.05 the outcome rests on the present scale.** Everything that was worse in at least half of the worlds is measured with the present spread of the ratings, and a higher `win_weight` widens the spread. With its own spread, only the drop from a thrown 9-11 was worse, in 2 of 8.

**Bridge weights: they brought the groups together sooner, at a price.** The table counts the 8 worlds in which two groups start to meet. "Gap" is how far the ratings are off about the difference between the groups. The last row comes from another world, where players of one group lose 0-11 on purpose to a player of the other. It says how much more than at present that player gains from each such match. The rule does not look at it.

| | Bridges 1.5 times (E) | Bridges 2 times (E) | Bridges 3 times (E) |
| --- | --- | --- | --- |
| Better: the gap | 6 of 8 | 7 of 8 | 7 of 8 |
| Better: predictions between the groups | 7 of 8 | 7 of 8 | 7 of 8 |
| Worse: predictions between the groups | 0 of 8 | 0 of 8 | 1 of 8 |
| Worse: predictions inside the groups | 0 of 8 | 0 of 8 | 8 of 8 |
| Worse: rating errors, small group | 0 of 8 | 2 of 8 | 7 of 8 |
| Worse: ranking, small group | 1 of 8 | 3 of 8 | 6 of 8 |
| Worse: rating errors, large group | 0 of 8 | 0 of 8 | 4 of 8 |
| Worse: ranking, large group | 0 of 8 | 0 of 8 | 3 of 8 |
| Gain from each match that others lose on purpose | 24% more | 46% more | 83% more |

- **How much sooner:** in the world with three matches a night between the groups, the true levels were 0.6 apart by design. Over the 20 nights from the first of these matches on, the ratings were off by 0.40 on average at present, by 0.36 at 1.5 times (E) and by 0.32 at 2 times (E).
- **Why 1.5 times (E) is undecided:** one thing that the rule looks at was worse, the ranking inside the small group in 1 of 8 worlds, by just over our bar (0.0104 against 0.01).
- **Mistakes of the rule for bridges:** it also picked 8% to 9% of the matches inside a group in the first five nights, when few players had met. In a world with one large group, where every pick is a mistake, 3 times (E) made all four measures worse. At 1.5 and 2 times (E) there was no material difference in any of them.
- **Predictions inside the groups:** the 8 of 8 at 3 times (E) is with a calibration fitted for that weight. With the present calibration it is 4 of 8, and 0 of 8 at 1.5 and 2 times (E).
- **Tournament weight:** counting matches between the groups as tournament matches (E), the weight that the engine already has, made no material difference to the gap in 8 of 8 worlds. Predictions between the groups were better in 5 of 8, with no material difference in 2 and 1 not settled. Nothing was worse in these 8 worlds. But the player to whom others lost on purpose gained 8% more from each such match. The reading rule gives this setting no outcome.
- **What the study can't say:** the control gave the same extra weight to matches inside a group. Those can hardly move the gap, so doing better than the control adds little. That extra weight had a price too: at 3 times (E), predictions inside the groups were worse in 8 of 8 worlds, and rating errors in the large group in 3 of 8. The study did not test whether larger rating changes for everybody would close the gap as well.

## The fit of the team weight on simulated leagues

The engine takes the mean of two partners as the level of their team. The candidate `team-weight` lets the weaker partner count for more, and `fit-team-weight` fits the weight from older matches. [This study](reports/team-weight-2026-12/team-weight.md) asks how often that fit is right. **Every number comes from leagues that we made up**, so it says nothing certain about real play, and it is no reason to choose a weight.

There are 7 made-up worlds, with 200 leagues each for three true weights: 0.50 (both partners count the same), 0.58 and 2/3. Each league was fitted at 400, 800, 1,600, 3,200 and 6,400 matches. The seed, the worlds and the bar were fixed before the run. The bar was that no world and size may have a rate of mistakes clearly above 5%. **The bar failed in 1 of 35 cases, so the maintainer put the candidate on hold on 2026-12-27.** The tool gives no value, and no cycle can lock with the candidate. Only a later decision of the maintainer, in a reviewed pull request, ends the hold.

| | What the rule did |
| --- | --- |
| Offered a value by mistake (true weight 0.50) | In the world with compressed ratings: in 16.5% of the leagues (95% interval 12.0% to 22.3%) at 6,400 matches, in at most 1.0% at the smaller sizes, and in 17.0% (12.4% to 22.8%) when a league was fitted at all five sizes. In the six other worlds: never |
| Found a true weight of 0.58 | Missed in more than half of the leagues at every size, in at least 6 of the 7 worlds. At 6,400 matches it was found in 0% to 14% of the leagues of six worlds, and in 72% in the world with compressed ratings, where the fit is too high |
| Found a true weight of 2/3 | Missed in more than half of the leagues up to 3,200 matches, in at least 5 of the 7 worlds. At 6,400 it was found in 1% to 98.5% of the leagues, depending on the world |

- **The probable cause of the mistakes is a bias, not bad luck.** In that world skill counts for less among weaker players, so that ratings at the weak end are compressed. We chose how strong that is, and we don't know whether real play is like it. A weight above 0.5 then seems to fit better although both partners count the same.
- **The bias grew with the number of matches.** In that world, with a true weight of 0.50, the mean fit went from 0.02 too high at 400 to 0.08 at 6,400. We expect that it does not go away with more, but no larger size was studied. In such a league, 6,400 matches take longer than the 18 months that an export may hold.
- **In most other worlds the fit was too low, not too high**, where the true weight was above 0.5. That is one reason why the rule misses so much. Another is that its interval is wide on purpose, to keep mistakes rare.

## What a rating gap means, on simulated leagues

OPEN takes a gap of one rating point between two teams to mean a game of about 11-4: the stronger team wins about 73% of the points. We chose that value, and it could be wrong. [`METHOD.md`](METHOD.md#what-would-reopen-the-meaning-of-a-rating-gap) now has a rule that will look for a large miss, with the ratings that players estimate for themselves. [This study](reports/rating-gap-2026-12/rating-gap.md) asks whether that rule can be trusted. **Every number comes from leagues that we made up.** No real estimate was read, so the study doesn't say whether 11-4 is right.

**Both conditions hold, the second one narrowly.** They were fixed before the run. The first is that the calculation finds the true share of points where we know it. The second is that a check stops false alarms, and does not clearly stop more than 5% of the sound results, all sound leagues taken together. Nothing changes by itself: the choice of 11-4 is reopened only when two official cycle reports in a row are off on the same side. A cycle's report makes this comparison with the players' own estimates, for information only (`METHOD.md`, section 11).

There are 20 kinds of league, with 200 leagues each. Each was read at 2,500 and at 7,500 usable matches. A match is usable when all four players have at least 5 earlier matches and each team has at least one player with an estimate. The study used `v1`. The present settings, `v2`, are `v1` in other rating units. These cancel in the calculation except where a rating is cut off at an end of the scale, but the study was not run with `v2`. In the "sound" leagues, courts are mixed at random or players are in three groups by level or by rating.

| | What the study found |
| --- | --- |
| Is the share right in sound leagues? | Yes at 7,500: the typical error (the median) was from 0.8 points too low to 0.1 too high in the nine kinds, in percentage points of share. At 2,500 only with mixed courts: 0.5 to 0.6 points too low |
| Does the check stop false alarms when courts follow the players' own estimates? | Yes: a false alarm in 1 of 400 at 7,500 and 0 of 400 at 2,500. But only 19 of those 400 had enough data for a verdict at 2,500, so that size shows little |
| Does the check leave sound leagues alone? | Of those that had enough data for a verdict, it blocked 45 of 681 at 2,500 (6.6%, 95% interval 4.97% to 8.7%) and 0 of 1,653 at 7,500. With groups by rating it blocked 44 of 63 at 2,500 (70%) and 0 of 491 at 7,500 |

- **The second condition was close to failing.** It fails when the whole interval is above 5%. With one more blocked league the condition would have failed. 44 of the 45 were in leagues with groups by rating, where only 63 were ready for a verdict. So at 2,500 the check blocks most of the leagues with groups by rating that are ready for a verdict. A blocked league gets no verdict, not a wrong one.
- **The check misses much when half of the rounds follow the players' own estimates.** At 7,500 the calculation then read 8.0 points too high. The check stopped only 28.0% of these leagues, and 71.5% ended in "no large miss found". When every round was made that way, it read 23.0 points too high, and the check stopped every league that had enough data.
- **A habit that all players share goes unnoticed.** When everybody understated how far they are from the average by 20%, the calculation read 4.3 points too high with mixed courts at 7,500, and every league ended in "no large miss found". With three groups by level it also read 4.3 points too high, but was precise enough for a verdict in only 73 of 200 leagues.
- **Leagues with groups need more matches.** With three groups by level or by rating, the result was precise enough for a verdict in 82 of 1,200 leagues at 2,500, and in 1,053 of 1,200 at 7,500. When each court had four players of about the same level, it was precise enough in 26 of 600 leagues even at 7,500.
- **Good and bad days pull the result down.** When a team's form changed from match to match, the calculation read 2.2 points too low with three groups at 7,500. The study did not settle whether that is within its limit of 2 points. Nor did it settle this for 1.9 points too low with mixed courts at 2,500.
- **Unusual leagues with groups need more matches too.** With three groups by level and a shared habit, changing form, or levels that change over the season, the result was precise enough in only 7 of 600 leagues at 2,500.
- **The rule finds only large misses.** When the result is only just precise enough, the measured share has to be below about 63% or above about 86% before the rule says anything against 11-4.

## How many matches a retune needs, on simulated leagues

[This study](reports/match-counts-2026-12/match-counts.md) asks how many matches OPEN needs to fit new engine settings, to test them, and to check the engine before ratings become official. **Every number comes from leagues that we made up**, so real play can differ. The seed, the worlds and the bars were public before the run ([plan](docs/plans/2026-12-31-match-count-study.md)). Two of the bars were met by none of the sizes.

| Question | What the study found |
| --- | --- |
| Do useless changes pass the test? | Never, in 30 combinations of a change and a world without a true gain, at any size up to 5,000 matches |
| How large must a test be? | 2,000 new matches found each true gain of 0.0015 or more in Brier score in at least 90% of leagues. 3,500 found all of them, and smaller gains of 0.001 to 0.0015 in 78% to 87% |
| How many matches does a fit need? | **None of the sizes met the bar.** With 5,000 matches the best setting on past matches still did slightly worse later in 44% to 100% of leagues in four of five worlds. In those worlds no setting gained more than 0.0003, so there was little to find, and the test let none of the picks pass |
| How many clubs? | **No number met the bar.** The spread of a measured gain fell from 0.0035 with 1 club to 0.0012 with 10 and 0.0010 with 20 |
| How large must the check before official ratings be? | 3,500 matches for side-out doubles and 2,000 for side-out singles. Both rest on the one world of three in which the engine's bias was small |
| And for rally doubles? | **None of the sizes was enough.** In two of three worlds the engine predicted rally matches worse than tuned Elo |

- **The size of the test rests on one world.** Only in the world with little noise did any change within the caps gain 0.001 or more.
- **Past matches alone don't show that a setting is better.** The fits used the first matches of each league, when ratings were still settling, which probably makes them look worse than a later fit would. The study did not test that.
- **With more noise the engine was overconfident**, by about 2 percentage points of the favourite's share. That is inside the proposed limit of 3, but 3,500 doubles matches could show it in only 7% to 22% of leagues.
- **The rally result has a likely cause.** The engine's win calibration for rally play was never fitted.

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
| `reports/reliability-2026-12/` | A study of reliability against the error of a rating on simulated leagues, with CSV and figure files. Its results depend on leagues that we made up |
| `reports/win-weight-and-bridges-2026-12/` | A study of `win_weight` and of extra weight for matches between groups on simulated leagues, with CSV and figure files. Its results depend on leagues that we made up |
| `reports/team-weight-2026-12/` | A study of how often the fit of the team weight is right on simulated leagues, with CSV and figure files. Its results depend on leagues that we made up |
| `reports/rating-gap-2026-12/` | A study of whether the share of points at a rating gap of one point is measured right on simulated leagues, with CSV and figure files. Its results depend on leagues that we made up |
| `reports/match-counts-2026-12/` | A study of how many matches a retune, its test and the check before official ratings need on simulated leagues, with a CSV file. Its results depend on leagues that we made up |
| `preregistration/` | The plan for a pre-registered test on play after 2026-11-24, and its lock record. Withdrawn on 2026-12-05 and never scored; see its README |
| `src/open_evaluation/`, `tests/` | The code for the next evaluation: the input validation, the privacy and wording checks, the weekly count and the lock of a cycle, the correction of a wrong lock record, the monitoring of the open window, the check of an engine release that changes only a label, the deletion of exports that are due, a cycle's score, report, PDF and ship decision, the scoring core (predictions, metrics, baselines, intervals), the comparison of the players' own estimates with the results, which tests the meaning of a rating gap, the simulations and a synthetic stand-in for the match data. A report on a candidate also has how far its ratings move, its results by match type, club and rating band, and the check of its change caps. The one on `team-weight` also has the results of lopsided teams and the fit of its value again. One candidate is built here: `team-weight`, another weight for the weaker player of a doubles team, on hold since 2026-12-27 so that no plan can use it, with the command that fits it |
| `cycles/` | The format of a cycle's plan and result, how a cycle is locked, monitored and scored, how its lock record is corrected, and how exports are deleted. Each cycle that locks gets a folder here |
| `label-changes/` | A record for each engine release that changed only a label and shipped without a cycle. The folder comes with the first one |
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

It invents a season of matches and the players' own estimates of their rating (the stand-in) and runs one cycle on it with the commands of a real one: `validate`, `lock`, a `count` for each Monday, `monitor`, `score` and `pdf`. It prints each command with its output, and at the end the path of the report and its PDF. It is a demonstration, and the report says so. Its numbers say nothing about real play. A real lock needs a Monday morning, this repository and GitHub's public log, so the script stands in for these with an invented clock and a repository in the new folder. It has no way to reach this one. The commands themselves have no option for that.

**Only the matches, to look at the input.** The folder has to be outside every git checkout:

```sh
uv run open-eval stand-in --out ../stand-in --seed 1 && uv run open-eval validate --data ../stand-in
```

Add `--estimates` for an invented `estimates.csv` beside the matches. The matches stay the same.

**The simulated part of `reports/behavior-2026-11/`**, compared with the published numbers:

```sh
uv run open-eval simulate --out ../simulations --compare reports/behavior-2026-11
```

Engines 1.0.0, 1.1.0 and 1.2.0, the one installed here, all give the published numbers again. That holds for these simulations, which do not use `v2`, and says nothing about live OPEN ratings, which can differ between the releases.

**The study in `reports/self-reported-2026-12/`**, compared with the published numbers. It took about 26 minutes with 10 processes, and `--jobs` sets their number:

```sh
uv run open-eval study --name self-reported --out ../self-reported --compare reports/self-reported-2026-12
```

**The study in `reports/reliability-2026-12/`**, in the same way. It took about 8 minutes with 10 processes:

```sh
uv run open-eval study --name reliability --out ../reliability --compare reports/reliability-2026-12
```

**The study in `reports/win-weight-and-bridges-2026-12/`**, in the same way. It took about 28 minutes with 12 processes:

```sh
uv run open-eval study --name win-weight-and-bridges --out ../win-weight-and-bridges --compare reports/win-weight-and-bridges-2026-12
```

**The study in `reports/team-weight-2026-12/`**, in the same way. It took about 1 hour and 46 minutes with 16 processes, on a computer that was busy with other work:

```sh
uv run open-eval study --name team-weight --out ../team-weight --compare reports/team-weight-2026-12
```

**The study in `reports/rating-gap-2026-12/`**, in the same way. It took about 23 minutes with 16 processes:

```sh
uv run open-eval study --name rating-gap --out ../rating-gap --compare reports/rating-gap-2026-12
```

**The study in `reports/match-counts-2026-12/`**, in the same way:

```sh
uv run open-eval study --name match-counts --out ../match-counts --compare reports/match-counts-2026-12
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
