"""Check the model's probabilities in the next season and test a monthly adjustment.

The published probabilities were calibrated on the spring of the first season. Here each month's probabilities
are adjusted with isotonic regression fitted on the month before, so only known outcomes are used.
The adjustment keeps the order of the scores, so the daily list of buildings stays the same.

Needs the scored table of the next season (make oot-validation).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss, log_loss


SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from project_paths import OOT_SCORED_CSV_PATH, PROJECT_ROOT  # noqa: E402


def adjust_monthly(scored: pd.DataFrame) -> pd.Series:
    """Adjusted probability of every row after the first month. Rows of the first month stay empty."""
    month = scored["calendar_date"].dt.to_period("M")
    adjusted = pd.Series(np.nan, index=scored.index)
    months = sorted(month.unique())
    for previous, current in zip(months[:-1], months[1:]):
        known = month == previous
        # The outcome of a month's last evening is only known on the first day of the next month.
        known &= scored["calendar_date"] < scored.loc[known, "calendar_date"].max()
        curve = IsotonicRegression(out_of_bounds="clip").fit(scored.loc[known, "model_probability"], scored.loc[known, "target"])
        rows = month == current
        adjusted[rows] = curve.predict(scored.loc[rows, "model_probability"])
    return adjusted


def calibration_error(target: np.ndarray, probability: np.ndarray, bins: int = 20) -> float:
    """Average gap between the predicted and the observed share, over equal-width bins."""
    group = np.minimum((probability * bins).astype(int), bins - 1)
    predicted = np.bincount(group, probability, minlength=bins)
    observed = np.bincount(group, target, minlength=bins)
    return float(np.abs(predicted - observed).sum() / len(target))


def summarize(scored: pd.DataFrame, capacity: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly expected and actual complaints on the daily list, and scores over all buildings."""
    scored = scored.assign(adjusted=adjust_monthly(scored))
    scored = scored.dropna(subset=["adjusted"])
    top = scored.sort_values(["calendar_date", "model_probability"], ascending=[True, False], kind="stable").groupby("calendar_date").head(capacity)
    daily = top.groupby("calendar_date").agg(happened=("target", "sum"), published=("model_probability", "sum"), adjusted=("adjusted", "sum"))
    monthly = daily.groupby(daily.index.to_period("M")).mean()
    monthly.insert(0, "days", daily.groupby(daily.index.to_period("M")).size())
    monthly.loc["All"] = [len(daily), *daily.mean()]

    target = scored["target"].to_numpy()
    rows = []
    for name, column in (("Published", "model_probability"), ("Adjusted monthly", "adjusted")):
        probability = scored[column].to_numpy(float)
        rows.append({
            "probabilities": name,
            "brier": brier_score_loss(target, probability),
            "log_loss": log_loss(target, np.clip(probability, 1e-6, 1 - 1e-6)),
            "calibration_error": calibration_error(target, probability),
        })
    return monthly.rename_axis("month").reset_index(), pd.DataFrame(rows)


def write_report(path: Path, monthly: pd.DataFrame, overall: pd.DataFrame, capacity: int) -> None:
    lines = [
        "# Do the probabilities hold in the next season?",
        "",
        f"Complaints expected and seen among the {capacity} buildings picked each day (daily mean).",
        "",
        "| Month | Days | What happened | Expected by the model | Expected after the monthly adjustment |",
        "|---|---|---|---|---|",
    ]
    for row in monthly.itertuples():
        label = row.month if isinstance(row.month, str) else row.month.strftime("%b %Y")
        lines.append(f"| {label} | {row.days:.0f} | {row.happened:.1f} | {row.published:.1f} | {row.adjusted:.1f} |")
    lines += ["", "All buildings and days in these months (lower is better):", "", "| Probabilities | Brier score | Log loss | Calibration error |", "|---|---|---|---|"]
    for row in overall.itertuples():
        lines.append(f"| {row.probabilities} | {row.brier:.4f} | {row.log_loss:.4f} | {row.calibration_error:.4f} |")
    lines += [
        "",
        "The adjustment is an isotonic regression refitted at the start of each month on the month before.",
        "It keeps the order of the scores, so the daily list does not change. October has no month before it.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scored", type=Path, default=OOT_SCORED_CSV_PATH)
    parser.add_argument("--reports-dir", type=Path, default=PROJECT_ROOT / "reports")
    parser.add_argument("--capacity", type=int, default=50)
    args = parser.parse_args()

    scored = pd.read_csv(args.scored, usecols=["calendar_date", "model_probability", "target"], parse_dates=["calendar_date"])
    monthly, overall = summarize(scored, args.capacity)
    monthly.round(4).to_csv(args.reports_dir / "monthly_calibration.csv", index=False)
    write_report(args.reports_dir / "monthly_calibration.md", monthly, overall, args.capacity)
    print((args.reports_dir / "monthly_calibration.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
