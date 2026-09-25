# -*- coding: utf-8 -*-
"""
Kaiser 量化交易系統 v9.0 - 核心演算法單元驗證腳本
測試任務 1.4 (黑K吞噬校準) 與任務 1.7 (權值慢牛動態門檻)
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

if __name__ == '__main__':
    test_etf_identification_and_tiering()
    test_bearish_calibration()
    test_tier1_dynamic_attack_k()
    print("🎉 全部單元測試驗證通過！")
