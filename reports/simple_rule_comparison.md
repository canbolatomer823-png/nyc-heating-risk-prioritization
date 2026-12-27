# Model against a simple rule

Buildings with a heating or hot-water complaint the next day, among 50 picked each day (daily mean).

| Window | Days | Model | Simple rule | Random | Model minus rule (95% interval) | Days model is ahead |
|---|---|---|---|---|---|---|
| Next season | 207 | 34.5 | 30.9 | 1.3 | +3.6 (+2.5 to +4.7) | 78% |
| Spring test | 49 | 13.7 | 19.5 | 0.3 | -5.8 (-7.9 to -4.0) | 10% |

## By temperature: next season

| Average temperature of the day | Days | Model | Simple rule | Model minus rule |
|---|---|---|---|---|
| Below 0 °C | 44 | 40.2 | 33.8 | +6.4 |
| 0 to 5 °C | 53 | 38.6 | 33.1 | +5.5 |
| 5 to 10 °C | 52 | 34.2 | 31.8 | +2.4 |
| 10 to 15 °C | 35 | 31.3 | 28.9 | +2.3 |
| 15 °C and above | 23 | 19.6 | 21.2 | -1.6 |

## By temperature: spring test

| Average temperature of the day | Days | Model | Simple rule | Model minus rule |
|---|---|---|---|---|
| 0 to 5 °C | 1 | 27.0 | 23.0 | +4.0 |
| 5 to 10 °C | 2 | 26.5 | 28.0 | -1.5 |
| 10 to 15 °C | 11 | 22.3 | 24.2 | -1.9 |
| 15 °C and above | 35 | 9.9 | 17.5 | -7.6 |

## By month

| Month | Days | Model | Simple rule | Random |
|---|---|---|---|---|
| Apr 2025 | 19 | 17.5 | 20.4 | 0.4 |
| May 2025 | 30 | 11.3 | 19.0 | 0.3 |
| Oct 2025 | 31 | 28.3 | 26.9 | 1.0 |
| Nov 2025 | 30 | 36.8 | 33.7 | 1.4 |
| Dec 2025 | 31 | 38.8 | 34.5 | 1.7 |
| Jan 2026 | 31 | 40.8 | 34.4 | 2.1 |
| Feb 2026 | 28 | 39.1 | 32.9 | 1.6 |
| Mar 2026 | 31 | 31.1 | 27.7 | 0.8 |
| Apr 2026 | 25 | 25.0 | 25.3 | 0.6 |

The rule: most complaints today; ties go to the last 7 days, then to the season so far.
The interval comes from a bootstrap that resamples whole weeks.
