# -*- coding: utf-8 -*-
"""
Kaiser 量化交易系統 v9.2 - 核心演算法單元驗證腳本 (含博大條款)
測試任務 1.4 (黑K校準)、任務 1.7 (慢牛門檻) 與任務 1.12 (博大條款)
"""
import sys, os
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

from analysis_engine import KaiserTradeEngine
import pandas as pd
import numpy as np

def test_bearish_calibration():
    # 測試 1: 實體跌幅 >= 1.5% 真正黑K吞噬
    dates = pd.date_range('2026-09-01', periods=5, freq='D')
    df1 = pd.DataFrame({
        'Open': [100.0, 100.0, 100.0, 100.0, 103.0],
        'High': [101.0, 101.0, 101.0, 102.5, 103.5],
        'Low': [99.0, 99.0, 99.0, 99.5, 99.0],
        'Close': [100.0, 100.0, 100.0, 102.0, 99.5], # 跌幅 2.45% (>= 1.5%)
        'Volume': [1000000, 1000000, 1000000, 1000000, 2000000]
    }, index=dates)
    engine1 = KaiserTradeEngine(df1, stock_code='9999')
    is_bearish = engine1.is_bearish_engulfing(4)
    assert is_bearish == True, f"實體跌幅 >= 1.5% 應判定為黑K吞噬，實際為 {is_bearish}"
    print("✅ 測試 1 通過: 實體黑K吞噬 (跌幅 >= 1.5%) 準確判定為出貨警戒 (-60分)")

    # 測試 2: 窄幅微型黑K (跌幅 < 1.5%) 不應誤殺
    df2 = pd.DataFrame({
        'Open': [100.0, 100.0, 100.0, 100.0, 102.0],
        'High': [101.0, 101.0, 101.0, 102.2, 102.2],
        'Low': [99.0, 99.0, 99.0, 99.8, 101.0],
        'Close': [100.0, 100.0, 100.0, 102.0, 101.2], # 跌幅僅 0.78% (< 1.5%)
        'Volume': [1000000, 1000000, 1000000, 1000000, 900000]
    }, index=dates)
    engine2 = KaiserTradeEngine(df2, stock_code='9999')
    is_bearish2 = engine2.is_bearish_engulfing(4)
    assert is_bearish2 == False, f"微型黑K (跌幅 < 1.5%) 不應誤殺為黑K吞噬，實際為 {is_bearish2}"
    print("✅ 測試 2 通過: 窄幅微型黑K (跌幅 < 1.5%) 準確校準為內困整理 (-15分，不誤殺)")

def test_tier1_dynamic_attack_k():
    # 測試 3: 權值慢牛 (如中華電) 漲幅 1.3% 帶量即判定為攻擊K
    dates = pd.date_range('2026-08-01', periods=25, freq='D')
    closes = [120.0] * 24 + [121.6] # 漲幅 1.33% (>= 1.2%)
    opens = [120.0] * 24 + [120.0]
    highs = [120.5] * 24 + [121.8]
    lows = [119.5] * 24 + [120.0]
    volumes = [5000000] * 24 + [7000000] # 放量 1.4倍 (>= 1.15倍)
    df3 = pd.DataFrame({
        'Open': opens, 'High': highs, 'Low': lows, 'Close': closes, 'Volume': volumes
    }, index=dates)
    # 中華電 2412 為 TW50 成分股，自動識別為 Tier 1
    engine3 = KaiserTradeEngine(df3, stock_code='2412', stock_name='中華電')
    is_atk = engine3.is_attack_k(24)
    assert is_atk == True, f"Tier 1 權值股漲幅 >= 1.2% 帶量應觸發攻擊K，實際為 {is_atk}"
    print("✅ 測試 3 通過: 權值慢牛 (中華電 1.3% 帶量) 成功觸發攻擊K表態 (100分，新起漲先鋒)")


def test_etf_identification_and_tiering():
    # 測試 4: ETF 身分自動識別與流動性分級
    # 0053 元大電子 (低量)
    df_53 = pd.DataFrame({
        'Open': [250.0]*20, 'High': [252.0]*20, 'Low': [249.0]*20, 'Close': [251.0]*20,
        'Volume': [50000]*20
    })
    engine_53 = KaiserTradeEngine(df_53, stock_code='0053', stock_name='元大電子')
    assert engine_53.market_tier == 'Tier 2 (主題/低量ETF)', f'0053 應為 Tier 2 (主題/低量ETF)，實際為 {engine_53.market_tier}'
    assert '低流動性' in engine_53.execution_guide, '0053 應標註低流動性ETF防滑價'
    assert '📦 ETF受益憑證' in engine_53.etf_tag, '0053 應具備 ETF 標籤'
    print('✅ 測試 4 通過: 0053 元大電子 自動識別為 [ETF] 且精準歸類為 Tier 2 (低流動性防滑價)')

    # 0050 元大台灣50 (高量)
    df_50 = pd.DataFrame({
        'Open': [180.0]*20, 'High': [182.0]*20, 'Low': [179.0]*20, 'Close': [181.0]*20,
        'Volume': [15000000]*20
    })
    engine_50 = KaiserTradeEngine(df_50, stock_code='0050', stock_name='元大台灣50')
    assert engine_50.market_tier == 'Tier 1 (大盤/高息ETF)', f'0050 應為 Tier 1 (大盤/高息ETF)，實際為 {engine_50.market_tier}'
    assert '軌道 A' in engine_50.execution_guide, '0050 應適用軌道 A 大盤指數型ETF波段'
    assert '📦 ETF受益憑證' in engine_50.etf_tag, '0050 應具備 ETF 標籤'
    print('✅ 測試 5 通過: 0050 元大台灣50 自動識別為 [ETF] 且精準歸類為 Tier 1 (大盤指數型ETF波段)')


def test_boda_liquidity_rule():
    # 測試 6: 【博大條款】單日脈衝放量但 5日均量不足 1500 張或均額 < 1.5 億，一票否決推薦分數歸零
    dates = pd.date_range('2026-09-01', periods=25, freq='D')
    # 平日每天只有 300 張 (300,000 股)，第 25 天突然放量至 1500 張 (1,500,000 股)
    # 5MAV = (300*4 + 1500)/5 = 540 張 < 1500 張！
    # 股價 140 元，成交金額 = 140 * 1500 * 1000 = 2.1 億，但 5日均額 = (0.42*4 + 2.1)/5 = 0.756 億 < 1.5 億！
    vols = [300000] * 24 + [1500000]
    closes = [135.0] * 23 + [136.0, 142.0] # 突破
    opens = [135.0] * 24 + [137.0]
    highs = [136.0] * 24 + [143.0]
    lows = [134.0] * 24 + [136.5]
    df_boda = pd.DataFrame({
        'Open': opens, 'High': highs, 'Low': lows, 'Close': closes, 'Volume': vols
    }, index=dates)
    engine_boda = KaiserTradeEngine(df_boda, stock_code='8109', stock_name='博大')
    res_boda = engine_boda.run_analysis()
    score_boda = res_boda['RecommendationScore'].iloc[-1]
    assert score_boda == 0, f'博大條款應使推薦分數歸零，實際為 {score_boda}'
    print('✅ 測試 6 通過: 【博大條款】冷門中小型股平日量縮 (5MAV < 1500張 或 5日均額 < 1.5億) 準確一票否決歸零 (0分，分流至警戒名單)')



def test_v109_three_dimensional_supply_and_pullback():
    # 測試 7 & 8: 萬海 (2615) 30天前有 134.5 元天量山頭 (9萬張)，中間深跌至 110 元 (-18% >= 8%)
    # Day 38 (模擬逼近山頭): 實體紅K漲至 125.5 元 (距前高 134.5 元約 7.17% <= 8.0%) -> 應觸發「挑戰前高 (上方具歷史套牢反壓)」，分數漸進折價封頂 <= 80 分
    # Day 39 (模擬 10/14 衝高受阻): 開 123 衝高 129.5 被砸回 125.0 (上影線 4.5 元 = 3.6% >= 2.5%，且長於實體 2 元) -> 應觸發「衝高受阻 (長上影線反壓)」，分數 0 分！
    dates = pd.date_range('2026-08-01', periods=40, freq='D')
    closes = [100.0] * 10 + [130.0] + [112.0] * 27 + [125.5, 125.0]
    highs  = [101.0] * 10 + [134.5] + [113.0] * 27 + [126.0, 129.5]
    lows   = [99.0]  * 10 + [125.0] + [110.0] * 27 + [120.0, 121.5]
    opens  = [100.0] * 10 + [126.0] + [112.0] * 27 + [120.5, 123.0]
    volumes = [2000000] * 10 + [89880000] + [15000000] * 27 + [34000000, 33149000]

    df_wh = pd.DataFrame({
        'Open': opens, 'High': highs, 'Low': lows, 'Close': closes, 'Volume': volumes
    }, index=dates)

    engine_wh = KaiserTradeEngine(df_wh, stock_code='2615')
    res_wh = engine_wh.run_analysis()

    # 驗證 Day 38 (逼近歷史山頭但無長上影線)
    sig_38 = res_wh['Signal'].iloc[38]
    sc_38 = res_wh['RecommendationScore'].iloc[38]
    sup_38 = res_wh['Supply_Status'].iloc[38]
    strat_38 = res_wh['EntryStrategy'].iloc[38]
    assert sig_38 == "挑戰前高 (上方具歷史套牢反壓)", f"Day 38 型態應為挑戰前高，實際為 {sig_38}"
    assert 0 < sc_38 <= 80, f"Day 38 分數應漸進折價並封頂 80 分，實際為 {sc_38}"
    assert "逼近前波天量套牢區" in sup_38, f"Day 38 籌碼狀態應為逼近套牢區，實際為 {sup_38}"
    assert "嚴禁早盤追高" in strat_38, f"Day 38 指引應警告嚴禁早盤追高，實際為 {strat_38}"
    print(f"✅ 測試 7 通過: 【萬海逼近山頭情境】精準識別『{sig_38}』，分數折價為 {sc_38} 分 (封頂80不進TOP3)，指引『{strat_38}』")

    # 驗證 Day 39 (衝撞山頭留 4.5 元長上影線避雷針)
    sig_39 = res_wh['Signal'].iloc[39]
    sc_39 = res_wh['RecommendationScore'].iloc[39]
    sup_39 = res_wh['Supply_Status'].iloc[39]
    strat_39 = res_wh['EntryStrategy'].iloc[39]
    assert sig_39 == "衝高受阻 (長上影線反壓)", f"Day 39 型態應為衝高受阻，實際為 {sig_39}"
    assert sc_39 == 0, f"Day 39 留長上影線避雷針分數應為 0，實際為 {sc_39}"
    assert "衝撞前波天量天花板受阻" in sup_39, f"Day 39 籌碼狀態應為衝撞受阻，實際為 {sup_39}"
    assert "觀望禁止追價" in strat_39, f"Day 39 指引應為觀望禁止追價，實際為 {strat_39}"
    print(f"✅ 測試 8 通過: 【萬海 10/14 避雷針受阻情境】精準識別『{sig_39}』，分數 {sc_39} 分，指引『{strat_39}』，語意 100% 同步！")

    # 測試 9: 和碩 (4938) 昨日 (Day 38) 剛從 92 元大底爆量 7.6 萬張突破至 102.5 元，今日 (Day 39) 量縮回測 100.0 元頸線
    # 應受 PEAK_MIN_AGE_DAYS = 6 保護，絕不誤判為歷史天量天花板，且精準識別為「多頭蓄勢 (突破後回測支撐)」與「✅ 籌碼換手良性」！
    closes_pg = [92.0] * 38 + [102.5, 100.0]
    highs_pg  = [93.0] * 38 + [103.0, 103.0]
    lows_pg   = [91.0] * 38 + [92.0,  99.3]
    opens_pg  = [92.0] * 38 + [92.5,  102.0]
    vols_pg   = [12000000] * 38 + [76122000, 24167000]

    df_pg = pd.DataFrame({
        'Open': opens_pg, 'High': highs_pg, 'Low': lows_pg, 'Close': closes_pg, 'Volume': vols_pg
    }, index=dates)

    engine_pg = KaiserTradeEngine(df_pg, stock_code='4938')
    res_pg = engine_pg.run_analysis()

    # 驗證 Day 38 (昨日突破第一根)
    sc_pg_38 = res_pg['RecommendationScore'].iloc[38]
    assert sc_pg_38 >= 120, f"和碩突破日應拿高分 >= 120，實際為 {sc_pg_38}"

    # 驗證 Day 39 (今日突破後第 1 天量縮回測頸線)
    has_trap_pg = bool(res_pg['Has_Hist_Trap_Peak'].iloc[39])
    sig_pg_39 = res_pg['Signal'].iloc[39]
    sup_pg_39 = res_pg['Supply_Status'].iloc[39]
    strat_pg_39 = res_pg['EntryStrategy'].iloc[39]
    sc_pg_39 = res_pg['RecommendationScore'].iloc[39]
    assert has_trap_pg == False, "和碩近 5 日剛突破，絕不可誤判為歷史套牢山頭"
    assert sig_pg_39 == "多頭蓄勢 (突破後回測支撐)", f"和碩回測日型態應為多頭蓄勢 (突破後回測支撐)，實際為 {sig_pg_39}"
    assert "✅ 籌碼換手良性" in sup_pg_39, f"和碩回測日籌碼狀態應為換手良性，實際為 {sup_pg_39}"
    assert sc_pg_39 >= 50, f"和碩回測日應保有續抱蓄勢分 >= 50，實際為 {sc_pg_39}"
    print(f"✅ 測試 9 通過: 【和碩 10/14 突破後回測保護】豁免歷史天花板誤殺！型態『{sig_pg_39}』({sc_pg_39}分)，籌碼『{sup_pg_39}』，指引『{strat_pg_39}』")

if __name__ == '__main__':
    test_v109_three_dimensional_supply_and_pullback()
    test_boda_liquidity_rule()
    test_etf_identification_and_tiering()
    test_bearish_calibration()
    test_tier1_dynamic_attack_k()
    print("🎉 全部單元測試驗證通過！")
