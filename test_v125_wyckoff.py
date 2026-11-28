#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kaiser 北極星掃描雷達 v12.5 全量回歸與威科夫五大模組自動化單元測試
"""
import sys
import os
import unittest
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analysis_engine as ae


def make_base_df(n=120, base_price=50.0, vol=2000000):
    dates = pd.date_range("2026-05-01", periods=n, freq="B")
    rng = np.random.default_rng(42)
    closes = np.full(n, base_price, dtype=float)
    opens = closes * 0.998
    highs = closes * 1.01
    lows = closes * 0.99
    vols = np.full(n, vol, dtype=float)
    # Gentle noise so indicators are finite
    for i in range(n):
        drift = rng.uniform(-0.004, 0.004)
        closes[i] = base_price * (1.0 + drift)
        opens[i] = closes[i] * 0.999
        highs[i] = max(opens[i], closes[i]) * 1.006
        lows[i] = min(opens[i], closes[i]) * 0.994
    df = pd.DataFrame({
        "Open": opens, "High": highs, "Low": lows, "Close": closes, "Volume": vols,
        "Foreign_Buy": np.zeros(n), "Trust_Buy": np.zeros(n), "Dealer_Buy": np.zeros(n),
    }, index=dates)
    return df


class TestV125WyckoffEngine(unittest.TestCase):
    def test_01_daily_range_poc_accuracy(self):
        df = make_base_df(60, base_price=100.0, vol=1_000_000)
        # Concentrate heavy volume around 102.0
        df.iloc[-20:, df.columns.get_loc("Open")] = 101.8
        df.iloc[-20:, df.columns.get_loc("High")] = 102.4
        df.iloc[-20:, df.columns.get_loc("Low")] = 101.6
        df.iloc[-20:, df.columns.get_loc("Close")] = 102.1
        df.iloc[-20:, df.columns.get_loc("Volume")] = 8_000_000
        poc, conc = ae._compute_daily_range_poc(
            df["High"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy(), df["Volume"].to_numpy()
        )
        self.assertTrue(101.0 <= poc <= 103.0, f"Expected POC near 102.0, got {poc}")
        self.assertGreater(conc, 40.0)

    def test_02_effort_vs_result_divergence_triggers_cap(self):
        df = make_base_df(120, base_price=50.0, vol=2_000_000)
        # Uptrend to high box position
        for i in range(60, 119):
            p = 50.0 + (i - 60) * 0.35
            df.iloc[i, df.columns.get_loc("Open")] = p * 0.995
            df.iloc[i, df.columns.get_loc("Close")] = p
            df.iloc[i, df.columns.get_loc("High")] = p * 1.008
            df.iloc[i, df.columns.get_loc("Low")] = p * 0.992
            df.iloc[i, df.columns.get_loc("Foreign_Buy")] = 500_000
        # Last bar: huge volume (3x 20d avg), very narrow body (doji/stagnation)
        p_last = df.iloc[-2]["Close"]
        df.iloc[-1, df.columns.get_loc("Open")] = p_last
        df.iloc[-1, df.columns.get_loc("Close")] = p_last * 1.002
        df.iloc[-1, df.columns.get_loc("High")] = p_last * 1.045
        df.iloc[-1, df.columns.get_loc("Low")] = p_last * 0.985
        df.iloc[-1, df.columns.get_loc("Volume")] = 7_500_000
        eng = ae.KaiserTradeEngine(df, stock_code="2303", stock_name="測試滯漲", latest_only=True)
        res = eng.run_analysis().iloc[-1]
        self.assertTrue(bool(res["Is_Wyckoff_Effort_Divergence"]))
        self.assertLessEqual(int(res["RecommendationScore"]), ae.WYCKOFF_EFFORT_CAP)
        self.assertIn("努力與結果背離", str(res["EntryStrategy"]))

    def test_03_utad_false_breakout_triggers_cap(self):
        df = make_base_df(120, base_price=60.0, vol=2_000_000)
        # Bar -2 breaks above 40D box high
        box_h = float(df["High"].iloc[-45:-4].max())
        df.iloc[-2, df.columns.get_loc("Open")] = box_h * 0.995
        df.iloc[-2, df.columns.get_loc("High")] = box_h * 1.035
        df.iloc[-2, df.columns.get_loc("Low")] = box_h * 0.99
        df.iloc[-2, df.columns.get_loc("Close")] = box_h * 1.02
        df.iloc[-2, df.columns.get_loc("Volume")] = 5_000_000
        # Bar -1 slams back inside box with long black body
        df.iloc[-1, df.columns.get_loc("Open")] = box_h * 1.015
        df.iloc[-1, df.columns.get_loc("High")] = box_h * 1.018
        df.iloc[-1, df.columns.get_loc("Low")] = box_h * 0.975
        df.iloc[-1, df.columns.get_loc("Close")] = box_h * 0.980
        df.iloc[-1, df.columns.get_loc("Volume")] = 4_800_000
        eng = ae.KaiserTradeEngine(df, stock_code="3008", stock_name="測試UTAD", latest_only=True)
        res = eng.run_analysis().iloc[-1]
        self.assertTrue(bool(res["Is_Wyckoff_UTAD"]))
        self.assertLessEqual(int(res["RecommendationScore"]), ae.WYCKOFF_UTAD_CAP)
        self.assertIn("UTAD", str(res["EntryStrategy"]))

    def test_04_sow_lpsy_escape_door_flag(self):
        df = make_base_df(120, base_price=80.0, vol=3_000_000)
        # Bar -3: SOW breakdown below 20D low with heavy volume
        low20 = float(df["Low"].iloc[-25:-4].min())
        df.iloc[-3, df.columns.get_loc("Open")] = low20 * 1.005
        df.iloc[-3, df.columns.get_loc("High")] = low20 * 1.008
        df.iloc[-3, df.columns.get_loc("Low")] = low20 * 0.945
        df.iloc[-3, df.columns.get_loc("Close")] = low20 * 0.950
        df.iloc[-3, df.columns.get_loc("Volume")] = 7_000_000
        # Bar -2: stay low
        df.iloc[-2, df.columns.get_loc("Open")] = low20 * 0.950
        df.iloc[-2, df.columns.get_loc("Close")] = low20 * 0.948
        df.iloc[-2, df.columns.get_loc("High")] = low20 * 0.955
        df.iloc[-2, df.columns.get_loc("Low")] = low20 * 0.940
        df.iloc[-2, df.columns.get_loc("Volume")] = 2_000_000
        # Bar -1: LPSY ultra-low volume weak bounce still below ice level
        df.iloc[-1, df.columns.get_loc("Open")] = low20 * 0.950
        df.iloc[-1, df.columns.get_loc("Close")] = low20 * 0.962
        df.iloc[-1, df.columns.get_loc("High")] = low20 * 0.968
        df.iloc[-1, df.columns.get_loc("Low")] = low20 * 0.948
        df.iloc[-1, df.columns.get_loc("Volume")] = 1_100_000
        eng = ae.KaiserTradeEngine(df, stock_code="3702", stock_name="測試LPSY", latest_only=True)
        res = eng.run_analysis().iloc[-1]
        self.assertTrue(bool(res["Is_Wyckoff_SOW_LPSY"]))
        self.assertIn("LPSY", str(res["EntryStrategy"]))

    def test_05_spring_golden_pit_detection(self):
        df = make_base_df(120, base_price=50.0, vol=2_000_000)
        b_low = float(df["Low"].iloc[-40:-3].min())
        # Last bar pierces below b_low by 3% with heavy vol & long lower shadow, closes back inside box
        df.iloc[-1, df.columns.get_loc("Open")] = b_low * 0.995
        df.iloc[-1, df.columns.get_loc("Low")] = b_low * 0.970
        df.iloc[-1, df.columns.get_loc("High")] = b_low * 1.022
        df.iloc[-1, df.columns.get_loc("Close")] = b_low * 1.018
        df.iloc[-1, df.columns.get_loc("Volume")] = 4_200_000
        df.iloc[-1, df.columns.get_loc("Foreign_Buy")] = 800_000
        eng = ae.KaiserTradeEngine(df, stock_code="2610", stock_name="測試Spring", latest_only=True)
        res = eng.run_analysis().iloc[-1]
        self.assertTrue(bool(res["Is_Wyckoff_Spring"]))
        self.assertIn("Spring黃金坑", str(res["EntryStrategy"]))

    def test_06_cause_days_and_lock_markup(self):
        df = make_base_df(120, base_price=40.0, vol=2_000_000)
        # Build 25 days flat consolidation + gentle uptrend with inst lock
        for i in range(90, 120):
            p = 40.0 + (i - 90) * 0.08
            df.iloc[i, df.columns.get_loc("Open")] = p * 0.998
            df.iloc[i, df.columns.get_loc("Close")] = p
            df.iloc[i, df.columns.get_loc("High")] = p * 1.005
            df.iloc[i, df.columns.get_loc("Low")] = p * 0.995
            df.iloc[i, df.columns.get_loc("Volume")] = 1_500_000
            df.iloc[i, df.columns.get_loc("Foreign_Buy")] = 600_000
        eng = ae.KaiserTradeEngine(df, stock_code="2891", stock_name="測試鎖倉", latest_only=True)
        res = eng.run_analysis().iloc[-1]
        self.assertGreaterEqual(int(res["Wyckoff_Cause_Days"]), 15)
        self.assertTrue(bool(res["Is_Wyckoff_Lock_Markup"]))
        self.assertIn("鎖倉拉升續抱", str(res["EntryStrategy"]))

    def test_07_toggle_off_reverts_cleanly_to_v124(self):
        df = make_base_df(120, base_price=50.0, vol=2_000_000)
        old_flag = ae.ENABLE_WYCKOFF_ENGINE
        try:
            ae.ENABLE_WYCKOFF_ENGINE = False
            eng = ae.KaiserTradeEngine(df, stock_code="2330", stock_name="測試開關", latest_only=True)
            res = eng.run_analysis().iloc[-1]
            self.assertNotIn("v12.5", str(res["EntryStrategy"]))
        finally:
            ae.ENABLE_WYCKOFF_ENGINE = old_flag

    def test_08_pro_fubon_40d_poc_mock_and_429_fallback(self):
        if not hasattr(ae, "FubonXRayEngine"):
            self.skipTest("OSS build does not include FubonXRayEngine")
        xr = ae.FubonXRayEngine(auto_connect=False, enable_fubon_40d_poc=True)
        xr.is_connected = True

        # Mock healthy Fubon 60m historical candles
        class _MockHist:
            def candles(self, symbol, **kwargs):
                return {"data": [{"open": 100, "high": 102, "low": 99, "close": 101, "volume": 500} for _ in range(30)]}

        class _MockRest:
            historical = _MockHist()

        xr.rest_stock = _MockRest()
        xr.xray_cache.pop("POC40D_2330", None)
        out_ok = xr._fetch_fubon_40d_range_poc("2330", fallback_poc=100.0)
        self.assertEqual(out_ok["source"], "富邦60分K")
        self.assertTrue(99.0 <= out_ok["range_poc_40d"] <= 102.0)

        # Mock HTTP 429 rate limit -> graceful fallback to Scheme A
        class _MockHist429:
            def candles(self, symbol, **kwargs):
                raise RuntimeError("429 Rate limit exceeded")

        class _MockRest429:
            historical = _MockHist429()

        xr.rest_stock = _MockRest429()
        xr.xray_cache.pop("POC40D_2317", None)
        out_fb = xr._fetch_fubon_40d_range_poc("2317", fallback_poc=188.5)
        self.assertEqual(out_fb["source"], "日K近似(降級)")
        self.assertEqual(out_fb["range_poc_40d"], 188.5)


    def test_09_v1251_no_cause_and_etf_lpsy_and_no_perf_warning(self):
        import warnings
        dates = pd.bdate_range("2026-07-01", periods=90)
        df = pd.DataFrame({
            "Open": np.full(90, 100.0),
            "High": np.full(90, 101.0),
            "Low": np.full(90, 99.0),
            "Close": np.full(90, 100.0),
            "Volume": np.full(90, 1000000.0),
            "Foreign_Buy": np.zeros(90),
            "Trust_Buy": np.zeros(90),
            "Dealer_Buy": np.zeros(90),
        }, index=dates)
        # 驗證不觸發 Pandas PerformanceWarning
        with warnings.catch_warnings(record=True) as wlist:
            warnings.simplefilter("always", pd.errors.PerformanceWarning)
            res = ae.KaiserTradeEngine(df.copy(), stock_code="2330", latest_only=True).run_analysis()
            perf_warns = [w for w in wlist if issubclass(w.category, pd.errors.PerformanceWarning)]
            self.assertEqual(len(perf_warns), 0, f"Unexpected PerformanceWarning: {perf_warns}")
        # 驗證 ETF (00xxx) 排除 LPSY 誤觸
        df_etf = df.copy()
        df_etf["Open"] = 16.0; df_etf["High"] = 16.2; df_etf["Low"] = 15.8; df_etf["Close"] = 16.0; df_etf["Volume"] = 5000000.0
        df_etf.iloc[-3, df_etf.columns.get_loc("Open")] = 16.0
        df_etf.iloc[-3, df_etf.columns.get_loc("Close")] = 15.0
        df_etf.iloc[-3, df_etf.columns.get_loc("Low")] = 14.9
        df_etf.iloc[-3, df_etf.columns.get_loc("Volume")] = 10000000.0
        df_etf.iloc[-1, df_etf.columns.get_loc("Close")] = 15.2
        df_etf.iloc[-1, df_etf.columns.get_loc("Volume")] = 2000000.0
        res_etf = ae.KaiserTradeEngine(df_etf, stock_code="00643", latest_only=True).run_analysis().iloc[-1]
        self.assertFalse(bool(res_etf["Is_Wyckoff_SOW_LPSY"]))

    def test_10_apply_xray_to_results_e2e(self):
        if not hasattr(ae, "FubonXRayEngine"):
            self.skipTest("OSS build without FubonXRayEngine")
        eng = ae.FubonXRayEngine(auto_connect=False)
        eng.is_connected = True
        eng.enable_fubon_40d_poc = True
        eng.analyze_single_candidate = lambda r, df_daily=None, allow_live_api=False: {
            "POC_Price": 100.0,
            "VWAP_Hold_Ratio_Pct": 72.0,
            "Fubon_XRay_Score_Adj": 0,
            "Revoke_DayTrade": False,
            "Upgrade_Dual_Mode": False,
            "富邦分價量表與POC": "🎯 POC 100.00元",
            "富邦5分K紫線與早盤基因": "🟣 紫線站穩72%",
            "千張大戶集保與60日法人": "➖ 中性",
            "當沖資格與處置五檔狀態": "✅ 可當沖 [實盤API]",
        }
        eng._fetch_fubon_40d_range_poc = lambda code, fallback_poc=0.0: {
            "range_poc_40d": 98.5,
            "conc_pct": 42.0,
            "source": "富邦60分K",
        }
        recs = [{
            "代碼": "2330",
            "名稱": "台積電",
            "收盤價": 102.0,
            "推薦分數": 120,
            "行情日期": "2026-11-27",
            "5日平均振幅%": 2.8,
            "作戰模式與當沖適性": "☯️ 波段當沖雙棲",
            "進場策略指引": "測試策略",
            "季線(MA60)": 95.0,
            "季線之上": "✅",
        }]
        out = eng.apply_xray_to_results(recs, top_n_live=5)
        self.assertEqual(len(out), 1)
        self.assertIn("40D區間POC 98.50元(富邦60m)", out[0]["富邦分價量表與POC"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
