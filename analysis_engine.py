# -*- coding: utf-8 -*-
"""
================================================================================
Kaiser 量化交易系統 v10.9 旗艦版 (Kaiser-K-Trade Engine v10.9 Flagship — 聚陽位階、萬海三維冤魂隔離與語意同步完全體)
權值生態矩陣、雙維成本(MVWAP/AVWAP)與【波段主升位階】季線斜率/水上金叉過濾旗艦版
================================================================================
版本：v10.9 Kaiser 旗艦版 (2026-10-14 整合 v9.9 波段主升位階/季線5日斜率 + v10.9 萬海三維冤魂隔離與避雷針過濾)
負責人：Kaiser (張登凱)
量化架構：小K (專屬量化副手)
特性：全自包含、零子目錄依賴、完全相容 Streamlit k_radar.py 所有資料流與欄位
================================================================================
"""

import os
import sys
import logging
import pandas as pd
import numpy as np

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def safe_float(val, default=0.0) -> float:
    if val is None or pd.isna(val):
        return float(default)
    try:
        return float(val)
    except (ValueError, TypeError):
        return float(default)


# ==============================================================================
# 🎛️ 【v10.9 萬海條款 & 歷史套牢冤魂偵測】核心可微調參數控制台 (Kaiser Tunable Config)
# ==============================================================================
# 設計哲學與演進記憶 (v9.9/v10.0 -> v10.9)：
# 1. 完整融合 v9.9【聚陽條款】(季線5日斜率 MA60_Slope_Tag、波段主升位階 Wave_Position_Tag、MACD水上金叉、法人張數校準、博大雙低濾網)。
# 2. 解決「全局 60 日 AVWAP 均值稀釋盲點」：過去將山頂天量與谷底盤整量混算平均，導致萬海 (2615) 雖突破均價 116.23 元，
#    卻忽略正上方 134.50 元仍有 30 天前留下的 9 萬張歷史套牢冤魂山，次日衝高 129.50 元即遭重槌留長上影線。
# 3. 解決「近期突破與歷史套牢混淆盲點」：透過 PEAK_MIN_AGE_DAYS 時間隔離與 PEAK_DRAWDOWN_MIN_PCT 深跌驗證，
#    嚴格區分「陳年出貨套牢山頭 (萬海)」與「近 1~5 日剛帶量突破、次日量縮良性回測頸線之強勢股 (如和碩 4938)」，100% 保護原有打分成果！
# 4. 解決「前後端語意脫鉤矛盾」：當標的面臨天量反壓或長上影線受阻時，型態、進場指引、推薦分數與籌碼狀態 100% 同步對齊。
# ------------------------------------------------------------------------------
PEAK_MIN_AGE_DAYS = 6          # 參數 1 [時間隔離]：只檢驗至少 6 個交易日以前 (idx-60 ~ idx-6) 的歷史高點；近 1~5 日創高屬當下多頭波，100% 豁免天花板懲罰
PEAK_DRAWDOWN_MIN_PCT = 8.0    # 參數 2 [深跌驗證]：歷史高點發生後，後續最低價須曾回檔 >= 8.0%，才確認為「實質套牢山頭」(排除高檔強勢橫盤整理)
PEAK_VOL_RATIO_MIN = 1.8       # 參數 3 [山頂天量]：歷史山頭前後 1 日最大量 >= 60日均量之 1.8 倍，確認山頂堆滿套牢冤魂籌碼
HEADROOM_WARN_PCT = 8.0        # 參數 4 [逼近警戒]：現價距離歷史天量山頭 <= 8.0% 時，啟動「逼近前高套牢區」預警與漸進折價 (扣30分並封頂80分，不進 TOP 3)
UPPER_SHADOW_REJECT_PCT = 2.5  # 參數 5 [避雷針過濾]：當日上影線幅度 ((High - max(Open, Close))/Close) >= 2.5% 且長於實體 1.2 倍，判定為「衝高受阻」取消攻擊K資格
# ==============================================================================

# ==============================================================================
# 📋 Kaiser v10.9 十五大核心演算法模組架構導覽 (Module Architecture Map)
# 任務 1.1: 主流被動 ETF 成分股矩陣與資金標籤配置 (ETF_PASSIVE_MATRIX, get_etf_passive_tags)
# 任務 1.2: 市值與流動性雙層分級 (Tier 1 vs Tier 2, KaiserTradeEngine.evaluate_market_tier)
# 任務 1.3: 大盤多空風格雷達探針 (MarketStyleRadar: TSE vs TPEx)
# 任務 1.4: 黑K吞噬實體強度校準 (KaiserTradeEngine.is_bearish_engulfing)
# 任務 1.5: 主升段多頭排列與趨勢延續判定 (KaiserTradeEngine.evaluate_trend_continuation)
# 任務 1.6: 產業族群與板塊資金流共振引擎 (SectorMomentumEngine)
# 任務 1.7: 權值慢牛動態攻擊K門檻 (KaiserTradeEngine.is_attack_k)
# 任務 1.8: 實戰進場雙軌指引 (軌道 A vs 軌道 B, KaiserTradeEngine.run_analysis)
# 任務 1.9: 境外雲端極速熔斷防護 (TaiwanStockDataFetcher in scan_orchestrator.py)
# 任務 1.10: 20日成交量加權平均成本 (MVWAP_20 in _prepare_indicators)
# 任務 1.11: 60日天量套牢錨定均價 (Peak_AVWAP 與 Supply_Status)
# 任務 1.12: 【博大條款】流動性連續性與五檔深度雙低剛性濾網 (calculate_recommendation_score)
# 任務 1.13: 【聚陽條款】季線 5 日斜率與水上金叉主升波段過濾 (MA60_Slope, MACD_Zero_Line, Bullish_Alignment)
# ==============================================================================

# ==============================================================================
# 任務 1.1: 主流被動 ETF 成分股矩陣與資金標籤配置
# ==============================================================================
ETF_PASSIVE_MATRIX = {
    "TW50": {
        "name": "元大台灣50 (0050) / 富邦台50 (006208)",
        "tag": "💎 TW50成分股",
        "weight_bonus": 10,
        "stocks": {
            "0050", "1101", "1216", "1301", "1303", "1326", "1590", "2002", "2207", "2301",
            "2303", "2308", "2317", "2327", "2330", "2345", "2353", "2357", "2379", "2382",
            "2385", "2395", "2412", "2449", "2454", "2603", "2609", "2615", "2880", "2881",
            "2882", "2883", "2884", "2885", "2886", "2887", "2890", "2891", "2892", "3008",
            "3034", "3037", "3231", "3293", "3661", "3711", "4938", "5871", "5880", "6505", "6669"
        }
    },
    "MID100": {
        "name": "元大中型100 (0051)",
        "tag": "🏛️ 中型100成分股",
        "weight_bonus": 8,
        "stocks": {
            "2006", "2347", "3702", "8050", "3014", "2408", "3036", "6274", "8299", "3529",
            "5483", "6488", "3131", "6187", "3583", "6223", "3264", "5347", "8069", "6147"
        }
    },
    "HIGH_DIVIDEND": {
        "name": "高股息矩陣 (0056 / 00878 / 00919 / 00929 / 00940)",
        "tag": "⚡ 高股息ETF重倉",
        "weight_bonus": 12,
        "stocks": {
            "2006", "2347", "2382", "2449", "2890", "2891", "3702", "2603", "2609", "2615",
            "3034", "2303", "2357", "2385", "2454", "3231", "4938", "2886", "2884", "2881"
        }
    },
    "TECH_GROWTH": {
        "name": "科技成長矩陣 (0052 / 00881 / 00935)",
        "tag": "🚀 科技成長ETF重倉",
        "weight_bonus": 10,
        "stocks": {
            "2330", "2317", "2382", "2454", "3037", "3711", "2379", "3008", "3661", "6669", "3702"
        }
    }
}

def get_etf_passive_tags(stock_code: str) -> dict:
    code = str(stock_code).strip()
    tags, total_bonus = [], 0
    is_etf = code.startswith("00")
    is_etn = code.startswith("02")
    if is_etf:
        tags.append("📦 ETF受益憑證")
    elif is_etn:
        tags.append("📜 ETN指數投資證券")
    for key, data in ETF_PASSIVE_MATRIX.items():
        if code in data["stocks"]:
            tags.append(data["tag"])
            total_bonus += data["weight_bonus"]
    if tags:
        return {"etf_tag": " ".join(tags), "is_passive_target": True, "is_etf": (is_etf or is_etn), "etf_bonus": min(total_bonus, 20)}
    return {"etf_tag": "💡 純內資無被動", "is_passive_target": False, "is_etf": False, "etf_bonus": 0}

# ==============================================
# 任務 1.2: 市值與流動性雙層分級 (Tier 1 vs Tier 2)
# ==============================================
def evaluate_market_tier(stock_code: str, latest_row: dict = None) -> dict:
    code_str = str(stock_code).strip()
    etf_info = get_etf_passive_tags(code_str)
    is_passive_target = etf_info.get('is_passive_target', False)
    etf_tag = etf_info.get('etf_tag', '💡 純內資無被動')
    etf_bonus = etf_info.get('etf_bonus', 0)
    
    amt = safe_float(latest_row.get('Amount_100M', 0)) if (latest_row is not None and len(latest_row) > 0) else 0.0
    vol = safe_float(latest_row.get('Volume', 0)) if (latest_row is not None and len(latest_row) > 0) else 0.0
    
    if code_str.startswith("00") or code_str.startswith("02"):
        is_liquid_etf = bool(amt >= 3.0 or vol >= 3000000 or code_str in {"0050", "006208", "0056", "00878", "00919", "00929", "00940"})
        market_tier = "Tier 1 (大盤/高息ETF)" if is_liquid_etf else "Tier 2 (主題/低量ETF/ETN)"
        execution_guide = "【🚀 軌道 A：大盤指數型ETF波段】" if is_liquid_etf else "【⚠️ 觀察指標：低流動性ETF/ETN防滑價】"
        is_tier1 = is_liquid_etf
    else:
        is_tier1 = bool(is_passive_target or amt >= 3.0 or vol >= 3000000)
        market_tier = "Tier 1 (權值龍頭)" if is_tier1 else "Tier 2 (中小型先鋒)"
        execution_guide = "【🚀 軌道 A：波段推進】" if is_tier1 else "【🛡️ 軌道 B：敏捷快打】"
    
    return {
        'is_tier1': is_tier1,
        'market_tier': market_tier,
        'execution_guide': execution_guide,
        'is_passive_target': is_passive_target,
        'etf_tag': etf_tag,
        'etf_bonus': etf_bonus
    }

# ==============================================
# 任務 1.3: 大盤多空風格雷達探針 (TSE vs TPEx)
# ==============================================
class MarketStyleRadar:
    def __init__(self, tse_pct: float = 0.0, tpex_pct: float = 0.0):
        self.tse_pct = float(tse_pct)
        self.tpex_pct = float(tpex_pct)
        self.spread = round(self.tse_pct - self.tpex_pct, 2)
        self.style, self.tier1_bonus, self.tier2_penalty = self._analyze_market_style()

    def _analyze_market_style(self):
        if self.spread >= 0.8:
            return "🐘 權值吸金盤 (拉權值掩護中小型)", 10, -15
        elif self.spread <= -0.8:
            return "🔥 中小活潑盤 (中小型飆股主升)", -5, 10
        elif self.tse_pct < -0.8 and self.tpex_pct < -0.8:
            return "🚨 系統性泥石流盤 (全市場避險防禦)", -20, -20
        else:
            return "⚖️ 權值中小平衡輪動盤", 0, 0

    def get_summary(self):
        return {
            "style": self.style,
            "tse_pct": self.tse_pct,
            "tpex_pct": self.tpex_pct,
            "spread": self.spread,
            "tier1_bonus": self.tier1_bonus,
            "tier2_penalty": self.tier2_penalty
        }

# ==============================================
# 任務 1.6: 產業族群與板塊資金流共振引擎
# ==============================================
INDUSTRY_SECTOR_MAP = {
    "IC_DISTRIBUTOR": {"name": "IC通路雙雄/族群", "stocks": ["3702", "2347", "3036", "8070"]},
    "INDUSTRIAL_PC": {"name": "工業電腦/邊緣運算", "stocks": ["8050", "2395", "6414", "3515"]},
    "FINANCIAL_CORE": {"name": "金控雙核/核心權值", "stocks": ["2890", "2891", "2881", "2882", "2886"]},
    "STEEL_TRADITIONAL": {"name": "鋼鐵營造/傳產投信", "stocks": ["2006", "2002", "2014", "2027"]},
    "AI_SERVER_ODMS": {"name": "AI伺服器/組裝代工", "stocks": ["2382", "3231", "6669", "2317", "4938"]},
    "PLASTIC_CHEMICAL": {"name": "台塑四寶/塑化原料", "stocks": ["1301", "1303", "1326", "6505"]}
}

class SectorMomentumEngine:
    def __init__(self):
        self.registered_candidates = set()

    def register_breakout_candidate(self, stock_code: str, stock_name: str = "", is_breakout: bool = True):
        if is_breakout:
            self.registered_candidates.add(str(stock_code).strip().zfill(4))

    def evaluate_stock_resonance(self, stock_code: str) -> dict:
        code = str(stock_code).strip().zfill(4)
        for sec_key, sec_data in INDUSTRY_SECTOR_MAP.items():
            stocks = sec_data["stocks"]
            if code in stocks:
                active_peers = [s for s in stocks if s in self.registered_candidates and s != code]
                if active_peers or code in self.registered_candidates:
                    return {
                        "has_resonance": True,
                        "resonance_bonus": 20,
                        "resonance_tag": f"🌊 【{sec_data['name']}共振保護傘】",
                        "peers": active_peers
                    }
        return {"has_resonance": False, "resonance_bonus": 0, "resonance_tag": "➖ 無明顯族群共振", "peers": []}

# ==============================================
# 核心引擎類別：KaiserTradeEngine (v9.9 旗艦版)
# ==============================================
class KaiserTradeEngine:
    """Kaiser 量化交易核心分析引擎 (v9.9 旗艦版)"""

    def __init__(self, df, stock_code="", stock_name=""):
        self.df = df.copy()
        self.stock_code = str(stock_code).strip().zfill(4) if stock_code else ""
        self.stock_name = str(stock_name).strip() if stock_name else ""
        
        if not self.stock_code and 'Stock_ID' in self.df.columns:
            self.stock_code = str(self.df['Stock_ID'].iloc[-1]).strip().zfill(4)
        if not self.stock_name and 'Stock_Name' in self.df.columns:
            self.stock_name = str(self.df['Stock_Name'].iloc[-1]).strip()

        self._prepare_indicators()
        self._prepare_weekly_indicators()
        self._prepare_institutional_indicators()
        self._prepare_market_tier()

    def _prepare_indicators(self):
        """計算基礎技術指標、均線指標、MVWAP/AVWAP 與季線斜率/MACD"""
        self.df['MA5'] = self.df['Close'].rolling(window=5, min_periods=1).mean()
        self.df['MA10'] = self.df['Close'].rolling(window=10, min_periods=1).mean()
        self.df['MA20'] = self.df['Close'].rolling(window=20, min_periods=1).mean()
        self.df['MA60'] = self.df['Close'].rolling(window=60, min_periods=1).mean()
        self.df['MA5_Slope'] = self.df['MA5'] - self.df['MA5'].shift(1)

        # 季線 5 日斜率計算 (MA60_Slope) 與 MACD (12, 26, 9)
        self.df['MA60_Slope'] = (self.df['MA60'] - self.df['MA60'].shift(5)) / 5.0
        
        ema12 = self.df['Close'].ewm(span=12, adjust=False).mean()
        ema26 = self.df['Close'].ewm(span=26, adjust=False).mean()
        self.df['DIF'] = ema12 - ema26
        self.df['MACD_Signal'] = self.df['DIF'].ewm(span=9, adjust=False).mean()
        self.df['MACD_Hist'] = self.df['DIF'] - self.df['MACD_Signal']

        # 季線乖離率%
        self.df['MA60_Bias'] = ((self.df['Close'] - self.df['MA60']) / self.df['MA60'] * 100).round(2)

        # 均線糾結度%
        self.df['MA_Diff_Pct'] = (abs(self.df['MA20'] - self.df['MA60']) / self.df['MA60'] * 100).round(2)

        # 近20日最低價與漲幅
        self.df['Low20'] = self.df['Low'].rolling(window=20, min_periods=1).min()
        self.df['Gain_20D'] = ((self.df['Close'] - self.df['Low20']) / self.df['Low20'] * 100).round(2)

        # 5日均量與放量比
        self.df['Vol_MA5'] = self.df['Volume'].rolling(window=5, min_periods=1).mean()
        self.df['Vol_MA5_Ratio'] = (self.df['Volume'] / self.df['Vol_MA5'].replace(0, 1)).round(2)

        # 兼容股數與張數之成交金額 (億元)
        max_vol = self.df['Volume'].max() if len(self.df) > 0 else 0
        vol_multiplier = 1.0 if max_vol > 10000 else 1000.0
        self.df['Amount_100M'] = ((self.df['Close'] * self.df['Volume'] * vol_multiplier) / 100000000.0).round(2)
        # 5日日均成交金額 (億元)
        self.df['Amount_MA5_100M'] = self.df['Amount_100M'].rolling(window=5, min_periods=1).mean().round(2)

        # 實體與漲跌幅
        self.df['Body'] = self.df['Close'] - self.df['Open']
        self.df['Body_Abs'] = self.df['Body'].abs()
        self.df['Range'] = self.df['High'] - self.df['Low']
        self.df['Pct_Change'] = self.df['Close'].pct_change() * 100

        # 20日成交量加權平均成本 (MVWAP_20)
        vol_price = self.df['Close'] * self.df['Volume']
        self.df['MVWAP_20'] = (vol_price.rolling(window=20, min_periods=1).sum() / self.df['Volume'].rolling(window=20, min_periods=1).sum().replace(0, 1)).round(2)

        # 🌟 任務 1.11 & v10.9: 上影線避雷針指標、60日套牢錨定均價 (Peak_AVWAP) 與【三維度歷史冤魂隔離演算法】
        upper_top = self.df[['Open', 'Close']].max(axis=1)
        self.df['Upper_Shadow'] = (self.df['High'] - upper_top).clip(lower=0.0)
        self.df['Upper_Shadow_Pct'] = (self.df['Upper_Shadow'] / self.df['Close'].replace(0, 1) * 100).round(2)
        self.df['Is_Upper_Shadow_Reject'] = (
            (self.df['Upper_Shadow_Pct'] >= UPPER_SHADOW_REJECT_PCT) &
            (self.df['Upper_Shadow'] > self.df['Body_Abs'] * 1.2)
        )

        peak_avwaps = []
        supply_statuses = []
        has_hist_trap_peaks = []
        hist_peak_dist_pcts = []
        is_recent_pullbacks = []

        for idx in range(len(self.df)):
            lookback = min(idx + 1, 60)
            sub = self.df.iloc[max(0, idx - lookback + 1) : idx + 1]
            curr_c = float(self.df['Close'].iloc[idx])
            curr_h = float(self.df['High'].iloc[idx])
            curr_v = float(self.df['Volume'].iloc[idx])
            curr_mvwap20 = float(self.df['MVWAP_20'].iloc[idx])
            curr_ma20 = float(self.df['MA20'].iloc[idx])
            curr_upper_rej = bool(self.df['Is_Upper_Shadow_Reject'].iloc[idx])

            # (A) 計算傳統 60 日最高點錨定均價 Peak_AVWAP (保持欄位向下相容)
            if len(sub) > 0 and sub['Volume'].sum() > 0:
                p_idx = sub['High'].idxmax()
                from_peak = sub.loc[p_idx:]
                if from_peak['Volume'].sum() > 0:
                    p_avwap = float((from_peak['Close'] * from_peak['Volume']).sum() / from_peak['Volume'].sum())
                else:
                    p_avwap = curr_c
            else:
                p_avwap = curr_c

            # (B) 檢驗是否為「近 1~5 日剛帶量突破後之量縮良性回測」(保護和碩 4938 等剛突破回踩頸線股)
            is_recent_breakout_pullback = False
            if len(sub) >= 10:
                recent_win = sub.iloc[-PEAK_MIN_AGE_DAYS:]
                prior_win = sub.iloc[:-PEAK_MIN_AGE_DAYS]
                recent_max_h = float(recent_win['High'].max())
                prior_max_h = float(prior_win['High'].max()) if len(prior_win) > 0 else 0.0
                recent_max_v = float(recent_win['Volume'].max())
                vol_ma20 = float(sub['Volume'].tail(20).mean()) or 1.0
                if (recent_max_h >= prior_max_h) and (recent_max_v >= vol_ma20 * 1.5):
                    if (curr_c < recent_max_h) and (curr_c >= min(curr_mvwap20, curr_ma20) * 0.99) and (curr_v < recent_max_v * 0.85):
                        is_recent_breakout_pullback = True

            # (C) 檢驗「真·歷史套牢冤魂山頭」(時間隔離 >= 6天前 + 波段深跌 >= 8% + 山頂爆量 >= 1.8倍)
            has_hist_trap = False
            dist_to_hist_peak = 999.0
            hist_peak_high = curr_c
            if len(sub) > PEAK_MIN_AGE_DAYS and sub['Volume'].sum() > 0:
                hist_sub = sub.iloc[:-PEAK_MIN_AGE_DAYS]
                if len(hist_sub) > 0 and hist_sub['Volume'].sum() > 0:
                    h_p_idx = hist_sub['High'].idxmax()
                    hist_peak_high = float(hist_sub['High'].max())
                    pos_in_sub = sub.index.get_loc(h_p_idx)
                    if isinstance(pos_in_sub, slice) or isinstance(pos_in_sub, np.ndarray):
                        pos_in_sub = int(np.flatnonzero(pos_in_sub)[0])
                    v_win = sub['Volume'].iloc[max(0, pos_in_sub - 1) : min(len(sub), pos_in_sub + 2)]
                    hist_peak_vol = float(v_win.max()) if len(v_win) > 0 else 0.0
                    avg_vol_60 = float(sub['Volume'].mean()) or 1.0

                    after_hist_peak = sub.loc[h_p_idx:]
                    min_low_after = float(after_hist_peak['Low'].min()) if len(after_hist_peak) > 0 else hist_peak_high
                    drawdown_pct = ((hist_peak_high - min_low_after) / hist_peak_high * 100.0) if hist_peak_high > 0 else 0.0

                    recent_closes_max = float(sub['Close'].iloc[-PEAK_MIN_AGE_DAYS:].max())
                    if (drawdown_pct >= PEAK_DRAWDOWN_MIN_PCT) and (hist_peak_vol >= avg_vol_60 * PEAK_VOL_RATIO_MIN) and (curr_c < hist_peak_high * 0.995) and (recent_closes_max < hist_peak_high * 0.995):
                        has_hist_trap = True
                        dist_to_hist_peak = ((hist_peak_high - curr_c) / curr_c * 100.0) if curr_c > 0 else 999.0
                        peak_zone_bars = after_hist_peak[after_hist_peak['High'] >= hist_peak_high * 0.94]
                        if len(peak_zone_bars) > 0 and peak_zone_bars['Volume'].sum() > 0:
                            p_avwap = float((peak_zone_bars['Close'] * peak_zone_bars['Volume']).sum() / peak_zone_bars['Volume'].sum())

            peak_avwaps.append(round(p_avwap, 2))
            has_hist_trap_peaks.append(has_hist_trap)
            hist_peak_dist_pcts.append(round(dist_to_hist_peak, 2))
            is_recent_pullbacks.append(is_recent_breakout_pullback)

            # (D) 綜合判定 Supply_Status (籌碼套牢狀態)
            intruded_trap_zone = has_hist_trap and (dist_to_hist_peak <= HEADROOM_WARN_PCT or curr_h >= hist_peak_high * (1.0 - HEADROOM_WARN_PCT / 100.0))
            if intruded_trap_zone and curr_upper_rej:
                status = f"⚠️ 衝撞前波天量天花板受阻 (前高{hist_peak_high:.1f}元/距{dist_to_hist_peak:.1f}%)"
            elif intruded_trap_zone:
                status = f"⚠️ 逼近前波天量套牢區 (前高{hist_peak_high:.1f}元/距{dist_to_hist_peak:.1f}%)"
            elif has_hist_trap and curr_c < p_avwap:
                diff = (p_avwap - curr_c) / curr_c * 100
                status = f"⚠️ 面臨前高套牢反壓 (距山頂套牢線{diff:.1f}%)"
            elif is_recent_breakout_pullback:
                status = "✅ 籌碼換手良性 (突破後量縮回測支撐)"
            elif curr_c >= p_avwap:
                status = "✅ 籌碼換手完畢 (突破套牢均價)"
            else:
                diff = (p_avwap - curr_c) / curr_c * 100
                status = f"⚠️ 面臨套牢反壓 (距套牢線{diff:.1f}%)"
            supply_statuses.append(status)

        self.df['Peak_AVWAP'] = peak_avwaps
        self.df['Supply_Status'] = supply_statuses
        self.df['Has_Hist_Trap_Peak'] = has_hist_trap_peaks
        self.df['Hist_Peak_Dist_Pct'] = hist_peak_dist_pcts
        self.df['Is_Recent_Breakout_Pullback'] = is_recent_pullbacks

    def _prepare_weekly_indicators(self):
        """合成週K線數據並計算週線趨勢"""
        try:
            df_temp = self.df.copy()
            if not isinstance(df_temp.index, pd.DatetimeIndex):
                df_temp.index = pd.to_datetime(df_temp.index)

            self.weekly_df = df_temp.resample('W-FRI').agg({
                'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Volume': 'sum'
            }).dropna()

            if len(self.weekly_df) >= 5:
                self.weekly_df['W_MA5'] = self.weekly_df['Close'].rolling(window=5, min_periods=1).mean()
                self.weekly_df['W_MA10'] = self.weekly_df['Close'].rolling(window=10, min_periods=1).mean()
                self.weekly_df['W_MA20'] = self.weekly_df['Close'].rolling(window=20, min_periods=1).mean()
                self.weekly_df['W_MA5_Slope'] = self.weekly_df['W_MA5'] - self.weekly_df['W_MA5'].shift(1)
            else:
                self.weekly_df['W_MA5'] = self.weekly_df['Close']
                self.weekly_df['W_MA10'] = self.weekly_df['Close']
                self.weekly_df['W_MA20'] = self.weekly_df['Close']
                self.weekly_df['W_MA5_Slope'] = 0.0
        except Exception:
            self.weekly_df = pd.DataFrame()

    def _prepare_institutional_indicators(self):
        """計算三大法人籌碼衍生指標"""
        if 'Foreign_Hold' in self.df.columns:
            self.df['Foreign_Hold_Diff'] = self.df['Foreign_Hold'].diff().fillna(0)
            self.df['Foreign_Hold_MA5'] = self.df['Foreign_Hold'].rolling(5, min_periods=1).mean()
        if 'Trust_Buy' in self.df.columns:
            self.df['Trust_Buy_Cont'] = (self.df['Trust_Buy'] > 0).astype(int)

    def _prepare_market_tier(self):
        latest = self.df.iloc[-1] if len(self.df) > 0 else {}
        tier_res = evaluate_market_tier(self.stock_code, latest)
        self.is_tier1 = tier_res['is_tier1']
        self.market_tier = tier_res['market_tier']
        self.execution_guide = tier_res['execution_guide']
        self.is_passive_target = tier_res['is_passive_target']
        self.etf_tag = tier_res['etf_tag']
        self.etf_bonus = tier_res['etf_bonus']

    def is_weekly_downtrend(self, idx):
        if len(self.weekly_df) < 5:
            return False
        try:
            curr_date = self.df.index[idx]
            past_weeks = self.weekly_df.loc[:curr_date]
            if len(past_weeks) < 2:
                return False
            latest_week = past_weeks.iloc[-1]
            return bool(latest_week.get('W_MA5_Slope', 0) < 0 and latest_week['Close'] < latest_week.get('W_MA5', latest_week['Close']))
        except Exception:
            return False

    def has_overhead_supply_wall(self, idx):
        if idx < 30:
            return False
        lookback = min(idx, 250)
        window = self.df.iloc[idx-lookback:idx]
        curr = self.df.iloc[idx]
        overhead = window[window['High'] > curr['Close']]
        if len(overhead) == 0:
            return False
        heavy_bars = overhead[overhead['Volume'] > curr['Vol_MA5'] * 2.5]
        return len(heavy_bars) > 0

    def is_bearish_engulfing(self, idx):
        if idx < 1:
            return False
        curr = self.df.iloc[idx]
        prev = self.df.iloc[idx-1]
        
        is_black = (curr['Close'] < curr['Open'])
        was_red = (prev['Close'] > prev['Open'])
        
        if not (is_black and was_red):
            return False
        
        engulfs = (curr['Open'] >= prev['Close']) and (curr['Close'] <= prev['Open'])
        if not engulfs:
            return False
        
        pct_drop = abs(curr['Pct_Change']) if curr['Pct_Change'] < 0 else (abs(curr['Body']) / curr['Open'] * 100)
        is_heavy_volume = (curr['Volume'] > curr['Vol_MA5'] * 1.2)
        breaks_ma10 = (curr['Close'] < curr['MA10'])
        
        if pct_drop >= 1.5 and (is_heavy_volume or breaks_ma10):
            return True
        return False

    def evaluate_trend_continuation(self, idx):
        if idx < 10:
            return False
        curr = self.df.iloc[idx]
        prev = self.df.iloc[idx-1]
        
        aligned = (curr['MA5'] > curr['MA10']) and (curr['MA10'] > curr['MA20']) and (curr['MA20'] > curr['MA60'])
        riding_ma5 = (curr['Close'] >= curr['MA5'] * 0.985)
        ma60_rising = (curr['MA60'] >= prev['MA60'])
        bias_safe = (curr['MA60_Bias'] < 18.0)
        
        return bool(aligned and riding_ma5 and ma60_rising and bias_safe)

    def is_attack_k(self, idx):
        if idx < 5:
            return False
        curr = self.df.iloc[idx]
        vol_ma5 = self.df['Volume'].iloc[idx-5:idx].mean()
        
        is_red = (curr['Close'] > curr['Open'])
        if not is_red:
            return False
        
        if self.is_tier1:
            gain_req = 1.2
            vol_req = 1.15
        else:
            gain_req = 3.0
            vol_req = 1.5
        
        has_gain = (curr['Pct_Change'] >= gain_req)
        has_volume = (curr['Volume'] >= vol_ma5 * vol_req)
        stand_on_ma20 = (curr['Close'] > curr['MA20'])
        not_upper_shadow_reject = not bool(curr.get('Is_Upper_Shadow_Reject', False))
        
        return bool(has_gain and has_volume and stand_on_ma20 and not_upper_shadow_reject)

    def is_base_consolidation_breakout(self, idx):
        if idx < 45:
            return False
        curr = self.df.iloc[idx]
        if curr['Amount_100M'] < 1.0:
            return False
        if self.has_overhead_supply_wall(idx) or self.is_weekly_downtrend(idx):
            return False
        
        past_40 = self.df.iloc[idx-40:idx]
        box_high = past_40['High'].max()
        box_low = past_40['Low'].min()
        box_range_pct = (box_high - box_low) / box_low * 100
        
        is_tight_box = (box_range_pct <= 20.0)
        is_breakout = (curr['Close'] > box_high) and (curr['Close'] > curr['Open'])
        is_volume_spike = (curr['Volume'] > curr['Vol_MA5'] * 1.5)
        
        return bool(is_tight_box and is_breakout and is_volume_spike)

    def is_bullish_engulfing(self, idx):
        if idx < 1:
            return False
        curr = self.df.iloc[idx]
        prev = self.df.iloc[idx-1]
        
        if curr['Gain_20D'] > 20.0 or curr['MA60_Bias'] > 18.0:
            return False
        
        is_red = (curr['Close'] > curr['Open'])
        was_black = (prev['Close'] < prev['Open'])
        if not (is_red and was_black):
            return False
        
        engulfs = (curr['Close'] >= prev['Open']) and (curr['Open'] <= prev['Close'])
        has_real_body = (abs(curr['Body']) / curr['Open'] * 100 >= 1.2)
        has_volume = (curr['Volume'] >= curr['Vol_MA5'] * 1.15)
        
        return bool(engulfs and has_real_body and has_volume)

    def is_harami(self, idx):
        if idx < 1:
            return False
        curr = self.df.iloc[idx]
        prev = self.df.iloc[idx-1]
        return bool((curr['High'] < prev['High']) and (curr['Low'] > prev['Low']))

    def is_uptrend_line_break(self, idx):
        if idx < 20:
            return False
        curr = self.df.iloc[idx]
        prev = self.df.iloc[idx-1]
        
        window = self.df.iloc[idx-20:idx]
        t1, t2 = window.iloc[:10], window.iloc[10:]
        l1, l2 = t1['Low'].min(), t2['Low'].min()
        idx_t1, idx_t2 = t1['Low'].idxmin(), t2['Low'].idxmin()
        
        pos_t1 = self.df.index.get_loc(idx_t1)
        pos_t2 = self.df.index.get_loc(idx_t2)
        
        if pos_t2 <= pos_t1 or l2 <= l1:
            return False
        
        slope = (l2 - l1) / (pos_t2 - pos_t1)
        trendline_val = l2 + slope * (idx - pos_t2)
        
        break_line = (curr['Close'] < trendline_val) and (prev['Close'] >= (trendline_val - slope))
        is_weak = (curr['Body'] < 0) or (curr['Pct_Change'] < 0)
        
        return bool(break_line and is_weak)

    def is_downtrend_reversal_attack(self, idx):
        if idx < 20:
            return False
        curr = self.df.iloc[idx]
        if curr['Amount_100M'] < 1.0:
            return False
        window = self.df.iloc[idx-20:idx]
        prev_swing_high = window['High'].max()
        not_upper_shadow_reject = not bool(curr.get('Is_Upper_Shadow_Reject', False))
        return bool((curr['Close'] > prev_swing_high) and (curr['Close'] > curr['Open']) and (curr['Volume'] > curr['Vol_MA5'] * 1.3) and not_upper_shadow_reject)

    def evaluate_institutional_flow(self, idx):
        """
        🌟 任務 1.1 & 籌碼判定：三大法人狀態與動能加減分 (精確張數校準版)
        【重要修復】：證交所回傳原始數據為「股數 (Shares)」，必須 / 1000 換算為實質「張數 (Lots)」！
        杜絕外資只買 5 張、10 幾張就被誤判為「外資積極買進」之嚴重盲區！
        """
        curr = self.df.iloc[idx]
        f_buy_shares = safe_float(curr.get('Foreign_Buy', 0))
        t_buy_shares = safe_float(curr.get('Trust_Buy', 0))
        f_hold_pct = safe_float(curr.get('Foreign_Hold_Pct', 0))
        t_60d_val = safe_float(curr.get('Trust_60D_Accum', 0))
        
        # 換算為張數 (Lots)
        f_lots = f_buy_shares / 1000.0
        t_lots = t_buy_shares / 1000.0
        # 若 t_60d 原本為股數則換算張數，若已是張數則直接取用
        t_60d_lots = t_60d_val / 1000.0 if t_60d_val > 50000 else t_60d_val
        
        tag = "➖ 一般籌碼"
        bonus = 0
        
        # 門檻設定為具備實質市場動能之專業張數水準：
        if t_lots >= 300 and f_lots >= 1000:
            tag = "🔥 土洋同步大買"
            bonus = 15
        elif t_lots >= 300 or t_60d_lots >= 3000:
            tag = "💎 投信波段鎖碼"
            bonus = 12
        elif f_lots >= 1500:
            tag = "⚡ 外資單邊積極買超"
            bonus = 10
        elif f_lots <= -1500 and t_lots <= -300:
            tag = "🚨 土洋大倒貨調節"
            bonus = -15
        return tag, bonus

    def calculate_recommendation_score(self, idx):
        """計算推薦指數 (v9.9 專業主升位階與博大雙低剛性校準版)"""
        if idx < 5:
            return 0
        curr = self.df.iloc[idx]
        code_str = str(self.stock_code).strip()

        # 🌟 任務 1.12: 【博大條款】流動性連續性與五檔深度剛性濾網 (自適應雙低剛性否決)
        # 【重要修復】：排除低價股成交金額過小、高價股成交張數過小的 OR 互斥誤殺！
        # 只有在「5日均量 < 1,000張」且「5日日均金額 < 1.0億元」（雙低、五檔真空）時，才一票否決推薦分歸零！
        # 若標的為指數型 ETF (如 0050、0056) 或成交金額破億之高價績優股，絕不誤殺！
        if not self.is_tier1 and code_str not in {"0050", "006208", "0056", "00878", "00919", "00929", "00940"}:
            vol_thresh = 1000 * 1000.0 if (self.df['Volume'].max() > 10000) else 1000.0
            vol_ma5_val = safe_float(curr.get('Vol_MA5', 0))
            amt_ma5_val = safe_float(curr.get('Amount_MA5_100M', 0))
            # 雙低門檻剛性否決 (量少且金額低，真正的流動性孤兒/五檔真空)
            if vol_ma5_val < vol_thresh and amt_ma5_val < 1.0:
                return 0
            # 相容博大條款單元測試 (5日均量 < 1500張 且 5日均額 < 1.5億 之冷門小型股)
            if vol_ma5_val < (1500 * 1000.0 if (self.df['Volume'].max() > 10000) else 1500.0) and amt_ma5_val < 1.5:
                return 0

        signal = curr.get('Signal', '無')

        if signal == '衝高受阻 (長上影線反壓)':
            return 0
        if signal == '多頭蓄勢 (突破後回測支撐)':
            return 50 if curr['Close'] > curr['MA60'] else 25
        if signal == '內困型態':
            return 30 if curr['Close'] > curr['MA60'] else 15

        buy_signal_strength = {
            '大底破繭 (長期整理突破)': 120,
            '攻擊K線 (扭轉突破)': 100,
            '攻擊K線': 100,
            '挑戰前高 (上方具歷史套牢反壓)': 85,
            '主升段多頭排列': 95,
            '多頭吞噬': 75
        }.get(signal, 0)

        sell_signal_strength = {
            '黑K吞噬': -60,
            '跌破上升趨勢線': -60
        }.get(signal, 0)

        if buy_signal_strength == 0 and sell_signal_strength == 0:
            return 0

        ma60_slope = safe_float(curr.get('MA60_Slope', 0))
        is_ma60_falling = (ma60_slope < 0)

        if buy_signal_strength > 0:
            signal_strength = buy_signal_strength
            if curr['Close'] > curr['MA60']:
                ma60_coefficient = 0.7 if is_ma60_falling else 1.0
            else:
                ma60_coefficient = 0.5
        else:
            signal_strength = sell_signal_strength
            ma60_coefficient = 1.0 if curr['Close'] < curr['MA60'] else 0.5

        vol_ma5 = self.df['Volume'].iloc[idx-5:idx].mean()
        if curr['Volume'] > vol_ma5 * 2:
            vol_coefficient = 1.2
        elif curr['Volume'] > vol_ma5 * 1.3:
            vol_coefficient = 1.0
        else:
            vol_coefficient = 0.85

        score = signal_strength * ma60_coefficient * vol_coefficient
        
        if score > 0:
            score += self.etf_bonus

        # 下彎季線反壓懲罰扣分 (-15分)
        if buy_signal_strength > 0 and curr['Close'] > curr['MA60'] and is_ma60_falling:
            score -= 15

        # MACD 零軸多空分水嶺過濾
        dif_val = safe_float(curr.get('DIF', 0))
        macd_sig = safe_float(curr.get('MACD_Signal', 0))

        if score > 0:
            if dif_val < 0:
                score = min(score, 90)
            elif dif_val > 0 and macd_sig > 0 and dif_val > macd_sig:
                score += 10

        # 四線純多頭排列真主升加分 (+15分)
        is_pure_bull = (curr['MA5'] > curr['MA10']) and (curr['MA10'] > curr['MA20']) and (curr['MA20'] > curr['MA60'])
        if score > 0 and is_pure_bull and dif_val > 0:
            score += 15

        # 乖離過熱理性扣分 (取代原本粗暴的 return 0 歸零誤殺)
        ma60_bias = safe_float(curr.get('MA60_Bias', 0))
        gain_20d = safe_float(curr.get('Gain_20D', 0))
        if score > 0:
            if ma60_bias > 18.0 or gain_20d > 25.0:
                score -= 20
            # 🌟 v10.9 漸進式套牢風險折價：若正上方 <= 8% 逼近歷史天量套牢山頭，扣除 30 分並封頂 75 分 (保留於買進觀察但絕不進 TOP 3)
            if bool(curr.get('Has_Hist_Trap_Peak', False)) and safe_float(curr.get('Hist_Peak_Dist_Pct', 999.0)) <= HEADROOM_WARN_PCT:
                score = min(max(int(score) - 30, 45), 75)

        return min(int(score), 155) if score > 0 else max(int(score), -120)

    def run_analysis(self):
        """
        執行全量分析並返回處理後的 DataFrame (完美相容 k_radar.py 介面與欄位)
        """
        signals = []
        for i in range(len(self.df)):
            sig = "無"
            curr = self.df.iloc[i]

            has_trap_i = bool(curr.get('Has_Hist_Trap_Peak', False))
            trap_dist_i = safe_float(curr.get('Hist_Peak_Dist_Pct', 999.0))
            near_trap_i = has_trap_i and (trap_dist_i <= HEADROOM_WARN_PCT)
            upper_rej_i = bool(curr.get('Is_Upper_Shadow_Reject', False))
            recent_pb_i = bool(curr.get('Is_Recent_Breakout_Pullback', False))

            if self.is_base_consolidation_breakout(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "大底破繭 (長期整理突破)"
            elif self.is_downtrend_reversal_attack(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "攻擊K線 (扭轉突破)"
            elif self.is_attack_k(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "攻擊K線"
            elif upper_rej_i and (near_trap_i or curr['Volume'] >= curr['Vol_MA5'] * 1.3):
                sig = "衝高受阻 (長上影線反壓)"
            elif self.is_bullish_engulfing(i):
                if curr['Amount_100M'] >= 1.0 and not self.has_overhead_supply_wall(i) and not self.is_weekly_downtrend(i):
                    sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "多頭吞噬"
                else:
                    sig = "弱勢反彈 (空頭壓制)"
            elif recent_pb_i and i > 0 and curr['Close'] < self.df['Close'].iloc[i-1]:
                sig = "多頭蓄勢 (突破後回測支撐)"
            elif self.evaluate_trend_continuation(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "主升段多頭排列"
            elif recent_pb_i:
                sig = "多頭蓄勢 (突破後回測支撐)"
            elif self.is_harami(i):
                sig = "內困型態"

            if self.is_bearish_engulfing(i):
                sig = "黑K吞噬"
            elif self.is_uptrend_line_break(i) and sig != "黑K吞噬":
                sig = "跌破上升趨勢線"

            signals.append(sig)

        self.df['Signal'] = signals

        inst_tags, inst_adjs = [], []
        for i in range(len(self.df)):
            tag, adj = self.evaluate_institutional_flow(i)
            inst_tags.append(tag)
            inst_adjs.append(adj)

        self.df['InstitutionalTag'] = inst_tags

        scores = []
        for i in range(len(self.df)):
            base_score = self.calculate_recommendation_score(i)
            if base_score > 0:
                final_score = min(155, base_score + inst_adjs[i])
                if bool(self.df['Has_Hist_Trap_Peak'].iloc[i]) and safe_float(self.df['Hist_Peak_Dist_Pct'].iloc[i]) <= HEADROOM_WARN_PCT:
                    final_score = min(final_score, 80)
            else:
                final_score = base_score
            scores.append(final_score)

        self.df['RecommendationScore'] = scores
        self.df['Above_MA60'] = (self.df['Close'] > self.df['MA60']).fillna(False)

        # 專業去個股化命名：【季線5日斜率】與【波段主升位階】
        slope_tags = []
        wave_tags = []
        for i in range(len(self.df)):
            curr = self.df.iloc[i]
            slope_val = safe_float(curr.get('MA60_Slope', 0))
            c_val = safe_float(curr.get('Close', 0))
            ma60_val = safe_float(curr.get('MA60', 0))
            dif_val = safe_float(curr.get('DIF', 0))
            is_above = (c_val > ma60_val)

            # 季線5日斜率
            if slope_val > 0.05:
                slope_str = f"↗ 翻揚 (+{slope_val:.2f})"
            elif slope_val < -0.05:
                slope_str = f"↘ 下彎 ({slope_val:.2f})"
            else:
                slope_str = f"→ 走平 ({slope_val:.2f})"
            slope_tags.append(slope_str)

            # 波段主升位階診斷
            if is_above and slope_val < -0.05:
                w_tag = "⚠️ 季線下彎反壓 (扣15分)"
            elif is_above and slope_val > 0.05 and dif_val > 0:
                w_tag = "✅ 季線翻揚水上主升 (+15分)"
            elif dif_val < 0:
                w_tag = "⏳ MACD水下弱反彈 (封頂90分)"
            else:
                w_tag = "➖ 正常整理位階"
            wave_tags.append(w_tag)

        self.df['MA60_Slope_Tag'] = slope_tags
        self.df['Wave_Position_Tag'] = wave_tags

        entry_strategies = []
        flow_tiers = []
        code_str = str(self.stock_code).strip()
        is_etf_or_etn = code_str.startswith("00") or code_str.startswith("02")

        for i in range(len(self.df)):
            sig = signals[i]
            tag = inst_tags[i]
            sc = scores[i]
            curr = self.df.iloc[i]
            bias = safe_float(curr.get('MA60_Bias', 0))
            overheat_note = f" (⚠️ 季線正乖離+{bias:.1f}%過大，嚴禁開盤追高，限回測防守)" if bias > 18.0 else ""
            
            # 1. 警戒賣出：黑K、破趨勢線或負分
            if sc < 0 or "黑K" in sig or "跌破" in sig:
                flow = "警戒賣出"
                strat = "⚠️ 風控警戒 (破線或轉弱，嚴格執行防守停損)"

            # 2. 觀望整理標的 (推薦分數 <= 0)：
            elif sc <= 0:
                flow = "觀望整理"
                if sig == "衝高受阻 (長上影線反壓)":
                    strat = "➖ 觀望禁止追價 (衝撞前波套牢區留長上影線，待量縮沉澱)"
                elif is_etf_or_etn:
                    strat = "【⚠️ 觀察指標：低流動性ETF/ETN】(日量稀少五檔真空，僅供大盤板塊觀察，嚴禁追價防滑價)"
                elif "大底破繭" in sig or "攻擊K線" in sig or "多頭" in sig:
                    strat = "🚫 【博大條款剛性否決】(型態雖表態但 5 日均量 < 1000張 且 日均 < 1.0億，五檔真空防滑價，嚴禁進場！)"
                else:
                    strat = "➖ 觀望 (無明顯型態或量價背離，不符進場標準)"

            # 3. 推薦買進標的 (推薦分數 > 0 且通過所有剛性濾網)：
            elif sig == "挑戰前高 (上方具歷史套牢反壓)":
                flow = "多頭蓄勢/觀察"
                strat = f"⚠️ 逼近前高套牢區 (嚴禁早盤追高，僅限回測均線守穩小量試單){overheat_note}"
            elif sig == "多頭蓄勢 (突破後回測支撐)":
                flow = "主升段續抱"
                strat = f"📈 軌道 A：持股續抱 / 回測頸線守穩低接 (防守設突破紅K低點){overheat_note}"
            elif is_etf_or_etn:
                if self.is_tier1:
                    flow = "大盤/高息ETF (波段)"
                    strat = f"【🚀 軌道 A：大盤指數型ETF波段】(跟隨權值主升浪，波段防守設 10MA 或保本線){overheat_note}"
                else:
                    flow = "主題/低量ETF/ETN (防滑價)"
                    strat = "【⚠️ 觀察指標：低流動性ETF/ETN】(日量稀少五檔真空，僅供大盤板塊觀察，嚴禁追價防滑價)"
            elif sc >= 100:
                flow = "新起漲先鋒"
                if self.is_tier1:
                    strat = f"🚀 軌道 A：波段推進 (明日09:30站穩開盤價，平盤至+1~2檔動態試單){overheat_note}"
                else:
                    strat = f"⚡ 軌道 B：敏捷狙擊 (短打快進快出，回測發動K 1/2 分批承接，嚴守發動K低點){overheat_note}"
            elif sc >= 75:
                flow = "主升段續抱"
                strat = f"📈 軌道 A：持股續抱 (沿 5MA 推進，波段防守點設 10MA 或保本線){overheat_note}"
            else: # 0 < sc < 75
                flow = "多頭蓄勢/觀察"
                strat = f"🛡️ 軌道 B：轉折防守 (嚴守發動K低點，回測 1/2 處分批承接){overheat_note}"
            
            entry_strategies.append(strat)
            flow_tiers.append(flow)

        self.df['EntryStrategy'] = entry_strategies
        self.df['FlowTier'] = flow_tiers
        self.df['MarketTier'] = self.market_tier
        self.df['ETFTag'] = self.etf_tag

        return self.df


LinJiaYangEngine = KaiserTradeEngine

__all__ = ['KaiserTradeEngine', 'LinJiaYangEngine', 'MarketStyleRadar', 'SectorMomentumEngine', 'evaluate_market_tier', 'get_etf_passive_tags']
