# Do the probabilities hold in the next season?

Complaints expected and seen among the 50 buildings picked each day (daily mean).

| Month | Days | What happened | Expected by the model | Expected after the monthly adjustment |
|---|---|---|---|---|
| Nov 2025 | 30 | 36.8 | 34.1 | 36.3 |
| Dec 2025 | 31 | 38.8 | 41.5 | 38.7 |
| Jan 2026 | 31 | 40.8 | 45.9 | 41.4 |
| Feb 2026 | 28 | 39.1 | 47.4 | 41.5 |
| Mar 2026 | 31 | 31.1 | 46.1 | 37.6 |
| Apr 2026 | 25 | 25.0 | 44.4 | 30.5 |
| All | 176 | 35.6 | 43.2 | 37.9 |

All buildings and days in these months (lower is better):

| Probabilities | Brier score | Log loss | Calibration error |
|---|---|---|---|
| Published | 0.0242 | 0.1051 | 0.0093 |
| Adjusted monthly | 0.0237 | 0.1016 | 0.0046 |

The adjustment is an isotonic regression refitted at the start of each month on the month before.
It keeps the order of the scores, so the daily list does not change. October has no month before it.
