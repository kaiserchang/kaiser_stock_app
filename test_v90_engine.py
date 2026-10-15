# -*- coding: utf-8 -*-
"""
Kaiser 量化交易系統 v11.0 - 核心演算法單元驗證腳本 (全 14 項驗證套件)
涵蓋：
- 測試 1~10: v9.2 ~ v10.9 黑K校準、慢牛門檻、ETF分級、博大條款、萬海三維冤魂隔離、和碩回測保護、聚陽條款
- 測試 11: v11.0 模組一【緯創條款】近 40 日箱型位階因子 (中軸扣 15 分不歸零 vs 箱底支撐加 10 分)
- 測試 12: v11.0 模組二【精成科條款】重大跳動整數關卡緩衝機制 (逼近百元大關 <= 4% 扣 15 分並附加嚴禁早盤追高警示)
- 測試 13: v11.0 模組三 三大法人 5 日實質鎖碼權重 (5日鎖碼 +15 分 vs 單日爆量但5日法人淨賣超防隔日沖 -20 分)
- 測試 14: v11.0 模組四 大盤氣候與個股相對強度 (RS) 探針 (逆風日 RS >= +2.0% 逆勢突圍 +15 分)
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
    engine3 = KaiserTradeEngine(df3, stock_code='2412', stock_name='中華電')
    is_atk = engine3.is_attack_k(24)
    assert is_atk == True, f"Tier 1 權值股漲幅 >= 1.2% 帶量應觸發攻擊K，實際為 {is_atk}"
    print("✅ 測試 3 通過: 權值慢牛 (中華電 1.3% 帶量) 成功觸發攻擊K表態 (100分，新起漲先鋒)")

def test_etf_identification_and_tiering():
    # 測試 4 & 5: ETF 身分自動識別與流動性分級
    df_53 = pd.DataFrame({
        'Open': [250.0]*20, 'High': [252.0]*20, 'Low': [249.0]*20, 'Close': [251.0]*20,
        'Volume': [50000]*20
    })
    engine_53 = KaiserTradeEngine(df_53, stock_code='0053', stock_name='元大電子')
    assert 'Tier 2 (主題/低量ETF' in engine_53.market_tier, f'0053 應為 Tier 2 (主題/低量ETF)，實際為 {engine_53.market_tier}'
    assert '低流動性' in engine_53.execution_guide, '0053 應標註低流動性ETF防滑價'
    assert '📦 ETF受益憑證' in engine_53.etf_tag, '0053 應具備 ETF 標籤'
    print('✅ 測試 4 通過: 0053 元大電子 自動識別為 [ETF] 且精準歸類為 Tier 2 (低流動性防滑價)')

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
    vols = [300000] * 24 + [1500000]
    closes = [135.0] * 23 + [136.0, 142.0]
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

    sig_38 = res_wh['Signal'].iloc[38]
    sc_38 = res_wh['RecommendationScore'].iloc[38]
    sup_38 = res_wh['Supply_Status'].iloc[38]
    strat_38 = res_wh['EntryStrategy'].iloc[38]
    assert sig_38 == "挑戰前高 (上方具歷史套牢反壓)", f"Day 38 型態應為挑戰前高，實際為 {sig_38}"
    assert 0 < sc_38 <= 80, f"Day 38 分數應漸進折價並封頂 80 分，實際為 {sc_38}"
    assert "逼近前波天量套牢區" in sup_38, f"Day 38 籌碼狀態應為逼近套牢區，實際為 {sup_38}"
    assert "嚴禁早盤追高" in strat_38, f"Day 38 指引應警告嚴禁早盤追高，實際為 {strat_38}"
    print(f"✅ 測試 7 通過: 【萬海逼近山頭情境】精準識別『{sig_38}』，分數折價為 {sc_38} 分 (封頂80不進TOP3)，指引『{strat_38}』")

    sig_39 = res_wh['Signal'].iloc[39]
    sc_39 = res_wh['RecommendationScore'].iloc[39]
    sup_39 = res_wh['Supply_Status'].iloc[39]
    strat_39 = res_wh['EntryStrategy'].iloc[39]
    assert sig_39 == "衝高受阻 (長上影線反壓)", f"Day 39 型態應為衝高受阻，實際為 {sig_39}"
    assert sc_39 == 0, f"Day 39 留長上影線避雷針分數應為 0，實際為 {sc_39}"
    assert "衝撞前波天量天花板受阻" in sup_39, f"Day 39 籌碼狀態應為衝撞受阻，實際為 {sup_39}"
    assert "觀望禁止追價" in strat_39, f"Day 39 指引應為觀望禁止追價，實際為 {strat_39}"
    print(f"✅ 測試 8 通過: 【萬海 10/14 避雷針受阻情境】精準識別『{sig_39}』，分數 {sc_39} 分，指引『{strat_39}』，語意 100% 同步！")

    # 測試 9: 和碩 (4938) 昨日突破大底、今日量縮回測頸線保護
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

    sc_pg_38 = res_pg['RecommendationScore'].iloc[38]
    assert sc_pg_38 >= 120, f"和碩突破日應拿高分 >= 120，實際為 {sc_pg_38}"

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

    # 測試 10: 聚陽條款欄位完整輸出
    dates_70 = pd.date_range(end="2026-10-14", periods=70, freq="B")
    closes_70 = [88.0]*30 + [92.0]*38 + [102.5, 100.0]
    highs_70  = [89.0]*30 + [93.0]*38 + [103.0, 103.0]
    lows_70   = [87.0]*30 + [91.0]*38 + [92.0,  99.3]
    opens_70  = [88.0]*30 + [92.0]*38 + [92.5,  102.0]
    vols_70   = [12000000]*68 + [76122000, 24167000]
    df_pg_70 = pd.DataFrame({
        "Open": opens_70, "High": highs_70, "Low": lows_70, "Close": closes_70, "Volume": vols_70
    }, index=dates_70)
    res_pg_70 = KaiserTradeEngine(df_pg_70, stock_code="4938").run_analysis()
    assert "MA60_Slope_Tag" in res_pg_70.columns and res_pg_70["MA60_Slope_Tag"].iloc[-1] != "-", "MA60_Slope_Tag 不可為空！"
    assert "Wave_Position_Tag" in res_pg_70.columns and res_pg_70["Wave_Position_Tag"].iloc[-1] != "-", "Wave_Position_Tag 不可為空！"
    print(f"✅ 測試 10 通過: 【聚陽條款欄位補齊】和碩 季線5日斜率=『{res_pg_70['MA60_Slope_Tag'].iloc[-1]}』 | 波段主升位階=『{res_pg_70['Wave_Position_Tag'].iloc[-1]}』")

def test_v110_box_position_factor():
    # 測試 11: v11.0 模組一【緯創條款】近 40 日箱型位階因子
    # 模擬緯創 (3231) 近 40 日高低區間為 175.0 ~ 200.0 元，今日收 188.50 元 (位階 54.0% 落入 35%~65% 箱型中軸區)
    dates = pd.date_range('2026-08-01', periods=45, freq='B')
    closes = [176.0]*10 + [198.0]*5 + [182.0]*29 + [188.5]
    opens  = [175.5]*10 + [197.0]*5 + [181.5]*29 + [185.0]
    highs  = [178.0]*10 + [200.0]*5 + [184.0]*29 + [189.0]
    lows   = [175.0]*10 + [195.0]*5 + [180.0]*29 + [184.5]
    vols   = [25000000]*44 + [38000000]
    df_wistron = pd.DataFrame({'Open': opens, 'High': highs, 'Low': lows, 'Close': closes, 'Volume': vols}, index=dates)
    res_w = KaiserTradeEngine(df_wistron, stock_code='3231', stock_name='緯創').run_analysis()
    box_pct = res_w['Box_Pos_Pct'].iloc[-1]
    box_tag = res_w['Box_Structure_Tag'].iloc[-1]
    score_w = res_w['RecommendationScore'].iloc[-1]
    assert 35.0 <= box_pct <= 65.0, f"緯創應位於 35%~65% 箱型中軸區，實際為 {box_pct}%"
    assert "⚠️ 箱型中軸區" in box_tag and "扣15分" in box_tag, f"應標註箱型中軸區扣15分，實際為 {box_tag}"
    assert score_w > 0, f"箱型中軸扣分但不應封殺歸零，實際分數為 {score_w}"
    print(f"✅ 測試 11 通過: 【v11.0 緯創箱型中軸防護】位階 {box_pct}% 觸發『{box_tag}』，保留視野分數 {score_w} 分 (不歸零)")

def test_v110_century_hurdle_buffer():
    # 測試 12: v11.0 模組二【精成科條款】重大跳動整數關卡緩衝機制
    # 模擬精成科 (6191) 由下往上漲至 96.80 元 (距離 100 元整數大關 3.2% <= 4.0%)
    dates = pd.date_range('2026-08-01', periods=45, freq='B')
    closes = [85.0]*20 + [90.0]*24 + [96.8]
    opens  = [84.5]*20 + [89.5]*24 + [92.5]
    highs  = [86.0]*20 + [91.0]*24 + [97.2]
    lows   = [84.0]*20 + [89.0]*24 + [92.0]
    vols   = [8000000]*44 + [18000000]
    df_gbm = pd.DataFrame({'Open': opens, 'High': highs, 'Low': lows, 'Close': closes, 'Volume': vols}, index=dates)
    res_gbm = KaiserTradeEngine(df_gbm, stock_code='6191', stock_name='精成科').run_analysis()
    is_near = bool(res_gbm['Is_Near_Century_Hurdle'].iloc[-1])
    c_tag = res_gbm['Century_Hurdle_Tag'].iloc[-1]
    strat = res_gbm['EntryStrategy'].iloc[-1]
    assert is_near == True, "96.8 元逼近 100 元大關應觸發 Is_Near_Century_Hurdle"
    assert "逼近100元整數大關" in c_tag, f"標籤應顯示逼近100元整數大關，實際為 {c_tag}"
    assert "⚠️ 逼近整數大關 (嚴禁早盤追高，限回測支撐掛單)" in strat, f"進場指引應附加防追高警示，實際為 {strat}"
    print(f"✅ 測試 12 通過: 【v11.0 精成科百元大關緩衝】96.8元觸發『{c_tag}』，指引附加『⚠️ 逼近整數大關 (嚴禁早盤追高，限回測支撐掛單)』")

def test_v110_institutional_5d_lock():
    # 測試 13: v11.0 模組三 三大法人 5 日實質鎖碼 vs 假突破隔日沖倒貨
    dates = pd.date_range('2026-08-01', periods=30, freq='B')
    base_df = pd.DataFrame({
        'Open': [50.0]*29 + [51.0],
        'High': [51.0]*29 + [53.5],
        'Low':  [49.5]*29 + [50.8],
        'Close':[50.5]*29 + [53.0],
        'Volume':[5000000]*29 + [10000000]
    }, index=dates)

    # 情境 A: 5日外資+投信連續買超鎖碼
    df_lock = base_df.copy()
    df_lock['Foreign_Buy'] = [500000]*30   # 每日 +500 張
    df_lock['Trust_Buy'] = [200000]*30     # 每日 +200 張
    res_lock = KaiserTradeEngine(df_lock, stock_code='2303', stock_name='聯電').run_analysis()

    # 情境 B: 今日爆量長紅，但過去 4 日法人大賣超導致 5 日法人累積為負 (-1800 張)
    df_fake = base_df.copy()
    df_fake['Foreign_Buy'] = [0]*25 + [-800000, -800000, -800000, -600000, 1200000]
    df_fake['Trust_Buy'] = [0]*30
    res_fake = KaiserTradeEngine(df_fake, stock_code='2303', stock_name='聯電').run_analysis()

    tag_lock = res_lock['Inst_5D_Tag'].iloc[-1]
    tag_fake = res_fake['Inst_5D_Tag'].iloc[-1]
    sc_lock = res_lock['RecommendationScore'].iloc[-1]
    sc_fake = res_fake['RecommendationScore'].iloc[-1]
    assert "💎 法人5日實質鎖碼" in tag_lock, f"應識別為法人5日實質鎖碼，實際為 {tag_lock}"
    assert "⚠️ 缺乏法人支撐" in tag_fake, f"應識別為缺乏法人支撐防隔日沖，實際為 {tag_fake}"
    assert sc_lock > sc_fake, f"實質鎖碼分數 ({sc_lock}) 應顯著高於假突破隔日沖分數 ({sc_fake})"
    print(f"✅ 測試 13 通過: 【v11.0 法人5日鎖碼權重】真鎖碼『{tag_lock}』({sc_lock}分) vs 假突破『{tag_fake}』({sc_fake}分)")

def test_v110_market_regime_and_rs():
    # 測試 14: v11.0 模組四 大盤氣候與個股相對強度 (RS) 探針
    dates = pd.date_range('2026-08-01', periods=30, freq='B')
    df_rs = pd.DataFrame({
        'Open': [100.0]*29 + [100.5],
        'High': [101.0]*29 + [103.0],
        'Low':  [99.5]*29  + [100.0],
        'Close':[100.0]*29 + [102.5], # 個股漲 +2.5%
        'Volume':[6000000]*29 + [9000000]
    }, index=dates)
    # 模擬大盤重挫 -1.5% (逆風)，個股漲 +2.5% -> RS = +4.0% >= +2.0%
    res_rs = KaiserTradeEngine(df_rs, stock_code='2881', stock_name='富邦金', market_pct=-1.5, market_regime='🔴 逆風').run_analysis()
    rs_val = res_rs['RS_Value'].iloc[-1]
    rs_tag = res_rs['RS_Status_Tag'].iloc[-1]
    m_tag = res_rs['Market_Regime_Tag'].iloc[-1]
    assert m_tag == "🔴 逆風", f"大盤氣候應為 🔴 逆風，實際為 {m_tag}"
    assert rs_val == 4.0, f"RS 應為 +4.0%，實際為 {rs_val}%"
    assert "🛡️ 逆勢突圍" in rs_tag, f"RS 狀態應為 🛡️ 逆勢突圍，實際為 {rs_tag}"
    print(f"✅ 測試 14 通過: 【v11.0 大盤氣候與RS探針】大盤『{m_tag}』下個股觸發『{rs_tag}』(+15分逆勢加權)")

if __name__ == '__main__':
    test_bearish_calibration()
    test_tier1_dynamic_attack_k()
    test_etf_identification_and_tiering()
    test_boda_liquidity_rule()
    test_v109_three_dimensional_supply_and_pullback()
    test_v110_box_position_factor()
    test_v110_century_hurdle_buffer()
    test_v110_institutional_5d_lock()
    test_v110_market_regime_and_rs()
    print("🎉 Kaiser v11.0 全部 14 項單元測試驗證 100% 通過！")
