# How many matches a retune needs, on simulated leagues

Every league is made up. Seed 20261231, 200 leagues in each cell. The design and the bars were public before the run. Simulated leagues are not real play.

## The test of a retune

The least size that finds every true gain of 0.0015 or more in at least 80% of leagues: **2,000** matches.

False passes: the bar holds (no change without a true gain may pass clearly more often than 5%).

| New matches | No true gain (30 cells) | True gain 0.001 to 0.0015 (2) | True gain 0.0015 or more (2) |
| --- | --- | --- | --- |
| 400 | 0.0% to 0.0% | 4.0% to 5.0% | 7.5% to 15.0% |
| 1,000 | 0.0% to 0.0% | 11.0% to 37.0% | 39.0% to 52.5% |
| 2,000 | 0.0% to 0.0% | 50.0% to 75.0% | 90.5% to 96.5% |
| 3,500 | 0.0% to 0.0% | 77.5% to 87.0% | 100.0% to 100.0% |
| 5,000 | 0.0% to 0.0% | 80.5% to 97.0% | 100.0% to 100.0% |

## The fit of a retune

The least size whose fit picks a harmful change in at most 5% of leagues in every world: **none of these sizes** matches.

| World | Matches fitted | Harmful pick | Mean true gain of the pick | Best true gain in the grid | Pick then passes at 3,500 |
| --- | --- | --- | --- | --- | --- |
| steady skill | 1,000 | 91.5% | -0.00092 | +0.00028 | 0.0% |
| steady skill | 2,500 | 83.0% | -0.00059 | +0.00028 | 0.0% |
| steady skill | 5,000 | 49.5% | -0.00013 | +0.00028 | 0.0% |
| changing skill | 1,000 | 99.5% | -0.00185 | +0.00006 | 0.0% |
| changing skill | 2,500 | 100.0% | -0.00132 | +0.00006 | 0.0% |
| changing skill | 5,000 | 100.0% | -0.00073 | +0.00006 | 0.0% |
| little noise | 1,000 | 2.0% | +0.00255 | +0.00383 | 94.5% |
| little noise | 2,500 | 0.0% | +0.00315 | +0.00383 | 100.0% |
| little noise | 5,000 | 0.0% | +0.00359 | +0.00383 | 100.0% |
| clubs apart | 1,000 | 89.0% | -0.00089 | +0.00030 | 0.0% |
| clubs apart | 2,500 | 83.0% | -0.00056 | +0.00030 | 0.0% |
| clubs apart | 5,000 | 51.5% | -0.00012 | +0.00030 | 0.0% |
| one club | 1,000 | 87.0% | -0.00080 | +0.00031 | 0.0% |
| one club | 2,500 | 79.0% | -0.00047 | +0.00031 | 0.0% |
| one club | 5,000 | 44.0% | -0.00005 | +0.00031 | 0.0% |

## Variety of clubs

The least number of clubs at which a measured gain varies by at most 0.0005 (SD) between leagues, for the change that varies most: **none of these sizes**.

| Clubs | Largest SD |
| --- | --- |
| 1 | 0.00348 |
| 2 | 0.00267 |
| 5 | 0.00166 |
| 10 | 0.00117 |
| 20 | 0.00101 |

## The check before official ratings

### Side-out doubles

The least size that passes a sound engine in at least 80% of leagues: **3,500** matches. The engine is sound in 1 of 3 worlds (little noise).

| World | Matches | Mean bias | Bias +/- | Lead +/- | Bias | Elo | Both |
| --- | --- | --- | --- | --- | --- | --- | --- |
| changing skill | 400 | -0.0253 | 0.0405 | 0.0186 | 0.0% | 1.5% | 0.0% |
| changing skill | 1,000 | -0.0237 | 0.0258 | 0.0118 | 0.0% | 14.5% | 0.0% |
| changing skill | 2,000 | -0.0216 | 0.0182 | 0.0082 | 1.0% | 62.5% | 1.0% |
| changing skill | 3,500 | -0.0191 | 0.0137 | 0.0060 | 21.5% | 98.0% | 21.5% |
| little noise | 400 | -0.0098 | 0.0330 | 0.0188 | 0.5% | 4.0% | 0.0% |
| little noise | 1,000 | -0.0085 | 0.0208 | 0.0123 | 52.5% | 32.5% | 19.0% |
| little noise | 2,000 | -0.0073 | 0.0147 | 0.0089 | 99.5% | 77.0% | 76.5% |
| little noise | 3,500 | -0.0062 | 0.0110 | 0.0069 | 100.0% | 97.5% | 97.5% |
| steady skill | 400 | -0.0250 | 0.0403 | 0.0188 | 0.0% | 3.0% | 0.0% |
| steady skill | 1,000 | -0.0247 | 0.0254 | 0.0118 | 0.0% | 10.0% | 0.0% |
| steady skill | 2,000 | -0.0230 | 0.0180 | 0.0081 | 0.0% | 51.0% | 0.0% |
| steady skill | 3,500 | -0.0212 | 0.0136 | 0.0060 | 7.0% | 97.0% | 7.0% |

How often a K change with a true loss of 0.001 or more is caught as clearly worse:

| World | Change | True gain | 400 | 1,000 | 2,000 | 3,500 |
| --- | --- | --- | --- | --- | --- | --- |
| little noise | harm K x0.8, calibration x1 | -0.00191 | 1.0% | 12.0% | 71.0% | 99.5% |
| steady skill | harm K x1.2, calibration x1 | -0.00121 | 0.5% | 10.5% | 32.0% | 48.5% |

### Side-out singles

The least size that passes a sound engine in at least 80% of leagues: **2,000** matches. The engine is sound in 1 of 3 worlds (little noise).

| World | Matches | Mean bias | Bias +/- | Lead +/- | Bias | Elo | Both |
| --- | --- | --- | --- | --- | --- | --- | --- |
| changing skill | 400 | -0.0192 | 0.0303 | 0.0148 | 1.5% | 25.0% | 1.0% |
| changing skill | 1,000 | -0.0194 | 0.0193 | 0.0093 | 7.5% | 80.0% | 7.0% |
| changing skill | 2,000 | -0.0176 | 0.0137 | 0.0065 | 36.0% | 100.0% | 36.0% |
| changing skill | 3,500 | -0.0160 | 0.0103 | 0.0048 | 91.0% | 100.0% | 91.0% |
| little noise | 400 | -0.0077 | 0.0246 | 0.0158 | 29.5% | 27.0% | 6.5% |
| little noise | 1,000 | -0.0063 | 0.0158 | 0.0102 | 94.5% | 83.5% | 78.5% |
| little noise | 2,000 | -0.0055 | 0.0111 | 0.0074 | 100.0% | 99.0% | 99.0% |
| little noise | 3,500 | -0.0046 | 0.0084 | 0.0056 | 100.0% | 100.0% | 100.0% |
| steady skill | 400 | -0.0226 | 0.0302 | 0.0146 | 1.0% | 24.0% | 0.5% |
| steady skill | 1,000 | -0.0216 | 0.0190 | 0.0092 | 3.0% | 75.0% | 2.5% |
| steady skill | 2,000 | -0.0209 | 0.0134 | 0.0064 | 14.5% | 98.5% | 14.5% |
| steady skill | 3,500 | -0.0196 | 0.0100 | 0.0048 | 55.5% | 100.0% | 55.5% |

How often a K change with a true loss of 0.001 or more is caught as clearly worse:

| World | Change | True gain | 400 | 1,000 | 2,000 | 3,500 |
| --- | --- | --- | --- | --- | --- | --- |
| changing skill | harm K x1.2, calibration x1 | -0.00133 | 8.5% | 40.0% | 75.5% | 95.0% |
| little noise | harm K x0.8, calibration x1 | -0.00139 | 3.0% | 23.5% | 66.0% | 97.0% |
| steady skill | harm K x1.2, calibration x1 | -0.00179 | 20.5% | 58.5% | 95.0% | 100.0% |

### Rally doubles

The least size that passes a sound engine in at least 80% of leagues: **none of these sizes** matches. The engine is sound in 1 of 3 worlds (little noise).

| World | Matches | Mean bias | Bias +/- | Lead +/- | Bias | Elo | Both |
| --- | --- | --- | --- | --- | --- | --- | --- |
| changing skill | 400 | -0.0254 | 0.0404 | 0.0370 | 0.0% | 0.0% | 0.0% |
| changing skill | 1,000 | -0.0242 | 0.0258 | 0.0232 | 0.0% | 0.0% | 0.0% |
| changing skill | 2,000 | -0.0223 | 0.0181 | 0.0159 | 0.5% | 0.0% | 0.0% |
| changing skill | 3,500 | -0.0195 | 0.0136 | 0.0115 | 16.0% | 0.0% | 0.0% |
| little noise | 400 | -0.0098 | 0.0327 | 0.0275 | 0.5% | 0.0% | 0.0% |
| little noise | 1,000 | -0.0085 | 0.0209 | 0.0172 | 56.0% | 2.5% | 2.5% |
| little noise | 2,000 | -0.0077 | 0.0148 | 0.0119 | 98.5% | 6.0% | 6.0% |
| little noise | 3,500 | -0.0062 | 0.0111 | 0.0087 | 100.0% | 41.5% | 41.5% |
| steady skill | 400 | -0.0270 | 0.0402 | 0.0372 | 0.0% | 0.0% | 0.0% |
| steady skill | 1,000 | -0.0255 | 0.0256 | 0.0233 | 0.0% | 0.0% | 0.0% |
| steady skill | 2,000 | -0.0238 | 0.0181 | 0.0160 | 0.0% | 0.0% | 0.0% |
| steady skill | 3,500 | -0.0214 | 0.0135 | 0.0115 | 4.0% | 0.0% | 0.0% |

How often a K change with a true loss of 0.001 or more is caught as clearly worse:

| World | Change | True gain | 400 | 1,000 | 2,000 | 3,500 |
| --- | --- | --- | --- | --- | --- | --- |
| changing skill | harm K x1.2, calibration x1 | -0.00402 | 42.5% | 96.0% | 100.0% | 100.0% |
| little noise | harm K x1.2, calibration x1 | -0.00193 | 5.5% | 33.5% | 71.0% | 88.5% |
| steady skill | harm K x1.2, calibration x1 | -0.00441 | 60.0% | 99.5% | 100.0% | 100.0% |
