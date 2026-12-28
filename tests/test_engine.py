"""Unit and integration tests for JUSIC PRO analysis engines and Flask API."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

import app as jusic_app
from core.analyzer import analyze_stock
from core.backtester import run_all_backtests
from core.indicators import compute_indicators
from core.stock_fetcher import parse_number
from core.storage import LocalStorage


def _make_synthetic_ohlcv(bars: int = 180) -> pd.DataFrame:
    dates = pd.date_range("2026-01-01", periods=bars, freq="B").strftime("%Y-%m-%d")
    base = 50000.0 + np.cumsum(np.sin(np.linspace(0, 12, bars)) * 450 + 120)
    return pd.DataFrame(
        {
            "date": dates,
            "open": base * 0.995,
            "high": base * 1.015,
            "low": base * 0.985,
            "close": base,
            "volume": np.linspace(1_000_000, 2_500_000, bars),
        }
    )


class TestJusicEngines(unittest.TestCase):
    def test_parse_number_formats(self) -> None:
        self.assertEqual(parse_number("183,900원"), 183900.0)
        self.assertEqual(parse_number("+45.55%"), 45.55)
        self.assertEqual(parse_number("5.78배"), 5.78)
        self.assertEqual(parse_number("3조 6,440억"), 36440.0)
        self.assertIsNone(parse_number("-"))
        self.assertIsNone(parse_number("N/A"))

    def test_indicators_and_backtester(self) -> None:
        df = _make_synthetic_ohlcv(180)
        tech = compute_indicators(df)
        self.assertIn("latest", tech)
        self.assertGreater(len(tech["series"]), 100)
        self.assertTrue(0 <= tech["latest"]["rsi14"] <= 100)
        self.assertGreater(tech["latest"]["atr14"], 0)
        self.assertTrue(len(tech["volume_profile"]) == 10)

        bt = run_all_backtests(df)
        self.assertEqual(len(bt["strategies"]), 4)
        self.assertIsNotNone(bt["best_strategy"])

    def test_analyzer_scoring_and_plan(self) -> None:
        df = _make_synthetic_ohlcv(180)
        tech = compute_indicators(df)
        last_close = tech["latest"]["close"]
        bundle = {
            "quote": {"close": last_close, "change_rate": 2.1, "high_52w": last_close * 1.3},
            "valuation": {"per": 10.5, "cns_per": 8.0, "sector_per": 15.0, "pbr": 1.1, "dividend_yield": 3.5},
            "consensus": {"target_price": last_close * 1.35, "rating": 4.2},
            "financials": {
                "annual": {
                    "rows": [
                        {"title": "매출액", "values": [{"num": 1000, "is_consensus": False}, {"num": 1250, "is_consensus": False}]},
                        {"title": "영업이익", "values": [{"num": 100, "is_consensus": False}, {"num": 140, "is_consensus": False}]},
                        {"title": "ROE", "values": [{"num": 12.0, "is_consensus": False}, {"num": 16.0, "is_consensus": False}]},
                        {"title": "부채비율", "values": [{"num": 55.0, "is_consensus": False}]},
                    ]
                },
                "quarter": {"rows": []},
            },
            "investor_days": [{"foreign": 10000, "institution": 5000} for _ in range(10)],
            "news": [{"sentiment": "긍정"}, {"sentiment": "긍정"}],
            "disclosures": [{"tag": "긍정"}],
            "researches": [{"id": 1}, {"id": 2}, {"id": 3}],
        }
        analysis = analyze_stock(bundle, tech)
        self.assertTrue(0 <= analysis["total_score"] <= 100)
        self.assertIn(analysis["grade"], {"S", "A", "B", "C", "D"})
        plan = analysis["price_plan"]
        self.assertLess(plan["stop_loss"], plan["entry_1"])
        self.assertGreater(plan["target_1"], plan["entry_1"])

    def test_storage_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalStorage(Path(tmp))
            res = store.toggle_watchlist("999999", "테스트주", "코스피")
            self.assertTrue(res["added"])
            store.save_memo("999999", "테스트 메모")
            state = store.get_state()
            self.assertEqual(state["memos"]["999999"], "테스트 메모")

    def test_flask_health_and_index(self) -> None:
        client = jusic_app.app.test_client()
        r1 = client.get("/api/health")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()["status"], "ok")
        r2 = client.get("/")
        self.assertEqual(r2.status_code, 200)

    def test_vercel_entrypoint_import(self) -> None:
        from api.index import app as vercel_app

        client = vercel_app.test_client()
        r = client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
