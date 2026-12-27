"""Compare XGBoost with the published logistic regression.

Eight XGBoost settings learn from the same days as the published model, the first 60% of the first season.
The setting that finds the most buildings on the next 20% of days is kept. It is then tested on days it has
not seen: the spring of the first season and the next season.

Needs the modeling tables of both windows (make modeling-table) and reports/simple_rule_comparison.csv,
which holds the daily results of the published model, the simple rule and a random pick.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from modeling.logistic_regression_model import build_classifier, split_date_windows  # noqa: E402
from modeling.risk_features import CATEGORICAL_FEATURES, MODEL_INPUT_COLUMNS, NUMERIC_FEATURES  # noqa: E402
from project_paths import FINAL_MODELING_TABLE_PATH, OOT_MODELING_TABLE_PATH, PROJECT_ROOT  # noqa: E402
from reporting.compare_simple_rule import interval_of_mean  # noqa: E402


SETTINGS = [
    {"n_estimators": 100, "max_depth": 6, "learning_rate": 0.10, "balanced": True},
    {"n_estimators": 300, "max_depth": 6, "learning_rate": 0.05, "balanced": True},
    {"n_estimators": 300, "max_depth": 4, "learning_rate": 0.10, "balanced": True},
    {"n_estimators": 300, "max_depth": 8, "learning_rate": 0.05, "balanced": True},
    {"n_estimators": 300, "max_depth": 6, "learning_rate": 0.05, "balanced": False},
    {"n_estimators": 300, "max_depth": 4, "learning_rate": 0.10, "balanced": False},
    {"n_estimators": 600, "max_depth": 4, "learning_rate": 0.05, "balanced": False},
    {"n_estimators": 300, "max_depth": 8, "learning_rate": 0.05, "balanced": False},
]


@dataclass
class Table:
    dates: np.ndarray  # datetime64[D], one per row
    target: np.ndarray
    numeric: np.ndarray
    categorical: pd.DataFrame

    def matrix(self, categories: dict[str, list[str]]) -> np.ndarray:
        """Numeric inputs followed by one column per category seen in training."""
        flags = [(self.categorical[name] == value).to_numpy(np.float32)[:, None] for name in categories for value in categories[name]]
        return np.hstack([self.numeric, *flags])


def load_table(path: Path, chunksize: int = 250_000) -> Table:
    numeric, rest = [], []
    for chunk in pd.read_csv(path, usecols=["calendar_date", "target", *MODEL_INPUT_COLUMNS], chunksize=chunksize, low_memory=False):
        numeric.append(chunk[NUMERIC_FEATURES].to_numpy(np.float32))
        rest.append(chunk[["calendar_date", "target", *CATEGORICAL_FEATURES]])
    table = pd.concat(rest, ignore_index=True)
    return Table(
        dates=table["calendar_date"].str[:10].to_numpy("datetime64[D]"),
        target=table["target"].to_numpy(np.int8),
        numeric=np.concatenate(numeric),
        categorical=table[CATEGORICAL_FEATURES].astype(str),
    )


def daily_hits(dates: np.ndarray, target: np.ndarray, scores: np.ndarray, capacity: int) -> pd.Series:
    """How many of each day's top-scored buildings had a complaint the next day."""
    order = np.lexsort((-scores, dates))
    days, first = np.unique(dates[order], return_index=True)
    picks = order[first[:, None] + np.arange(capacity)]
    return pd.Series(target[picks].sum(axis=1), index=pd.DatetimeIndex(days))


def fit(setting: dict, matrix: np.ndarray, target: np.ndarray, threads: int):
    options = {key: value for key, value in setting.items() if key != "balanced"}
    weight = float((target == 0).sum() / (target == 1).sum()) if setting["balanced"] else 1.0
    model = build_classifier("xgboost", scale_pos_weight=weight, **options)
    model.set_params(tree_method="hist", n_jobs=threads)
    return model.fit(matrix, target)


def compare(first: Table, following: Table, capacity: int, threads: int, settings: list[dict] = SETTINGS, fit_model=fit):
    """Return the selection table, the daily results of the kept setting, its test scores and its main inputs."""
    train_days, calibration_days, threshold_days, spring_days = split_date_windows([str(day) for day in np.unique(first.dates)])
    in_days = lambda days: np.isin(first.dates, np.array(sorted(days), dtype="datetime64[D]"))  # noqa: E731
    train, selection, spring = in_days(train_days), in_days(calibration_days | threshold_days), in_days(spring_days)
    categories = {name: sorted(first.categorical.loc[train, name].unique()) for name in CATEGORICAL_FEATURES}
    matrix = first.matrix(categories)

    tried, models = [], []
    for setting in settings:
        model = fit_model(setting, matrix[train], first.target[train], threads)
        scores = model.predict_proba(matrix[selection])[:, 1]
        hits = daily_hits(first.dates[selection], first.target[selection], scores, capacity).mean()
        tried.append({**setting, "hits": hits, "average_precision": average_precision_score(first.target[selection], scores)})
        models.append(model)
        print(tried[-1], flush=True)
    tried = pd.DataFrame(tried)
    best = int(tried["hits"].idxmax())
    tried["kept"] = tried.index == best

    daily, scores_by_window = [], {}
    for label, table, rows, data in (
        ("Next season", following, np.ones(len(following.target), bool), None),
        ("Spring test", first, spring, matrix),
    ):
        data = table.matrix(categories) if data is None else data[rows]
        scores = models[best].predict_proba(data)[:, 1]
        hits = daily_hits(table.dates[rows], table.target[rows], scores, capacity)
        daily.append(pd.DataFrame({"window": label, "date": hits.index, "xgboost_hits": hits.to_numpy()}))
        scores_by_window[label] = {
            "roc_auc": roc_auc_score(table.target[rows], scores),
            "average_precision": average_precision_score(table.target[rows], scores),
        }

    names = [*NUMERIC_FEATURES, *(f"{name}={value}" for name in categories for value in categories[name])]
    gain = models[best].get_booster().get_score(importance_type="total_gain")
    gain = pd.Series({names[int(key[1:])]: value for key, value in gain.items()})
    return tried, pd.concat(daily, ignore_index=True), scores_by_window, (gain / gain.sum()).sort_values(ascending=False)


def write_report(path: Path, tried: pd.DataFrame, daily: pd.DataFrame, scores: dict, gain: pd.Series, capacity: int) -> None:
    lines = [
        "# XGBoost against the published model",
        "",
        f"Buildings with a heating or hot-water complaint the next day, among {capacity} picked each day (daily mean).",
        "",
        "| Window | Days | XGBoost | Logistic regression | Simple rule | XGBoost minus logistic (95% interval) | Days XGBoost is ahead | ROC-AUC of XGBoost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for label, group in daily.groupby("window", sort=False):
        gap = (group["xgboost_hits"] - group["model_hits"]).to_numpy(float)
        low, high = interval_of_mean(gap)
        lines.append(
            f"| {label} | {len(group)} | {group['xgboost_hits'].mean():.1f} | {group['model_hits'].mean():.1f} | {group['rule_hits'].mean():.1f} "
            f"| {gap.mean():+.1f} ({low:+.1f} to {high:+.1f}) | {np.mean(gap > 0):.0%} | {scores[label]['roc_auc']:.2f} |"
        )
    lines += [
        "",
        "Both models learn from the same days. The interval comes from a bootstrap that resamples whole weeks.",
        "",
        "## Choosing the setting",
        "",
        "Judged only on the 48 days after training (February to April 2025). The kept setting was then tested once.",
        "",
        "| Trees | Depth | Learning rate | Class weights | Buildings found | Average precision | |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in tried.itertuples():
        lines.append(
            f"| {row.n_estimators} | {row.max_depth} | {row.learning_rate:.2f} | {'balanced' if row.balanced else 'none'} "
            f"| {row.hits:.1f} | {row.average_precision:.3f} | {'kept' if row.kept else ''} |"
        )
    lines += ["", "## What it uses most", "", "Share of the total gain in the trees:", ""]
    lines += [f"- `{name}`: {share:.0%}" for name, share in gain.head(6).items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--first-table", type=Path, default=FINAL_MODELING_TABLE_PATH)
    parser.add_argument("--next-table", type=Path, default=OOT_MODELING_TABLE_PATH)
    parser.add_argument("--reports-dir", type=Path, default=PROJECT_ROOT / "reports")
    parser.add_argument("--capacity", type=int, default=50)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()

    results = compare(load_table(args.first_table), load_table(args.next_table), args.capacity, args.threads)
    save(args.reports_dir, *results, args.capacity)


def save(reports_dir: Path, tried: pd.DataFrame, daily: pd.DataFrame, scores: dict, gain: pd.Series, capacity: int) -> None:
    published = pd.read_csv(reports_dir / "simple_rule_comparison.csv", parse_dates=["date"])
    daily = daily.merge(published, on=["window", "date"], how="inner", validate="one_to_one")
    daily = daily[["window", "date", "capacity", "xgboost_hits", "model_hits", "rule_hits", "random_hits"]]
    daily.to_csv(reports_dir / "xgboost_comparison.csv", index=False)
    write_report(reports_dir / "xgboost_comparison.md", tried, daily, scores, gain, capacity)
    print((reports_dir / "xgboost_comparison.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
