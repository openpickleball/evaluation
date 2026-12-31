# The evaluation method for matches submitted through OPEN

Status: **draft, not locked.** This file fixes nothing until cycle 1 locks. Until then any rule here can change, and the change will show in this file's history.

## In plain language

OPEN gives every player a rating, and the rating is used to predict who wins a match. This method checks how good those predictions are on real matches that players, organizers and partner apps submit through OPEN.

The check runs in rounds called cycles. Before a cycle starts, we write down which engine version and settings are being tested and how they will be judged, and we freeze that record (a lock). The cycle then collects new matches until it holds 400 doubles matches with side-out scoring between players who each have at least 5 earlier matches, or until 12 months have passed, whichever comes first. A cycle that tests new settings needs more, 3,500 of these matches, because small improvements are hard to tell from luck. We count every Monday before 10:00 UTC, and the next cycle locks in the same session as the count that ends the last one. Every prediction for a match uses only matches played before it.

We wait a little over 30 days after a cycle ends, because a disputed match can stay open in OPEN for up to 30 days. Then we take the final match list at a fixed time, score the cycle once, and publish the report. A cycle is never scored a second time to get a better answer. If a run has to be repeated, both runs are published and the first run on the locked versions stands.

Each report says how often the favourite won, how close the predicted chances were to what happened, and how the engine compares with simpler rating methods (Elo, Glicko-2, TrueSkill, "the higher-rated team wins" and a coin flip). The comparison is not fully even: the engine uses the points scored in each game, while the simpler methods see only who won. When a number would tell how a few matches ended, a report leaves it out and says so. Some cases are accepted all the same, and sections 3, 7, 10 and 11 say which. A report on a change to the engine will usually leave out how often the favourite of the changed engine won, because the two engines nearly always pick the same favourite.

Other kinds of matches, which are singles and matches with rally scoring, get results of their own when the table for a kind has at least 100 scored matches, with at least 20 different players. These results are for information. They decide nothing and are never added to those of side-out doubles. A kind gets no results either when the engine called nearly all of its matches even, because its numbers would then tell how the few others ended. Until some cycle has results for a kind, nobody has tested how accurate its predictions are. Each report names the kinds for which its own cycle has no result.

A cycle can also test a change to the engine. Only a published engine release can ship directly, and only while the release it was tested against is still the one OPEN runs. A bug fix or a new feature ships if the cycle shows it is not worse than the version locked for the cycle by more than a small, fixed margin. A new set of parameter values ships only if it is measurably better. Each of these tests gets its own sentence in the report. One kind of release needs no cycle: one that changes only a label shown beside a rating, such as reliability. It ships after a check that every rating, its uncertainty and every prediction stay exactly the same. No report says that OPEN as a whole passed or failed.

Between cycle reports we check the version locked for the open cycle every week in private. At three fixed points in each cycle we also check one warning sign. If it goes off, we investigate. It never ships a change and never ends a cycle early.

Match data stay private. Reports hold totals and averages only, never names, never the codes used for players, matches, events, clubs or submitters, and never anything about a single player. A spread is shown only as its middle and quartiles, and only for groups of at least 20.

## Limitations first

These limits apply to every result produced under this method. Sections 2 to 15 give the rules they refer to.

- The data are self-selected and self-submitted. Players choose which matches to submit. A match a player submits counts once one player on each team confirms it, or once an organizer or approved app sends the same match. A match from a trusted organizer or partner app counts as soon as it is created, a verified organizer out of its trial (or its approved app) can confirm a pending event match alone, and a moderator's bulk release confirms trial matches, all with no player's confirmation. Fabricated, one-sided or colluding submissions can get through. The method can flag some patterns in aggregate, but it cannot prove that any match was played as reported (section 13).
- A player can dispute a match after losing it. If the dispute is still open at the export, the match is not scored. Some matches have no organizer who can settle a dispute: self-reported matches, club matches with no event, every trial match (even after the organizer's trial ends), and every event match whose organizer is in its trial or not verified. On these, a dispute that is never withdrawn voids the match after 30 days whatever the wait, so it removes the match for good. Either way a match can be removed for a reason tied to the result. The report counts the window chains that had a dispute and did not end counted, but it cannot put them back.
- A match can stay unconfirmed indefinitely, for example when a losing team never confirms a match a player submitted, or disputes it before confirming. It never counts. The method sees only how many window chains were never confirmed, by state at export, submission route and event, not why.
- We do not know how the player pool is structured. Groups of players who rarely meet anyone outside their group are rated against each other only, and a closed group is rated level with the rest whatever its strength.
- There will be few matches early on. Cycle 1's history will almost certainly hold fewer than 400 eligible matches, so its baselines and their win calibration will run at their default settings rather than tuned ones (section 6).
- The current parameter set `v2` is `v1` in other rating units (section 9), and `v1` was fitted on one club's league and tournament play, not on play submitted through OPEN. Every cycle tests it on a different population from the one it was fitted on.
- No player is seeded. Everyone starts at the same rating (3.0 under `v2`), so the engine predicts worst for new players.
- The win probability treats every point as independent, which fits side-out scoring only roughly. One fitted calibration value (`a` = 0.476 in `v1` and `v2`) corrects the overall sharpness and nothing else.
- No setting was fitted on singles or on rally matches. Singles use the calibration value that was fitted on doubles, and rally matches use `a` = 1.0, a chosen start. How accurate the predictions are for such a group is untested until a cycle has scored at least 100 real matches of it, with at least 20 different players, and its numbers give away no single results (section 3). Each report names the groups that have no result in its own cycle. It does not look at earlier cycles, which can have one.
- The export does not say when the last point of a rally game must be won on serve. Such a game is predicted as an ordinary rally game (section 4).
- Within a day, the order of play comes from the place in the day that the export gives, which rests on the times and sequences submitted. Where those are missing or wrong, the order is approximate.
- Matches are not independent: the same players recur across dates. The two-way interval allows for this but errs wide, and neither interval is exact.
- Players saw ratings that were computed from the matches submitted so far. The evaluation replays the final match list in order of play, so a match submitted late changes the replay but did not change what players saw at the time.
- Play between a cycle's stopping date and the next lock is history that no cycle tests. The weekly count keeps that to about a week.
- At about 400 matches, a non-inferiority bar of -0.005 can behave like a test of being clearly better. In v3's power simulation the interval half-width was about +/-0.014 both between the engine and tuned Elo and between two parameter sets of the same engine. At that width a candidate has to be about 0.009 ahead in point estimate to pass. A FAIL on such a bar does not show that the candidate is worse.
- A report shows an interval only for matches on 30 dates or more (section 7). On fewer dates a reader cannot check a criterion from the report, because the ends that decided it are withheld. A month almost never has 30 dates with matches, and a cycle of one club that plays once a week may show no interval at all. And 30 dates is no proof that an interval tells nothing about a single match. On fewer dates the pass or fail of a criterion can, rarely, settle the result of one.

## 1. Sources and changes

This method carries over the rules of the withdrawn pre-registered test (`preregistration/analysis-plan-v3.md`, called "v3" below), the design for running the evaluation in cycles, and the method and validation design of the first evaluation (`writeup.md`, sections 1 and 3). The rules are recast for matches submitted through OPEN. Where a rule differs from its source, the reason is given in the same paragraph. Published records (`writeup.md`, `reports/` and `preregistration/`) are not changed by this file.

The engine's model is described in its [model description](https://github.com/openpickleball/engine/blob/v1.2.0/docs/model.md) at release 1.2.0. `writeup.md`, section 1, summarises it.

## 2. Input

### The file `matches.csv`

The evaluation reads `matches.csv`, exported from the OPEN backend. It holds one row per match, with a header row, in UTF-8. The columns start from the 13 of [issue #7](https://github.com/openpickleball/evaluation/issues/7) and add seven.

| Column | What it holds | Allowed values | From the backend |
| --- | --- | --- | --- |
| `match_id` | The match's code | Non-empty text, unique in the file | The match's public code (`M` and 12 characters, section 2), the id the backend gives the engine |
| `played_on` | The local date of play | `YYYY-MM-DD` | `Match.played_on` |
| `played_at` | Not used. The export leaves it empty, so that no time of play leaves the backend | Empty | Nothing |
| `sequence` | The match's place in its day | Integer, 0 or more | Counted from 0 over the day's counted matches, in the engine's order of play |
| `rating_format` | The rating pool the match counts in | `singles`, `doubles` | `Match.format`. The doubles categories are left out, because they show gender divisions |
| `match_type` | The kind of play | `tournament`, `league`, `rec_verified` (club or other verified play), `self_reported` | `Match.match_type`, stored once when the match was recorded |
| `event` | The event the match belongs to | The event's code, or empty when there is none | The match's event |
| `club` | The club the match belongs to | The club's code, or empty when there is none | The match's club; if it has none, its event's club; otherwise empty |
| `scoring` | How points are scored | `side_out`, `rally` | `Match.scoring_type` |
| `points_to` | Points a game is played to | `11`, `15`, `21` | `Match.game_target` |
| `win_by` | Margin needed to win a game | `1`, `2` | `Match.win_by` |
| `cap` | The point at which a game ends whatever the margin | A whole number above `points_to`, or empty (no cap) | `Match.score_cap` |
| `best_of` | Games in the match | `1`, `3`, `5` | `Match.best_of` |
| `team_a`, `team_b` | The players on each side | One code (singles) or two codes (doubles), separated by `;` | The match's participants on team A and team B, by player code |
| `games` | Each game's score, team A first | `a-b` per game, separated by `;`, in game order | The match's games, ordered by game number |
| `confirmed_teams` | The teams with a player who confirmed | `A`, `B`, `A;B`, or empty | The teams of the participants with a confirm decision |
| `submitted_via` | What kind of account submitted the match | `user`, `app` | `app` when a partner application submitted it, `user` when a user account did |
| `submitter` | The account that submitted the match | A player code, or an `S-` code | The submitting user's player code when that user has a player profile; otherwise an export-only private code for the user account or application (see below) |
| `submitter_team` | The team of the submitting user, if they played | `A`, `B` or empty | `A` or `B` when the submitting user is a participant; empty for an app or for a user who did not play |

`confirmed_teams` is added to issue #7's columns because engine 1.2.0 with `v2` counts a self-reported match only when a player on each team has confirmed it. Without the column, the replay would drop every self-reported match the backend counts, and the evaluation would not score the matches OPEN rates. The engine asks for a confirming player on each team, so the evaluation names one player of each team listed here to it. Which one changes nothing.

`event`, `club`, `submitter` and `submitter_team` are there for the checks of sections 10 and 13: segment calibration by club, the per-submitter summary and the one-sided submission check. `submitted_via` has only the values `user` and `app` because the backend stores no field that says a user submitted as an organizer, so an `organizer` value could not be exported the same way twice. A match entered by an organizer is recognised by its `match_type` and `event` instead.

`club` falls back to the event's club because a match entered at an event may not name a club itself, and segment calibration by club (section 10) should still place it.

User accounts and partner applications have no OPEN public code in the backend: only players, events, clubs, organizers, matches and results files have one. So `submitter` is the submitting user's player code when the user has a player profile, which ties a player's own submissions to their matches. Otherwise it is an export-only private code: `S-` followed by a stable keyed hash of the account's or application's id, with the key held privately. It is never a raw database id, which would be guessable and stable across systems.

`sequence` can change between exports when another match of the day is confirmed late or voided, so exports are compared by `match_id`.

Rows are read in the engine's order of play: by `played_on`, then by `sequence`, then by `match_id`. The backend orders matches for its own ratings by date, time, sequence and match id.

The data version of a file is the first 12 hexadecimal digits of its sha256. Validation stops at the first bad row and names its `match_id` and the reason.

The file holds no names. Its player, match, event and club codes are OPEN's public identifiers, which OPEN shows with display names to signed-in users, so they identify players. Every public code is a type letter followed by Crockford base32 characters in groups of four, the last a check character: players `P`, events `E` and clubs `C` with 8 characters (written `P-####-####`, where each # stands for one base32 character; this is a placeholder, not a code), and matches `M` with 12. So no code is a bare number, and the identifier check of section 15 can find every code in a text by its form without mistaking a count or a score for one.

A player's code never changes. The backend has no player merge, and when an account is deleted the player stays in the ledger under the same code with its personal data cleared. Burn-in counts, history hashes and retention all rest on these stable codes, so a backend change to this behaviour would be a change to this method. Its `S-` submitter codes are private to the export. The file is private in full, and no code from it is ever published (section 15).

### The file `estimates.csv`

A player can give an estimate of their own rating when they sign up ([openpickleball/backend#862](https://github.com/openpickleball/backend/issues/862)). It changes no rating and no prediction. It is used only for the comparison in section 11.

The file comes with each scoring export, the one that a cycle is scored on ("When a match is final" below). The weekly exports never have it. The estimates are in a file of their own beside `matches.csv`, because an estimate belongs to a player and not to a match. So `matches.csv` and its data version stay as they are. The file has a header row and is in UTF-8.

| Column | What it holds | Allowed values |
| --- | --- | --- |
| `player` | The player's code | A player code of `matches.csv` in the same export, unique in the file |
| `estimated_rating` | The estimate | 2.00 to 8.00, always with two decimals |

Only players who gave an estimate, have not removed it, and play in at least one match of that `matches.csv` have a row. A player without an estimate has no row, and never an empty value. The time when it was given is not exported: a player can give it only at sign-up or when the player profile is created, and can't change it. When no player has an estimate, the file has only its header row.

An estimate that is removed is missing from every later scoring export. The copies in earlier scoring exports are not changed, and are deleted with their export (section 14). The file is private in full. Only totals are published, never the estimate of a player.

- **A missing file does not stop a score.** The report then says that the export had no `estimates.csv`, and it has no comparison. A file with only its header row is not missing: it gives "not enough data".
- **A file that breaks a rule of this section stops a locked run before the run is logged.** It is no reason for a deviation: export again, or leave the file out and have no comparison. A deviation goes on without the comparison and says that the file could not be read, because it can be bound to an export that nobody can change any more.
- **The first logged run of a cycle fixes the file**, as it fixes the matches and the chain counts. The same matches with another file, with one added or with it left out are another export. The look at the submitters (section 13) is such a run, so a forgotten file has to be added before it.

### The chain counts

Each scoring export also writes a few counts, in `window_counts.json`. All of them are built on one rule: **every figure counts correction chains, not rows.** The reason is that one played match should count once, however many times it was edited.

The backend never edits a match in place: an edit voids the old match and inserts a correction with a new `match_id`, and a correction can itself be corrected. A correction chain starts at the match that corrects no other match and includes every correction that follows from it. A chain belongs to a window when any of its matches is dated in the window; a chain with matches in two windows counts in each. Each chain is counted once per window, and its state at export is the state of its last match:

- counted (and so scored, if it is eligible and dated in the window);
- `held_duplicate`: an open duplicate hold on the last match. This takes precedence over any other status;
- `pending`;
- `disputed`;
- voided, by its cause, taken from the backend's record of the void:
  - `duplicate_voided`: the newer copy, which the backend voided when a duplicate hold ended (section 13, "Duplicates");
  - `dispute_expired`: voided because a dispute on it expired;
  - `moderator_voided`: voided by a moderator;
  - `organizer_voided`: voided by a member of the organizer or a partner app, or by a dispute an organizer settled as void;
  - `voided_other`: voided for any other cause.

A chain whose last match is counted never appears in the withheld or unconfirmed counts, however many voided links it has: the match it stands for is in the data. Whether any match of a chain that is not counted was ever confirmed decides only which summary it falls in:

- **Withheld chains**, confirmed at some point. The export writes the number of withheld chains in the window by state at export. These are counts only, with no rows and no identifiers. A match that was once confirmed never returns to pending, but a chain can end in a pending correction, so `pending` can appear.
- **Unconfirmed chains**, never confirmed. The export writes `unconfirmed_window_matches`: the number of such chains, by state at export, by `submitted_via` (`user` or `app`) of the chain's first match and by whether that first match has an event. These are counts only, with no rows and no identifiers. A match never confirmed, including one disputed before anyone confirmed it, never enters `matches.csv`, so without these counts the method could not see a match kept out that way. The split shows where such matches come from without pointing to anyone.

The export also writes two more counts, each from the backend's chain and dispute records alone:

- **Corrected window chains**: the number of chains in the window with at least one correction whose last match is counted. A single number.
- **Disputed window chains**: the number of chains in the window that had a dispute opened on any of their matches and whose last match is not counted at export, across both summaries, split by the chain's state at export. This is the possible outcome-driven figure. A dispute is the act a losing team takes, and a chain that ends counted lost nothing, so the figure is defined by the dispute record, not by how the match was finally voided.

Every published figure is per chain. Every report gives the withheld chains by state, the unconfirmed chains by state, route and event, the corrected window chains and the disputed window chains. Section 13 explains why: a dispute opened after a loss can keep a match out of the scored set, and the disputed window chains show how often that could have happened. The void causes are reported as categories for information only.

### Which matches `matches.csv` holds

The file holds every match that counts for ratings at the moment of export: every match the backend returns from `Match.objects.counted()`, which means it is confirmed and not held as a possible duplicate. Every such match is in the file, whoever submitted it and whatever its format or match type. The one exception is a match with a player whom a moderator removed for being under 13. It is left out of every file and count. A match that is pending, disputed or voided at export is not in the file.

A player-submitted match is confirmed once at least one player on each team confirms it; the submitter's own confirmation counts for their team. A self-reported match is also confirmed when a verified organizer or an approved app, out of its trial, sends the same match (section 3). A trusted organizer's or partner app's match is confirmed when it is created, with no player's confirmation; during an organizer's trial it stays pending until confirmed. An organizer can confirm a pending event match alone, or settle a dispute on it, only when the organizer is verified and its trial has ended and the match is not a trial match. Then a member of the organizer (including one who also played) or an approved application of that organizer can confirm it alone. A trial match (one recorded during its organizer's trial, which stays a trial match after the trial ends), and any event match whose organizer is in its trial or not verified, counts only once a player on each team confirms it or a moderator releases it in bulk, and a dispute on it ends only by the players or by expiry. So no organizer can settle a dispute on a self-reported match, a club match with no event, a trial match, or an event match whose organizer is in its trial or not verified. Nothing is confirmed automatically. A dispute can be opened at any time, and one that is not resolved expires 30 days after it was opened and voids the match.

The backend never edits a match in place, except for its status, and never deletes one. An edit voids the old match and inserts a correction with a new `match_id`. So a corrected match appears in the file at most once, as its correction.

v3 removed every self-reported match before counting, because its league data did not record who had confirmed it. The backend does record confirmations and counts a self-reported match once both teams have confirmed it, so this method keeps self-reported matches and scores them like any other, apart from the case that section 3 names.

### When a match is final

A cycle's data are exported at 12:00 UTC on export day. Export day is the later of the stopping date S plus 32 days and the date of the next cycle's lock. When locks are delayed, export day moves with the lock date; that is defined in advance by this rule, not chosen. A later export is a reported deviation (section 14). The day and time are fixed in advance so that nobody can choose the export moment after seeing how matches are going, including after seeing the private monitoring output (section 12). The backend voids expired disputes once a day, at 03:30 UTC. Date S ends at the latest at 12:00 UTC on S+1 (in the UTC-12 time zone), so a dispute opened during S in any time zone expires by 12:00 UTC on S+31, and the daily expiry run at 03:30 UTC on S+32 has voided it before the 12:00 UTC export. This timing assumes the daily expiry job ran. For disputes a missed run changes nothing that is scored: an expired dispute shows as `disputed` rather than `dispute_expired`, in the withheld or the unconfirmed counts, and the match is not counted either way. The same job also ends a possible-duplicate hold after 14 days when the earlier match is confirmed: it voids the newer copy (`duplicate_voided`), after which the earlier match counts again; a hold against a pending or disputed earlier match lasts until that match is settled. A missed run can leave such a match withheld as `held_duplicate` when it would otherwise be scored. So a missed run of the expiry job in the 48 hours before an export is a reported deviation, reported with the number of matches it affected. Taking the later of that and the next lock's date means a stop that is found late (section 8) never forces a deviation. Only matches that are confirmed and counted in that export are scored.

The wait lets most disputes opened around the close run out. It does not settle every dispute: a dispute can be opened at any time, including during the wait, and one opened late may still be open at the export. The withheld and unconfirmed chain counts show those matches.

- A match from a window that is voided after the window's export, whether before or after the score run, stays in that cycle's result. It is listed as a reported deviation of that cycle in the next report (section 14), and the window is never rescored silently.
- A match from a scored window that becomes counted only after the export is not scored. It joins the history of later cycles and is counted in the next report.
- A correction of a scored match is both: the old match is a cancellation after scoring and the correction a late addition.

### Privacy

The data stay outside this repository, on the maintainer's machine. The maintainer also holds one encrypted backup offline. The private data folder is always outside the repository, so no match data can be committed by mistake. Only aggregates are published. Every written report passes the identifier check and the wording check of section 15.

### Dependency

The backend writes the export as defined here: `matches.csv`, and the per-chain withheld, unconfirmed, corrected and disputed counts (openpickleball/backend#789). With a scoring export it also writes `estimates.csv` (openpickleball/backend#862). No export runs before the Privacy Policy that covers it is published, and cycle 1 cannot lock until one has run.

## 3. Eligibility and burn-in

Every match is in one of four groups, by its rating format and its scoring:

| Group | Rating format | Scoring | What its results are for |
| --- | --- | --- | --- |
| Side-out doubles | doubles | `side_out` | Everything: the criteria, the alarm and the stopping date |
| Side-out singles | singles | `side_out` | Information only |
| Rally doubles | doubles | `rally` | Information only |
| Rally singles | singles | `rally` | Information only |

A match is burn-in eligible in its group when both of these hold:

- its game format is one the engine accepts and has a win model for. Matches with `win_by` 1 or 2, with or without a cap, all have one. A match in another format stays in the history;
- each of its players has at least 5 earlier counted matches in its rating format, under either scoring.

Earlier counted matches are the earlier rows of the export, in the order of play of section 2: every row is a match the backend counts. They are counted in the match's own format, singles or doubles. Side-out and rally matches count alike, because both move the same rating. The count never depends on scores or ratings. This is v3's rule: v3's data held doubles only.

Eligibility depends only on who played, when and in which format. It never depends on the score or on who won. The count that closes a window (section 8) uses this rule.

**Where this method says eligible or scored matches and names no group, it means side-out doubles.** The criteria, the comparison with a candidate, the alarm of section 12, the count that closes a window, the rating bands and the experience groups are all on side-out doubles alone. That is what the calibration of `v1`, which `v2` keeps, was fitted on. Matches of every group stay in the ledger as rating history.

The three other groups follow these rules:

- A report gives numbers for a group when the matches that its table is on are at least 100 scored matches, with at least 20 different players, and the locked release did not call nearly all of them even (the next point). The table can be on fewer matches than were scored, because `Config()` can have declined some (sections 6 and 7). Otherwise it gives the group's counts only, and says which of the three was the reason, never how many players there were. 100 is the size of the first checkpoint of section 12. At 400 matches the interval of a Brier score difference reaches about 0.014 to each side, so at 100 it reaches about 0.028, and with fewer matches the numbers say almost nothing. This limit is far above the 20 that privacy needs. The 20 players are the rule that section 10 has for a club: without it, 100 matches between the same two players would show how often one of them beats the other.
- Two chances within one millionth (0.000001) of each other count as equal here, and a chance within one millionth of 0.5 is an even call. A call of exactly 0.5 adds the same to the accuracy, the Brier score and the log loss, whoever won. A call that is only within one millionth of it adds nearly the same to the Brier score and the log loss, and the accuracy still counts it as a win or a loss. So when 1 to 19 of the matches are not even calls, one of these numbers alone can tell how those few ended, and other rows let a reader work the same numbers out. Such a group has counts only. The rule is also tested with exactly 0.5, because the accuracy tells an exact even call from one that is a rounding error away. When no call stands out, or 20 or more do, the numbers stay. This rule reads the predictions and never who won. Section 7 has the same rule for two systems together, and the end of this section has it for side-out doubles.
- **What we accept beyond this rule.** The rule tests two relations: chances near 0.5, and chances near those of the other system. Other unusual patterns in the predictions can still let a reader who guesses the pattern work out how a few matches ended, though not which matches they are. These are examples, not a full list:
  - Chances that are close, but not within the limit.
  - Gaps that are all within the limit but of very different size, such as one of half a millionth among rounding errors.
  - One system that gives nearly every match the same chance, other than 0.5, or chances of the two systems that mirror each other.
  - A sum of several Brier scores, log losses or point-share errors of one of these groups. Only side-out doubles have a search for such sums, with whole factors from -2 to 2 (sections 7 and 11). It covers the Brier scores of the baseline table, of the comparison with a candidate, of the result with no burn-in and of live against frozen, and the squared errors of the point share in the first two. On side-out doubles we accept a sum with other factors, a sum of log losses or of mean absolute errors of the point share, and a sum of only the scores within the experience group "0" or "1 to 4". An example of the last is a `Config()` whose chances mirror those of the locked release in all but a few matches of the group.
  - The share of matches won by the submitting team (section 13), beside a group in which many calls are a rounding error away from 0.5. The check of that share counts only exactly 0.5 as even.

  No fixed list can be full, because the published numbers are unrounded and use the chances themselves. The reviews of this method found these patterns only with made-up predictions. That does not show that they cannot happen.
- No result of the predictions is over two groups. Counts of matches, the rating stability of section 11 and the checks of section 13 are not about one group.
- A candidate is not scored on them.

The scored set of a cycle is the eligible matches in its window that the locked release predicted. The scored set of another group is made in the same way from the eligible matches of that group. The engine can decline a match for reasons the eligibility rule does not see (for example the engine's limit on repeated self-reported matches between the same two teams). The same goes for a self-reported match that OPEN counts because an organizer sent the same match, when no player of one of the teams confirmed it: it counts as an earlier match and toward the target of section 8, and it is never scored. The report flags how many matches of side-out doubles the eligibility count and the locked release's predictions disagree on. For each other group the same shows as its eligible matches against its scored ones.

When a cycle ends with fewer than 20 scored matches of side-out doubles, its report gives their number and no result: no metric, table, figure or criterion. The other groups have no result then either, only their counts. The numbers of so few matches say little about the engine and much about single matches. The report still says what was locked, which deviations there were, how many matches the window held, the chain counts of section 2 and whether the look at the submitters found anything (section 13). A candidate of such a cycle is not tested, so it does not ship, and it can be tested again in a later cycle.

The same goes for a cycle in which the locked release called all but 1 to 19 of the scored matches of side-out doubles even. An even call is what it is for the other groups above, and the rule is tested with exactly 0.5 too. Every number of the locked release would then tell how the few others ended. The report gives the counts and this reason, never how many calls were not even. When every call is even, no match stands out and the numbers stay.

## 4. Predictions

### The locked release and the current release

This method uses two terms. The locked release of a cycle is the release recorded in that cycle's lock: every score, scored set, baseline comparison, criterion, paired difference, rating band, rating shift and monitoring run of the cycle uses it. The current release is used only for the ship check in section 9, "Ship guarantees", and is defined there. Keeping the two apart means a cycle is always judged against what it locked, while a ship is always checked against what OPEN would actually be running.

The release that cycle 1 will lock is engine 1.2.0 (`openpickleball-engine==1.2.0`, wheel sha256 `38e4f0bbd3512075ed24e017697968b3e3760eae27834d22f452664a7b542ff8`, installed-files digest `772b643126fe4f2cdd79ca4222cb4278396c55ac4a2c4f30e37545bf544b9e5f`) with the published parameter set `Config.published("v2")`, parameter fingerprint `90cd033631e6dc04`. The wheel is the one on PyPI, and the signed provenance of the engine's GitHub release confirms it. v3 named engine 1.0.0 with the parameter set `v1` (fingerprint `f9149f3c38a01efc`), and this draft named engine 1.1.0 with `v1` until 2026-12-29. The release changed so that cycle 1 tests the engine and the settings that OPEN runs in the pilot. `v2` is a change of rating units (section 9). The repository records the release a new lock takes up in a committed file, `release.json` (engine version, wheel sha256, parameter set name and parameter fingerprint), starting with engine 1.0.0, and every lock records it again.

Every cycle report scores the locked release, and every candidate is compared with it. `Config()` (the engine defaults, parameter fingerprint `1058623faf5d9367`) is reported beside it for information. That release is the named set `v2`, not `Config()`.

### Replay protocol

- Every player starts at the same rating: 3.0 under `v2` and 3.5 under `Config()`. No player is seeded.
- The engine replays the ledger on a schedule every 7 days (`replay_interval_days`) from an anchor: the first match date in the ledger, of any format, which is the engine's default. Each match is predicted from the latest replay strictly before its date, plus the matches recorded live since then, in order of play. This is the first evaluation's and v3's protocol. v3 named the first doubles match date as the anchor; its ledger held only doubles, so the two were the same. With singles in the ledger, the engine's own default keeps the replay identical to what the engine does.
- No match is predicted from any match played after it.
- The locked release, `Config()` and any candidate use the same anchor and the same ledger.

The evaluation replays the final export in order of play. Players saw ratings computed from the matches submitted at the time, so a match submitted late can make the replay differ from what players saw live.

### Win probability

The engine's own win probability (`open_engine.winprob`): the expected point share is turned into a game and match win probability under independent points, clipped to [0.000001, 0.999999], and calibrated with the parameter set's `a` for the scoring of the match as `1 / (1 + exp(-a * ln(p / (1 - p))))`. `v1` and `v2` use side-out `a` = 0.476 and rally `a` = 1.0, and `Config()` uses 1.0 for both. The side-out `a` comes from the fit of `v1` and is never refitted in a cycle.

The settings are tested as they are. So side-out singles get the side-out `a`, although it was fitted on doubles, and rally matches get the rally `a`, which is a declared start and not a fit. If a report suggests that singles needs an `a` of its own, that is an issue for the engine.

In some rally games the last point must be won on serve. The export has no field for this rule, so such a game is predicted as an ordinary rally game, in which every rally scores a point.

## 5. Metrics

As in v3, section 6:

- Brier score: the mean squared difference between the calibrated win probability and the result (1 if team A won, 0 if not).
- Log loss, with probabilities clipped to [0.000001, 0.999999].
- Accuracy: the share of matches the predicted favourite won.
- The reliability table: predicted against observed win rate, in ten bins of predicted probability, each 0.1 wide (0 to 0.1, 0.1 to 0.2, and so on), as in `writeup.md`.
- Point-share mean squared error and mean absolute error: the actual share of all points in the match against the expected share.
- Favourite-side point-share bias: the mean, over matches, of the actual minus the expected point share, taken from the predicted favourite's side (team A is the favourite when its expected share is 0.5 or more). A negative value means the favourite did worse than predicted, so the predictions were overconfident; a positive value means they were underconfident.

Win metrics use the calibrated probability. Point-share metrics use the expected share directly. No metric changes from v3.

## 6. Baselines

### The rows

Every report has these rows, all scored on one common set: the scored set of section 3, less any match a row could not predict. A row that gets counts only (section 7) takes no match out of that set, also when it is `Config()` and it predicted every match. Each row's paired difference against the locked release is given.

- the locked release, and `Config()` for information;
- Elo, tuned and at its default (K 32);
- Glicko-2, tuned and at its default;
- TrueSkill, tuned and at its default;
- higher-rated team wins: a hard call of 1 or 0 from the locked release's expected share (0.5 when the shares are even); its log loss is not defined;
- coin flip: 0.5 for every match.

Each tuned row appears twice: with the fitted win calibration below, and uncalibrated.

Each other group that has numbers (section 3) has a table with the same rows. It is on the group's scored matches that `Config()` predicted too. When `Config()` gets counts only by the rules of section 7, it is on the group's whole scored set.

### How each baseline works and is tuned

All baselines see wins and losses only. Each runs over the whole ledger in order of play, updating after every match, and each builds a doubles team as the first evaluation did (`writeup.md`, section 7, "Related work"):

- Elo rates a team as the mean of its two players' ratings (v3, section 7: "team rating the mean of the players").
- Glicko-2 is defined for two players, so each player is updated against a composite opponent built from the two opponents' values. It predicts with Glickman's formula, in which both sides' RDs enter, so a more uncertain matchup gets a probability closer to 0.5.
- TrueSkill models a team's performance as the sum of its players' performances, so it handles doubles directly.

Two things change from the first evaluation and v3, each on purpose. First, each baseline keeps one rating per player for singles and one for doubles, as the engine does on this file. The sources rated one format only. Second, burn-in is section 3's rule for every row. The first evaluation and v3 gave each baseline its own burn-in, counted in its own history; with several rating formats those counts could differ from the engine's and split the common set, so one rule defines the common set once. The tuning grids and tie rules are the first evaluation's; v3 used the same.

- Elo: start 1500, win probability `1 / (1 + 10**((R_B - R_A) / 400))`. K from (8, 12, 16, 20, 24, 32, 40, 48, 64, 80, 96, 128, 160). A tie picks the smaller K. The default is K 32.
- Glicko-2: initial volatility 0.06. Tau from (0.3, 0.5, 0.7, 0.9, 1.2), initial RD from (150, 250, 350) and a rating period of 7, 14 or 28 days. A tie picks the smallest tau, then RD, then period. The default is tau 0.5, initial RD 350, a 7-day period.
- TrueSkill: start mean 25 and deviation 25/3, draw probability 0. Beta from (0.5, 0.75, 1, 1.5, 2) times 25/6 and tau from (0, 0.5, 1, 2, 4) times 25/300. A tie picks the smallest beta, then tau. The default is beta 25/6 and tau 25/300.

Each tuned baseline is chosen by the lowest uncalibrated Brier score on the cycle's history: every eligible match with `played_on` on or before the cycle's lock date, as it stands in the final export.

Tuning happens when the cycle is scored, not at the lock. v3 and [issue #9](https://github.com/openpickleball/evaluation/issues/9) tuned Elo at the lock and recorded its K there. That no longer works: the next cycle locks as soon as a window closes, before the 30-day wait (section 8), so its history is not final at the lock. Tuning at scoring keeps late-submitted history matches in the fit. Tuning reads only matches dated on or before the lock date, so no match of the window can enter it.

### Shared win calibration

Every tuned baseline gets the same kind of fitted win calibration as the engine: its win probability `p` becomes `1 / (1 + exp(-a * ln(p / (1 - p))))`, with `p` clipped to [0.000001, 0.999999]. Its `a` is chosen by the lowest Brier score of its tuned setting's predictions on the cycle's history, from 0.20 to 3.00 in steps of 0.05 (the engine's own search range for `a`). A tie picks the smaller `a`.

In the first evaluation only the engine had a fitted calibration, and before it the engine was behind Glicko-2 and TrueSkill. Giving the tuned baselines the same correction removes that advantage. The uncalibrated rows stay beside the calibrated ones, so the effect of the calibration is visible.

Two details differ from the engine's own fit, and both are stated here on purpose. First, the baselines' grid of 0.05 steps is coarser than the engine's refined fit of `a`; a grid is simple to reproduce, and a step of 0.05 is small next to the differences the baseline rows are read for. Second, an `a` at either end of the range is reported as at its bound, not refused. The first evaluation's engine fit refused a value at its search bound (`writeup.md`, section 1, "Strict tune"), while its tuned baseline settings at the edge of their grids were reported as found (for example Glicko-2's tau 0.3, the grid's lowest value). Here the shared calibration reports an `a` at a bound instead of refusing, because refusing would block a cycle's whole report over a row that decides nothing.

### Minimum history for tuning

A baseline is tuned, and its calibration fitted, only when the cycle's history holds at least 400 burn-in-eligible matches (doubles, side-out), counted in the final export. The same rule holds for each other group: its baselines are tuned and calibrated on the eligible matches of that group in the history, when there are at least 400. Only the group's own matches are scored when its settings and its `a` are chosen. The ratings behind them move with every match of the rating format, under either scoring. Otherwise the tuned rows use the defaults (Elo K 32, the Glicko-2 and TrueSkill defaults above, and calibration `a` 1.0), and the report says so. 400 matches is the size of a cycle; with fewer, a fitted K or `a` would mostly fit noise. Cycle 1 will almost certainly fall under this rule.

### What is and is not fair

Only the engine uses point scores. The baselines see who won and nothing else, which is how they are defined. A lead for the engine can come partly from that extra information, and the report says so beside the table.

The baselines are tuned and calibrated on each cycle's own history, while the engine's values were fitted once, for `v1`, on one club's play and are never refitted in a cycle. When the history is large enough, that favours the baselines. Every row is scored on the same matches, with the same burn-in, the same intervals and paired differences.

## 7. Intervals

- The decision interval is the two-way bootstrap of the first evaluation: match dates and players are resampled independently, with replacement. In each resample, a match's weight changes by (the times its date was drawn, minus 1) plus, for each of its players, (the times that player was drawn, minus 1). These are additive weights (v3, section 8: "match dates and players resampled independently, additive weights"). 2,000 resamples, seed 20261114, 95% percentile intervals. It is conservative: it counts some shared dependence twice.
- The date bootstrap (the match date as the only cluster, same resamples and seed) is shown beside it, labelled too narrow, because players recur across dates.
- Every metric that is a mean over matches gets a two-way interval, and reliability bins get date-bootstrap intervals, apart from those on too few dates (the next point).
- The public files of a cycle give an interval only for matches on 30 dates or more. On fewer dates they give neither the two-way interval nor the date one, in any table, whoever played and whatever the number of matches on each date. The mean and its count stay. The reason: the seed is public, and somebody can know the line-ups and who played on which date. That person can try every split of the results against the published ends, and on few dates only one result of a date with a single match may fit them.
- 30 is a limit chosen on measurements, and not a proof. The measurements ([issue #63](https://github.com/openpickleball/evaluation/issues/63)) are of invented seasons with one match on the last date and 3 or 8 on each other date. They compare the result of that match in two seasons with the same published mean and ends. In the table, 0 means that the published numbers settle the result, and 1 that they tell nothing about it. The errors are 0.01 to 0.04 in the first two rows, up to 0.10 in the third and 0.05 to 0.22 in the last.

| Matches on each other date | Line-ups | 10 dates | 15 | 20 | 25 | 30 | 40 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | one foursome per date | 0.05 | 0.13 | 0.44 | 0.63 | 0.79 | 0.90 |
| 8 | one foursome per date | 0.15 | 0.70 | 0.86 | 0.92 | 0.96 | 0.99 |
| 3 | changing within a date | 0.18 | 0.47 | 0.80 | 0.91 | 0.88 | 1.04 |
| 8 | changing within a date | 0.47 | 1.26 | 0.93 | 1.01 | 1.10 | 0.99 |

- Neither larger dates nor rounding would close this. With 20 matches on each other date and one foursome per date, the measure was 0.00 at 4 and 6 dates, 0.16 at 8 and 0.74 at 12. With 2 decimals, 6 such dates still gave 0.23.
- What stays open: on 30 dates or more the ends can still lean a little toward one result, as the first row shows. The measurements above are of the accuracy only. Two systems together tell more than one: at 12 dates the accuracies of two settled the match, and at 20 and 30 dates too few seasons agreed to say. The same goes for dates of very uneven size at 20 dates or more. And on fewer dates the published pass or fail of a criterion can, rarely, settle the result of a single match, although no end is shown (the next two points).
- An interval on 4 to 29 dates is still worked out in private, and it decides. The criteria of section 9 and the alarm of section 12 use it as they would on more dates. The report then gives the result of each criterion and says that the ends are withheld, and why. `score.json` has `numbers_withheld`.
- The result of a criterion tells on which side of its bar a hidden end is. On few dates this alone can settle the result of a single match, for a reader who also knows the mean, the seed, the line-ups and the predicted chances. We accept this, because without it no candidate could be tested in a cycle on few dates. The table gives how often it happened in invented seasons: one match on the last date, 3 or 8 on each other date, one foursome per date, and the same two chances for every match (0.6 from the locked release, and 0.65 or 0.7 from the candidate). Each case has 60,000 seasons. The range is over the cases measured. These are estimates: a season counts as settled only when at least 10 of the invented seasons have the same public results and all of them have the same result of the single match. Other published results that rest on a private interval tell something of it too, for example whether an alarm went off (section 12) or whether a fit of the team weight found a value (section 9). What they tell was not measured.

| Dates | Matches on each other date | Seasons in which the criteria settled the single match |
| --- | --- | --- |
| 4 | 8 | 3.4% to 4.9% |
| 6 | 8 | 0.5% to 1.1% |
| 8 | 3 or 8 | 0.4% to 1.4% |
| 12 | 3 or 8 | 0% to 1.0% |
| 20 | 3 or 8 | at most 0.02% |
| 29 | 3 | none found |

- On 3 dates or fewer no interval is worked out at all, also not in private. With so few dates the ends are next to the results themselves. Those of the date interval are the means of single dates: one resample in 4 draws the same of two dates twice, and one in 27 the same of three dates three times, and both are more than the 2.5% beyond each end. Those of the two-way interval leave few sums to solve. A criterion that needs an interval does not pass on so few dates, and an alarm does not go off.
- Every paired difference is paired by match, on the matches both sides score, and the report gives each comparison's paired count. This is v3's rule (v3, section 4: a match one side scores and the other does not "is left out of that comparison only"). For a candidate, the report also gives two counts: scored-set matches the locked release predicted and the candidate declined, and eligible window matches the candidate predicted and the locked release declined. A candidate that declines many matches could look better by leaving out hard ones, so these counts are published beside every candidate comparison.
- When a rating system makes no prediction for 1 to 19 of the scored matches, the report gives only counts for that system. Its other numbers, taken from those of the whole scored set, would give the results of those few matches. The same goes when it predicts fewer than 20 of the scored matches, and when the matches that it is compared on differ by 1 to 19 from those of another table in the report. The rating systems here are the candidate and `Config()`, because every baseline predicts every match. When only one of the two has to give way to the other, it is `Config()`. What a match that the locked release called even adds to its numbers is known, so all of this is also tested on only the matches that it did not call even. On side-out doubles every sum of the Brier scores is tried, and every sum of the squared errors of the point share, of these two systems and of the locked release on the matches of each and on each match type, with whole factors from -2 to 2. So a system also gets counts only when it is near the locked release in one part of the matches and near an even call in another. A table by month is not required by this method, so it gives way before either of them. When `Config()` gets counts only, the common set of section 6 is formed without it.
- The same goes for the scored matches of each other group: `Config()` gets counts only there when it declined 1 to 19 of them, or when those that it predicted do not pass the three rules of section 3 (100 matches, 20 different players, and not nearly all even calls of the locked release).
- In every group, side-out doubles included, `Config()` also gets counts only when 1 to 19 of its own calls are not even. The same goes when its chances, or its expected shares of the points, equal those of the locked release in all but 1 to 19 of the matches, because the difference of two scores is then over those few. Equal means within one millionth, as in section 3, and exactly equal is tested beside it. The report gives the reason.
- In every group two more numbers can give way. The accuracies of the locked release and of `Config()` together tell how often the favourite won where the two have another favourite, and where they have the same one. A match that only one of the two calls exactly 0.5 counts in both parts. Their favourite-side biases do the same for the share of the points, and have no even calls: a share of exactly 0.5 counts as a call for team A. When either part is 1 to 19 matches, by the predicted chances or by the expected shares, the table withholds the accuracy of `Config()`, its difference and its favourite-side bias, and says so. The same goes when exactly one match is called 0.5 by only one of the two, however large both parts are: whether the two counts of wins together are odd or even then tells who won that match. The other numbers of `Config()` stay.
- The candidate beside the locked release follows the same rules as `Config()`: counts only, or no accuracy and no favourite-side bias. The second is what most reports will have. A candidate is close to the release that it changes, so the two have another favourite in only a few matches. No criterion uses these two numbers. The Brier score and the log loss stay.
- When a cycle has a candidate, `Config()` is tested beside it too. It gets counts only when its chances, or its expected shares, and those of the candidate differ in only 1 to 19 of the matches that either of them predicted. A match that one of them declined counts there with the locked release's prediction in its place, because the two published differences to the locked release add up to that. And its accuracy and favourite-side bias give way when, beside those of the locked release and of the candidate, they would tell how 1 to 19 matches ended.
- The table of the baselines has the locked release on the matches that `Config()` predicted. Every system is tested beside that row too, and beside the row on the matches that the candidate predicted. When the accuracy or the favourite-side bias of the candidate would tell of 1 to 19 matches only because of the row on the matches of `Config()`, then `Config()` gets counts only. That table is then on all the scored matches, and the candidate keeps its two numbers.
- Which numbers give way depends on the predictions and never on who won.
- A candidate that gets counts only is still judged by the rule of its cycle, on all matches that both sides predicted. The report gives the sentences of section 9 and says that their numbers are withheld, and why. When fewer than 20 of the scored matches were predicted by both sides, the candidate is not tested.

## 8. Cycles

### The weekly count

`count` runs on a fixed schedule: every Monday, before 10:00 UTC. It reads only who played (`team_a`, `team_b`), the order-of-play fields (`played_on`, `played_at`, `sequence`, `match_id`) and the format fields (`rating_format`, `scoring`, `points_to`, `win_by`, `cap`, `best_of`). It needs the order of play because burn-in counts earlier matches, and that depends on the order within a day (section 3). It never reads `games`, so it never sees a score or a winner. Each run records its data version. Rows dated after the run's own UTC date are left out of the count and their number is reported in the run, so that a wrongly dated row can never set a stopping date in the future. A missed Monday run is a reported deviation (section 14), and the next scheduled run applies. v3 had the count run weekly at no fixed time. A fixed time is needed here because the lock happens in the same session as the count (below), and a lock date can be fixed only before 10:00 UTC.

### Windows

- Cycles are numbered from 1. Cycle 1 is the first cycle on matches submitted through OPEN. The withdrawn v3 test is not a cycle.
- A cycle's lock date L is the UTC date on which it locks. Its history is every match with `played_on` on or before L. Its window starts on the calendar date L+1. v3 started its window on the first match date after the lock; with play submitted from many time zones, a calendar date is simpler and leaves no day unassigned.
- The window's 12-month date is the same day of the month 12 months after the start, or the last day of that month when that day does not exist.
- The stopping date is set by the first scheduled run whose data show the cycle's target of burn-in-eligible matches since the window start. The target is 400, or 3,500 in a cycle whose plan names the rule `parameter-set`, and the lock fixes it. The stopping date is the first match date on which the running count reached the target in that run's data. If no run before the 12-month date D shows the target, the first scheduled run on or after D sets the stopping date: it is the date the count reached the target in that run's data if that date is on or before D, and otherwise D. So the window never runs past 12 months. The stopping date is never later than the UTC date of the run that sets it, since that run leaves out rows dated after its own date. The data version of the run that set it is recorded. Later confirmations never move it, because the next window has already started from it. v3 ended on a fixed date (2027-06-30); a fixed date fits only one test, so each cycle gets a 12-month limit instead.
- Only side-out doubles close a window. The count also gives the eligible matches of each other group, for information, and these never move a stopping date.
- Every match on the stopping date is in the window, so a window can hold more matches than its target. The report gives the number of eligible matches in the window as they stand in the final export, which can be above or below the target.
- Matches after the stopping date are never read for that cycle's results.
- There is no minimum number of tournaments. The report gives the number of tournaments and tournament matches in the window.

### The lock date

From cycle 2 on, a cycle locks in the same session as the scheduled run that set the previous cycle's stopping date. Cycle 1 locks under step 1 below. A lock date L may be fixed only before 10:00 UTC on date L, and the lock counts only when it is published before then. Before then no place on earth (the latest offset is UTC+14) has begun date L+1, so no match of the new window can have been played before the lock. A lock's history holds only matches dated on or before L. Rows in the lock's data dated after L are left out of it, and their number is recorded and reported; they never stop the lock, because a wrong date on one submitted match should not hold up a cycle.

The lock computes no metric and reads no outcome. So a match dated L that is played after the lock is harmless: it is history, like every match dated on or before L.

v3 also required a day with no play and the maintainer's local date to equal the UTC date. Those rules guarded against a window match being played before the lock; the 10:00 UTC rule does that for every time zone, so they are dropped.

A lock is taken from a clean, merged state: the method, the cycle plan and the code it fixes are exactly as merged, or generated from Appendix A (nothing unmerged or uncommitted), and a cycle has only one lock. So nothing that has not been reviewed and merged is ever locked.

If a cycle cannot lock in the session of the run that set the previous stopping date, it locks in the next scheduled Monday session instead, and L is that date. This is a reported deviation (section 14), listed with its reason. It keeps the 10:00 UTC rule rather than locking late in the day.

A lock that is published at or after 10:00 UTC on its lock date never counts, whatever the reason and however few minutes it is late. The export gives no times of play, so nobody could show that no match of its window had been played. The time is the one at which GitHub's public activity log shows that the branch `lock/cycle-NN` was first created, because the lock pushes that branch and its tag together. When it was first created at another commit than the tag's, the lock does not count. The score run checks it before it computes anything. While GitHub gives no time, the lock does not count until it does.

A lock that does not count uses up its cycle number, because its tag can neither move nor be used again. That cycle is declared ended without a result, with the public reason "locked late" (section 14), and its window is no window. The same plan locks under the next number, at the next scheduled Monday session: its `cycle.json` differs only in the cycle's number and, when the release or the code changed meanwhile, in what names them. A value fitted for it does not have to be fitted again because of the added week. This lock waits until that plan is merged, so that a late lock never drops a candidate. It keeps the stopping date of the last cycle that counts, and the next report names the cycle that was locked late.

If no plan for the cycle is merged when it locks, it locks with rule `none` (the locked release only), using the standard plan of Appendix A. A missing plan never holds up the lock, and no candidate is chosen after the window opens. A plan for a cycle that has already locked is never merged as that cycle's plan, and its candidate waits for a later cycle, because a plan merged after its lock would describe a test that never ran.

A candidate must be built on, and an in-repository candidate's parity shown against, the release its lock will record (section 9). A candidate built on a different release would be compared with something it was never built against. So if the pinned release changes after a plan merges, the plan must be refreshed before its cycle locks. If an in-repository candidate's parity test fails at the lock, the cycle also takes the standard plan of Appendix A with rule `none`, as for a stale plan, because the test it would run is no longer the one planned. A merged plan is stale when its candidate was built on, or its in-repository candidate's parity was shown against, a release other than the one in `release.json` at the lock. A plan with no candidate is never stale. The lock ignores a stale plan and fixes the standard plan of Appendix A instead, with rule `none`.

The standard plan is part of this file, so it is merged whenever this method is, and the lock fixes its text as the cycle's plan. Locking it never breaks the rule that a lock is taken from a clean, merged state. These cases, a missing plan, a stale plan and a failed parity test, are reported deviations (section 14): the report says which case applied, and the result stands.

A cycle that locks while a decided ship's pin and `release.json` change is not yet merged locks against a release that has already been superseded, so its candidate cannot ship (section 9, "Ship guarantees"). Its plan should use rule `none`, or the candidate should wait for a later cycle.

### Order of lock, wait and score

1. Cycle 1 locks at the first scheduled Monday session, before 10:00 UTC, at which all of these hold: the backend export exists, submitted matches have started to arrive, and the evaluation code, `release.json` and the wording check's hash list (section 15) are merged. The owner confirmed the last two open rules of section 9 on 2026-12-24. Its history is every match dated on or before its lock date. Its stopping date and the next lock follow the weekly count like every other cycle's.
2. When the weekly count sets cycle N's stopping date, cycle N+1 locks in the same session.
3. At 12:00 UTC on export day (section 2, "When a match is final"), the data are exported.
4. Cycle N is scored on that export, from what its lock fixed (section 14), including any correction of a lock record made before its first locked score run; a correction after that run creates no new result. Its baselines are tuned and calibrated then, on its history (section 6). Changes merged for later cycles do not touch it.
5. After scoring, cycle N's window joins the history of every later cycle. It is never scored again as a test window.

This order departs from the cycle design and issue #9, which scored cycle N and then locked cycle N+1 in the same sitting. Because of the 30-day wait, that would turn more than 30 days of play into history that is never tested. Locking at the close and scoring after the wait limits the untested play to the days between the stopping date and the next lock. The weekly schedule keeps that to about a week. It is longer when late confirmations move the 400th eligible match earlier, before the previous Monday's run, or when the lock is delayed to a later Monday session.

### A cycle with no candidate

A cycle with no candidate still locks, is scored and publishes its report. The report gives the locked release against tuned Elo and the other baselines, the calibration and point-share tables, the favourite-side bias, `Config()` beside the locked release, the window's match counts, and the information-only results of section 11.

### Folders

Each cycle has a public folder `cycles/NN/` holding its `plan.md` (the cycle's rule, written before the lock), `cycle.json` beside it (the same rule in machine-readable form, as issue #9 names it), `lock.md` (the public lock summary: hashes, dates and counts only), `ended.json` when the cycle ended without a result (section 14), `report.md`, `report.pdf`, and aggregate CSVs and figures. `report.md` is the source of truth; the PDF is rendered from it with the same figures and leads with a plain-language summary, then the criteria, then tables, then limitations.

### Power

At about 400 matches, v3's power simulation put the two-way 95% half-width of a Brier difference at about +/-0.014. It found that width both for tuned Elo against `v1` and for `Config()` against `v1`, which is the same engine with different parameters. At that width a cycle can detect a lead like the first evaluation's tuned engine over tuned Elo (+0.0175). It cannot detect a gain like `v1` over `Config()` (+0.0047): an even chance of detecting that needs about 3,500 matches.

The change caps keep a new parameter set much closer to the locked release than `v1` was to `Config()`, so its half-width is smaller. In a study on simulated leagues ([issue #76](https://github.com/openpickleball/evaluation/issues/76)), a change within the caps with a true gain of 0.0015 or more passed in at least 90% of leagues at 2,000 matches and in all of them at 3,500. One with a gain of 0.001 to 0.0015 passed in 50% to 75% at 2,000 and in 78% to 87% at 3,500. No change without a true gain passed at any size. All the gains of 0.001 or more were in one of its five worlds, and simulated leagues are not real play.

The paired half-width for a candidate depends on how closely its predictions move with the locked release's. So each cycle's plan states its expected half-width, from a simulation on the synthetic stand-in data, before the lock. A feature candidate passes when its point estimate exceeds -0.005 plus that half-width.

## 9. Release rules

Each cycle's `plan.md` and `cycle.json` name its rule before the lock: `none` (report on the locked release only), `feature` or `parameter-set`. Every lower-bound bar is strict: a bound exactly at the bar does not pass, as in the first evaluation's rule.

### Feature or bug fix

A bug fix or a new feature that changes no parameter value (for example a fix to how a game's score is read) ships if the two-way 95% lower bound of (locked release Brier minus candidate Brier), paired by match, is above -0.005.

It also needs the cycle plan to state the reason for the change, before the lock.

### Parameter set

A candidate that changes any parameter value (see "Which rule a candidate uses"), such as a new published parameter set, is tested under the gain rule against the locked release. The difference is taken as locked release minus candidate, paired by match, so that a positive value favours the candidate.

The gain criterion passes if the two-way 95% lower bound of the Brier difference is above 0, or the lower bound of the log-loss difference is above 0.

The non-inferiority criterion passes if the two-way 95% lower bound of the Brier difference is above -0.005.

The candidate must also pass the change caps of [openpickleball/engine#48](https://github.com/openpickleball/engine/issues/48) in force at the cycle's lock, apart from moves that were approved before the lock (section 10).

The candidate ships when all of these pass. Because the gain criterion can pass on Brier or on log loss, it has two chances to pass, so its false-pass rate is above the nominal 2.5% of one one-sided bound. This is the first evaluation's default-change rule and v3's criterion 3, kept unchanged, except that the comparison is with the locked release. The design and issue #9 called this rule `defaults`. The locked release is the named set `v2`, not the engine's `Config()` defaults, so the rule tests a new set against `v2`. Whether `Config()`'s defaults change is the engine maintainers' decision, and a cycle result is evidence for it, as v3's owner decision 8 said.

Four more rules hold for a parameter set. The maintainer decided them on 2026-12-31 ([issue #76](https://github.com/openpickleball/evaluation/issues/76)).

- **The least gain.** The estimated Brier difference must be at least 0.001. A new set moves every rating, and a smaller gain is not worth that. This is a judgment.
- **The least size.** A window that ends at 12 months with fewer than 2,000 scored matches, or a scored set with fewer than 500 different players or 60 match dates, gives the outcome "inconclusive". The candidate does not ship and can be tested again. The study tested the 2,000. The 500 and 60 are a judgment.
- **No harm to other groups.** The candidate does not ship if it is clearly worse in side-out singles, rally doubles or rally singles: if the whole two-way 95% interval of the Brier difference is below 0 on at least 400 scored matches of that group with at least 20 different players. With fewer matches the report says that harm could not be checked.
- **Clubs are no condition.** Naming a club is optional, and a match that a player reports never has one. So all matches of a window could come from one large league, and nobody could tell from the count. In the study, a gain measured with one club varied about three times as much as with ten. Each report states this limit and how many scored matches name a club.

### When a retune is tried

The first refit of the engine's settings is tried when OPEN has 5,000 eligible matches of side-out doubles, and each later one when the last test has ended and that number has doubled. "No change" is a valid answer each time.

A fit alone does not make a candidate. The settings are fitted on the older matches and compared with the locked release on the latest fifth of the eligible matches of the export, which the fit does not read. They become a candidate only if their Brier score is better there by at least 0.001. In the study, no fit on 5,000 matches or fewer met its bar without such a step: where little could be gained, the settings that fitted best often did slightly worse later. The 5,000 and the fifth are a judgment, and [issue #34](https://github.com/openpickleball/evaluation/issues/34) has to check the step on simulated leagues before it is used.

### A change of a label only

Reliability and `established` are labels: they are shown beside a rating, and no rating or prediction is made from them. An engine release with a published parameter set that changes only labels ships without a cycle, because every prediction stays the same and a cycle would have no difference to test. This also holds when it changes a parameter value or adds a parameter, and the parameter-set rule then does not apply.

It ships through a pull request that moves the pin and `release.json` to it. The pull request holds the record of a check, a file in `label-changes/` that also states the reason for the change. The check compares the new release with the current one, and all of these must be exactly equal, with no tolerance:

- the rating and the RD of every player after every match;
- which matches are predicted and which are declined;
- the expected share and the win probability of every predicted match.

The check runs on made-up matches that anyone can make again from this repository, among them players who come back after long breaks, and on the newest export that is still held, if there is one. Its record says how many matches and players were compared and that all were equal, and it gives no result of a match. A release with any difference, however small, is a normal candidate under the other rules.

The pull request may merge only when no decided ship waits for its pin, and when every locked cycle with a candidate has its official result or is declared ended without one. Otherwise it would replace the release that this candidate is tested against. Once merged, it is the current release, and the next lock takes it up. A candidate reported as evidence against the release before it can then no longer ship by pull request, and is retested.

The report of the first cycle that locks with the change names it as a change of a label, with its reason. No report describes it as a gain in accuracy, because it changes no prediction. The command `open-eval check-label-change` makes the check.

### A change of rating units

A change of rating units says the same thing in other numbers. It multiplies every scale, `k_min`, `k_max` and each rating-gap limit that is on by one factor, and it can move the start and the ends of the rating scale. The engine's rule for it is ["A change of units"](https://github.com/openpickleball/engine/blob/v1.2.0/docs/parameters.md#a-change-of-units).

`v2` is `v1` changed in this way, with the factor 2.28, a start of 3.0 and a lowest rating of 0.0. The maintainer decided it before cycle 1 ([openpickleball/engine#249](https://github.com/openpickleball/engine/issues/249)), so that a gap of one point between two teams means a side-out game of about 11-4. It did not have to pass a cycle. No cycle had locked a release that it would replace, and while no rating reaches an end of the scale, it predicts the same as `v1` apart from float rounding, so a cycle would have had no difference to test. On eight invented seasons with 12,540 matches, no win probability differed by more than 1e-12 and no rating reached an end. In invented seasons with skills four times as far apart and rallies that the stronger team won more often, some ratings did reach one, and a win probability then differed by up to about 0.1. No report describes `v2` as a gain in accuracy.

This was for the time before the first lock only. After it, a change of units has no rule of its own here and is a normal candidate.

### Which rule a candidate uses

A parameter value change is a change to any existing parameter's value, or a new parameter. Unless it changes only a label (above), a candidate that makes one, alone or together with code, must pass the parameter-set rule: the gain bar, the -0.005 Brier bar and the change caps. So a weaker-partner team weight ([issue #14](https://github.com/openpickleball/evaluation/issues/14)) and any refit of `k_min` or `k_max` fall under the parameter-set rule. A candidate that changes code with no parameter value changed uses the feature rule. A new parameter value changes every rating, so it has to show a gain; a code change that keeps the values is judged on not being worse. The owner confirmed this rule on 2026-12-24.

One candidate is tested per cycle. Where a candidate has a value to choose (for example issue #14's weight `w`, or a value from issue #16's `win_weight` grid), the value is fitted before the lock, by a rule written in the cycle plan, and only the chosen value is tested. The fit uses a Monday export named in the plan, and every match dated on or before that export's date. The plan records the export's data version, and its date as the cutoff. That export must be no more than 28 days old when the plan merges; otherwise the plan is refit on a newer export before merging, so the fit is at most 28 days behind the play available when the plan merges. That export is kept under the retention rule of section 14, so the fit can be reproduced. If the export would pass 18 months before the cycle's report, the value is fitted again on a newer export before the lock. The cycle's final history is not available until after its lock, so the fit cannot wait for it. That export can include the previous cycle's window, not yet scored. The fitted value is published in the plan before the lock, so it may reflect outcomes of the still-open window N-1, but never of the window it is used in. This is the one exception to the rule that no interim result is published (section 12): the value is a single setting, not a score, and the alternative, fitting on older play only, would test a value further from current play. This does not affect the previous cycle's own result, because its candidate and rule were locked earlier. Testing several values on one window would give each of them a chance to pass by luck. A cycle plan may list other values as information only. The owner confirmed the one-candidate rule on 2026-12-24, and approved the timing of the fit on 2026-12-05.

### What changed from v3's criteria

v3 judged a fixed release against tuned Elo (its criterion 1) and against a favourite-side bias bar of 0.015 (its criterion 2). Here each cycle answers a different question, whether a candidate should replace what ships, so the release rules compare the candidate with its cycle's locked release. Tuned Elo and the favourite-side bias are reported for information in every cycle. The bias bar is dropped as a criterion because v3's power simulation showed that a well-calibrated release would fail it in about one sample in five at this size.

### Candidates that change engine code

The repository pins the engine of the release in `release.json`, and each lock records that release as the locked release. A candidate is named in its cycle `plan.md` by an `openpickleball/engine` release, tag or commit and its built wheel's sha256. Each engine runs in its own environment, and the predictions are joined by `match_id` for the paired comparison. A candidate that changes only parameters runs in the locked release's environment. The lock records every engine's version, wheel sha256, installed-files digest and parameter fingerprint.

A candidate may also be code in this repository's evaluation package (issue #14's weighting can be built this way). It is named in its cycle plan by its repository version and the package source sha256, and it must reproduce the locked release exactly at its no-change setting (for issue #14, `w = 0.5` reproduces the locked release), shown by a parity test before the lock. The parity test runs on the synthetic stand-in data, never on real data, so it reads no outcome of any window. The lock records the source hash in place of a wheel. The parity test makes sure any difference in the scores comes from the change itself and not from the reimplementation. This parity test is required whatever engine is installed.

The public code's golden-number parity tests pin its numbers to the first evaluation's code. The golden numbers were made with engine 1.0.0 and `v1`, and engines 1.1.0 and 1.2.0 give the same ones with `v1`, so the tests run on all three, always with `v1`. Only those tests are skipped, with a stated reason, when another engine is installed ([issue #11](https://github.com/openpickleball/evaluation/issues/11)).

### Evidence for an engine change

OPEN runs only published engine releases with published parameter sets. So a candidate that is not one (an engine commit or pre-release, code in this repository, or parameter values the engine has not published as a named set) can never ship directly. If it passes its rule and its locked release is still the current release when the result is decided, it is reported as evidence for an engine change, not as a ship. It is not a decided ship: the score run records no ship for any candidate that cannot ship directly, so it never holds up the scoring of a later window.

When the engine later publishes the implementation or the named set, that release can ship through an engine-release pull request (a pull request that moves the pin and `release.json` to that published release), without a new cycle, if it reproduces the candidate's predictions on the same scored window within 1e-12; the parity check is recorded in the pull request. The check is made within 90 days of the report, while the export is still held. A release that comes later is tested as a normal candidate in a later cycle. An engine-release pull request may merge only if the evidence candidate's locked release is still the current release when it merges. Otherwise, and whenever the published release does not reproduce the predictions, the published release is tested as a normal candidate in a later cycle. A candidate whose locked release was already superseded when its result was decided gets only the "will be retested" outcome and is not evidence that can ship by pull request, for the same reason any superseded candidate is retested. This was decided by the owner on 2026-12-05. It avoids spending a whole cycle on a release already tested, while a release that differs in any prediction is tested again.

### Ship guarantees

Because cycle N+1 locks before cycle N is scored, a candidate can be locked against a release that is replaced before its own scoring. These rules keep OPEN from shipping a combination that no cycle tested:

- A ship is decided at the score run of the cycle that tested it, and counts from that moment.
- The current release is the release of the latest ship, whichever came last of a ship decided at a score run, a merged engine-release pull request and a merged change of a label only. Before any ship it is the release in `release.json`. It is judged from every ship decided or merged by the moment it is checked, never from a cycle's own lock, because a lock holds only the cycle's past.
- "The same release" means the same engine version, wheel sha256 and parameter fingerprint, the three values that together fix every prediction.
- A candidate ships only if its locked release is still the current release when its ship is decided. Otherwise a passing candidate's result is reported as evidence, and the candidate is retested against the new release in the next cycle that can lock it. A candidate that fails gets its normal FAIL sentences.
- An engine-release pull request may merge only if the evidence candidate's locked release is still the current release.
- While a decided ship's pin and `release.json` change is not yet merged, no later window is scored. A cycle that locks in that time is locked against a superseded release, so its candidate cannot ship (section 8, "The lock date").
- A decided ship is never undone by anything after its decision. A bug or a void found later is reported in the next report, and a later cycle can test a fix. Undoing a ship would put OPEN back on a release that the later cycles were not locked against.
- Together these rules allow at most one ship per release.

### After a ship

After a ship, the pin and `release.json` move in a pull request. The move takes effect at the first lock after that pull request merges. A pin move for later cycles is not a deviation for a cycle that has already locked: that cycle is scored with the engines its own lock fixed.

### Singles and rally matches

The results of side-out singles, rally doubles and rally singles are for information, with two exceptions: the check for harm of a parameter set (above), and the check before ratings become official (below). They close no window and raise no alarm.

A later change of this method can make such a group a criterion for a gain. It has to merge before a lock, and it holds only for the cycles that lock after it. It needs at least one earlier cycle that scored 400 matches of that group, and it has to state the group's own target and bar.

### Before ratings become official

OPEN has two official ratings, doubles and singles. Both become official at the same time, and matches with rally scoring count in both. The maintainer decided this on 2026-12-31 ([issue #76](https://github.com/openpickleball/evaluation/issues/76)). Other conditions, such as the approval of the governing board, are not part of this method.

The check is made once for a cycle plan that names it, on the release that the plan locks, with a target of 3,500 eligible matches of side-out doubles.

- **Doubles** decides when. The check passes when the scored set has at least 3,500 matches, 500 different players and 60 match dates, the whole two-way 95% interval of the favourite-side bias is within +/-0.03, and the two-way 95% lower bound of (tuned Elo Brier minus locked release Brier) is above -0.005.
- **Singles** is judged on the side-out singles matches that the window has. It holds both ratings back only if the data clearly shows that its predictions are off: if the whole interval of its bias is outside +/-0.03, or the whole interval of (tuned Elo Brier minus locked release Brier) is below 0. Too few matches never hold it back.
- **Rally** holds nothing back. Its results are reported in the same way. The win calibration for rally was never fitted. Under `v2` it changes the stated chance of winning and no rating. It is fitted when there are matches to fit it on.
- **What the report has to say.** The number of matches and the margin of each group, in plain words. If singles has fewer than 2,000 matches, that its accuracy is not established. If a group has too few matches for any number (section 3), that nothing is known about it.

In the study, a sound engine passed the doubles check at 3,500 matches in 98% of leagues, and 2,000 matches were enough for the same check in singles. Both rest on one simulated world. In two noisier worlds the engine was overconfident by about 0.02, and passed the doubles check in 7% and 22% of leagues. So a failed check does not show that the engine is off by more than the limit. A failed check can be repeated in a later cycle, and every one is published.

A retune does not have to succeed before ratings become official.

### Report sentences

Each criterion is reported in its own sentence. There is no composite verdict, no sentence that says OPEN or a candidate "passed the cycle", and one criterion passing is never described as the candidate passing.

- Non-inferiority, PASS: "The candidate was not worse than the locked release by more than 0.005 in Brier score."
- Non-inferiority, FAIL: "The data did not show that the candidate is not worse than the locked release by more than 0.005 in Brier score. This does not show that the candidate is worse."
- Gain, PASS: "The candidate's Brier score was better than the locked release's, with a 95% lower bound above 0." (or "log loss", or both, as the case may be).
- Gain, FAIL: "The data did not show that the candidate's Brier score or log loss is better than the locked release's."
- Change caps: "The candidate stayed within the change caps in force at the lock.", "The candidate broke the change caps in force at the lock.", "The candidate moved past the change caps in force at the lock, only by moves that the maintainer approved before the lock." or "No change caps applied at the lock."
- Stated reason, for a feature: "The cycle plan gave this reason for the change: ..."
- Rule outcome, in a separate sentence: "Under the feature rule, the candidate ships." or "Under the feature rule, the candidate does not ship." (and the same with "parameter-set rule").
- When a candidate that cannot ship directly (an engine commit or pre-release, code in this repository, or unpublished parameter values) passes its rule and its locked release is still the current release, the rule outcome sentence is instead: "The candidate met every criterion of the [feature|parameter-set] rule. This is evidence for an engine change, not a ship; a later engine release that reproduces these predictions can ship without a new cycle, if this candidate's locked release is still the current release when its engine-release pull request merges."
- When fewer than 20 matches were scored, there is no criterion sentence, and the rule outcome sentence is instead: "Fewer than 20 matches were scored, so the candidate was not tested. It does not ship and can be tested again in a later cycle."
- When the locked release called nearly all of the scored matches even (section 3), there is no criterion sentence either, and the rule outcome sentence is instead: "The locked release called nearly all of the scored matches even, so its numbers would tell how the few others ended. The candidate was not tested. It does not ship and can be tested again in a later cycle."
- When fewer than 20 of the scored matches were predicted by both sides, there is no criterion sentence either, and the rule outcome sentence is instead: "Fewer than 20 of the scored matches were predicted by both the candidate and the locked release, so the candidate was not tested. It does not ship and can be tested again in a later cycle."
- When any candidate, including one that cannot ship directly, passes but its locked release is no longer the current release, the rule outcome sentence is instead: "The release this candidate was tested against is no longer the current release, so the candidate does not ship and will be retested."

Every criterion is published whatever it shows. When its interval is on 4 to 29 dates, its sentence is the same, and the report says beside it that the ends are withheld and why (section 7).

## 10. Parameter changes, rating shifts and segments

- Parameter versioning, the rule for existing ratings and the change caps belong to the engine ([openpickleball/engine#48](https://github.com/openpickleball/engine/issues/48)). Each parameter set is identified here by its published name and parameter fingerprint.
- A parameter-set candidate must pass the change caps in force at its cycle's lock. The caps are the ones that the locked engine release states for itself. Engine 1.1.0 is the first release that has any. This repository keeps a copy of the caps of each release. While it has no copy for a release, no parameter-set candidate can be planned on that release, so a missing copy is never read as no caps.
- The maintainer can approve an exception: a parameter-set candidate may move a setting past its cap, also a setting that the caps list as "no move". The cycle plan lists each such move before the lock, with the setting, its value in the locked release, the value it may move to and the reason. The merge of the plan is the approval, and the lock fixes the list, so no move can be added or widened later. A move past a cap that is not on the list, or that goes further than the list allows, breaks the caps. A parameter that the locked release does not have, such as a new setting of a candidate, has no cap there. Its value counts as a move past the caps and needs the same approval. In `from`, the plan then gives the value at which the candidate repeats the locked release, or `null` for a candidate that is an engine of its own. The report shows each approved move as an approved exception, with the cap, the move and the reason, and never says that the candidate stayed within the caps. The rating-shift summary below stands beside it. The gain and non-inferiority criteria apply in full. The engine's own caps do not change, and publishing such a set follows the engine's own steps for a move past a cap.
- Every candidate report gives a rating-shift summary: history is replayed under the locked release and under the candidate through the cycle's stopping date and never past it, so no part of the next, open window is published, and the change in each player's rating is reported as a percentile summary (section 13). The largest movers are written to the private folder only.
- Every candidate report gives segment calibration for information: reliability and Brier score by match type, by club and by rating band. These tables are on side-out doubles. A match's rating band comes from the locked release's pre-match mean rating of its four players, from its own replay: below 2.0, 2.0 to 3.0, 3.0 to 4.0, 4.0 to 5.0, and 5.0 and above, each lower edge inclusive. They are in the rating units of `v2`. The bands are fixed here so that none is chosen after the data are seen. Segment calibration by club is published only for clubs with at least 50 scored matches and at least 20 different players in the window. They are ranked by scored-match count and labelled by rank (Club 1, Club 2, ...), never by code or name; ties are broken by an order kept private (the sort order of the club codes), and only the rank is published. All other clubs are pooled as "other clubs", and matches with an empty `club` form their own segment, "no club", so that no match is dropped from the table. Both pooled segments are reported with their match counts, and a pooled segment with fewer than 50 matches or fewer than 20 different players is shown as a count only, with no metric, for the same reason of noise. The tables give the locked release and the candidate side by side, on the scored matches that both predicted, or the locked release alone when the candidate gets counts only. For both, a match is in the reliability bin of the locked release's win probability. Beside its bins, each segment has one line for all its matches: how often the locked release's favourite won, and the mean chance that each side gave that favourite. A match type, a rating band or a bin in these tables with fewer than 20 matches is shown as a count only. So is any other segment, bin or month whose numbers, together with the report's other numbers for the locked release and the candidate, would give the results of 1 to 19 matches. The months give way first, then the bins, then the rating bands, then the clubs. The rules of section 7 on even calls, on equal chances and on favourites cover the tables on all the matches of a system and the experience groups of section 11. They do not cover the split of the locked release's or the candidate's numbers by match type, month, club, rating band, longest break or lopsided team. Nor do they cover the baselines. One pattern that this accepts: a system gives the chances of the locked release in one month, and even calls in another, but for a few matches. Beside the locked release's scores by month, the scores of that system then tell how those few ended. The same goes for a group by longest break or a segment in the place of the month. The reliability tables of section 11 show every bin whatever its size. From those tables, from such a split, or from the accuracy of a baseline, a reader can work out the results of a few matches, though not which matches they are. A club's code or name with its matches could point to its players, and a club with fewer matches gives a figure too noisy to read. A shift in who plays shows up there as new groups join. Issue #15 also asked for a split by region; the backend stores no region, so there is none.
- A retune of parameters is tested only in a cycle whose plan names it. Section 9 says when one is tried. The engine's own schedule (engine#48) has to say the same.

## 11. Information-only results

These are fixed here so that none is chosen after the fact. None is a criterion.

- The baseline table of section 6, with paired differences against the locked release.
- Results by match type (tournament, league, club or other verified play, self-reported).
- Side-out singles, rally doubles and rally singles, each apart: the number of matches in the window, how many of them were eligible and how many were scored. A group that has numbers by the rules of section 3 also has the metrics of section 5 without the reliability table, for the rows of section 6, with their intervals and paired differences. Beside them stands the mean chance that the locked release gave its favourite, and how often the favourite won. This pair is the check of the calibration. A table in ten bins is left out, because so few matches in ten bins would be noise. The report names each group that has no result, and gives the reason: too few scored matches, too few different players, nearly all calls even, or a cycle with no result at all. It says that the accuracy on such a group is untested until a cycle has scored enough of it, because an earlier cycle can have done so. As section 10 accepts for the other tables, the accuracies of a baseline and of another row of a group can together give the results of a few matches, though not which matches they are. So can the accuracy of a baseline alone, when it called all but a few matches of the group even. For these groups, the rules on even calls and on equal chances in sections 3 and 7 are only for the locked release and `Config()`, because no candidate is scored on them. What section 3 accepts beyond these rules holds here too.
- The withheld chains, the unconfirmed chains (`unconfirmed_window_matches`), the corrected window chains and the disputed window chains of section 2, all counted per correction chain.
- Experience groups, on side-out doubles: matches whose fewest earlier matches among the four players is 0, 1 to 4, or 5 or more, scored with no burn-in, the locked release against `Config()` and tuned Elo. Earlier matches are counted in the match's rating format, as in section 3. v3 counted every earlier match in the ledger; its ledger held one format, so the two were the same. With several formats in the ledger, section 3's eligibility already counts per format, so one counting rule applies throughout. Each experience group follows the rules of section 7 on its own matches, but in "0" and "1 to 4" without the search for sums of scores (section 3). When the locked release called nearly all of them even, the group has no numbers. When `Config()` called nearly all of them even, or its chances or expected shares nearly all equal those of the locked release, it has counts only there. When the accuracies would tell how a few matches ended, that of `Config()` is withheld. In "1 to 4" that will be so in nearly every report. "5 or more" repeats the baseline table, so what is withheld there is withheld here.
- Error by longest break: the mean absolute point-share error and the Brier score of the locked release on the scored matches, by the longest break among the four players of a match. A player's break is the number of days from the player's last earlier counted match in the match's rating format to the match, and earlier matches are counted as in section 3. The groups are 0 to 7, 8 to 14, 15 to 30, 31 to 60, 61 to 90, 91 to 180, 181 to 365 and over 365 days. A group is shown as a count only when it has fewer than 20 matches, or when its numbers, together with the report's other numbers, would give the results of 1 to 19 matches. It gives way before any other table. Only players who came back are seen, and they may differ from those who did not. So the table does not show how accurate the rating of a player who is still away is.
- The same groups over all cycles, as running totals. They have every cycle with an official result, also one with a higher number that was scored first. Each cycle's matches count as the release that it locked predicted them, and nothing is predicted again with a later release. So a total can mix releases, and the report names the release of each cycle. A group that is shown in its cycle's report joins the total at once, or with the next totals when that report has none. Otherwise its matches wait. The waiting matches of a group join together, once they are at least 20 and their sum, together with the other numbers of the cycles' official reports, gives no results of 1 to 19 matches. Matches that have joined stay in every later total. The report gives the number of matches in each total, the number that wait, and the two means. The totals have no interval, because the matches of earlier cycles are not kept. A deviation, a cycle that ended without a result, a cycle with fewer than 20 scored matches and one with nearly all calls even (section 3) add nothing. When the private record of another cycle that counts is missing or damaged, when another cycle has a finished run whose result is not published yet, or when the totals cannot be worked out, the report gives no totals and says so.
- Live against frozen within each tournament day: the locked release live against the same release frozen at a replay through the day before the match date, split by the same experience groups, plus all tournament matches of side-out doubles, as in v3. The number is a difference of two scores, so it is only over the matches in which the live and the frozen chances differ. A group with fewer than 20 matches is a count only. When such groups have 1 to 19 matches together, the smallest other group is withheld too, however many of its chances differ, because the total less the shown groups would give theirs. A group is also withheld when the chances differ in only 1 to 19 of its matches, by more than one millionth or at all. The total less the shown groups gives the hidden ones together. When all groups hidden so far have 1 to 19 such matches together, another group goes too: of those that are enough, the one with the fewest such matches. The total is withheld when it has only 1 to 19 of them itself. A group in which nothing differs tells nothing by itself. The live score less this difference is the frozen one, and a frozen chance for four new players is exactly 0.5. So these numbers are tested alone, and also together with other Brier scores that the report shows: those of the locked release by match type, by month and by experience group, those of `Config()` in the baseline table and the experience groups, those of the candidate, those of the result with no burn-in, and those of the locked release on the same matches as each of these. Every choice of whole factors from -2 to 2 for the numbers of live against frozen is tried, and the other scores then take the factors, also from -2 to 2, that leave the fewest matches. When 1 to 19 are left, alone or together, live against frozen gives way and the other tables stay: as few groups as possible, and the total only when no choice of groups is enough. Section 3 accepts other sums, and section 10 the splits by longest break, segment and lopsided team, which are not tested here. The report says why a group is withheld.
- Convergence and rating stability, as in the first evaluation, under the locked release on every match through the stopping date. A rating has settled when it stays within 0.57 of its later level, which is the first evaluation's 0.25 in the units of `v2`.
- The reliability and point-share calibration tables of the locked release on the scored set, and of each tuned baseline on the common set.
- The game-points diagnostic carried over from v3: the bias against the exact expected share of a game's points under the match's own game rules.
- For a parameter-set candidate, the result with no burn-in. It is withheld when the other numbers of the report would leave 1 to 19 of its matches, and when only 1 to 19 of its matches outside the scored set stand out. A match stands out when the candidate gives it neither an even call nor the chance of a system whose Brier score the experience groups show there, which can be the locked release or `Config()`. Each experience group can have another one of the three, and every such choice is tried. The calls of the locked release that are not even are tested in the same way. The factors are whole ones from -2 to 2 for each score, as for live against frozen.
- For a candidate that changes how a team's rating is made from the ratings of its players: the residual of lopsided teams, and the fit of the candidate's value. The lopsided team of a match is the one whose partners are further apart in rating, and the residual is its actual share of the points minus the expected share. It is given for the locked release and for the candidate, on the scored matches that both predicted, in three bins by how much larger that team's gap is than the other team's: below 0.5, 0.5 to below 1.0, and 1.0 and above, on a side-out rating scale of 2.9. The ratings are the locked release's, just before the match. A match in which both gaps are equal is only counted. A bin is shown as a count only when it has fewer than 20 matches, or when its numbers, together with the report's other numbers, would give the results of 1 to 19 matches. The fit is that of the cycle's plan, repeated on the matches of the scoring export up to the plan's cutoff, with its two-way and its date interval when those matches are on 30 dates or more (section 7).
- The self-submitted play checks of section 13.
- The number of history matches added or removed since the lock (section 14).
- The match-count flags of section 3 and the deviations of section 14.

### What would reopen the meaning of a rating gap

A gap of one point between two teams is taken to mean a side-out game of about 11-4, which is 73% of the points. That is a declared starting value ([openpickleball/engine#249](https://github.com/openpickleball/engine/issues/249)). The maintainer approved this rule on 2026-12-26, its cross-check on 2026-12-27, further details on 2026-12-29 and the order of the reports on 2026-12-30, before any estimate was read by this evaluation ([issue #47](https://github.com/openpickleball/evaluation/issues/47), [issue #72](https://github.com/openpickleball/evaluation/issues/72)).

The comparison asks: when the players' own estimates of two teams differ by one point, what share of the points does the stronger team win? It uses every match of the scoring export through the cycle's stopping date, and the locked release's ratings just before each match. The calculation and its check are in `src/open_evaluation/rating_gap.py`.

Here a counted match is side-out doubles in a game format of section 3 that the locked release rated and did not decline, burn-in included. Rally and singles matches do not count toward the 10. A usable match is a counted match in which every player has at least 5 earlier matches, counted as in section 3 in the match's rating format, with at least one estimate on each team.

The first line that applies is the result:

| Result | When |
| --- | --- |
| Not enough data | Fewer than 400 players with an estimate and at least 10 counted matches, fewer than 2,500 usable matches, no result of the calculation, or a 95% interval wider than 0.12 |
| The calculations disagree | The check, which uses no rating, has no result or differs by more than 0.08 |
| Above the range | The whole interval is above 79% of the points (about 11-3) |
| Below the range | The whole interval is below 69% of the points (about 11-5) |
| No large miss found | Otherwise |

**The decision is reopened only when two cycle reports in a row are above the range, or two in a row are below it.** Nothing changes by itself. Only official reports count, not the report of a deviation. The two have to be consecutive by cycle number, not by the order in which the cycles were scored: any other result in between, also "not enough data" or a report without this comparison, starts the count again. A cycle that is declared ended without a result has no official report and is skipped. While a cycle between the two has neither an official report nor such a declaration, the rule waits for it. It never waits for a cycle with a lower number than both.

- It finds only large misses. At the widest interval, the measured share has to be below about 63% or above about 86%. Every report that shows a share says so.
- Two reports in a row share most of their matches, so the second is not an independent confirmation.
- It cannot correct a habit that players share, such as understating how far they are from the average. Players choose whether to answer, and may give a number that they know from elsewhere. When courts follow the players' own estimates, the calculation reads too high. In the study the check stopped every league that was made this way in every round and had enough data for a verdict. When half of the rounds were, the calculation read 8 points too high at 7,500 usable matches, and the check stopped only 28% of the leagues.
- It says nothing about whether the engine predicts better, and is never a criterion.
- When at least 400 players have an estimate and at least 10 counted matches, the report gives the average estimate of these players beside the average of their doubles ratings under the locked release at the cycle's stopping date, for information only, each rounded to one decimal. With fewer it gives neither, so that no two reports show the estimate of a single player. The averages cannot show that the start of 3.0 is wrong, because players may misjudge themselves as a group.
- With not enough data the report gives the two counts and no share.
- Rally games are left out.

On made-up leagues with 7,500 usable matches, the typical error (the median) was within 2 points of share for each of the nine kinds of league with mixed courts, or with three groups by level or by current rating, where nothing else was unusual, with true results of 11-3, 11-4 and 11-5 ([the study](reports/rating-gap-2026-12/rating-gap.md)). At 2,500 it was so with mixed courts, while with three groups the interval was mostly too wide for a verdict. At 2,500 the check also blocked 44 of the 63 leagues with groups by rating that were ready for a verdict, and at 7,500 none of 491. The study used `v1`. `v2` is `v1` in other rating units, which cancel in the calculation except where a rating is cut off at an end of the scale, but the study was not run with `v2`.

How a report gives the comparison:

- The shares are whole percentages, and only in `report.md` and its PDF. No other file and no output of a command has them. The unrounded numbers decide the result, and a report with a share says so.
- The ends of the interval are left out when the usable matches are on fewer than 30 dates (section 7). The result still stands.
- `score.json` names the result in `rating_gap`, only when the report has the comparison. Later reports read there whether two reports in a row reopen the decision.
- A cycle without a result (section 3) has no comparison either, and its report says so. When the comparison could not be worked out, the report says that and the rest of it stands. Both count as a report without this comparison.

**What the numbers can give away.** The usable and the counted matches of two reports on one cycle are compared only when both show a share. When they are not the same, the later report carries the same privacy warning as for the other results. The two counts and the two averages alone never cause it. The tests for 1 to 19 matches that other numbers of a report go through are not made for the shares, the averages and the two counts. In place of that we measured, on invented matches, how much one match can move the shares. There were six invented leagues of 800 players with mixed courts, each read at 2,500 usable matches and each with a verdict, under `v1`. The result of one random counted match was turned around and all ratings were worked out again, in 600 tries. The largest move was 0.15 points for the main share, 0.27 for an end of the interval and 0.14 for the check, and the mean was 0.02 to 0.03. A rounded number changed in some tries: the main share in 4 of the 600 tries, the check in 9, the low end in 35 and the high end in 1. These are the largest moves of these tries and not a bound. A whole percentage hides most of that, and a reader would also need the estimates, which are private. We accept that a share which happens to be close to a rounding limit, or the result itself when it is close to a limit of the rule, can still tell something of a single match to somebody who knows all the rest.

Any analysis not named here or in a cycle's plan is exploratory and is labelled so.

## 12. Monitoring

- At each scheduled weekly run, the open window's locked release is scored, frozen, on the matches at hand, using the metrics of section 5 on the open window's scored set so far. That is side-out doubles alone. Monitoring never scores a candidate, and never singles or rally matches.
- While a window is open, monitoring output goes only to the private folder. No interim result is published, so no window gets an unplanned look in public. The one exception is a value fitted for a cycle plan (section 9, "Which rule a candidate uses"), which may reflect the open window's outcomes and is published in the plan. The public sees each window's results once, in its cycle report.
- The alarm is checked only at three checkpoints per window: the first scheduled run at which the window's scored set reaches 100 matches, then 200, then 300. Checkpoint k is computed on the window's first k scored matches in order of play, so its size is fixed. If one run reaches several checkpoints, each is computed on its own first k matches and counts as a separate look. At a checkpoint, the alarm goes off when the two-way 95% interval of the favourite-side point-share bias excludes 0 and the estimate is outside +/-0.03. The interval is private, so the alarm uses it from 4 dates on (section 7).
- With three looks per window and both conditions required, a false alarm should be rare. A weekly rule on the estimate alone would have gone off in most cycles: the spread of the bias in v3's power simulation implies about a 15% chance of a false alarm at each weekly look at 100 matches, and a window has many such looks.
- The weekly scores of the other metrics stay private and raise no alarm.
- An alarm means investigate, and the next report notes the alarm and what the investigation found. An alarm never ships anything, never closes a window early and never changes a rule for the open window.
- Monitoring runs from cycle 1. The cycle design kept it off during cycle 1 because v3 watched only a count; v3 is withdrawn, and this method fixes the alarm before cycle 1 locks, so there is no reason to wait. This changes one line of issue #9 ("refuses while cycle 1 is open").

## 13. Self-submitted play

Matches submitted through OPEN carry threats that league exports did not. The first evaluation's simulations showed that carrying, sandbagging, fabricated league matches and closed groups can each move ratings with no warning from reliability (`writeup.md`, section 4.8). This method cannot stop any of them. It publishes aggregate checks for information, so that a reader can see when the data look unusual:

- the match-type mix;
- the share won by the submitting team, over user-submitted matches of every format with a non-empty `submitter_team`. It is withheld when it would, together with the report's numbers for the locked release, `Config()` and the candidate, those of each group of section 3 included, give the results of 1 to 19 matches. A number that the report withholds is not among them. That check has the limits that section 3 names;
- the share of matches submitted per submitter, as a percentile summary;
- connectivity between groups of players, in aggregate (for example how many players fall outside the largest connected group);
- the withheld chains in the window, by status at export, counted per correction chain;
- the number of window chains never confirmed and not counted at export, by state at export, by `submitted_via` and by event or no event (`unconfirmed_window_matches`);
- the disputed window chains (section 2).

No check names, codes or describes a single player, event, club or submitter. Every published percentile summary gives only the median and the 25th and 75th percentiles, and is published only when its group has at least 20 members; otherwise the report says "fewer than 20" and nothing more. The extremes of a small group, or any percentile beyond the quartiles, can point to one person.

The check for a submitter far above the rest stays private. The maintainer looks at the full per-submitter distribution, and the report says only whether it found anything, never which submitter. A published outlier would describe one submitter.

### Fabricated or colluding player submissions

A self-reported match, a club match with no event, a trial match, or an event match whose organizer is in its trial or not verified counts once one player on each team confirms it (a trial match can also be released by a moderator, and a self-reported match is also confirmed when a verified organizer or an approved app, out of its trial, sends the same match). For those matches, that stops one player from inventing a match alone, but two colluding teams can confirm a match that never happened. The method can detect unusual totals: a submitter far above the rest in the private per-submitter check, or a jump in one match type in aggregate. It cannot tell a fabricated match from a real one. For self-reported matches only, the engine limits repeats between the same two teams (at most 4 in 90 days, each repeat weighted less), which caps how much one pair of teams can add that way.

### Fabrication by an organizer or app

A match from a trusted organizer or partner app is confirmed when it is created, with no player's confirmation. A pending event match can also be confirmed alone by a member of the event's organizer, or by an approved application of that organizer, once the organizer is verified and out of its trial and the match is not a trial match. A moderator's bulk release confirms trial matches with no player's confirmation. So one organizer account or one app can create a counted match alone. The engine's repeat limit does not apply to these matches, because they are not self-reported: the first evaluation's simulation found that fabricated league matches count without limit (`writeup.md`, section 4.8). The private per-submitter check and the match-type mix can show an unusual volume from one submitter; the report says only whether one was found. The method cannot tell whether an organizer's matches were played.

### One-sided submission

Players who submit only their wins push their ratings up. The share of matches won by the submitting team shows this in aggregate. It is taken over user-submitted matches with a non-empty `submitter_team`, that is, matches submitted by a user who played. If it is well above one half, winners submit more often than losers. The method cannot tell whether that comes from deliberate one-sided submission or from winners simply being keener to submit, and it cannot point to which players do it. The report leaves this share out, and says why, when fewer than 20 matches or fewer than 20 different submitters are behind it, or when the share, together with the report's other numbers for the locked release, `Config()` and the candidate, could give the results of 1 to 19 matches. Section 3 names examples of what this check does not find. Who won never decides whether it is left out. A losing team can also leave a match a player submitted unconfirmed for good, since the backend does not expire pending matches by default. Such a match never counts and never appears in the export file. The report gives the unconfirmed counts of section 2 for information, but the method cannot tell a match left pending by a losing team from one that was never played or simply forgotten.

### Disputing a lost match

A player who loses can dispute the match. If the dispute is still open at the export, the match is not counted and so not scored. On a self-reported match, a club match with no event, a trial match (even after the organizer's trial ends), or an event match whose organizer is in its trial or not verified, no organizer can settle a dispute, so a dispute that is never withdrawn voids the match after 30 days whatever the wait and removes it for good. Either way a match is removed for a reason tied to its result. A player can also dispute a match before anyone confirms it, so it never counts. The disputed window chains (section 2) count every window chain that had a dispute opened on any of its matches, before or after confirmation, and did not end counted at export, split by its state at export. They are counted from the backend's dispute record, per correction chain, so an edited match counts once. The method cannot tell an honest dispute from a tactical one, and it cannot put the match back.

### Who chooses to submit

Players decide which matches to submit, so the scored matches are not a random sample of play. The match-type mix and the per-submitter summary describe who the data come from. Nothing in the method can show how the matches that were never submitted would have gone.

### Closed groups

A group that plays only among itself is rated against itself only, and is rated level with the main pool whatever its strength. The connectivity summary shows how much of the pool is linked and how many players sit in small separate groups. It cannot say whether a separate group is stronger or weaker than the rest.

### Sandbagging

A player who loses on purpose lowers their rating and can then win matches against weaker opponents. Point share limits how much one lost match costs, but the first evaluation's simulation found that fifteen thrown matches lowered an established player for most of the next 60. The method cannot detect sandbagging in aggregate data; a lower favourite-side bias in a segment is at most a hint.

### Duplicates

When the backend flags a possible duplicate, it holds both matches out of the count while the flag is open: the earlier match (the one recorded first, where a correction keeps its original's place) and the newer copy. If the flag is resolved, the hold ends. Otherwise, 14 days after the flag, if the earlier match is confirmed, the backend voids the newer copy, which appears as `duplicate_voided`, and the earlier match counts again. A hold against a pending or disputed earlier match lasts until that match is settled. The export holds only counted matches, so a window match still held at export appears in the withheld or unconfirmed chains as `held_duplicate`. A duplicate the backend does not flag is counted twice by the engine and by the evaluation alike, and the method cannot detect it.

## 14. Locks and deviations

### What a lock fixes

A lock fixes, before the window opens, everything that decides the cycle's result:

- this method (`METHOD.md`), the cycle's `plan.md` and `cycle.json`, the evaluation package source and `release.json`, each by its sha256;
- each engine's version, wheel sha256, installed-files digest and parameter fingerprint (for a candidate built in this repository, its package source sha256 in place of a wheel);
- the window start (the calendar date L+1), the lock time and lock date L (UTC), and the data version of the export it read;
- the history's match count, first and last date and sha256 as they stand at the lock;
- from cycle 2 on, the previous cycle's stopping date and the data version of the weekly run that set it. The previous cycle is the last one whose lock counts (section 8, "The lock date").

These are recorded publicly in `cycles/NN/lock.md` (hashes, dates and counts only), and the lock is identified by a permanent reference, a repository tag, that later changes to the repository cannot move. So anyone can check, after the report, that what was scored is what was fixed before the window opened.

The history will change after the lock: matches dated on or before L keep arriving as late confirmations, and some are cancelled. Under this schedule that is expected, so it is a reported deviation only (below): the report gives the number of history matches added and removed since the lock, and the result stands. When the export of the lock has been deleted by then ("Retention" below), the report says so and that they were not counted.

### Scoring

Each window is scored once, from what its lock fixed, on the export of section 2. Changes merged for later cycles never touch it, and it is not scored before that export. The first run on what the lock fixed is the result. If a run on what the lock fixed is not yet possible, any earlier run is a result-changing deviation, and the report gives no result sentence until a run on what the lock fixed exists.

If a run on what the lock fixed cannot succeed without changing it (for example, the locked code fails on the real export), the fault is fixed and the window is run as a result-changing deviation. That result is published as evidence only, with no ship sentence, and the report says plainly that no locked result exists. The candidate is retested in the next cycle that can lock it. A result from changed code was not fixed in advance, so it cannot decide a ship.

Once such a deviation has shown results, an export that is corrected later cannot give the cycle an official result. Otherwise somebody could choose, after seeing results, which export counts. The locked code can still give the result on the same export that the deviation read, and on no other.

### A cycle that ends without a result

When the run on what the lock fixed can never finish, or when its lock was published too late to count (section 8, "The lock date"), the maintainer can declare that the cycle ended without a result. The declaration is a file in the cycle's public folder, `cycles/NN/ended.json`, with the reason in plain words, and it counts from the moment it is merged. It never changes or goes away. The next cycle can then be scored, and its report gives the declaration and its reason.

A cycle that has its result cannot be declared ended. A result that somebody has seen and does not like is no reason: once a run on what the lock fixed has made its report, a declaration does not count, and that run is finished and published. After the declaration the cycle gets no official result any more. A deviation run can still report on it as evidence, unless its lock was too late to count.

A later run never replaces the first result: it is published beside it as a result-changing deviation. Every run is logged privately.

### Retention

Every export, lock-time match list and scoring export is kept privately for a fixed time, and must then be deleted, with everything made from it that holds a code:

- a weekly export that nothing else uses is kept until the next count is recorded;
- any other is kept until every cycle that uses it has its official result, with its report published, or is declared ended without one, and then for 90 days more. The 90 days start with the cycle's last report, or with the declaration when that came later. When the score of the cycle ran again on that export after that, they start with that run;
- none is kept more than 18 months after the export, even if a rule could still use it.

So a report on a deviation alone does not start the 90 days: the export stays for the official result that can still come. Within these times the published numbers can be reproduced, and the checks of this method can be made: a rerun, a count of deviations, an engine-release parity check (section 9). Deleting the exports afterwards keeps no more private data than the method needs. The private record behind the running totals of section 11 is kept without a limit. It holds counts and sums by group, which waiting matches joined the totals in that report, by group and cycle, and how many matches the report's tables have in common, and no code. The sum of a group with one match is the error of that match, without anything that says which match it is.

A cycle uses the export of its lock, the export of each count that set its stopping date or reached a monitoring checkpoint, every export that a run of its score read, the export that its fitted value was made on, and the export that the cycle before it was scored on. A cycle whose lock was too late to count is not taken as the one before. A cycle's last report is the last one that it published, a deviation's included. Each deletion is recorded privately, so that a deleted export is not taken for a missing one. When a limit takes an export that a report would compare with, the report says what was not compared. The offline backup follows the same limits.

### Deviations

There are two kinds of deviation. Each is reported with its reason.

**Result-changing deviations.** Any change after the lock to what the lock fixed: the method, the plan, `cycle.json`, the code, `release.json` or the engines. A rerun of the score, and a run on changed code, are also of this kind. A result that depends on one is evidence only and never decides a ship, because it was not fixed before the window opened. Where both exist, the results under both versions are reported.

**Reported deviations.** These depart from the schedule or touch the data, but leave what the lock fixed unchanged:

- a missed Monday count run;
- a lock taken in a later Monday session than the run that set the previous stopping date;
- a missing or stale plan, or a failed parity test, replaced by the standard plan of Appendix A (section 8);
- a missed run of the backend's daily expiry job in the 48 hours before an export, with the number of matches it affected, which may be 0 (section 2);
- an export later than 12:00 UTC on export day;
- a window match voided or corrected after the window's export, whether before or after the score run (section 2);
- a window match left out after its export because a player in it was removed for being under 13. The export does not say why a match is gone, so these have no count of their own and are in the counts of matches that no longer count;
- history matches added or removed after the lock;
- a cycle before this one that was declared ended without a result (above);
- a correction of a lock record (below).

Each is reported with its effect, and with its counts as far as the exports that are still kept give them, and the result stands. These are things the schedule and the data can do to any cycle; voiding a result for them would let ordinary delays or late edits decide which cycles count.

A lock record that was already wrong at lock time (it does not match the files and engines as they stood when the lock was taken) may be corrected. The correction changes nothing that was tested: not the plan, the candidate, the method, the code, the engines, the lock date, the window start or the history record. It is published beside the original record with its reason, and scoring uses the corrected record. A correction made after the first locked score run creates no new result: the result already published stands. A correction keeps a clerical error from voiding a cycle, and its limits keep it from becoming a way to change what was tested after the window opened.

A decided ship is never undone by a deviation found after its decision (section 9, "Ship guarantees"). A bug found after scoring is fixed, the window is rerun as a result-changing deviation, both results are reported, and a later cycle can test the fix.

### Changing this method

`METHOD.md` and the code change only between locks, through pull requests. A change takes effect at the next lock and never touches a cycle already locked, which is scored from what its lock fixed (section 8, step 4). Each report lists the changes to the method and the code since the previous cycle.

## 15. Identifier and wording checks

- The input holds no names, so there is no name check for this data. An identifier check replaces it: every report is refused before it is written if it contains any player, match, event, club or submitter code from the input, including `S-` codes. The check matches whole tokens against every code value in the input, so it never matches a bare number. Player, match, event and club codes are OPEN's public identifiers and identify players, and `S-` codes are private to the export, so none is ever published.
- A wording check lowercases a text, splits it into word tokens, and compares the sha256 of every run of one to three consecutive tokens with a committed list of hashes of terms that public files must not contain. The maintainer supplies the terms and turns them into the hash list, so the list itself names nothing.
- The wording check runs three ways: in the report writer before any file is written, on the text of each rendered PDF, and in CI over every tracked file and over each pull request's title and body.
- It skips `writeup.md`, `reports/` and `preregistration/`, which are published records and are never rewritten.
- A token check cannot catch every paraphrase, so each report is also read through before it is pushed.

## Appendix A. The standard rule-`none` plan

A cycle locks with this plan when no plan for it is merged by its lock, when its merged plan is stale, or when its in-repository candidate fails its parity test at the lock (section 8, "The lock date"). The lock fixes this text, with the cycle number and the reason filled in, as the cycle's `plan.md`, and the `cycle.json` below as its `cycle.json`. Because it is part of this file, it is always merged with the method it is locked under.

The plan text:

> Cycle NN: standard plan, rule `none`.
>
> This cycle tests no candidate. It reports on the locked release only: the release in `release.json` at the lock. It has no fitted value, no expected half-width and no rule outcome sentence. Every other result of the method is reported as for any cycle with no candidate (section 8, "A cycle with no candidate").
>
> This cycle uses the standard plan because [no plan for it was merged by its lock | its in-repository candidate failed its parity test at the lock | its merged plan's candidate was built on, or its in-repository parity was shown against, a release other than the one in `release.json` at its lock]. This is a reported deviation (section 14).

The standard `cycle.json`, in full. The cycle number and the reason are the only filled-in fields. The example shows cycle 1; each cycle's file holds its own number. The reason is `no_plan_merged`, `parity_failed` or `stale_plan`, in the same order as the reasons in the plan text:

```json
{
  "cycle": 1,
  "rule": "none",
  "candidate": null,
  "fitted_value": null,
  "standard_plan": true,
  "standard_plan_reason": "no_plan_merged"
}
```

