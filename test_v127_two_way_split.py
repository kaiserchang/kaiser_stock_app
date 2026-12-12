#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kaiser 北極星 v12.7 單元驗證測試：
驗證 230 筆實證修正案 E（破底翻兩層降權 88/115、核心 ETF 豁免、健康主升段解封 125、攻擊股低接兩刀切標籤、Pro X-Ray 同步對齊）。
"""
import unittest
import numpy as np
import pandas as pd
import analysis_engine as ae


class TestV127TwoWaySplit(unittest.TestCase):
    def test_01_constants(self):
        self.assertEqual(ae.REBOUND_BELOW_MA60_CAP_SCORE, 88)
        self.assertEqual(ae.REBOUND_ABOVE_MA60_CAP_SCORE, 115)
        self.assertEqual(ae.MAIN_UPTREND_HEALTHY_CAP_SCORE, 125)
        self.assertEqual(ae.MAIN_UPTREND_HEALTHY_BASE_BOOST, 22)

    def test_02_healthy_main_uptrend_unlocked_and_b1_tagged(self):
        # 穩定沿 5MA 上漲的健康主升段（季線乖離 ~11%、40日箱位 >90% 處高檔箱頂區，應豁免 82 分死鎖！）
        n = 120
        dates = pd.bdate_range("2026-06-01", periods=n)
        c = np.linspace(75.0, 125.0, n)
        df = pd.DataFrame({
            "Open": c * 0.996, "High": c * 1.006, "Low": c * 0.993, "Close": c,
            "Volume": np.full(n, 3500.0),
            "Foreign_Buy": np.full(n, 600.0),
            "Trust_Buy": np.full(n, 300.0),
        }, index=dates)
        res = ae.KaiserTradeEngine(df, stock_code="2412", latest_only=True).run_analysis().iloc[-1]
        sig = str(res["Signal"])
        sc = int(res["Score"])
        strat = str(res["EntryStrategy"])
        tmode = str(res["Trade_Mode_Tag"])
        self.assertEqual(sig, "主升段多頭排列", f"Unexpected signal: {sig}")
        self.assertGreater(sc, 82, f"Healthy main uptrend should be unlocked > 82, got {sc}")
        self.assertLessEqual(sc, 125, f"Healthy main uptrend cap should be <= 125, got {sc}")
        self.assertIn("[🎯B-1優先池]", tmode)
        self.assertIn("v12.7趨勢蓄勢B-1優先池", strat)

    def test_03_pure_momentum_attack_k_no_knife_catching(self):
        # 帶量長紅突破（攻擊K線）：應標記純動能 T+0 禁 B-1 接刀，移除舊版 B-1 回測 1/2 文案
        n = 120
        dates = pd.bdate_range("2026-06-01", periods=n)
        c = np.concatenate([np.linspace(30.0, 50.0, n - 1), [54.2]])
        v = np.concatenate([np.full(n - 1, 2000.0), [8500.0]])
        df = pd.DataFrame({
            "Open": np.concatenate([c[:-1] * 0.998, [50.4]]),
            "High": c * 1.002,
            "Low": np.concatenate([c[:-1] * 0.992, [50.2]]),
            "Close": c,
            "Volume": v,
            "Foreign_Buy": np.full(n, 800.0),
            "Trust_Buy": np.full(n, 400.0),
        }, index=dates)
        res = ae.KaiserTradeEngine(df, stock_code="3035", latest_only=True).run_analysis().iloc[-1]
        sig = str(res["Signal"])
        strat = str(res["EntryStrategy"])
        tmode = str(res["Trade_Mode_Tag"])
        self.assertIn("攻擊K線", sig, f"Expected 攻擊K線, got {sig}")
        self.assertIn("[⚡純動能T+0・禁B-1接刀]", tmode)
        self.assertNotIn("B-1回測發動K 1/2", strat)
        self.assertTrue("禁接刀" in strat or "嚴禁轉B-1接刀" in strat, f"Missing no-knife warning: {strat}")

    def test_04_below_ma60_rebound_capped_88_and_etf_exempt(self):
        # 季線下且月線下破底翻（站回5MA但未過20MA、量比約1.1x）：非 ETF 強制封頂 <= 88；核心 ETF 0050 豁免
        n = 120
        dates = pd.bdate_range("2026-06-01", periods=n)
        c = np.concatenate([
            np.linspace(100.0, 112.0, 70),
            np.linspace(111.0, 82.0, 48),
            [80.5, 84.5],
        ])
        v = np.concatenate([np.full(n - 1, 2500.0), [2800.0]])
        df = pd.DataFrame({
            "Open": np.concatenate([c[:-1] * 1.004, [80.8]]),
            "High": c * 1.003,
            "Low": np.concatenate([c[:-1] * 0.99, [80.4]]),
            "Close": c,
            "Volume": v,
            "Foreign_Buy": np.concatenate([np.full(n - 4, -300.0), [800.0, 900.0, 1200.0, 2500.0]]),
            "Trust_Buy": np.concatenate([np.full(n - 4, -100.0), [300.0, 400.0, 500.0, 800.0]]),
        }, index=dates)
        res_stk = ae.KaiserTradeEngine(df, stock_code="2379", latest_only=True).run_analysis().iloc[-1]
        self.assertEqual(str(res_stk["Signal"]), "破底翻強攻 (主流轉折起漲)")
        self.assertLessEqual(int(res_stk["Score"]), 88, f"Below-MA60 non-ETF rebound must be <= 88, got {int(res_stk['Score'])}")
        self.assertIn("[⚡純動能T+0・禁B-1接刀]", str(res_stk["Trade_Mode_Tag"]))
        self.assertIn("v12.7破底翻降權禁接刀", str(res_stk["EntryStrategy"]))

        res_etf = ae.KaiserTradeEngine(df, stock_code="0050", latest_only=True).run_analysis().iloc[-1]
        self.assertEqual(str(res_etf["Signal"]), "破底翻強攻 (主流轉折起漲)")
        self.assertGreater(int(res_etf["Score"]), 88, f"Core ETF 0050 must be exempt from 88 cap, got {int(res_etf['Score'])}")

    def test_05_pro_xray_postprocessing_alignment(self):
        if not hasattr(ae, "FubonXRayEngine"):
            self.skipTest("OSS build does not include FubonXRayEngine")
        with open(ae.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("REBOUND_BELOW_MA60_CAP_SCORE", src)
        self.assertIn("REBOUND_ABOVE_MA60_CAP_SCORE", src)
        self.assertIn("MAIN_UPTREND_HEALTHY_CAP_SCORE", src)
        self.assertIn("_is_healthy_main_up_xr", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
