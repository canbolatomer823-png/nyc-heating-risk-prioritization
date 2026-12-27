"""The interactive page shows the numbers in reports/, and the new comparisons do not look ahead."""

from __future__ import annotations

import base64
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from modeling.compare_xgboost import Table, daily_hits  # noqa: E402
from reporting.build_season_page import last_week  # noqa: E402
from reporting.check_calibration import adjust_monthly  # noqa: E402
from reporting.compare_simple_rule import TEMPERATURE_BANDS, by_temperature, interval_of_mean  # noqa: E402


DOCS = PROJECT_ROOT / "docs"
REPORTS = PROJECT_ROOT / "reports"
FILLED_BY_PAGE = {"c", "s", "z", "n", "k", "p", "a", "b"}


def page_text() -> dict[str, dict[str, str]]:
    source = (DOCS / "text.js").read_text(encoding="utf-8")
    english, turkish = source.split("\n  tr: {")
    return {name: dict(re.findall(r'(\w+): "((?:[^"\\]|\\.)*)"', part)) for name, part in (("en", english), ("tr", turkish))}


class SeasonPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        source = (DOCS / "season.js").read_text(encoding="utf-8")
        cls.season = json.loads(source[source.index("{") : source.rindex("}") + 1])
        cls.daily = pd.read_csv(REPORTS / "simple_rule_comparison.csv")
        cls.xgboost = pd.read_csv(REPORTS / "xgboost_comparison.csv")
        cls.monthly = pd.read_csv(REPORTS / "monthly_calibration.csv").set_index("month")

    def test_daily_lists_match_the_published_results(self) -> None:
        season = self.daily[self.daily["window"] == "Next season"]
        for name, column in (("model", "model_hits"), ("rule", "rule_hits")):
            picks = np.frombuffer(base64.b64decode(self.season[name]["building"]), "<u2").reshape(207, 50)
            after = np.frombuffer(base64.b64decode(self.season[name]["next"]), "u1").reshape(207, 50)
            self.assertTrue(all(len(set(day)) == 50 for day in picks))
            self.assertEqual((after > 0).sum(axis=1).tolist(), season[column].astype(int).tolist())
            self.assertEqual(self.season[name]["hits"], season[column].astype(int).tolist())

    def test_quoted_numbers_match_the_reports(self) -> None:
        numbers = self.season["numbers"]
        season, spring = (self.xgboost[self.xgboost["window"] == name] for name in ("Next season", "Spring test"))
        gain = (season["xgboost_hits"] - season["model_hits"]).to_numpy(float)
        low, high = interval_of_mean(gain)
        expected = {
            "model": season["model_hits"].mean(),
            "rule": season["rule_hits"].mean(),
            "springModel": spring["model_hits"].mean(),
            "springRule": spring["rule_hits"].mean(),
            "treeGain": gain.mean(),
            "treeLow": low,
            "treeHigh": high,
            "treeSpringGain": (spring["xgboost_hits"] - spring["model_hits"]).mean(),
            "expected": self.monthly.loc["All", "published"],
            "came": self.monthly.loc["All", "happened"],
            "adjusted": self.monthly.loc["All", "adjusted"],
        }
        for name, value in expected.items():
            self.assertAlmostEqual(numbers[name], value, places=3, msg=name)

    def test_both_languages_are_complete(self) -> None:
        text = page_text()
        self.assertEqual(set(text["en"]), set(text["tr"]))
        used = set(re.findall(r'data-t="(\w+)"', (DOCS / "index.html").read_text(encoding="utf-8")))
        used |= set(re.findall(r'\bt\("(\w+)"', (DOCS / "page.js").read_text(encoding="utf-8")))
        self.assertLessEqual(used, set(text["en"]))
        for language, entries in text.items():
            for key, value in entries.items():
                names = set(re.findall(r"\{(\w+)", value))
                self.assertLessEqual(names, set(self.season["numbers"]) | FILLED_BY_PAGE, msg=f"{language}.{key}")

    def test_page_holds_no_addresses(self) -> None:
        allowed = {"firstDay", "days", "buildings", "start", "x", "y", "model", "rule", "positives", "celsius", "bands", "months", "compare", "numbers"}
        self.assertEqual(set(self.season), allowed)
        self.assertEqual(set(self.season["model"]), {"building", "probability", "today", "week", "next", "borough", "hits"})


class ComparisonTest(unittest.TestCase):
    def test_daily_hits_uses_the_top_scores_of_each_day(self) -> None:
        dates = np.array(["2025-01-01"] * 3 + ["2025-01-02"] * 3, dtype="datetime64[D]")
        target = np.array([1, 0, 1, 0, 1, 1])
        scores = np.array([0.9, 0.8, 0.1, 0.9, 0.2, 0.3])
        self.assertEqual(daily_hits(dates, target, scores, 2).tolist(), [1, 1])

    def test_unseen_category_gets_no_column(self) -> None:
        table = Table(
            dates=np.array(["2025-01-01"] * 2, dtype="datetime64[D]"),
            target=np.zeros(2),
            numeric=np.ones((2, 1), np.float32),
            categorical=pd.DataFrame({"borough": ["BRONX", "NEW"]}),
        )
        self.assertEqual(table.matrix({"borough": ["BRONX"]}).tolist(), [[1.0, 1.0], [1.0, 0.0]])

    def test_monthly_adjustment_uses_only_the_month_before(self) -> None:
        rng = np.random.default_rng(1)
        scored = pd.DataFrame({
            "calendar_date": np.repeat(pd.date_range("2025-10-01", "2025-12-31"), 40),
            "model_probability": rng.random(92 * 40),
        })
        scored["target"] = (rng.random(len(scored)) < scored["model_probability"] / 2).astype(int)
        adjusted = adjust_monthly(scored)
        month = scored["calendar_date"].dt.month
        self.assertTrue(adjusted[month == 10].isna().all())
        self.assertLess(abs(adjusted[month == 11].mean() - scored.loc[month == 11, "target"].mean()), 0.05)

        changed = scored.copy()
        unknown = (month == 12) | (scored["calendar_date"] == "2025-11-30")
        changed.loc[unknown, "target"] = 1 - changed.loc[unknown, "target"]
        pd.testing.assert_series_equal(adjusted, adjust_monthly(changed))

        november = scored[month == 11].assign(adjusted=adjusted).sort_values("model_probability")
        self.assertTrue((november["adjusted"].diff().dropna() >= 0).all())

    def test_every_day_falls_into_one_temperature_band(self) -> None:
        daily = pd.DataFrame({"temperature_c": [-12.0, 0.0, 4.99, 5.0, 14.99, 15.0, 30.0], "model_hits": 1, "rule_hits": 0})
        bands = by_temperature(daily)
        self.assertEqual(bands["days"].sum(), len(daily))
        self.assertEqual(bands["band"].tolist(), [label for label, _, _ in TEMPERATURE_BANDS])

    def test_last_week_adds_seven_days(self) -> None:
        self.assertEqual(last_week(np.ones((1, 9), int)).tolist(), [[1, 2, 3, 4, 5, 6, 7, 7, 7]])


if __name__ == "__main__":
    unittest.main()
