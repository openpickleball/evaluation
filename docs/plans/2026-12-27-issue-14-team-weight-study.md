# Plan: how often the fit of the team weight is right, on simulated leagues (issue #14, parts 4 and 5)

Risk tier: High. The code reads no private data and changes no default. But its result decides whether `fit-team-weight` may go on offering values, and a wrong number here would be read as leave to trust a fit, or not to.

Approval: this run is autonomous. The maintainer has not separately approved this plan. The coordinating session decided the questions, the bar for false alarms, the seed, the true weights, the sizes, the number of leagues and what follows from the result. The session that works on the issue chose the details of the worlds, the bars for power and bias, and the reading rules, and puts them to the coordinating session before the merge.

Domain skills: `superpowers:test-driven-development`: invoke. `dataviz`: invoke for the figure. Others: not applicable, because this is a command-line Python package.

Commits and pull requests say "Refs #14". The issue stays open: a fit on real matches and a cycle need matches from OPEN.

## Two pull requests

1. This one (part 4): the study's code, its tests on tiny sizes, the command and this plan. The study is not run, not even in part.
2. The run (part 5): a new folder `reports/team-weight-2026-12/`, the README rows, and the change of the command that the result asks for ("What follows").

**The seed, sizes, worlds, true weights, measures, bars and reading rules are fixed when this pull request merges.** If one of them has to change later, the work stops and the coordinating session decides. If a bug in the code is found after any result was seen, the report names it and says what changed, and the first output stays available in a commit. No test or trial uses the study's seed, not even for one league.

## What was known before the design

**Pilots.** Throwaway scripts ran before the fit was written, with their own seeds (1 to 3, 0 to 65, 1000 to 1065 and 2000 to 2039). Every one had a true weight of 0.5. They had a pool of 120, form SD 0.6, and skills with an SD of 0.6 (wide) or 0.3 (narrow), and some had half or all of the partners fixed or a pool of 300. No mean, sign or size of a fit was printed. One script printed 60 fits as their distance from their own median, for its fit on 1,600 and on 6,400 matches.

| Matches | 400 | 800 | 1,600 | 3,200 | 6,400 |
| --- | --- | --- | --- | --- | --- |
| Spread (SD) of the fit, wide skills | 0.085 | 0.063 | 0.039 | 0.028 | 0.022 |
| Spread (SD) of the fit, narrow skills | 0.151 | 0.102 | 0.074 | 0.049 | 0.034 |

- The error that the two-way interval assumes was about 2.2 times that spread, and that of the date interval about equal to it. So we expect the two-way interval to cover the true weight more often than 95%, and the rule to offer a value by mistake seldom, **unless something shifts the fit**. Whether and how far a world shifts it is not known, and is the main thing that the study adds.
- For the same reason we expect the rule to miss a true weight of 0.58 often, above all at small sizes.
- With only fixed partners the weight changed no prediction, so such a league has no fit.

**Examples of the finished command.** The tests, reviews and trials of parts 2 and 3 ran it on a few made-up leagues. With a true weight of 0.75 it gave 0.74 and, in another league, 0.72. These are single leagues and not of a world below.

**Timing.** One league of the pilots' kind (seed 5001) took 17.6 seconds of processor time for the fits at all five sizes. Only times were printed.

## The study

### Seed, leagues, engine

- The seed is **20261229**. It stands in the code as a constant, and no option changes it.
- 7 worlds, times 3 true weights (**0.50, 0.58 and 2/3**), times **200 leagues**: 4,200 leagues.
- League `n` of a world and a true weight starts from `seeded(20261229, "team weight, <world>, <weight>", n)`, so **every league is independent of every other**, also between worlds and weights. Each kind of draw has its own generator, seeded in a fixed order from that one: skills, schedule, form, rallies, skill steps. A new kind goes last.
- Engine 1.1.0 with the settings of `v1`.
- **The fit is the command's own.** The study calls `weight_fit.fit_weight`, which holds the rule of `verdict`. It has no copy of either.

### Sizes

A league is played once. Each size is the ledger up to and with the match that is its 400th, 800th, 1,600th, 3,200th or 6,400th burn-in-eligible match (`eligibility.eligible`). So the sizes are nested, as when the same data is fitted again after it has grown. The earlier matches that are not eligible are in the ledger too, as in real use.

### Common to all worlds

- 120 players, everybody new at 3.5. Two league nights a week (Mondays and Thursdays), with 4 rounds on 10 courts, 40 matches a night. In each round 20 of the teams play and the others sit out.
- 6,400 eligible matches take about 170 nights, which is about 19 months. That is a little more than an export may hold (18 months), and it is there to see what many matches do.
- True skill is normal with mean 3.8 and SD 0.6, clipped to 2.0 to 6.0, unless a world says otherwise.
- The strength of a team is `w * weaker + (1 - w) * stronger`, from the true skills and the true weight `w`. A form term, normal with SD 0.6, is drawn for each match and added to the difference of the two strengths. The chance of a point is `expected_point_share` of the sum on the scale 2.9.
- A match is one game to 11, win by 2, entered as a league match.

### Worlds

| World | What differs from the first |
| --- | --- |
| `random partners, wide skills` | nothing. New partners are drawn in every round |
| `random partners, narrow skills` | the SD of true skill is 0.3 |
| `mostly fixed partners` | 96 of the 120 players are in 48 pairs, drawn at random, and in every round each pair stays together with a chance of 0.9. The players of a pair that splits join the other 24 for that round, who all draw new partners. In each round 20 of the 60 teams are drawn |
| `skewed skills` | true skill is 3.0 plus a gamma draw with shape 2 and scale 0.4: many weaker players and a long tail of strong ones |
| `changing skill` | before each night after the first, every player's skill takes a normal step with SD 0.03, clipped to the same range |
| `uneven noise` | no form for the team. Each player has a form of their own in each match, and that of a team is the mean of its two partners' form. Its SD is 1.2 for a true skill of 3.0 or less, 0.4 for 4.6 or more, and on a straight line between. That is more noise on average than in the first world too |
| `compressed weak end` | the difference of the two strengths is multiplied by a factor before form is added: 0.5 when the mean true skill of the four players is 3.4 or less, 1 when it is 4.2 or more, and on a straight line between |

- **Pairs that split.** Two partners who never part have equal ratings all league long, and then the weight changes no prediction for their team. With pairs that never change, 48 of the 60 teams would say nothing about the weight, and the look-alike would not be there. The draws come from the schedule stream: one for each pair and round, in the order of the pairs, before the partners are drawn.
- **Compressed ratings.** `compressed weak end` is the world that has them by construction. Skills count for less in play at a lower level, so the ratings of the weaker players lie closer together than their skills. The true weight is still defined, because the factor changes neither the sign of the difference nor the rule for the strength of a team.
- **How hard that world is, from the formula and not from a run.** A partner with skill s plays at a mean level of (s + 3 x 3.8) / 4 when the others are at the mean, and a gap in rating is there the factor times a gap in skill. For partners 0.68 apart around 3.8, the factors are 0.697 and 0.803. The weight that the ratings stand for is the ratio of the inverse factors: (1 / 0.697) / (1 / 0.697 + 1 / 0.803) = 0.535, where the truth is 0.50. That is a rough first-order value. The size of the factor is our choice, and it decides how hard this world is.
- `uneven noise` is the world whose noise differs from what the fit assumes. By the formula it compresses the weak end only by a few percent more than the strong end.
- In every world the ratings also start out compressed, because everybody starts at the same one. The report shows how compressed they are (below), so that nobody has to take our word.
- `skewed skills`, `mostly fixed partners` and `compressed weak end` are the three look-alikes. They are there because the command warns of what they have.
- `uneven noise`, `changing skill` and `compressed weak end` break what the engine's model assumes. In every world the form term does so too, because the engine knows of none.

### What is taken from each league and size

The whole `WeightFit`: the fit, the best weight of the grid, both intervals, the offered value and the reason for none. And for information, whether `verdict` would offer a value if it were given the **date interval** in place of the two-way one.

### The questions

Every rate has a 95% Wilson interval, over all 200 leagues of its cell. A league without a fit counts as one in which nothing was offered. Every mean has a t interval. No interval is corrected for the number of cells, and the report says so and gives that number.

**a. False alarms.** At a true weight of 0.50: how often a value is offered, for each world and size (35 cells). **The bar: no cell may have its interval wholly above 5%.** With 200 leagues that means at most 16 false alarms in each cell; 17 have an interval from 5.4%.

- **The chance that the bar fails by bad luck.** Worked out before any run from the binomial distribution. In one cell whose true rate is exactly 5%, 17 or more come up with a chance of 2.4%. If all 35 cells had exactly 5%, the bar would fail with a chance between 16% (the sizes of a world rise and fall together) and 57% (all cells independent). The sizes are nested, so the truth lies between. With a true rate of 3% in every cell it is below 0.5%, and with 2.5% or less it is practically 0.
- **What the bar can miss.** A cell with a true rate of 8% fails with a chance of 43%, one with 10% with 79%, one with 12% with 95%. So a bar that holds says that the study found no cell whose rate is clearly above 5%, and not that all are below.
- The bar stays as it is in either case. If it fails, the maintainer is asked, the bar is not changed, and part 5 makes the command offer no value until the maintainer has decided.

**b. Repeated looks.** At 0.50: how often at least one of the five sizes offers a value, for each world. No bar. It stands beside (a) in the summary, because a person who fits again and again has this rate and not that of (a). These are exactly five looks, each at double the matches of the one before. Someone who also looks in between has this rate or a higher one. Information: the same two rates with the date interval as the one that decides, to show what the choice of the two-way interval costs and saves.

**c. Power.** At 0.58 and at 2/3: how often a value is offered, for each world and size.

**d. Bias.** The mean of (fit minus true weight), for each world, true weight and size, over all leagues with a fit. Beside it, for the offered values alone, the mean of (offered value minus true weight). Those are selected: at small sizes only a high fit can be offered, so they are expected to be too high. At 0.50 every offered value is above 0.5 by the rule itself, so their mean is above the truth at every size, also for a perfect fit. Each has the number of leagues that it rests on. The leagues without a fit are counted, by reason. With fewer than 2 leagues there is no interval, and with none there is no mean. The spread (SD) of the fits stands beside the mean. Leagues whose best weight is an end of the grid have no fit and are the most extreme, so leaving them out can move a mean toward the middle and change the coverage.

The fit looks for the weight that predicts best from estimated ratings. Where noise hides which partner is weaker, that weight can lie closer to 0.5 than the true one. So "too low" or a low coverage at 0.58 and 2/3 can come from that, and need not be a fault of the interval.

**e. Coverage.** How often each of the two intervals has the true weight in it, among the leagues that have an interval.

**For information: how compressed the ratings are.** At the end of each size, the slope of the rating (under `v1`, on the scale of true skill by `to_truth_scale`) on the true skill of that night, for the weaker half and for the stronger half of the players by true skill, apart. It is one least-squares slope with a constant for each half and league, and the table has the mean over the 200 leagues. 1 means that the ratings are as far apart as the skills.

### The reading rules

Fixed here, before any result. They speak of simulated leagues only. The unrounded ends of the intervals decide each of them.

- **a.** "The bar holds" when no cell has its interval wholly above 5%, "the bar fails" otherwise, and the report names every cell that fails.
- **b.** No outcome. The report gives the largest rate of (b) beside the largest of (a).
- **c.** For each true weight and size: "usually found" when the interval lies wholly above 80% in at least 5 of the 7 worlds, "usually missed" when it lies wholly below 50% in at least 5 of the 7, "neither" otherwise.
- **d.** For each cell: "too high" or "too low" when the interval of the mean lies wholly beyond 0.02 on that side, "small" when it lies wholly within -0.02 to 0.02, "not settled" otherwise, and also when fewer than 20 leagues have a value. 0.02 is a quarter of the way from 0.50 to 0.58, and is our assumption. The offered values get the same words, in the section on bias alone. **A bias of all fits at 6,400 matches is named in the summary, for each world and true weight that is too high or too low there, with the number of leagues and the sentence that it is still there at 6,400 matches.** When there is none, the summary says how many of the means are "not settled" and how many do not exist.
- **e.** For each cell and interval: "covers less than 95%" when the interval of the rate lies wholly below 95%, "covers more than 95%" when it lies wholly above, "not told apart from 95%" otherwise.

**No simulated result is a reason to choose a candidate or a weight for real play.** The report says so at the top.

### What follows

Fixed here and in the code before the run. The report prints the one that applies, and part 5 carries it out:

- **The bar holds:** the warning "How often this rule offers a value by mistake has not been measured yet." is replaced by the measured rate: the highest rate of a single fit and the highest of the five repeated looks among the seven worlds, named as that of five looks at doubling sizes, with a link to the report. The warning on look-alikes stays, whatever the study finds.
- **The bar fails:** the maintainer is asked, and the bar is not changed. `fit-team-weight` offers no value for a plan until the maintainer has decided, and says so. The report says it at the top.

### The report

`open-eval study --name team-weight --out DIR [--jobs N] [--compare DIR]` writes `team-weight.md`, CSV files and one figure. All text comes from the code and the numbers, and every sentence holds for any result. Paragraphs are short, tables carry lists. It opens with:

1. the outcome of the bar and what follows from it;
2. what the study can't say: we chose the worlds, noise and skills; seven worlds are not all worlds, and a real league can differ in a way that none has; one true weight for all teams; 120 players, one place and one format; `v1` only; the sizes are nested, so they are no separate confirmations; 6,400 matches take longer than the 18 months of an export; the best weight need not be the true one; the intervals are not corrected for the number of cells; it is no ship verdict and no reason to choose a weight;
3. what was run: engine, fingerprint, seed, leagues, true weights, sizes, and that the rules were fixed before;
4. a summary with both sides: the highest rate of a false alarm for one fit and for five looks, and beside it, for 0.58 and 2/3, at which size the rule finds the weight. Every bias at 6,400 matches that the rule names.

Then a section for each question, the leagues without a fit, and how compressed the ratings are.

CSV files: `offers.csv` (each rate of a, b and c, for both intervals), `bias.csv`, `coverage.csv`, `no-fit.csv`, `stretch.csv`, and `leagues.csv` with one row for each league and size (21,000), so that every other number can be worked out again. The figure shows the rate of offered values by size, one panel for each true weight, one line for each world, with a line at 5% in the first panel.

## Acceptance criteria

1. The command runs the design above and writes the files. The number of jobs and `PYTHONHASHSEED` change no byte of the text files.
2. No option is new, `OPTIONS` in `tests/test_cli.py` is unchanged, and no test or assertion that is on main changes.
3. `--compare DIR` works for the new study as for the others: a rerun has 0 differences, a changed file is found.
4. The seed, sizes, worlds, true weights, bars and rules in the code are those above, and tests pin them.
5. No test or trial uses the seed 20261229.
6. The study calls `fit_weight` and `verdict` of `weight_fit.py`, which does not change here. A test shows that a changed rule there changes the study.
7. Outside `simulations/` only `publish.py` changes, and no published number with it. No merged module of `simulations/` changes, apart from `study_command.py` (the fourth name). If another has to, the published comparisons that use it are run and stay at 0 differences.
8. `reports/`, `writeup.md`, `preregistration/`, `release.json` and `METHOD.md` do not change.
9. A league without a fit is in the denominator of every rate of an offer and in a table of its own.
10. The new tests take at most about 30 seconds of processor time.
11. The run should take about 1 to 1.5 hours, and writing the files well under a minute, on this 24-core computer. If a timing of the finished code with another seed says more than 3 hours, the coordinating session hears of it before anything shrinks.

## Files that change

New in `src/open_evaluation/simulations/`: `weight_leagues.py` (the worlds and leagues, from the pieces of `league.py` and `entered_match`), `weight_study.py` (constants, what is taken from a league, the rates, means and rules), `weight_report.py`, `weight_figures.py`. Edited: `study_command.py`, and `../publish.py`: `find_codes` returns early without codes. It copied the rest of the text for every word, so `leagues.csv` would have taken over ten minutes. A new test under `tests/` holds that. New tests under `tests/simulations/`, one file per module with a name of its own. `README.md` names the study's code where it lists the others, if it does; the row of the report comes in part 5.

## Risks

- **A result seen before the design is fixed.** Timing runs print only times. No report made from more than 3 leagues a cell is read, and no mean, rate or coverage is worked out from the worlds of this study before the merge, at any seed.
- **A wrong number that no test sees.** A second, simpler calculation in the tests works out rates, means, intervals and coverage again from made-up leagues. Made-up values differ from row to row, also after rounding.
- **Planted faults.** Before the pull request each of these is planted in a copy outside the checkout, and at least one test has to fail. An unchanged copy has to pass:
  1. the date interval in place of the two-way one, in the rate, in the coverage and in a table;
  2. leagues without a fit left out of a rate;
  3. the any-size rate made from the last size only;
  4. the true weight on the stronger player; the true weight not used; the weight of another cell;
  5. bias turned around, offered values in place of all fits and the other way round;
  6. a size cut at all matches in place of the eligible ones, or one match too early;
  7. the noise, steps, pairs or skew of a world left out or given to another;
  8. worlds, sizes or true weights swapped in a table or in the figure;
  9. the bar tested on the rate in place of its interval, or on the upper end; a cell left out; each rule's bars swapped, 4 worlds or 19 leagues taken as enough;
  10. two cells or two leagues that share a stream;
  11. a pair that never splits, or whose players do not join the others;
  12. the factor turned around, on the form too, or by the level of one team only;
  13. the last world missing in a table or in the figure, or offered values in the list of lasting bias.
- **A sentence that does not hold for another result.** Tests build the report from made-up results: the bar holds, fails in one cell, fails in all; nothing offered at all; no fit at all; everything too high at 6,400; nothing settled.

## Proof

Criteria 1 and 3: tests at tiny sizes with 1 and 2 jobs, and a changed file. Criterion 2: `git diff --stat origin/main -- tests/` shows only new files. Criteria 4 and 5: tests of the constants, and a search of the tests for the seed. Criterion 6: a test that puts another `verdict` in place. Criteria 7 and 8: `git diff --stat origin/main`. Live drive: the command at tiny sizes and another seed, `--compare` against itself and a changed copy, a folder that is not empty.

## What changed after the first version

No result of this design was seen before any of these changes, at any seed. The seed, the sizes, the true weights and the bars are those of the first version.

**The design, after a review:**

- **`mostly fixed partners`: pairs split with a chance of 0.1 in each round.** Before, they never did, so most teams said nothing about the weight.
- **`compressed weak end` is new.** `uneven noise` was meant as the world with compressed ratings, but by its formula it compresses the weak end only slightly. It stays, for its noise.
- **Counts that follow:** 35 cells for the bar, 21 combinations, 4,200 leagues, at least 5 of the 7 worlds, and the chances of the bar.
- **A mean needs 20 leagues for a reading.** Two equal rounded offers have an interval without width, and would read as "too high".
- **The summary lists a lasting bias of all fits only.** At 0.50 the offered values are above the truth by the rule itself.
- **If the bar fails**, the plan said both that nothing changes by itself and that the command offers no value. It has one meaning now.
- **More caveats** in the report: on the best weight and the true one, on the leagues without a fit, on five looks, and on what a bar that holds can miss.

**Settled while the code was written:**

- The first version gave 52% as the chance that the bar fails when all cells are independent, from the rounded 2.4%. For its 30 cells it was 51%.
- `skewed skills` is clipped to 2.0 to 6.0 too. The plan names no other range for it, and one of its players in about 200 would be above 6.0.
- `gaming.ROUNDS` is 3, so `weight_leagues.py` has its own constant for the 4 rounds.
- The names of the true weights in the seeds, tables and files are `0.50`, `0.58` and `2/3`.
- The means of the compression have their t intervals in `stretch.csv`, and the table of the report has the means alone.
- `leagues.csv` has 9 digits, so that no count of another file turns on rounding. It does not hold the mean losses of the grid, because no number of the report needs them.
- The number of players and courts are fields of a world, so that the tests can play small leagues. A test pins the values of the study.
- The first panel of the figure has a scale of its own, and its title says so.

## Not done

No fit on real matches, no candidate, no cycle plan, no change of the command or its warnings (part 5), no other K values, no singles or mixed play, no `Config()`.
