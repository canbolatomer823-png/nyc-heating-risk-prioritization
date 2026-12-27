"""Build docs/season.js, the data behind the interactive page.

The daily lists come from the scored tables and the raw complaint file. The averages come from the tables in
reports/, so the page and the reports show the same numbers. Building positions are rounded to a grid of about
25 metres, and no address or building number is written.

Run it after simple-rule, compare-xgboost and calibration-check.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd


SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from project_paths import FINAL_SCORED_CSV_PATH, OOT_SCORED_CSV_PATH, PROJECT_ROOT  # noqa: E402
from reporting.compare_simple_rule import (  # noqa: E402
    COMPLAINTS_FILE,
    WINDOWS,
    by_temperature,
    interval_of_mean,
    load_daily_counts,
    pick_by_rule,
)


CAPACITY = 50
GRID = 2047  # the city is about 50 km wide, so one step is about 25 metres
NO_POSITION = 65535
BOROUGHS = ["BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND"]


def encode(values: np.ndarray, kind: str) -> str:
    return base64.b64encode(values.astype(kind).tobytes()).decode()


def load_probabilities(path: Path, buildings: pd.Index, dates: pd.DatetimeIndex) -> np.ndarray:
    """Building x day matrix of the model's probabilities. Days without a score stay empty."""
    scored = pd.read_csv(path, usecols=["building_id", "calendar_date", "model_probability"], dtype={"building_id": str})
    rows = buildings.get_indexer(scored["building_id"])
    days = (pd.to_datetime(scored["calendar_date"]) - dates[0]).dt.days.to_numpy()
    matrix = np.full((len(buildings), len(dates)), np.nan)
    matrix[rows[rows >= 0], days[rows >= 0]] = scored["model_probability"].to_numpy()[rows >= 0]
    return matrix


def load_places(path: Path, buildings: pd.Index) -> pd.DataFrame:
    """Rounded map position and borough code of every building."""
    raw = pd.read_csv(path, usecols=["building_id", "borough", "latitude", "longitude"], dtype={"building_id": str})
    raw[["latitude", "longitude"]] = raw[["latitude", "longitude"]].apply(pd.to_numeric, errors="coerce")
    places = raw.groupby("building_id").agg(borough=("borough", "first"), latitude=("latitude", "median"), longitude=("longitude", "median"))
    places = places.reindex(buildings)
    x, y = places["longitude"] * np.cos(np.radians(40.7)), places["latitude"]
    step = max(x.max() - x.min(), y.max() - y.min()) / GRID
    return pd.DataFrame({
        "x": ((x - x.min()) / step).round().fillna(NO_POSITION).astype(int),
        "y": ((y.max() - y) / step).round().fillna(NO_POSITION).astype(int),
        "borough": places["borough"].map(BOROUGHS.index).astype(int),
    })


def last_week(counts: np.ndarray) -> np.ndarray:
    """Complaints over the seven days ending on each day."""
    total = np.cumsum(counts, axis=1)
    total[:, 7:] -= np.cumsum(counts, axis=1)[:, :-7]
    return total


def daily_list(picks: np.ndarray, counts: np.ndarray, week: np.ndarray, probability: np.ndarray, borough: np.ndarray) -> dict:
    """The picks of every evening in rank order, flattened day by day. `picks` is day x rank."""
    days = np.arange(len(picks))[:, None]
    after = counts[picks, days + 1]
    small = lambda values: encode(np.minimum(values, 255), "u1")  # noqa: E731
    return {
        "building": encode(picks, "<u2"),
        "probability": small(np.round(probability[picks, days] * 100)),
        "today": small(counts[picks, days]),
        "week": small(week[picks, days]),
        "next": small(after),
        "borough": small(borough[picks]),
        "hits": (after > 0).sum(axis=1).tolist(),
    }


def quiet_picks(counts: np.ndarray, week: np.ndarray, probability: np.ndarray, first_day: int) -> dict:
    """Among the model's spring picks: how many had no complaint for a week, and how often each group was right."""
    quiet, hit = [], []
    for day in range(first_day, counts.shape[1] - 1):
        picks = np.argsort(-probability[:, day], kind="stable")[:CAPACITY]
        quiet.append(week[picks, day] == 0)
        hit.append(counts[picks, day + 1] > 0)
    quiet, hit = np.concatenate(quiet), np.concatenate(hit)
    return {"quiet": 100 * quiet.mean(), "quietHit": 100 * hit[quiet].mean(), "otherHit": 100 * hit[~quiet].mean()}


def build(data_root: Path, reports_dir: Path) -> dict:
    season, spring = WINDOWS
    scored_path = lambda window, path: data_root / window["name"] / "processed" / path.name  # noqa: E731
    raw_path = lambda window: data_root / window["name"] / "raw" / COMPLAINTS_FILE  # noqa: E731

    dates, buildings, counts = load_daily_counts(raw_path(season), *season["panel"])
    days = len(dates) - 1  # the last day has no next day
    week = last_week(counts)
    places = load_places(raw_path(season), buildings)
    probability = load_probabilities(scored_path(season, OOT_SCORED_CSV_PATH), buildings, dates)
    by_model = np.stack([np.argsort(-probability[:, day], kind="stable")[:CAPACITY] for day in range(days)])
    by_rule = np.stack([pick_by_rule(counts, day, CAPACITY) for day in range(days)])
    lists = {
        "model": daily_list(by_model, counts, week, probability, places["borough"].to_numpy()),
        "rule": daily_list(by_rule, counts, week, probability, places["borough"].to_numpy()),
    }

    simple = pd.read_csv(reports_dir / "simple_rule_comparison.csv", parse_dates=["date"])
    xgboost = pd.read_csv(reports_dir / "xgboost_comparison.csv", parse_dates=["date"])
    monthly = pd.read_csv(reports_dir / "monthly_calibration.csv").set_index("month")
    in_season, in_spring = (simple[simple["window"] == window["label"]] for window in WINDOWS)
    if lists["model"]["hits"] != in_season["model_hits"].astype(int).tolist() or lists["rule"]["hits"] != in_season["rule_hits"].tolist():
        raise ValueError("The daily lists do not match reports/simple_rule_comparison.csv")

    spring_dates, spring_buildings, spring_counts = load_daily_counts(raw_path(spring), *spring["panel"])
    spring_probability = load_probabilities(scored_path(spring, FINAL_SCORED_CSV_PATH), spring_buildings, spring_dates)
    quiet = quiet_picks(spring_counts, last_week(spring_counts), spring_probability, spring_dates.get_loc(spring["evaluate"][0]))

    bands = by_temperature(in_season)
    gain = {label: group["xgboost_hits"] - group["model_hits"] for label, group in xgboost.groupby("window")}
    low, high = interval_of_mean(gain[season["label"]].to_numpy(float))
    means = xgboost.groupby("window")[["xgboost_hits", "model_hits", "rule_hits", "random_hits"]].mean()
    overall = monthly.loc["All"]
    numbers = {
        "records": int(counts.sum()),
        "days": days,
        "model": in_season["model_hits"].mean(),
        "rule": in_season["rule_hits"].mean(),
        "cold": bands["model"].iloc[0] - bands["rule"].iloc[0],
        "springModel": in_spring["model_hits"].mean(),
        "springRule": in_spring["rule_hits"].mean(),
        **quiet,
        "treeGain": gain[season["label"]].mean(),
        "treeLow": low,
        "treeHigh": high,
        "treeSpringGain": gain[spring["label"]].mean(),
        "expected": overall["published"],
        "came": overall["happened"],
        "adjusted": overall["adjusted"],
    }
    typical = (np.abs(in_season["model_hits"] - numbers["model"]) + np.abs(in_season["rule_hits"] - numbers["rule"])).to_numpy()
    return {
        "firstDay": season["evaluate"][0],
        "days": days,
        "buildings": len(buildings),
        "start": int(np.flatnonzero(typical < 1)[0]),  # the first evening close to the season's average
        "x": encode(places["x"].to_numpy(), "<u2"),
        "y": encode(places["y"].to_numpy(), "<u2"),
        **lists,
        "positives": (counts[:, 1:] > 0).sum(axis=0).tolist(),
        "celsius": in_season["temperature_c"].round(1).tolist(),
        "bands": [{"days": int(band.days), "model": round(band.model, 4), "rule": round(band.rule, 4)} for band in bands.itertuples()],
        "months": [{"month": month, **row[["happened", "published", "adjusted"]].round(4).to_dict()} for month, row in monthly.drop("All").iterrows()],
        "compare": [
            {"name": name, "season": round(means.loc[season["label"], column], 4), "spring": round(means.loc[spring["label"], column], 4)}
            for name, column in (("xgboost", "xgboost_hits"), ("logistic", "model_hits"), ("rule", "rule_hits"), ("random", "random_hits"))
        ],
        "numbers": {key: value if isinstance(value, int) else round(float(value), 4) for key, value in numbers.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=PROJECT_ROOT / "data" / "windows")
    parser.add_argument("--reports-dir", type=Path, default=PROJECT_ROOT / "reports")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "docs" / "season.js")
    args = parser.parse_args()

    season = build(args.data_root, args.reports_dir)
    args.output.write_text(
        "// Written by src/reporting/build_season_page.py. Building positions are approximate; there are no addresses.\n"
        f"const SEASON = {json.dumps(season, separators=(',', ':'))};\n",
        encoding="utf-8",
    )
    print(json.dumps(season["numbers"], indent=2))


if __name__ == "__main__":
    main()
