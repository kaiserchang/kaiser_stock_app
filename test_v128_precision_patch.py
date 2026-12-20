#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kaiser 北極星 v12.8 單元驗證測試：
驗證 P0 藥華藥/信邦條款（季線5日斜率 >= -0.05 始准健康主升段解封）、
P1 5日累計漲幅 (ret_5d) 與過熱快閃禁留倉標記、
P1 盤前預期回測甜價帶自動估算（限 B-1 優先池 / 蓄力觀察池）、
P2 在手庫存「收站POC鐵底」vs「收貼POC溫水區」(-0.3%) 語意精準化，
以及 38 欄 (Pro) / 34 欄 (OSS) 100% Schema 相容性。
"""
import re
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
import analysis_engine as ae


class TestV128PrecisionPatch(unittest.TestCase):
    def test_01_v128_constants(self):
        self.assertEqual(ae.MAIN_UPTREND_MIN_MA60_SLOPE, -0.05)
        self.assertEqual(ae.RET_5D_APPEND_MIN_PCT, 15.0)
        self.assertEqual(ae.RET_5D_OVERHEAT_FLASH_PCT, 20.0)
        self.assertEqual(ae.BB_RANK_OVERHEAT_FLASH_MIN, 9.0)
        self.assertEqual(ae.INV_POC_WARM_BUFFER_PCT, 0.003)

    def test_02_p0_declining_ma60_blocks_healthy_uptrend_unlock(self):
        # 構造前期扣抵高檔 240 -> 中段壓低 -> 近 25 日穩定上爬站上 MA60（MA5 > MA10 > MA20 > MA60、乖離 <= 18%），但 MA60 5日斜率仍明顯下彎 (< -0.05)
        n = 120
        dates = pd.bdate_range("2026-06-01", periods=n)
        c = np.concatenate([
            np.full(55, 130.0),               # 早期平盤
            np.array([220.0, 220.0, 220.0, 220.0, 110.0]),  # idx=55..58 扣抵高檔拉低 5 日斜率；idx=59 單日扣抵低點 110 使今日 MA60 >= 昨 MA60 騙過 evaluate_trend_continuation
            np.full(20, 118.0),               # 整理壓低季線
            np.linspace(122.0, 140.0, 40),    # 近 40 日沿 5MA 緩升，形成 MA5>MA10>MA20>MA60 主升段多頭排列
        ])
        df = pd.DataFrame({
            "Open": c * 0.997,
            "High": c * 1.005,
            "Low": c * 0.994,
            "Close": c,
            "Volume": np.full(n, 3000.0),
            "Foreign_Buy": np.full(n, 600.0),
            "Trust_Buy": np.full(n, 300.0),
        }, index=dates)
        res = ae.KaiserTradeEngine(df, stock_code="3023", latest_only=True).run_analysis().iloc[-1]
        self.assertEqual(str(res["Signal"]), "主升段多頭排列", f"Unexpected signal: {res['Signal']}")
        self.assertLess(float(res["MA60_Slope"]), -0.05, f"Expected declining MA60 slope, got {res['MA60_Slope']}")
        self.assertLessEqual(
            int(res["Score"]), 82,
            f"Declining MA60 main uptrend must be capped <= 82 (信邦/藥華藥條款), got {int(res['Score'])}"
        )

    def test_03_p1_ret5d_append_and_overheat_flash_tag(self):
        # 構造近 5 日大漲 > +20% 的過熱股
        n = 120
        dates = pd.bdate_range("2026-06-01", periods=n)
        base = np.linspace(80.0, 100.0, n - 5)
        surge = np.array([105.0, 110.0, 115.0, 119.0, 123.0])  # 5日漲幅 +23%
        c = np.concatenate([base, surge])
        v = np.concatenate([np.full(n - 5, 2500.0), [4000.0, 4500.0, 5000.0, 5500.0, 7500.0]])
        df = pd.DataFrame({
            "Open": c * 0.985,
            "High": c * 1.005,
            "Low": c * 0.982,
            "Close": c,
            "Volume": v,
            "Foreign_Buy": np.full(n, 500.0),
            "Trust_Buy": np.full(n, 200.0),
        }, index=dates)
        res = ae.KaiserTradeEngine(df, stock_code="1795", latest_only=True).run_analysis().iloc[-1]
        self.assertGreaterEqual(float(res["Ret_5D_Pct"]), 20.0)
        self.assertIn("｜5日+", str(res["Box_Structure_Tag"]))
        if int(res["Score"]) > 0:
            self.assertIn("🔥【高檔過熱・限極短快閃勿留倉】", str(res["EntryStrategy"]))

        # 對照組：平緩上漲 5日 < 15% 不應出現 ｜5日+
        c_calm = np.linspace(80.0, 100.0, n)
        df_calm = pd.DataFrame({
            "Open": c_calm * 0.997,
            "High": c_calm * 1.004,
            "Low": c_calm * 0.994,
            "Close": c_calm,
            "Volume": np.full(n, 2500.0),
            "Foreign_Buy": np.full(n, 500.0),
            "Trust_Buy": np.full(n, 200.0),
        }, index=dates)
        res_calm = ae.KaiserTradeEngine(df_calm, stock_code="2412", latest_only=True).run_analysis().iloc[-1]
        self.assertNotIn("｜5日+", str(res_calm["Box_Structure_Tag"]))

    def test_04_p1_b1_sweet_zone_and_two_way_split_discipline(self):
        # (a) 直接測 _compute_b1_sweet_zone 邊界與 tick 對齊
        lo, hi = ae._compute_b1_sweet_zone(
            close_p=125.0, ma5_p=123.2, mvwap20_p=121.0, poc_day_p=124.0, poc_40d_p=122.0, bar_low_p=123.5, bar_open_p=124.0
        )
        self.assertTrue(0 < lo < hi < 125.0, f"Invalid sweet zone: {lo}~{hi}")
        self.assertEqual((lo * 2) % 1, 0.0, "100~500 元應對齊 0.5 元 tick")
        self.assertEqual((hi * 2) % 1, 0.0, "100~500 元應對齊 0.5 元 tick")

        # 無錨點落入近端支撐窗時應退回 -2.5% ~ -1.0% 標準溫和回測帶
        lo_fb, hi_fb = ae._compute_b1_sweet_zone(close_p=80.0, ma5_p=65.0, mvwap20_p=60.0)
        self.assertTrue(77.0 <= lo_fb < hi_fb < 80.0, f"Unexpected fallback zone: {lo_fb}~{hi_fb}")

        # (b) B-1 優先池應印出 🎯建議B-1甜價帶
        n = 120
        dates = pd.bdate_range("2026-06-01", periods=n)
        c = np.linspace(75.0, 125.0, n)
        df_b1 = pd.DataFrame({
            "Open": c * 0.996, "High": c * 1.006, "Low": c * 0.993, "Close": c,
            "Volume": np.full(n, 3500.0), "Foreign_Buy": np.full(n, 600.0), "Trust_Buy": np.full(n, 300.0),
        }, index=dates)
        res_b1 = ae.KaiserTradeEngine(df_b1, stock_code="2412", latest_only=True).run_analysis().iloc[-1]
        self.assertIn("[🎯B-1優先池]", str(res_b1["Trade_Mode_Tag"]))
        m = re.search(r"🎯建議B-1甜價帶：([0-9.]+)~([0-9.]+)", str(res_b1["EntryStrategy"]))
        self.assertIsNotNone(m, f"Missing B-1 sweet zone in: {res_b1['EntryStrategy']}")
        self.assertLess(float(m.group(1)), float(m.group(2)))
        self.assertLess(float(m.group(2)), float(res_b1["Close"]))

        # (c) 純動能禁接刀池不應印出 🎯建議B-1甜價帶
        c_mom = np.concatenate([np.linspace(30.0, 50.0, n - 1), [54.2]])
        v_mom = np.concatenate([np.full(n - 1, 2000.0), [8500.0]])
        df_mom = pd.DataFrame({
            "Open": np.concatenate([c_mom[:-1] * 0.998, [50.4]]),
            "High": c_mom * 1.002,
            "Low": np.concatenate([c_mom[:-1] * 0.992, [50.2]]),
            "Close": c_mom,
            "Volume": v_mom,
            "Foreign_Buy": np.full(n, 800.0),
            "Trust_Buy": np.full(n, 400.0),
        }, index=dates)
        res_mom = ae.KaiserTradeEngine(df_mom, stock_code="3035", latest_only=True).run_analysis().iloc[-1]
        self.assertIn("[⚡純動能T+0・禁B-1接刀]", str(res_mom["Trade_Mode_Tag"]))
        self.assertNotIn("🎯建議B-1甜價帶", str(res_mom["EntryStrategy"]))

    def test_05_p2_pro_xray_inv_poc_semantics_and_p0_stage2_sync(self):
        if not hasattr(ae, "FubonXRayEngine"):
            self.skipTest("OSS build does not include FubonXRayEngine")

        eng = ae.FubonXRayEngine(auto_connect=False)
        eng.is_connected = False
        eng.inventory_codes = {"0052", "2377"}

        # Mock analyze_single_candidate 回傳精確 POC 與溫水區資料
        def fake_analyze(*args, **kwargs):
            row = kwargs.get("row", args[0] if args else {})
            code = str(row.get("代碼", "")) if isinstance(row, dict) else str(row)
            if code == "0052":
                # 收盤 50.35 < POC 50.45（-0.20% 在 -0.3% 溫水緩衝帶內）
                return {
                    "富邦分價量表與POC": "🎯 POC 50.45元｜溫水區佔68% (收貼POC溫水區/+15分)",
                    "富邦5分K紫線與早盤基因": "🟡 紫線站穩52%｜日內圍繞紫線震盪 (0分)",
                    "千張大戶集保與60日法人": "➖ 千張大戶持平(+0.00%)｜60日法人中性 (0分)",
                    "當沖資格與處置五檔狀態": "📌【在手庫存】✅ 可當沖",
                    "Fubon_XRay_Score_Adj": 0,
                    "Revoke_DayTrade": False,
                    "Upgrade_Dual_Mode": False,
                    "POC_Price": 50.45,
                    "VWAP_Hold_Ratio_Pct": 52.0,
                }
            if code == "2377":
                # 收盤 138.50 >= POC 138.00（實質收站）
                return {
                    "富邦分價量表與POC": "🎯 POC 138.00元｜溫水區佔70% (收站最大量峰鐵底/+15分)",
                    "富邦5分K紫線與早盤基因": "🟡 紫線站穩55%｜日內圍繞紫線震盪 (0分)",
                    "千張大戶集保與60日法人": "➖ 千張大戶持平(+0.00%)｜60日法人中性 (0分)",
                    "當沖資格與處置五檔狀態": "📌【在手庫存】✅ 可當沖",
                    "Fubon_XRay_Score_Adj": 0,
                    "Revoke_DayTrade": False,
                    "Upgrade_Dual_Mode": False,
                    "POC_Price": 138.00,
                    "VWAP_Hold_Ratio_Pct": 55.0,
                }
            # 3023 信邦：主升段多頭排列但季線下彎 (-0.57)，X-Ray 強也不能破 82 分
            return {
                "富邦分價量表與POC": "🎯 POC 210.00元｜溫水區佔72% (收站最大量峰鐵底/+15分)",
                "富邦5分K紫線與早盤基因": "🟣 紫線站穩92%｜09:15黃金窗強攻 (+15分)",
                "千張大戶集保與60日法人": "📈 千張大戶週增+0.30%｜投信60日+500張 (+5分)",
                "當沖資格與處置五檔狀態": "✅ 可當沖",
                "Fubon_XRay_Score_Adj": 35,
                "Revoke_DayTrade": False,
                "Upgrade_Dual_Mode": True,
                "POC_Price": 210.00,
                "VWAP_Hold_Ratio_Pct": 92.0,
            }

        rows = [
            {
                "代碼": "0052", "名稱": "富邦科技", "收盤價": 50.35, "推薦分數": 0,
                "行情日期": "2026-12-18", "季線之上": "✅", "季線(MA60)": 48.0, "20日MVWAP": 51.2,
                "5日平均振幅%": 2.1, "外資買賣(張)": 100, "投信買賣(張)": 0,
                "最新形態": "觀望", "作戰模式與當沖適性": "➖ 觀望", "進場策略指引": "➖ 觀望",
            },
            {
                "代碼": "2377", "名稱": "微星", "收盤價": 138.50, "推薦分數": 0,
                "行情日期": "2026-12-18", "季線之上": "✅", "季線(MA60)": 130.0, "20日MVWAP": 140.0,
                "5日平均振幅%": 3.2, "外資買賣(張)": 200, "投信買賣(張)": 50,
                "最新形態": "觀望", "作戰模式與當沖適性": "➖ 觀望", "進場策略指引": "➖ 觀望",
            },
            {
                "代碼": "3023", "名稱": "信邦", "收盤價": 212.0, "推薦分數": 82,
                "行情日期": "2026-12-18", "季線之上": "✅", "季線(MA60)": 205.0, "季線5日斜率": "↘ 下彎 (-0.57)",
                "20日MVWAP": 208.0, "5日平均振幅%": 3.5, "外資買賣(張)": 300, "投信買賣(張)": 100,
                "箱型結構標籤": "⚠️ 高檔箱頂警戒區", "最新形態": "主升段多頭排列",
                "作戰模式與當沖適性": "[🎯B-1優先池] 🌊 波段",
                "進場策略指引": "趨勢蓄勢 🎯建議B-1甜價帶：207.00~210.00",
            },
        ]

        with patch.object(eng, "analyze_single_candidate", side_effect=fake_analyze):
            out = eng.apply_xray_to_results(rows, top_n_live=0)

        by_code = {r["代碼"]: r for r in out}
        # 0052: 收盤 < POC (-0.20%) -> 收貼POC溫水區
        self.assertIn("收貼POC溫水區", by_code["0052"]["進場策略指引"])
        self.assertNotIn("收站POC鐵底", by_code["0052"]["進場策略指引"])
        # 2377: 收盤 >= POC -> 收站POC鐵底
        self.assertIn("收站POC鐵底", by_code["2377"]["進場策略指引"])
        # 3023: 季線下彎 (-0.57) -> Stage 2 亦封頂 <= 82 分，且甜價帶不重複
        self.assertLessEqual(by_code["3023"]["推薦分數"], 82)
        self.assertEqual(by_code["3023"]["進場策略指引"].count("🎯建議B-1甜價帶："), 1)

    def test_06_csv_schema_column_count_unchanged(self):
        # 驗證 k_radar.py 輸出字典維持嚴格 38 欄 (Pro) 或 34 欄 (OSS)
        radar_path = Path(ae.__file__).parent / "k_radar.py"
        txt = radar_path.read_text(encoding="utf-8")
        is_pro = hasattr(ae, "FubonXRayEngine")
        m = re.search(r"return \{\s*'代碼': stock_id,(.*?)\n\s*\}", txt, re.S)
        self.assertIsNotNone(m, "Could not locate row dict in k_radar.py")
        keys = re.findall(r"'([^']+)':", m.group(0))
        expected = 38 if is_pro else 34
        self.assertEqual(len(keys), expected, f"Expected {expected} CSV columns, got {len(keys)}: {keys}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
