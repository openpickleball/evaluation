# Pre-registered test (plan v3)

> **Withdrawn on 2026-12-05. This test will not be scored.** The plan was written for one club's league play, which served only to get the engine and the evaluation method started. OPEN has no users yet, so there is no real play for this test to measure. The real evaluation will run on matches that players submit through OPEN, under a method published in this repository before any of that play is scored. No result from this test's window was computed. The plan and lock record below are kept unchanged, as a record of what was planned and when.

This folder holds the plan for a pre-registered test of the OPEN engine on play after 2026-11-24, and the record of when it was locked.

| File | What it holds |
| --- | --- |
| `analysis-plan-v3.md` | The plan, published exactly as locked |
| `analysis-plan-v3-lock.md` | The lock record: hashes, dates and counts only, no player data |

## Checking the plan

The plan was locked on 2026-11-24 at 19:55 UTC. Its sha256 is:

```
04aca3b314633bb63c6fc4df27c2aa8029249789b3b9dd246f119510b0d0b3b3
```

It is the `plan_sha256` in the lock record. To check the file here, run `sha256sum analysis-plan-v3.md`. The plan is published byte for byte, so nothing in it has been edited for publication.

## Reading it

- The plan's status line still says "DRAFT. Not locked." Editing it at the lock would have changed the plan's sha256. The lock record is the proof that the lock happened.
- Links to issues and pull requests (`#26`, `#40` and so on) point to the evaluation's private repository, so readers cannot open them. The plan states each decision in its own text.
- Commands such as `v3-lock` and `v3-score` belong to the evaluation code, which is not published.
- Owner decision 11 records that the plan runs no comparison with any outside rating system.

## What the plan set out to do

The plan was to count new play each week and stop at 400 matches eligible after burn-in, or on 2027-06-30, whichever came first, then score the test once, with that first scored run as the result. It was withdrawn before it stopped and was never scored.
