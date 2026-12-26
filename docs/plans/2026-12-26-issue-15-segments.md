# Results by match type, club and rating band: plan for #15, third pull request

Closes #15.

**Goal:** a candidate's report shows how well the locked release and the candidate are calibrated for each match type, club and rating band, no number of it gives a few matches away, and a cycle with a candidate can get its locked result. The run is autonomous, so nobody approved this plan separately.

Risk tier: High. The part reads clubs and results, and it opens cycles with a candidate.

Domain skills: none applies.

## Who decided what

- Brad approved two texts for `METHOD.md` on 2026-12-26, word for word. The first goes into the segment bullet of section 10: small bins are a count only, both sides use the bins of the locked release, and the tables of section 11 stay as they are, with their limit stated. The second goes into section 13 and says when the share won by the submitting team is left out. He also approved the removal of `assert BUILDERS == {}` from `test_no_part_can_be_built_yet`, and a change to `tests/test_words_for_few.py`: three cases of `test_the_share_beside_the_matches_that_the_defaults_declined` go, because the share and the reliability bins together give away 8, 19 and 15 matches in them, against the new text of section 13. The same cases are in `test_the_share_gives_way_to_the_bins`, which expects no share.
- The session that coordinates this run decided that the 20 players of a club are counted over its scored matches, which is the stricter reading, that the share of the submitting team gives way to the new tables and not the other way round, that this is checked in every cycle, that the existing tests may take the new parts out in their setup where they assume an empty `BUILDERS`, each with a proof, that the new cause has a reason of its own with the sentence "withheld, because the share and the tables above could together give away who won a few matches", and that a search over the published files has to test the withholding.
- The other readings below are of the session that wrote this.

## Acceptance criteria

1. The report of a cycle with a candidate has, for each match type, club and rating band: the count, how often the favourite of the locked release won, the mean chance that each side gave it, the Brier score of each side, and the bins, on the scored matches that both predicted. With counts only for the candidate it has the locked release alone, on all scored matches.
2. For both sides a match is in the bin of the locked release's win probability.
3. Clubs, bands and pooled segments follow section 10 to the letter: at least 50 scored matches and 20 different players over them, ranks by scored matches, ties by the private order of the codes, every lower edge of a band inclusive.
4. A match type, band or bin with 1 to 19 matches is a count only, and so is a pooled segment with fewer than 50 matches or 20 players.
5. No sum or difference of the numbers of a report gives the results of 1 to 19 matches, beyond what section 10 names and what the tables on main already show at any size. The months give way first, then the bins, the rating bands and the clubs. A search over the published files tests this on many invented cycles.
6. The share won by the submitting team is left out exactly as section 13 now says, in every cycle. Who won never decides it: swapping winners with the groups held fixed gives the same decision.
7. No code or name of a club, player or match is in the report, a public file, an error or the terminal.
8. All three parts are in `BUILDERS`. A cycle with a candidate gets a locked result, and CI takes a plan with one. A candidate that is code without ratings still has to wait.
9. A report of a cycle without a candidate stays the same, except where criterion 6 leaves the share out.
10. `METHOD.md` changes by the two approved texts only. No document or message says that the parts of a candidate's report cannot be made yet, except for code without ratings.
11. In the tests on main only setup changes, apart from the approved assertion and the three approved cases.

## Readings

- **The matches of the tables**, called compared matches here, are the scored matches that both sides predicted, or all scored matches when the candidate gets counts only. A club qualifies and is ranked by all its scored matches. Its count in the table is of the compared ones, and the text says so. The limits of the pooled segments apply to the count that the table shows, which is never above the scored one.
- **The rating of a player before a match** is what the replay holds at that moment for the match's format, unrounded, or the default rating of the settings for a new player. This is what the prediction uses.
- **The favourite** has a chance above one half. An even call counts half, as in the accuracy metric, and the chance of its favourite is one half for both sides.
- **A segment gives way as a whole**: with its line for all matches, its Brier scores and all its bins, because its count stays.
- **"Give way first"**: match types are kept first, then clubs (by rank, the pooled ones last), then bands, then bins, then months, the larger ones first within each kind. Each is shown only when it gives nothing away together with all that is kept before it. A number shown later can never make an earlier one unsafe, because the later one is checked against all of them. The share of the submitting team comes last of all.
- **What the segments, bins and months are compared with**: the numbers of the locked release on the scored matches, the common set and the comparison, by match type and month, and its reliability bins, and the numbers of the candidate. The accuracies of two systems put together are the exception that section 10 names, and so are the bins of the baselines.
- **What the share is compared with**: section 13 has no such exception for the locked release, `Config()` and the candidate, so the accuracies of all three count, also in the experience groups. The numbers of the tuned baselines do not, because the text does not name them. The accuracy of `Config()` on the scored matches is among the given rows twice, always as the same row: the experience group with 5 or more earlier matches is the scored matches that `Config()` predicted, because the burn-in is 5 too. So a test can only fail when both are gone.

## Files that change

- `src/open_evaluation/report_section.py` (new, a commit of its own without any other change): `Section`, `SectionError`, the names of the parts, `DESCRIPTIONS`, `reads_ratings` and `with_approved` move there from `candidate_sections.py`, which imports the builders. `candidate_sections` still gives every name that it gives today.
- `src/open_evaluation/few_sums.py` (new): `gives_a_few(new, given) -> bool`. Each row has one whole-number factor for each match. It says whether some sum of the rows leaves 1 to 19 matches and is not already one of the given rows alone. It is exact, modulo a large prime, and answers yes when a search gets too long.
- `src/open_evaluation/segment_groups.py` (new): the segment of each match, the rating before it, and which segments, bins and months are shown. It works on factors for five sums: the squared errors of each side, the results, and the chances of each side.
- `src/open_evaluation/segments.py` (new): `build_segments(data) -> Section`, with its text, tables and `segments.csv`. Every shown set is named by `publishes`.
- `src/open_evaluation/information.py`: with a candidate the months also give way to the segments and to the reliability bins. `src/open_evaluation/play_checks.py`: the share of the submitting team, as above, beside the four causes that it has today and after them, as the reason `few_together` with its own sentence in `information_report.py`. `src/open_evaluation/kept_answer.py` (new) keeps the choice of the segments and the months, so that one report works each out once.
- `src/open_evaluation/candidate_sections.py`: `BUILDERS` has the three builders.
- `METHOD.md`: the two approved texts. `cycles/README.md`, `RUNBOOK.md`, `README.md` and the messages in the code: candidate reports can be made. `cycles/README.md` also gets the columns of `segments.csv` and the reading on the 20 players.
- Tests on main, setup only: a helper (`tests/no_parts.py`) takes the registered parts out in `test_candidate_sections.py`, `test_approved_moves.py`, `test_early_deviation.py`, `test_score_candidate.py`, `test_check_cycles.py`, `test_change_caps_table.py`, `test_candidate_caps.py` and `test_rating_shifts.py`.

### `segments.csv`

One row for each number: `kind` (`match_type`, `club`, `rating_band`), `segment`, `from` and `to` (the bin, empty for the whole segment), `side` (`locked` or `candidate`, empty for what happened), `measure` (`favourite_won`, `favourite_chance`, `brier`, `observed`, `predicted`), `matches`, `value`, the two intervals and `hidden` (`fewer than 20`, `fewer than 50 matches or 20 players` for a pooled segment under its limits, `withheld`, or empty). Every digit, as in the other tables of numbers. A whole segment that is hidden still has its counts, and its bins too. An empty bin is left out.

## Order of work

1. Move `Section`, alone. 2. `few_sums`, against the search in `tests/set_algebra.py` and against brute force. 3. The segments of the matches. 4. What is shown. 5. The part, its text and its table. 6. The months and the share. 7. The registration, with the setup edits. 8. The search over the published files. 9. The documents.

## Risks

- **A group that can be worked out.** The search in the tests uses its own algebra and its own definitions of the sets, and reads what is shown from the files.
- **A code in public.** Tests have clubs in the data and look for their codes everywhere.
- **A slow search.** It is measured on a window of realistic size, with a limit after which it hides. The first search reached that limit for the share in a few cycles of 420 matches and left it out without need. It now uses that a sum can lack only one of the groups whose factors differ in the new row alone. After the review the limit is 200,000 steps instead of 20,000.
- **Reports without a candidate.** One is compared byte for byte with that of main.
- **Frozen tests.** Each setup edit is proven: the test fails without it on the new code, and still catches a planted defect. A test on main that loses a share it expected is not edited: that goes to Brad.

## Proof

| Criterion | Test |
| --- | --- |
| 1, 2, 4 | `tests/test_segments.py`, with numbers worked out by hand and by an own calculation |
| 3 | `tests/test_segment_groups.py` |
| 5 | `tests/test_few_sums.py`, `tests/test_segments_apart.py`, and for the review `tests/test_date_ends.py`, `tests/test_odd_and_even.py`, `tests/test_even_chances.py`, `tests/test_published_rows.py`, `tests/test_long_search.py` |
| 6 | `tests/test_share_beside_tables.py` |
| 7, 8 | `tests/test_candidate_report.py`, a scored cycle from the plan to the published report with the real parts |
| 9 | a comparison with the report of main |
| 10, 11 | the diff against main |

## Changes after the review

- **Single dates.** On 2 or 3 dates the ends of a date interval are the means of single dates. So a set on so few dates also brings a row for each date, for every mean that has a date interval. A segment, bin or month is added with all its rows or not at all. The older tables bring theirs as given rows.
- **Odd and even.** Wins are whole numbers. So for the results the search also counts modulo 2, and hides what would leave an odd factor for one match alone.
- **Even chances.** A chance of exactly 0.5 is known, so it has no factor in the rows of the locked chances.
- **Given rows.** They are the sets of the tables: the common set of the baselines, the comparison and the shown match types. The accuracy on all scored matches is no longer among them when no table has it.

## Known limits after the review

- **Four dates or more.** From four dates on, an end of a date interval is a mix of dates that nobody can name, so no row stands for it. One resample in 256 draws only one of four dates, which is less than the 2.5% of each tail.
- **Odd and even of several matches.** A sum that has odd factors for more than one match says only whether their wins together are odd or even. That is no result, so nothing gives way to it.
- **Halves of sums.** The search modulo 2 adds the published rows as they are. Two rows whose factors are 1 or -1 on the same matches have a sum with only even factors, and half of it is a whole number again. The search does not add such halves modulo 2. That gives a result away only if the matches on which two sides agree are those of another sum, but for one match.
- **The limit of the search.** A search that takes more than 200,000 steps answers yes, so it hides a number that may be harmless. In ordinary invented cycles of 420 matches the longest took about 10,000. When the chances of the locked release, the candidate and the defaults have nothing to do with each other, 2 of 8 shares reached the limit.
- **Small bins.** A bin with a small count has no result, but its count stays visible.
- **The count of a club.** A club needs 50 scored matches. Its count in the tables is of the matches that both sides predicted, so it can be below 50 when the candidate declined some.
- **Months without a candidate.** They follow the rule that main has, which does not count single dates.
