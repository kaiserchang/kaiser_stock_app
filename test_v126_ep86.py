#!/usr/bin/env python3
import unittest
import warnings
import numpy as np
import pandas as pd
import analysis_engine as ae


def make_df(n=260, base=100.0, vol=1_000_000.0):
    dates = pd.bdate_range("2025-10-01", periods=n)
    return pd.DataFrame({
        "Open": np.full(n, base, dtype=float),
        "High": np.full(n, base * 1.01, dtype=float),
        "Low": np.full(n, base * 0.99, dtype=float),
        "Close": np.full(n, base, dtype=float),
        "Volume": np.full(n, vol, dtype=float),
        "Foreign_Buy": np.zeros(n, dtype=float),
        "Trust_Buy": np.zeros(n, dtype=float),
        "Dealer_Buy": np.zeros(n, dtype=float),
    }, index=dates)


class TestV126EP86(unittest.TestCase):
    def test_01_bb_squeeze_and_box_tag_embedded(self):
        df = make_df(160, base=100.0, vol=2_000_000.0)
        # First 100 bars volatile, last 60 bars tight squeeze
        for i in range(100):
            swing = 4.0 if i % 2 == 0 else -4.0
            df.iloc[i, df.columns.get_loc("Close")] = 100.0 + swing
            df.iloc[i, df.columns.get_loc("High")] = 105.0 + swing
            df.iloc[i, df.columns.get_loc("Low")] = 95.0 + swing
        for i in range(100, 160):
            df.iloc[i, df.columns.get_loc("Close")] = 100.2 + (i - 100) * 0.01
            df.iloc[i, df.columns.get_loc("High")] = 100.6 + (i - 100) * 0.01
            df.iloc[i, df.columns.get_loc("Low")] = 99.8 + (i - 100) * 0.01
        with warnings.catch_warnings(record=True) as wl:
            warnings.simplefilter("always", pd.errors.PerformanceWarning)
            res = ae.KaiserTradeEngine(df, stock_code="2330", latest_only=True).run_analysis().iloc[-1]
            perf_w = [w for w in wl if issubclass(w.category, pd.errors.PerformanceWarning)]
            self.assertEqual(len(perf_w), 0, f"Unexpected PerformanceWarning: {perf_w}")
        self.assertEqual(res["BB_State"], "壓縮蓄勢")
        self.assertIn("布林", str(res["Box_Structure_Tag"]))
        self.assertIn("KD(", str(res["Box_Structure_Tag"]))

    def test_02_floor_buy_signal_triggers_on_core_etf(self):
        df = make_df(260, base=100.0, vol=5_000_000.0)
        # Gentle random walk then sharp non-limit-down drop (-6%) with 2.5x volume
        rng = np.random.default_rng(7)
        c = 100.0 + np.cumsum(rng.normal(0, 0.5, 259))
        for i in range(259):
            df.iloc[i, df.columns.get_loc("Open")] = c[i]
            df.iloc[i, df.columns.get_loc("Close")] = c[i]
            df.iloc[i, df.columns.get_loc("High")] = c[i] * 1.008
            df.iloc[i, df.columns.get_loc("Low")] = c[i] * 0.992
        last_c = c[-1] * 0.935  # -6.5% (not limit down)
        df.iloc[-1, df.columns.get_loc("Open")] = c[-1] * 0.98
        df.iloc[-1, df.columns.get_loc("Close")] = last_c
        df.iloc[-1, df.columns.get_loc("High")] = c[-1] * 0.985
        df.iloc[-1, df.columns.get_loc("Low")] = last_c * 0.99
        df.iloc[-1, df.columns.get_loc("Volume")] = 15_000_000.0
        res = ae.KaiserTradeEngine(df, stock_code="0050", latest_only=True).run_analysis().iloc[-1]
        self.assertTrue(bool(res["Floor_Buy_Signal"]))
        self.assertIn("EP86地板爆量抄底", str(res["EntryStrategy"]))

    def test_03_ep86_tofu_fake_foreign_triggers(self):
        df = make_df(120, base=50.0, vol=5_000_000.0)
        # Sudden foreign buy + trust co-buy + +4% surge
        df.iloc[-1, df.columns.get_loc("Open")] = 50.0
        df.iloc[-1, df.columns.get_loc("Close")] = 52.0
        df.iloc[-1, df.columns.get_loc("High")] = 52.3
        df.iloc[-1, df.columns.get_loc("Low")] = 49.9
        df.iloc[-1, df.columns.get_loc("Foreign_Buy")] = 800_000.0  # 800 lots
        df.iloc[-1, df.columns.get_loc("Trust_Buy")] = 300_000.0    # 300 lots
        res = ae.KaiserTradeEngine(df, stock_code="2610", latest_only=True).run_analysis().iloc[-1]
        self.assertTrue(bool(res["Is_Fake_Foreign_DayTrade"]))
        self.assertIn("假外資吃豆腐", str(res["Inst_Purity_Tag"]))

    def test_04_kd_overbought_vs_dull_distinction(self):
        # Continuous uptrend to trigger 3-day KD > 80 dulling
        df = make_df(120, base=50.0, vol=2_000_000.0)
        for i in range(100, 120):
            p = 50.0 + (i - 99) * 1.5
            df.iloc[i, df.columns.get_loc("Open")] = p - 0.5
            df.iloc[i, df.columns.get_loc("Close")] = p
            df.iloc[i, df.columns.get_loc("High")] = p + 0.3
            df.iloc[i, df.columns.get_loc("Low")] = p - 0.8
        res = ae.KaiserTradeEngine(df, stock_code="2303", latest_only=True).run_analysis().iloc[-1]
        self.assertEqual(res["KD_State"], "高檔鈍化")


if __name__ == "__main__":
    unittest.main()
