"""Compare the model's daily top-k list with a simple rule.

The rule: at the end of each day, pick the k buildings with the most complaints that day.
Ties go to the building with more complaints over the last 7 days, then over the season so far.
The rule uses only what is known when the model scores, and both are judged on the next day.

Needs the raw HPD complaint file, the NOAA station file and the model's daily ranking metrics for each window.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd


SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from etl.download_noaa_gsod_weather import aggregate_daily_summary  # noqa: E402
from project_paths import FINAL_WINDOW_NAME, OOT_WINDOW_NAME, PROJECT_ROOT  # noqa: E402


COMPLAINTS_FILE = "hpd_complaints_and_problems_heat.csv"
WINDOWS = [
    {
        "label": "Next season",
        "name": OOT_WINDOW_NAME,
        "panel": ("2025-10-01", "2026-04-26"),
        "evaluate": ("2025-10-01", "2026-04-25"),
        "metrics": "out_of_time_ranking_metrics.csv",
        "weather": "noaa_ghcn_nyc_station_daily.csv",
    },
    {
        "label": "Spring test",
        "name": FINAL_WINDOW_NAME,
        "panel": ("2024-10-01", "2025-05-31"),
        "evaluate": ("2025-04-12", "2025-05-30"),
        "metrics": "logistic_regression_ranking_metrics.csv",
        "weather": "noaa_gsod_nyc_station_daily.csv",
    },
]
TEMPERATURE_BANDS = [
    ("Below 0 °C", -np.inf, 0),
    ("0 to 5 °C", 0, 5),
    ("5 to 10 °C", 5, 10),
    ("10 to 15 °C", 10, 15),
    ("15 °C and above", 15, np.inf),
]


def load_daily_counts(path: Path, start: str, end: str) -> tuple[pd.DatetimeIndex, pd.Index, np.ndarray]:
    """Return the dates, the building ids and a building x day matrix of complaint counts."""
    rows = pd.read_csv(path, usecols=["received_date", "building_id"], dtype=str)
    rows["date"] = pd.to_datetime(rows["received_date"].str[:10], errors="coerce")
    rows = rows.dropna(subset=["date", "building_id"])
    rows = rows[rows["date"].between(start, end)]
    dates = pd.date_range(start, end)
    building_codes, buildings = pd.factorize(rows["building_id"], sort=True)
    day_codes = (rows["date"] - dates[0]).dt.days.to_numpy()
    counts = np.zeros((len(buildings), len(dates)), dtype=np.int32)
    np.add.at(counts, (building_codes, day_codes), 1)
    return dates, buildings, counts


def load_daily_temperature(path: Path) -> pd.Series:
    """Average temperature of each day in °C, from the station file the model also uses."""
    with path.open(newline="", encoding="utf-8") as handle:
        summary = aggregate_daily_summary(list(csv.DictReader(handle)))
    return pd.Series({pd.Timestamp(row["date"]): float(row["weather_avg_temp_c"]) for row in summary})


def pick_by_rule(counts: np.ndarray, day: int, capacity: int) -> np.ndarray:
    """Row numbers of the buildings the simple rule would visit after the given day."""
    today = counts[:, day]
    last_week = counts[:, max(0, day - 6) : day + 1].sum(axis=1)
    season = counts[:, : day + 1].sum(axis=1)
    order = np.lexsort((np.arange(len(counts)), -season, -last_week, -today))
    return order[:capacity]


def compare_window(data_root: Path, window: dict, capacity: int) -> pd.DataFrame:
    root = data_root / window["name"]
    dates, _, counts = load_daily_counts(root / "raw" / COMPLAINTS_FILE, *window["panel"])
    model = pd.read_csv(root / "reports" / window["metrics"], parse_dates=["calendar_date"])
    model = model[model["k"] == capacity].set_index("calendar_date")
    temperature = load_daily_temperature(root / "raw" / window["weather"])

    rows = []
    for date in pd.date_range(*window["evaluate"]):
        day = dates.get_loc(date)
        complaint_tomorrow = counts[:, day + 1] >= 1
        rows.append(
            {
                "window": window["label"],
                "date": date,
                "temperature_c": temperature.loc[date],
                "capacity": capacity,
                "model_hits": float(model.loc[date, "positive_hits_at_k"]),
                "rule_hits": int(complaint_tomorrow[pick_by_rule(counts, day, capacity)].sum()),
                "random_hits": round(capacity * complaint_tomorrow.mean(), 4),
            }
        )
        base_rate = float(model.loc[date, "actual_positive_rate"])
        if abs(base_rate - complaint_tomorrow.mean()) > 1e-3:
            raise ValueError(f"{date.date()}: complaint file and model metrics describe different data")
    return pd.DataFrame(rows)


def interval_of_mean(values: np.ndarray, block: int = 7, draws: int = 4000, seed: int = 7) -> tuple[float, float]:
    """95% interval for the mean of a daily series, resampling whole weeks to respect autocorrelation."""
    rng = np.random.default_rng(seed)
    size = len(values)
    means = []
    for _ in range(draws):
        starts = rng.integers(0, size - block + 1, size // block + 1)
        means.append(np.concatenate([values[s : s + block] for s in starts])[:size].mean())
    low, high = np.percentile(means, [2.5, 97.5])
    return float(low), float(high)


def by_temperature(daily: pd.DataFrame) -> pd.DataFrame:
    """Daily mean of each method within bands of the day's average temperature."""
    rows = []
    for label, low, high in TEMPERATURE_BANDS:
        group = daily[(daily["temperature_c"] >= low) & (daily["temperature_c"] < high)]
        if not group.empty:
            rows.append({"band": label, "days": len(group), "model": group["model_hits"].mean(), "rule": group["rule_hits"].mean()})
    return pd.DataFrame(rows)


def write_report(path: Path, daily: pd.DataFrame, capacity: int) -> None:
    lines = [
        "# Model against a simple rule",
        "",
        f"Buildings with a heating or hot-water complaint the next day, among {capacity} picked each day (daily mean).",
        "",
        "| Window | Days | Model | Simple rule | Random | Model minus rule (95% interval) | Days model is ahead |",
        "|---|---|---|---|---|---|---|",
    ]
    for label, group in daily.groupby("window", sort=False):
        gap = (group["model_hits"] - group["rule_hits"]).to_numpy()
        low, high = interval_of_mean(gap)
        lines.append(
            f"| {label} | {len(group)} | {group['model_hits'].mean():.1f} | {group['rule_hits'].mean():.1f} "
            f"| {group['random_hits'].mean():.1f} | {gap.mean():+.1f} ({low:+.1f} to {high:+.1f}) | {np.mean(gap > 0):.0%} |"
        )
    for label, group in daily.groupby("window", sort=False):
        lines += ["", f"## By temperature: {label.lower()}", "", "| Average temperature of the day | Days | Model | Simple rule | Model minus rule |", "|---|---|---|---|---|"]
        for row in by_temperature(group).itertuples():
            lines.append(f"| {row.band} | {row.days} | {row.model:.1f} | {row.rule:.1f} | {row.model - row.rule:+.1f} |")
    lines += ["", "## By month", "", "| Month | Days | Model | Simple rule | Random |", "|---|---|---|---|---|"]
    by_month = daily.groupby(daily["date"].dt.to_period("M"))
    for month, group in by_month:
        lines.append(
            f"| {month.strftime('%b %Y')} | {len(group)} | {group['model_hits'].mean():.1f} "
            f"| {group['rule_hits'].mean():.1f} | {group['random_hits'].mean():.1f} |"
        )
    lines += [
        "",
        "The rule: most complaints today; ties go to the last 7 days, then to the season so far.",
        "The interval comes from a bootstrap that resamples whole weeks.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=PROJECT_ROOT / "data" / "windows")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "reports")
    parser.add_argument("--capacity", type=int, default=50)
    args = parser.parse_args()

    daily = pd.concat([compare_window(args.data_root, w, args.capacity) for w in WINDOWS], ignore_index=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    daily.to_csv(args.output_dir / "simple_rule_comparison.csv", index=False)
    write_report(args.output_dir / "simple_rule_comparison.md", daily, args.capacity)
    print((args.output_dir / "simple_rule_comparison.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
