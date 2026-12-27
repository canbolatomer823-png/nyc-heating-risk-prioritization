# NYC heating-complaint risk

<img src="docs/images/34-of-50.png" width="100%" alt="On an average day, 34 of the 50 buildings at the top of the model's list had a heating complaint the next day. A simple rule finds 31 and a random pick finds 1. New York City, October 2025 to April 2026.">

Between October 2024 and May 2025, New York City logged 282,296 complaint records about missing heat or hot water. Inspectors cannot visit every building. This project answers one question at the end of each day: **which 50 buildings should they check tomorrow?**

**[Open the interactive page](https://canbolatomer823-png.github.io/nyc-heating-risk-prioritization/)** to walk through the next season one evening at a time.

The model ranks 36,170 buildings by the risk of a complaint the next day. It uses open data on complaints, buildings, violations, weather and neighbourhoods.

## Results

Buildings with a complaint the next day, among 50 picked each day (daily average):

| | Next season<br>Oct 2025 to Apr 2026, 207 days | Spring test<br>Apr to May 2025, 49 days |
|:--|--:|--:|
| **Model** (logistic regression) | 34.5 | 13.7 |
| XGBoost, trained on the same days | **36.0** | 18.7 |
| Simple rule: most complaints today | 30.9 | **19.5** |
| Random pick | 1.3 | 0.3 |
| ROC-AUC of the model | 0.81 | 0.80 |

**Next season.** The model was not retrained. It found 3.6 more buildings a day than the simple rule (95% interval 2.5 to 4.7) and was ahead on 78% of the days. The model helps most when it is cold: below 0 °C it finds 6.4 more buildings a day. At 15 °C and above, the rule is ahead.

**Spring.** The simple rule is better. The model learned from October to February, and by April its inputs look different. The drift report shows the biggest shifts in temperature (PSI 5.7) and in each building's running complaint total (PSI 2.0). The main reason: a quarter of the model's picks had gone a week without a complaint, and only 5% of those had one the next day, against 35% of the others. Their long winter record had kept them on the list.

**XGBoost.** It finds 1.5 more buildings a day in the next season (95% interval 1.1 to 1.9) and 5.0 more in spring. It leans most on complaints from the last seven days, while the logistic regression leans on the record of the whole season. I keep the logistic regression as the main model because its score is a plain sum of the inputs and easy to explain.

**Probabilities.** The ranking held up in the next season, but the probabilities drifted. From November to April the model expected 43 of its 50 picks to have a complaint, and 36 did. Adjusting the probabilities every month with the month before brings the expectation down to 38.

<img src="docs/images/hits-by-month.png" width="100%" alt="Monthly averages for the model and the simple rule from October to April. The gap is widest in January, 41 against 34. In April both find 25.">

Full tables: [simple rule](reports/simple_rule_comparison.md), [XGBoost](reports/xgboost_comparison.md), [probabilities](reports/monthly_calibration.md). Code: [`compare_simple_rule.py`](src/reporting/compare_simple_rule.py), [`compare_xgboost.py`](src/modeling/compare_xgboost.py), [`check_calibration.py`](src/reporting/check_calibration.py).

## How it works

1. **Collect** 311 and HPD complaints, building records, violations, NOAA weather and Census data.
2. **Build one table** with a row for every building and day: 8.8 million rows for the first season.
3. **Fit a logistic regression** with 46 inputs and calibrate it with Platt scaling, so a score can be read as a probability.
4. **Publish a daily list** of 50 buildings with the reasons behind each score. A FastAPI service in Docker returns the list and scores new records. It also ran briefly on AWS (S3, ECR, EKS).

## How I checked it

| Check | What was done |
|:--|:--|
| Time order | Trained on October to February, calibrated and tuned on February to April, tested on April and May |
| Monthly backtest | Five folds from January to May 2025, each trained only on earlier months |
| Next season | 8.3 million new rows scored without retraining |
| Leakage | A column that copied the target was kept out. Violations count only from the day they were issued |
| Model choice | Eight XGBoost settings compared on February to April only. The best one was then tested once |
| Probabilities | Expected complaints compared with what happened, month by month |
| Drift | Population stability index (PSI) between the training and test periods |
| Fairness | Compared by borough and neighbourhood vulnerability. At the 0.2 threshold the model catches 18% of next-day complaints in the Bronx and 10% in Brooklyn |

## Limits

- A complaint is not the same as a heating failure. Some tenants never call.
- The data cover only buildings with at least one complaint in the season.
- The list is meant for planning visits. It should not trigger fines or decide anything about tenants.
- Raw data and model files are not in this repository because of their size.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make test
```

Use Python 3.9 to 3.12, because scikit-learn is pinned to 1.4. Tests that need the full data are skipped. To rebuild the data, follow [`src/etl/README.md`](src/etl/README.md), then run `make train` and `make serve`.

## Repository

| Folder | Contents |
|:--|:--|
| [`src/etl`](src/etl) | Downloads and the building-day table |
| [`src/modeling`](src/modeling) | Inputs, model, backtest and statistical checks |
| [`src/reporting`](src/reporting) | Daily list, simple-rule comparison, drift and fairness reports |
| [`src/api`](src/api) | FastAPI service |
| [`reports`](reports) | [Model card](reports/model_card.md), [data card](reports/data_card.md) and comparison tables |
| [`docs`](docs) | The interactive page, in English and Turkish |

Built by [Ömer Canbolat](https://github.com/canbolatomer823-png), final-year statistics student at Ankara University.
