# XGBoost against the published model

Buildings with a heating or hot-water complaint the next day, among 50 picked each day (daily mean).

| Window | Days | XGBoost | Logistic regression | Simple rule | XGBoost minus logistic (95% interval) | Days XGBoost is ahead | ROC-AUC of XGBoost |
|---|---|---|---|---|---|---|---|
| Next season | 207 | 36.0 | 34.5 | 30.9 | +1.5 (+1.1 to +1.9) | 66% | 0.83 |
| Spring test | 49 | 18.7 | 13.7 | 19.5 | +5.0 (+4.1 to +6.5) | 90% | 0.82 |

Both models learn from the same days. The interval comes from a bootstrap that resamples whole weeks.

## Choosing the setting

Judged only on the 48 days after training (February to April 2025). The kept setting was then tested once.

| Trees | Depth | Learning rate | Class weights | Buildings found | Average precision | |
|---|---|---|---|---|---|---|
| 100 | 6 | 0.10 | balanced | 34.0 | 0.226 |  |
| 300 | 6 | 0.05 | balanced | 34.3 | 0.225 |  |
| 300 | 4 | 0.10 | balanced | 34.6 | 0.223 | kept |
| 300 | 8 | 0.05 | balanced | 33.6 | 0.220 |  |
| 300 | 6 | 0.05 | none | 34.1 | 0.227 |  |
| 300 | 4 | 0.10 | none | 34.0 | 0.224 |  |
| 600 | 4 | 0.05 | none | 34.0 | 0.225 |  |
| 300 | 8 | 0.05 | none | 33.2 | 0.224 |  |

## What it uses most

Share of the total gain in the trees:

- `rolling_7d_complaints`: 44%
- `days_since_last_complaint_capped`: 8%
- `complaint_day_count_prior`: 6%
- `unit_count_proxy`: 5%
- `rolling_3d_complaints`: 5%
- `weather_wind_mps_mean`: 5%
