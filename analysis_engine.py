# -*- coding: utf-8 -*-
"""
================================================================================
Kaiser 量化交易系統 v11.6 旗艦版 (Kaiser-K-Trade Engine v11.6 Flagship — 佳世達/智原高乖離漲停防隔日沖、逆風低乖離良駒避風港加權與良駒做T整合版)
分級主控攻擊量(1.20x/1.382x)、0.618右峰量縮背離、良性換手過峰豁免權、日K凹洞量洗盤止穩、高乖離漲停防隔日沖封頂與哨兵v3.8股性定錨版
================================================================================
版本：v11.6 Kaiser 旗艦版 (2026-10-30 新增【佳世達/智原條款：高乖離(>20%)單日漲停/急漲(>=8.5%)防隔日沖折價與逆風封頂85分】、【遠傳/統一/彰銀條款：逆風低乖離(<=10%)大航母良駒避風港+20分加權】、【微星/大聯大/0050條款：良駒破底翻站回VWAP做T指引與晶技條款早盤微摸魚指引】)
負責人：Kaiser (張登凱)
量化架構：小K (專屬量化副手)
特性：全自包含、零子目錄依賴、完全相容 Streamlit k_radar.py 與富邦哨兵 v3.7 所有資料流與欄位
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
# 🎛️ 【v10.9 ~ v11.5 核心可微調參數控制台】 (Kaiser Tunable Config)
# ==============================================================================
# --- v10.9 & v11.4 萬海/大成鋼條款 & 歷史套牢冤魂偵測參數 ---
PEAK_MIN_AGE_DAYS = 6             # 參數 1 [時間隔離]：只檢驗至少 6 個交易日以前 (idx-60 ~ idx-6) 的歷史高點；近 1~5 日創高屬當下多頭波，100% 豁免天花板懲罰
PEAK_DRAWDOWN_MIN_PCT = 8.0       # 參數 2 [深跌驗證]：歷史高點發生後，後續最低價須曾回檔 >= 8.0%，才確認為「實質套牢山頭」(排除高檔強勢橫盤整理)
PEAK_VOL_RATIO_MIN = 1.8          # 參數 3 [山頂天量]：歷史山頭頭部區間 (High>=前高*0.94 或 ±5日) 最大量 >= 60日均量之 1.8 倍，確認左峰堆滿套牢冤魂籌碼
HEADROOM_WARN_PCT = 8.0           # 參數 4 [逼近警戒]：現價距離歷史天量山頭 <= 8.0% 時，啟動「逼近前高套牢區」預警與漸進折價
UPPER_SHADOW_REJECT_PCT = 2.5     # 參數 5 [避雷針過濾]：當日上影線幅度 ((High - max(Open, Close))/Close) >= 2.5% 且長於實體 1.2 倍，判定為「衝高受阻」取消攻擊K資格
PURE_PEAK_CEILING_DIST_PCT = 6.0  # 參數 5A [大成鋼條款-純價格前高防呆]：前高曾回檔 >= 8% 且現價距前高 <= 6.0% (未突破) 時，強制檢驗前高天花板
RIGHT_PEAK_WEAK_VOL_RATIO = 0.618 # 參數 5B [謝佳穎0.618黃金分割-右峰量縮背離]：逼近前高時若當下 5日均量與當日量皆 < 左峰最大量之 0.618 (61.8%)，判定為「無量右峰撞頂」，封頂 65 分
BOX_CEILING_WARN_LOW_PCT = 75.0   # 參數 5C [大成鋼條款-箱型前高反壓下界]：箱型位階 75%~95% 且未突破前高者，改標記「⚠️ 箱型前高反壓區 (扣20分)」
BOX_TRUE_BREAKOUT_MIN_PCT = 95.0  # 參數 5D [大成鋼條款-真創高箱型門檻]：箱型位階 >= 95% 且實質突破前高者，方標記為「🚀 箱型創高強勢區」

# --- v11.5 謝佳穎主控盤量價心法參數 (與富邦哨兵 v3.7 100% 同步) ---
TIER1_ATTACK_VOL_RATIO = 1.20     # 參數 5E [謝氏分級攻擊量-大航母良駒]：Tier 1 權值/ETF 攻擊K量能門檻 >= 5日均量 × 1.20 倍 (對齊哨兵 v3.7 CARRIER)
TIER2_ATTACK_VOL_RATIO = 1.382    # 參數 5F [謝氏分級攻擊量-轉折與烈馬]：Tier 2 中小型股黃金分割攻擊K量能門檻 >= 5日均量 × 1.382 倍 (對齊哨兵 v3.7 PIVOT/VOLATILE)
DAILY_CAVE_VOL_RATIO = 0.55       # 參數 5G [謝氏日K凹洞量門檻]：突破後拉回守支撐且當日量縮至 <= 5日均量 55% (或前波突破巨量 45%) 且留腳/收紅，判定為「🐊 凹洞量洗盤止穩」
DAILY_CAVE_BONUS = 25             # 參數 5H [謝氏日K凹洞量加分]：出現日K凹洞量洗盤止穩時額外加 25 分，直接推送至 B-1 軌核心觀察池

# --- v11.0 四大砲灰防護模組參數 (緯創/精成科實戰復盤進化) ---
BOX_LOOKBACK_DAYS = 40                         # 參數 6 [箱型視窗]：近 40 日箱型高低區間計算視窗
BOX_MIDLINE_LOW_PCT = 35.0                     # 參數 7 [箱型中軸下界]：35% ~ 65% 為不上不下無險可守中軸區 (扣 15 分，不歸零)
BOX_MIDLINE_HIGH_PCT = 65.0                    # 參數 8 [箱型中軸上界]
BOX_BOTTOM_SUPPORT_PCT = 20.0                  # 參數 9 [箱型下緣支撐]：<= 20% 且守穩季線之上給予 +10 分支撐加分
BOX_MIN_AMPLITUDE_PCT = 8.0                    # 參數 10 [有效箱型振幅]：40日高低振幅 >= 8.0% 始啟動箱型中軸扣分
MAJOR_INTEGER_HURDLES = (100.0, 200.0, 500.0, 1000.0)  # 參數 11 [重大跳動整數大關]：台股跳動檔位變換與心理大關
CENTURY_BUFFER_PCT = 4.0                       # 參數 12 [整數關卡緩衝區]：由下往上逼近整數大關 <= 4.0% 內扣 15 分並警示嚴禁追高
INST_5D_LOCK_BONUS = 15                        # 參數 13 [法人5日鎖碼加分]：近 5 日三大法人累積買超 >= 500 張且投信鎖碼加 15 分
INST_5D_DIVERGENCE_PENALTY = 20                # 參數 14 [假突破隔日沖扣分]：單日爆量紅K但近 5 日法人累積為負值扣 20 分
RS_ALPHA_BONUS = 15                            # 參數 15 [逆風抗跌RS加分]：大盤逆風時個股 RS >= +2.0% 逆勢突圍加 15 分
RS_BREAKDOWN_PENALTY = 20                      # 參數 16 [隨盤破線RS扣分]：大盤逆風時個股 RS <= -1.5% 且破月線扣 20 分

# --- v11.6 佳世達/智原防隔日沖 ＆ 遠傳/統一/彰銀逆風低乖離良駒加權參數 (2026-10-30 實戰進化) ---
EXTREME_BIAS_WARN_PCT = 20.0                   # 參數 17 [佳世達/智原條款-高乖離門檻]：季線正乖離 >= 20.0% 界定為高乖離警戒區
LIMIT_UP_SURGE_PCT = 8.5                       # 參數 18 [佳世達/智原條款-單日急漲/漲停門檻]：單日漲幅 >= 8.5% 視為漲停/準漲停極易聚集隔日沖浮額
OVERHEAT_CLIMAX_PENALTY = 30                   # 參數 19 [佳世達/智原條款-高乖離急漲折價]：高乖離(>=20%)且單日急漲(>=8.5%)扣 30 分，防隔日沖多殺多
STORM_OVERHEAT_CAP_SCORE = 85                  # 參數 20 [佳世達/智原條款-逆風隔日沖封頂]：大盤逆風或無投信鎖碼之高乖離漲停股，推薦分數強制封頂 85 分(不進TOP 3)
SAFE_CARRIER_BIAS_MAX_PCT = 10.0               # 參數 21 [遠傳/彰銀條款-安全低乖離良駒上限]：季線正乖離 0% ~ 10.0% 為暴風雨最安全護城河位階
STORM_SAFE_CARRIER_BONUS = 20                  # 參數 22 [遠傳/彰銀條款-逆風低乖離良駒加權]：大盤逆風時，低乖離(<=10%)且逆勢抗跌之良駒/鎖碼股額外加 20 分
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
        is_liquid_etf = bool(amt >= 3.0 or vol >= 3000000 or code_str in {"0050", "006208", "0052", "00713", "0056", "00878", "00919", "00929", "00940"})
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
# 核心引擎類別：KaiserTradeEngine (v11.5 旗艦版)
# ==============================================
class KaiserTradeEngine:
    """Kaiser 量化交易核心分析引擎 (v11.5 謝佳穎主控盤量價心法整合旗艦版)"""

    def __init__(self, df, stock_code="", stock_name="", market_pct=0.0, market_regime="🟡 震盪", inst_data=None):
        self.df = df.copy()
        self.stock_code = str(stock_code).strip().zfill(4) if stock_code else ""
        self.stock_name = str(stock_name).strip() if stock_name else ""
        self.market_pct = safe_float(market_pct, 0.0)
        self.market_regime = str(market_regime).strip() if market_regime else "🟡 震盪"
        self.inst_data = inst_data
        
        if not self.stock_code and 'Stock_ID' in self.df.columns:
            self.stock_code = str(self.df['Stock_ID'].iloc[-1]).strip().zfill(4)
        if not self.stock_name and 'Stock_Name' in self.df.columns:
            self.stock_name = str(self.df['Stock_Name'].iloc[-1]).strip()

        self._prepare_indicators()
        self._prepare_weekly_indicators()

    def _prepare_indicators(self):
        """計算基礎技術指標、均線指標、MVWAP/AVWAP、季線斜率/MACD、箱型位階、整數關卡、謝氏主控量價與大盤RS"""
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
        self.df['Pct_Change'] = self.df['Close'].pct_change().fillna(0.0) * 100

        # 20日成交量加權平均成本 (MVWAP_20)
        vol_price = self.df['Close'] * self.df['Volume']
        self.df['MVWAP_20'] = (vol_price.rolling(window=20, min_periods=1).sum() / self.df['Volume'].rolling(window=20, min_periods=1).sum().replace(0, 1)).round(2)
        self.df['MVWAP20'] = self.df['MVWAP_20']

        # 先準備 Market Tier 與法人 5 日鎖碼指標，供後續【謝佳穎左峰良性換手過峰豁免權】精準讀取
        self._prepare_market_tier()
        self._prepare_institutional_indicators()

        # 🌟 任務 1.16 (v11.0 模組一): 近 40 日箱型位階因子 (Box_Pos_Pct, Box_Structure_Tag)
        self.df['Box_High_40'] = self.df['High'].rolling(window=BOX_LOOKBACK_DAYS, min_periods=5).max()
        self.df['Box_Low_40'] = self.df['Low'].rolling(window=BOX_LOOKBACK_DAYS, min_periods=5).min()
        box_span = (self.df['Box_High_40'] - self.df['Box_Low_40']).replace(0, 1.0)
        self.df['Box_Range_Pct'] = ((self.df['Box_High_40'] - self.df['Box_Low_40']) / self.df['Box_Low_40'].replace(0, 1.0) * 100.0).round(2)
        self.df['Box_Pos_Pct'] = (((self.df['Close'] - self.df['Box_Low_40']) / box_span) * 100.0).clip(0.0, 100.0).round(1)

        box_tags = []
        box_adjs = []
        for idx in range(len(self.df)):
            b_pos = safe_float(self.df['Box_Pos_Pct'].iloc[idx], 50.0)
            b_rng = safe_float(self.df['Box_Range_Pct'].iloc[idx], 0.0)
            c_val = safe_float(self.df['Close'].iloc[idx], 0.0)
            ma60_v = safe_float(self.df['MA60'].iloc[idx], 0.0)
            if b_rng >= BOX_MIN_AMPLITUDE_PCT and (BOX_MIDLINE_LOW_PCT <= b_pos <= BOX_MIDLINE_HIGH_PCT):
                box_tags.append(f"⚠️ 箱型中軸區 ({b_pos:.1f}%/扣15分)")
                box_adjs.append(-15)
            elif b_rng >= BOX_MIN_AMPLITUDE_PCT and (b_pos <= BOX_BOTTOM_SUPPORT_PCT) and (c_val >= ma60_v):
                box_tags.append(f"🛡️ 箱型下緣支撐 ({b_pos:.1f}%/+10分)")
                box_adjs.append(10)
            elif b_pos >= 80.0:
                box_tags.append(f"🚀 箱型上緣強勢區 ({b_pos:.1f}%)")
                box_adjs.append(0)
            else:
                box_tags.append(f"✅ 正常位階區 ({b_pos:.1f}%)")
                box_adjs.append(0)
        self.df['Box_Structure_Tag'] = box_tags
        self.df['Box_Score_Adj'] = box_adjs

        # 🌟 任務 1.17 (v11.0 模組二): 重大跳動整數關卡緩衝機制 (Is_Near_Century_Hurdle, Century_Hurdle_Tag)
        near_hurdles = []
        hurdle_tags = []
        hurdle_adjs = []
        for idx in range(len(self.df)):
            curr_c = safe_float(self.df['Close'].iloc[idx], 0.0)
            recent_5_closes = self.df['Close'].iloc[max(0, idx - 4) : idx + 1]
            max_5_c = float(recent_5_closes.max()) if len(recent_5_closes) > 0 else curr_c
            matched_h = None
            dist_h = 0.0
            for h_val in MAJOR_INTEGER_HURDLES:
                if 0 < curr_c < h_val:
                    d_pct = (h_val - curr_c) / h_val * 100.0
                    if d_pct <= CENTURY_BUFFER_PCT and max_5_c < h_val:
                        matched_h = int(h_val)
                        dist_h = d_pct
                        break
            if matched_h is not None:
                near_hurdles.append(True)
                hurdle_tags.append(f"⚠️ 逼近{matched_h}元整數大關 (距{dist_h:.1f}%/扣15分)")
                hurdle_adjs.append(-15)
            else:
                near_hurdles.append(False)
                hurdle_tags.append("✅ 無整數關卡反壓")
                hurdle_adjs.append(0)
        self.df['Is_Near_Century_Hurdle'] = near_hurdles
        self.df['Century_Hurdle_Tag'] = hurdle_tags
        self.df['Century_Score_Adj'] = hurdle_adjs

        # 🌟 任務 1.19 (v11.0 模組四): 大盤氣候與個股相對強度探針 (Market_Regime_Tag, RS_Value, RS_Status_Tag)
        if "逆風" in self.market_regime or "BEAR" in self.market_regime.upper() or self.market_pct <= -1.0:
            norm_regime = "🔴 逆風"
        elif "順風" in self.market_regime or "BULL" in self.market_regime.upper() or self.market_pct >= 0.5:
            norm_regime = "🟢 順風"
        else:
            norm_regime = "🟡 震盪"
        self.df['Market_Regime_Tag'] = norm_regime
        self.df['RS_Value'] = (self.df['Pct_Change'] - self.market_pct).round(2)

        rs_tags = []
        rs_adjs = []
        for idx in range(len(self.df)):
            rs_v = safe_float(self.df['RS_Value'].iloc[idx], 0.0)
            c_val = safe_float(self.df['Close'].iloc[idx], 0.0)
            ma20_v = safe_float(self.df['MA20'].iloc[idx], 0.0)
            if norm_regime == "🔴 逆風" and rs_v >= 2.0 and c_val >= ma20_v:
                rs_tags.append(f"🛡️ 逆勢突圍 (RS {rs_v:+.2f}%)")
                rs_adjs.append(RS_ALPHA_BONUS)
            elif norm_regime == "🔴 逆風" and rs_v <= -1.5 and c_val < ma20_v:
                rs_tags.append(f"⚠️ 隨盤破線轉弱 (RS {rs_v:+.2f}%)")
                rs_adjs.append(-RS_BREAKDOWN_PENALTY)
            elif rs_v >= 1.5:
                rs_tags.append(f"📈 強於大盤 (RS {rs_v:+.2f}%)")
                rs_adjs.append(0)
            elif rs_v <= -1.5:
                rs_tags.append(f"📉 弱於大盤 (RS {rs_v:+.2f}%)")
                rs_adjs.append(0)
            else:
                rs_tags.append(f"➖ 與大盤同步 (RS {rs_v:+.2f}%)")
                rs_adjs.append(0)
        self.df['RS_Status_Tag'] = rs_tags
        self.df['RS_Score_Adj'] = rs_adjs

        # 🌟 任務 1.11 & v10.9 & v11.5: 上影線避雷針、下影線留腳指標、60日套牢錨定均價 (Peak_AVWAP) 與【謝氏左右峰量能比對 / 良性換手過峰豁免 / 日K凹洞量】
        upper_top = self.df[['Open', 'Close']].max(axis=1)
        lower_bot = self.df[['Open', 'Close']].min(axis=1)
        self.df['Upper_Shadow'] = (self.df['High'] - upper_top).clip(lower=0.0)
        self.df['Lower_Shadow'] = (lower_bot - self.df['Low']).clip(lower=0.0)
        self.df['Upper_Shadow_Pct'] = (self.df['Upper_Shadow'] / self.df['Close'].replace(0, 1) * 100).round(2)
        self.df['Lower_Shadow_Ratio'] = (self.df['Lower_Shadow'] / self.df['Range'].replace(0, 1)).round(2)
        self.df['Is_Upper_Shadow_Reject'] = (
            (self.df['Upper_Shadow_Pct'] >= UPPER_SHADOW_REJECT_PCT) &
            (self.df['Upper_Shadow'] > self.df['Body_Abs'] * 1.2)
        )

        peak_avwaps = []
        supply_statuses = []
        has_hist_trap_peaks = []
        hist_peak_dist_pcts = []
        is_recent_pullbacks = []
        is_daily_cave_vols = []
        is_weak_right_peaks = []
        is_benign_peak_handovers = []
        right_peak_vol_ratios = []

        req_atk_ratio = TIER1_ATTACK_VOL_RATIO if self.is_tier1 else TIER2_ATTACK_VOL_RATIO

        for idx in range(len(self.df)):
            lookback = min(idx + 1, 60)
            sub = self.df.iloc[max(0, idx - lookback + 1) : idx + 1]
            curr_o = float(self.df['Open'].iloc[idx])
            curr_c = float(self.df['Close'].iloc[idx])
            curr_h = float(self.df['High'].iloc[idx])
            curr_l = float(self.df['Low'].iloc[idx])
            curr_v = float(self.df['Volume'].iloc[idx])
            curr_vol_ma5 = float(self.df['Vol_MA5'].iloc[idx]) if 'Vol_MA5' in self.df.columns else curr_v
            curr_mvwap20 = float(self.df['MVWAP_20'].iloc[idx])
            curr_ma20 = float(self.df['MA20'].iloc[idx])
            curr_ma60 = float(self.df['MA60'].iloc[idx])
            curr_upper_rej = bool(self.df['Is_Upper_Shadow_Reject'].iloc[idx])
            curr_low_sh_ratio = float(self.df['Lower_Shadow_Ratio'].iloc[idx])
            curr_i5d = float(self.df['Inst_5D_Lots'].iloc[idx]) if 'Inst_5D_Lots' in self.df.columns else 0.0
            curr_t5d = float(self.df['Trust_5D_Lots'].iloc[idx]) if 'Trust_5D_Lots' in self.df.columns else 0.0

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

            # (B) 檢驗是否為「近 1~5 日剛帶量突破後之量縮良性回測」與 v11.5【謝氏日K級凹洞量洗盤止穩】
            is_recent_breakout_pullback = False
            is_daily_cave_vol = False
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
                        # 檢驗是否達到謝佳穎【🐊 日K凹洞量洗盤止穩】：量縮至 5MAV 55% 以下或突破天量 45% 以下，且守穩季線
                        if (curr_c >= curr_ma60) and ((curr_v <= curr_vol_ma5 * DAILY_CAVE_VOL_RATIO) or (curr_v <= recent_max_v * 0.45)):
                            if (curr_c >= curr_o) or (curr_low_sh_ratio >= 0.30) or (abs(curr_c - curr_o) / max(curr_o, 1.0) * 100.0 <= 2.2):
                                is_daily_cave_vol = True

                # 擴展檢驗近 10 日內曾有主控攻擊紅K後之標準日K凹洞量回測
                if not is_daily_cave_vol and len(sub) >= 12:
                    win_10 = sub.iloc[-10:-1]
                    atk_bars = win_10[(win_10['Close'] > win_10['Open']) & (win_10['Volume'] >= win_10['Vol_MA5'] * req_atk_ratio) & (win_10['Pct_Change'] >= (1.5 if self.is_tier1 else 3.0))]
                    if len(atk_bars) > 0:
                        last_atk = atk_bars.iloc[-1]
                        atk_low = float(last_atk['Low'])
                        atk_high = float(last_atk['High'])
                        atk_vol = float(last_atk['Volume'])
                        if (curr_c < atk_high) and (curr_l >= atk_low * 0.995) and (curr_c >= curr_ma60) and (curr_c >= curr_mvwap20 * 0.99):
                            if (curr_v <= curr_vol_ma5 * DAILY_CAVE_VOL_RATIO) or (curr_v <= atk_vol * 0.42):
                                if (curr_c >= curr_o) or (curr_low_sh_ratio >= 0.30):
                                    is_daily_cave_vol = True
                                    is_recent_breakout_pullback = True

            # (C) 🌟 v11.4 & v11.5 【大成鋼條款 ＋ 謝佳穎 0.618 右峰量縮背離與良性換手過峰豁免權】
            has_hist_trap = False
            dist_to_hist_peak = 999.0
            hist_peak_high = curr_c
            is_weak_right_peak = False
            is_benign_handover = False
            right_vol_ratio = 1.0

            if len(sub) > PEAK_MIN_AGE_DAYS and sub['Volume'].sum() > 0:
                hist_sub = sub.iloc[:-PEAK_MIN_AGE_DAYS]
                if len(hist_sub) > 0 and hist_sub['Volume'].sum() > 0:
                    h_p_idx = hist_sub['High'].idxmax()
                    hist_peak_high = float(hist_sub['High'].max())
                    pos_in_sub = sub.index.get_loc(h_p_idx)
                    if isinstance(pos_in_sub, slice) or isinstance(pos_in_sub, np.ndarray):
                        pos_in_sub = int(np.flatnonzero(pos_in_sub)[0])

                    v_win_5d = sub['Volume'].iloc[max(0, pos_in_sub - 5) : min(len(sub) - PEAK_MIN_AGE_DAYS, pos_in_sub + 6)]
                    peak_band_bars = hist_sub[hist_sub['High'] >= hist_peak_high * 0.94]
                    vol_5d_max = float(v_win_5d.max()) if len(v_win_5d) > 0 else 0.0
                    vol_band_max = float(peak_band_bars['Volume'].max()) if len(peak_band_bars) > 0 else 0.0
                    hist_peak_vol = max(vol_5d_max, vol_band_max)
                    avg_vol_60 = float(sub['Volume'].mean()) or 1.0

                    after_hist_peak = sub.loc[h_p_idx:]
                    min_low_after = float(after_hist_peak['Low'].min()) if len(after_hist_peak) > 0 else hist_peak_high
                    drawdown_pct = ((hist_peak_high - min_low_after) / hist_peak_high * 100.0) if hist_peak_high > 0 else 0.0

                    recent_closes_max = float(sub['Close'].iloc[-PEAK_MIN_AGE_DAYS:].max())
                    not_broken_out = (curr_c < hist_peak_high * 0.995) and (recent_closes_max < hist_peak_high * 0.995)
                    raw_dist_pct = ((hist_peak_high - curr_c) / curr_c * 100.0) if curr_c > 0 else 999.0

                    is_vol_trap_peak = (hist_peak_vol >= avg_vol_60 * PEAK_VOL_RATIO_MIN)
                    is_pure_price_ceiling = (0.0 <= raw_dist_pct <= PURE_PEAK_CEILING_DIST_PCT)

                    if (drawdown_pct >= PEAK_DRAWDOWN_MIN_PCT) and not_broken_out and (is_vol_trap_peak or is_pure_price_ceiling):
                        has_hist_trap = True
                        dist_to_hist_peak = raw_dist_pct
                        all_peak_zone_bars = sub[sub['High'] >= hist_peak_high * 0.94]
                        if len(all_peak_zone_bars) > 0 and all_peak_zone_bars['Volume'].sum() > 0:
                            p_avwap = float((all_peak_zone_bars['Close'] * all_peak_zone_bars['Volume']).sum() / all_peak_zone_bars['Volume'].sum())

                        # 【謝佳穎 0.618 右峰量縮背離 vs 良性換手過峰豁免權】
                        if hist_peak_vol > 0:
                            right_vol_ratio = curr_vol_ma5 / hist_peak_vol
                            curr_day_peak_ratio = curr_v / hist_peak_vol
                            eff_peak_ratio = max(right_vol_ratio, curr_day_peak_ratio)
                            if (dist_to_hist_peak <= HEADROOM_WARN_PCT) and (right_vol_ratio < RIGHT_PEAK_WEAK_VOL_RATIO) and (curr_day_peak_ratio < RIGHT_PEAK_WEAK_VOL_RATIO):
                                is_weak_right_peak = True
                            elif (
                                (dist_to_hist_peak <= HEADROOM_WARN_PCT)
                                and (eff_peak_ratio >= RIGHT_PEAK_WEAK_VOL_RATIO)
                                and (curr_v >= curr_vol_ma5 * req_atk_ratio)
                                and (curr_c > curr_o)
                                and (not curr_upper_rej)
                                and (curr_c >= p_avwap * 0.96) and (curr_c >= curr_mvwap20) and (curr_c >= curr_ma20)
                                and (curr_i5d >= 1000 or curr_t5d >= 300)
                            ):
                                # 滿足謝佳穎「過頭量良性換手（>=0.618左峰量＋主控攻擊量＋站上套牢AVWAP＋法人5日實質鎖碼）」：豁免封頂懲罰！
                                is_benign_handover = True

            peak_avwaps.append(round(p_avwap, 2))
            has_hist_trap_peaks.append(has_hist_trap)
            hist_peak_dist_pcts.append(round(dist_to_hist_peak, 2))
            is_recent_pullbacks.append(is_recent_breakout_pullback)
            is_daily_cave_vols.append(is_daily_cave_vol)
            is_weak_right_peaks.append(is_weak_right_peak)
            is_benign_peak_handovers.append(is_benign_handover)
            right_peak_vol_ratios.append(round(right_vol_ratio * 100.0, 1))

            # (D) 綜合判定 Supply_Status (籌碼套牢狀態)
            intruded_trap_zone = has_hist_trap and (dist_to_hist_peak <= HEADROOM_WARN_PCT or curr_h >= hist_peak_high * (1.0 - HEADROOM_WARN_PCT / 100.0))
            vol_weak_note = f"/右峰量縮僅{int(round(right_vol_ratio * 100))}%" if is_weak_right_peak else ""
            if intruded_trap_zone and curr_upper_rej:
                status = f"⚠️ 衝撞前波天量天花板受阻 (前高{hist_peak_high:.1f}元/距{dist_to_hist_peak:.1f}%{vol_weak_note})"
            elif intruded_trap_zone and is_benign_handover:
                eff_pct = int(round(max(right_vol_ratio, curr_v / max(hist_peak_vol, 1.0)) * 100))
                status = f"🔥 帶量良性換手挑戰前高 (前高{hist_peak_high:.1f}元/右峰量達左峰{eff_pct}%>=61.8%・法人鎖碼豁免)"
            elif intruded_trap_zone:
                status = f"⚠️ 逼近前波天量套牢區 (前高{hist_peak_high:.1f}元/距{dist_to_hist_peak:.1f}%{vol_weak_note})"
            elif has_hist_trap and curr_c < p_avwap:
                diff = (p_avwap - curr_c) / curr_c * 100
                status = f"⚠️ 面臨前高套牢反壓 (距山頂套牢線{diff:.1f}%)"
            elif is_daily_cave_vol:
                status = "✅ 籌碼換手良性 (🐊謝氏凹洞量洗盤止穩・突破後量縮回測支撐)"
            elif is_recent_breakout_pullback:
                status = "✅ 籌碼換手良性 (突破後量縮回測支撐)"
            elif curr_c >= p_avwap:
                status = "✅ 籌碼換手完畢 (突破套牢均價)"
            else:
                diff = (p_avwap - curr_c) / curr_c * 100
                status = f"⚠️ 面臨套牢反壓 (距套牢線{diff:.1f}%)"
            supply_statuses.append(status)

        self.df['Peak_AVWAP'] = peak_avwaps
        self.df['AVWAP60_High'] = peak_avwaps
        self.df['Supply_Status'] = supply_statuses
        self.df['VWAP_Status'] = supply_statuses
        self.df['Has_Hist_Trap_Peak'] = has_hist_trap_peaks
        self.df['Hist_Peak_Dist_Pct'] = hist_peak_dist_pcts
        self.df['Is_Recent_Breakout_Pullback'] = is_recent_pullbacks
        self.df['Is_Daily_Cave_Volume'] = is_daily_cave_vols
        self.df['Is_Weak_Right_Peak'] = is_weak_right_peaks
        self.df['Is_Benign_Peak_Handover'] = is_benign_peak_handovers
        self.df['Right_Peak_Vol_Ratio_Pct'] = right_peak_vol_ratios

        # (E) 🌟 v11.4 & v11.5：結合前高狀態與良性換手豁免二次校準 Box_Structure_Tag 與 Box_Score_Adj
        refined_box_tags = []
        refined_box_adjs = []
        for idx in range(len(self.df)):
            b_pos = safe_float(self.df['Box_Pos_Pct'].iloc[idx], 50.0)
            b_rng = safe_float(self.df['Box_Range_Pct'].iloc[idx], 0.0)
            c_val = safe_float(self.df['Close'].iloc[idx], 0.0)
            ma60_v = safe_float(self.df['MA60'].iloc[idx], 0.0)
            has_trap = bool(self.df['Has_Hist_Trap_Peak'].iloc[idx])
            trap_dist = safe_float(self.df['Hist_Peak_Dist_Pct'].iloc[idx], 999.0)
            is_pb = bool(self.df['Is_Recent_Breakout_Pullback'].iloc[idx])
            is_benign = bool(self.df['Is_Benign_Peak_Handover'].iloc[idx])

            if b_rng >= BOX_MIN_AMPLITUDE_PCT and (BOX_MIDLINE_LOW_PCT <= b_pos <= BOX_MIDLINE_HIGH_PCT):
                refined_box_tags.append(f"⚠️ 箱型中軸區 ({b_pos:.1f}%/扣15分)")
                refined_box_adjs.append(-15)
            elif b_rng >= BOX_MIN_AMPLITUDE_PCT and (b_pos <= BOX_BOTTOM_SUPPORT_PCT) and (c_val >= ma60_v):
                refined_box_tags.append(f"🛡️ 箱型下緣支撐 ({b_pos:.1f}%/+10分)")
                refined_box_adjs.append(10)
            elif (BOX_CEILING_WARN_LOW_PCT <= b_pos < BOX_TRUE_BREAKOUT_MIN_PCT) and has_trap and (trap_dist <= HEADROOM_WARN_PCT) and (not is_pb) and (not is_benign):
                refined_box_tags.append(f"⚠️ 箱型前高反壓區 ({b_pos:.1f}%/扣20分)")
                refined_box_adjs.append(-20)
            elif b_pos >= BOX_TRUE_BREAKOUT_MIN_PCT or (b_pos >= 80.0 and (not has_trap or is_benign)):
                refined_box_tags.append(f"🚀 箱型上緣強勢區 ({b_pos:.1f}%)")
                refined_box_adjs.append(0)
            else:
                refined_box_tags.append(f"✅ 正常位階區 ({b_pos:.1f}%)")
                refined_box_adjs.append(0)
        self.df['Box_Structure_Tag'] = refined_box_tags
        self.df['Box_Score_Adj'] = refined_box_adjs

        # (F) 🌟 v11.5 新增：謝佳穎【主控量態標籤 (Master_Vol_Tag)】與哨兵 v3.7【建議股性標籤 (Suggested_Category_Code / Tag)】
        master_vol_tags = []
        cat_codes = []
        cat_tags = []
        for idx in range(len(self.df)):
            curr = self.df.iloc[idx]
            is_red = float(curr['Close']) > float(curr['Open'])
            v_ratio = safe_float(curr.get('Vol_MA5_Ratio', 1.0), 1.0)
            is_cave = bool(curr.get('Is_Daily_Cave_Volume', False))
            is_weak_rp = bool(curr.get('Is_Weak_Right_Peak', False))
            is_benign_rp = bool(curr.get('Is_Benign_Peak_Handover', False))
            is_up_rej = bool(curr.get('Is_Upper_Shadow_Reject', False))

            if is_up_rej:
                m_tag = f"⚠️ 爆量避雷針力竭 ({v_ratio:.2f}x均量)"
            elif is_cave:
                m_tag = f"🐊 謝氏凹洞量洗盤 ({v_ratio:.2f}x均量・止穩留腳)"
            elif is_benign_rp:
                m_tag = f"🔥 謝氏過頭換手攻擊量 ({v_ratio:.2f}x均量・>=0.618左峰)"
            elif is_weak_rp:
                m_tag = f"🏔️ 右峰量縮背離 ({v_ratio:.2f}x均量・<0.618左峰)"
            elif is_red and v_ratio >= TIER2_ATTACK_VOL_RATIO:
                m_tag = f"🔥 謝氏主控攻擊量 ({v_ratio:.2f}x>=1.382x)"
            elif is_red and self.is_tier1 and v_ratio >= TIER1_ATTACK_VOL_RATIO:
                m_tag = f"🛡️ 良駒溫和攻擊量 ({v_ratio:.2f}x>=1.20x)"
            elif v_ratio <= DAILY_CAVE_VOL_RATIO:
                m_tag = f"💧 量縮整理 ({v_ratio:.2f}x均量)"
            else:
                m_tag = f"➖ 一般量能 ({v_ratio:.2f}x均量)"
            master_vol_tags.append(m_tag)

            bias_v = safe_float(curr.get('MA60_Bias', 0.0), 0.0)
            gain_v = safe_float(curr.get('Gain_20D', 0.0), 0.0)
            pct_v = safe_float(curr.get('Pct_Change', 0.0), 0.0)
            if self.is_tier1 or self.is_passive_target:
                c_code = "CARRIER"
                c_tag = "🛡️ 大航母良駒 (CARRIER)"
            elif bias_v >= 15.0 or gain_v >= 18.0 or pct_v >= 6.0:
                c_code = "VOLATILE"
                c_tag = "⚡ 週期烈馬／神經刀 (VOLATILE)"
            else:
                c_code = "PIVOT"
                c_tag = "🎯 精密轉折部隊 (PIVOT)"
            cat_codes.append(c_code)
            cat_tags.append(c_tag)

        self.df['Master_Vol_Tag'] = master_vol_tags
        self.df['Suggested_Category_Code'] = cat_codes
        self.df['Suggested_Category_Tag'] = cat_tags

        # (G) 🌟 v11.6 新增：【佳世達/智原條款：高乖離單日漲停/急漲隔日沖高危偵測】與【遠傳/統一/彰銀條款：逆風低乖離良駒避風港偵測】
        overheat_climax_flags = []
        storm_safe_carrier_flags = []
        for idx in range(len(self.df)):
            curr = self.df.iloc[idx]
            bias_v = safe_float(curr.get('MA60_Bias', 0.0), 0.0)
            gain_20_v = safe_float(curr.get('Gain_20D', 0.0), 0.0)
            pct_v = safe_float(curr.get('Pct_Change', 0.0), 0.0)
            rs_v = safe_float(curr.get('RS_Value', 0.0), 0.0)
            c_val = safe_float(curr.get('Close', 0.0), 0.0)
            mvwap_v = safe_float(curr.get('MVWAP_20', 0.0), 0.0)
            ma60_v = safe_float(curr.get('MA60', 0.0), 0.0)
            t5d_v = safe_float(curr.get('Trust_5D_Lots', 0.0), 0.0)
            i5d_v = safe_float(curr.get('Inst_5D_Lots', 0.0), 0.0)
            m_reg = str(curr.get('Market_Regime_Tag', '🟡 震盪'))

            # 高乖離 (>=20% 或 20日漲幅 >=28%) 且當日急拉漲停/準漲停 (Pct_Change >= 8.5%)
            is_climax_risk = bool((bias_v >= EXTREME_BIAS_WARN_PCT or gain_20_v >= 28.0) and (pct_v >= LIMIT_UP_SURGE_PCT))
            overheat_climax_flags.append(is_climax_risk)

            # 逆風低乖離避風港：大盤逆風 + 季線水上低乖離 (0 <= bias <= 10.0%) + 守穩 MVWAP20 + 逆勢抗跌 (RS >= 1.5% 且未暴漲超過 8.5%) + (Tier1良駒 或 法人5日偏多/投信鎖碼)
            is_safe_haven = bool(
                (m_reg == "🔴 逆風")
                and (c_val >= ma60_v)
                and (0.0 <= bias_v <= SAFE_CARRIER_BIAS_MAX_PCT)
                and (c_val >= mvwap_v * 0.99)
                and (rs_v >= 1.5)
                and (pct_v < LIMIT_UP_SURGE_PCT)
                and (self.is_tier1 or t5d_v >= 100 or i5d_v >= 300)
            )
            storm_safe_carrier_flags.append(is_safe_haven)

        self.df['Is_Overheat_LimitUp_Risk'] = overheat_climax_flags
        self.df['Is_Storm_Safe_Carrier'] = storm_safe_carrier_flags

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
        """計算三大法人籌碼衍生指標與 v11.0 法人 5 日實質鎖碼權重"""
        if 'Foreign_Hold' in self.df.columns:
            self.df['Foreign_Hold_Diff'] = self.df['Foreign_Hold'].diff().fillna(0)
            self.df['Foreign_Hold_MA5'] = self.df['Foreign_Hold'].rolling(5, min_periods=1).mean()
        if 'Trust_Buy' in self.df.columns:
            self.df['Trust_Buy_Cont'] = (self.df['Trust_Buy'] > 0).astype(int)

        # 🌟 任務 1.18 (v11.0 模組三): 三大法人 5 日實質鎖碼計算 (Inst_5D_Lots, Inst_5D_Tag)
        has_inst_cols = ('Foreign_Buy' in self.df.columns) or ('Trust_Buy' in self.df.columns) or ('Foreign_Net_Lots' in self.df.columns) or ('Trust_Net_Lots' in self.df.columns)
        if has_inst_cols:
            if 'Foreign_Net_Lots' in self.df.columns:
                f_lots_series = pd.to_numeric(self.df['Foreign_Net_Lots'], errors='coerce').fillna(0.0)
            elif 'Foreign_Buy' in self.df.columns:
                f_raw = pd.to_numeric(self.df['Foreign_Buy'], errors='coerce').fillna(0.0)
                f_lots_series = (f_raw / 1000.0) if f_raw.abs().max() > 2000 else f_raw
            else:
                f_lots_series = pd.Series(0.0, index=self.df.index)

            if 'Trust_Net_Lots' in self.df.columns:
                t_lots_series = pd.to_numeric(self.df['Trust_Net_Lots'], errors='coerce').fillna(0.0)
            elif 'Trust_Buy' in self.df.columns:
                t_raw = pd.to_numeric(self.df['Trust_Buy'], errors='coerce').fillna(0.0)
                t_lots_series = (t_raw / 1000.0) if t_raw.abs().max() > 2000 else t_raw
            else:
                t_lots_series = pd.Series(0.0, index=self.df.index)

            if 'Dealer_Net_Lots' in self.df.columns:
                d_lots_series = pd.to_numeric(self.df['Dealer_Net_Lots'], errors='coerce').fillna(0.0)
            elif 'Dealer_Buy' in self.df.columns:
                d_raw = pd.to_numeric(self.df['Dealer_Buy'], errors='coerce').fillna(0.0)
                d_lots_series = (d_raw / 1000.0) if d_raw.abs().max() > 2000 else d_raw
            else:
                d_lots_series = pd.Series(0.0, index=self.df.index)

            total_daily_lots = f_lots_series + t_lots_series + d_lots_series
            self.df['Inst_5D_Lots'] = total_daily_lots.rolling(window=5, min_periods=1).sum().round(0)
            self.df['Trust_5D_Lots'] = t_lots_series.rolling(window=5, min_periods=1).sum().round(0)
            self.df['Trust_5D_Buy_Days'] = (t_lots_series > 0).astype(int).rolling(window=5, min_periods=1).sum()
        else:
            self.df['Inst_5D_Lots'] = 0.0
            self.df['Trust_5D_Lots'] = 0.0
            self.df['Trust_5D_Buy_Days'] = 0

        inst_5d_tags = []
        inst_5d_adjs = []
        for idx in range(len(self.df)):
            if not has_inst_cols:
                inst_5d_tags.append("➖ 法人籌碼中性")
                inst_5d_adjs.append(0)
                continue
            i5d = int(round(safe_float(self.df['Inst_5D_Lots'].iloc[idx], 0.0)))
            t5d = int(round(safe_float(self.df['Trust_5D_Lots'].iloc[idx], 0.0)))
            t_days = int(safe_float(self.df['Trust_5D_Buy_Days'].iloc[idx], 0))
            curr_v = safe_float(self.df['Volume'].iloc[idx], 0.0)
            v_ma5 = safe_float(self.df['Vol_MA5'].iloc[idx], 1.0)
            is_red = safe_float(self.df['Close'].iloc[idx]) > safe_float(self.df['Open'].iloc[idx])

            if i5d >= 500 and (t_days >= 2 or t5d >= 200 or i5d >= 1500):
                inst_5d_tags.append(f"💎 法人5日實質鎖碼 ({i5d:+,}張)")
                inst_5d_adjs.append(INST_5D_LOCK_BONUS)
            elif i5d < 0 and is_red and curr_v >= v_ma5 * 1.3:
                inst_5d_tags.append(f"⚠️ 缺乏法人支撐 (5日{i5d:+,}張/防隔日沖倒貨)")
                inst_5d_adjs.append(-INST_5D_DIVERGENCE_PENALTY)
            elif i5d > 0:
                inst_5d_tags.append(f"📈 法人5日偏多 ({i5d:+,}張)")
                inst_5d_adjs.append(0)
            elif i5d < 0:
                inst_5d_tags.append(f"📉 法人5日調節 ({i5d:+,}張)")
                inst_5d_adjs.append(0)
            else:
                inst_5d_tags.append("➖ 法人籌碼中性")
                inst_5d_adjs.append(0)

        self.df['Inst_5D_Tag'] = inst_5d_tags
        self.df['Inst_5D_Score_Adj'] = inst_5d_adjs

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
        """
        🌟 任務 1.7 & v11.5 升級：謝佳穎主控盤分級攻擊K門檻 (與富邦哨兵 v3.7 100% 對齊)
        - Tier 1 (權值龍頭/大航母良駒 CARRIER)：漲幅 >= 1.2% 且成交量 >= 5日均量 × 1.20 倍
        - Tier 2 (中小型轉折/週期烈馬 PIVOT/VOLATILE)：漲幅 >= 3.0% 且成交量 >= 5日均量 × 1.382 倍 (黃金分割攻擊量)
        """
        if idx < 5:
            return False
        curr = self.df.iloc[idx]
        vol_ma5 = self.df['Volume'].iloc[idx-5:idx].mean()
        
        is_red = (curr['Close'] > curr['Open'])
        if not is_red:
            return False
        
        if self.is_tier1:
            gain_req = 1.2
            vol_req = TIER1_ATTACK_VOL_RATIO   # 1.20x (對齊哨兵 v3.7 CARRIER)
        else:
            gain_req = 3.0
            vol_req = TIER2_ATTACK_VOL_RATIO   # 1.382x (對齊哨兵 v3.7 PIVOT/VOLATILE)
        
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
        is_volume_spike = (curr['Volume'] > curr['Vol_MA5'] * TIER2_ATTACK_VOL_RATIO)
        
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
        has_volume = (curr['Volume'] >= curr['Vol_MA5'] * TIER1_ATTACK_VOL_RATIO)
        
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
        return bool((curr['Close'] > prev_swing_high) and (curr['Close'] > curr['Open']) and (curr['Volume'] > curr['Vol_MA5'] * TIER2_ATTACK_VOL_RATIO) and not_upper_shadow_reject)

    def evaluate_institutional_flow(self, idx):
        """
        🌟 任務 1.1 & 籌碼判定：三大法人狀態與動能加減分 (精確張數校準版)
        【重要修復】：證交所回傳原始數據為「股數 (Shares)」，必須 / 1000 換算為實質「張數 (Lots)」！
        """
        curr = self.df.iloc[idx]
        f_buy_shares = safe_float(curr.get('Foreign_Buy', 0))
        t_buy_shares = safe_float(curr.get('Trust_Buy', 0))
        t_60d_val = safe_float(curr.get('Trust_60D_Accum', 0))
        
        # 換算為張數 (Lots)
        f_lots = f_buy_shares / 1000.0 if abs(f_buy_shares) > 2000 else f_buy_shares
        t_lots = t_buy_shares / 1000.0 if abs(t_buy_shares) > 2000 else t_buy_shares
        t_60d_lots = t_60d_val / 1000.0 if t_60d_val > 50000 else t_60d_val
        
        tag = "➖ 一般籌碼"
        bonus = 0
        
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
        """計算推薦指數 (v11.5 整合謝佳穎主控量價、日K凹洞量加權與良性換手過峰豁免權)"""
        if idx < 5:
            return 0
        curr = self.df.iloc[idx]
        code_str = str(self.stock_code).strip()

        # 🌟 任務 1.12: 【博大條款】流動性連續性與五檔深度剛性濾網
        if not self.is_tier1 and code_str not in {"0050", "006208", "0052", "00713", "0056", "00878", "00919", "00929", "00940"}:
            vol_thresh = 1000 * 1000.0 if (self.df['Volume'].max() > 10000) else 1000.0
            vol_ma5_val = safe_float(curr.get('Vol_MA5', 0))
            amt_ma5_val = safe_float(curr.get('Amount_MA5_100M', 0))
            if vol_ma5_val < vol_thresh and amt_ma5_val < 1.0:
                return 0
            if vol_ma5_val < (1500 * 1000.0 if (self.df['Volume'].max() > 10000) else 1500.0) and amt_ma5_val < 1.5:
                return 0

        signal = curr.get('Signal', '無')

        if signal == '衝高受阻 (長上影線反壓)':
            return 0
        if signal == '多頭蓄勢 (突破後回測支撐)':
            base_pb = 50 if curr['Close'] > curr['MA60'] else 25
            # 🌟 v11.5 謝佳穎【日K凹洞量洗盤止穩】加權 (+25分)，將優質突破縮量洗盤股推送至 B-1 核心伏擊池
            if bool(curr.get('Is_Daily_Cave_Volume', False)) and curr['Close'] > curr['MA60']:
                base_pb += DAILY_CAVE_BONUS
            base_pb += int(safe_float(curr.get('Box_Score_Adj', 0)))
            base_pb += int(safe_float(curr.get('Century_Score_Adj', 0)))
            base_pb += int(safe_float(curr.get('RS_Score_Adj', 0)))
            return max(base_pb, 15)
        if signal == '內困型態':
            base_hm = 30 if curr['Close'] > curr['MA60'] else 15
            base_hm += int(safe_float(curr.get('Box_Score_Adj', 0)))
            base_hm += int(safe_float(curr.get('Century_Score_Adj', 0)))
            base_hm += int(safe_float(curr.get('RS_Score_Adj', 0)))
            return max(base_hm, 10)

        buy_signal_strength = {
            '大底破繭 (長期整理突破)': 120,
            '攻擊K線 (扭轉突破)': 100,
            '攻擊K線': 100,
            '挑戰前高 (上方具歷史套牢反壓)': 95 if bool(curr.get('Is_Benign_Peak_Handover', False)) else 85,
            '主升段多頭排列': 95,
            '多頭吞噬': 75
        }.get(signal, 0)

        sell_signal_strength = {
            '黑K吞噬': -60,
            '跌破上升趨勢線': -60
        }.get(signal, 0)

        if buy_signal_strength == 0 and sell_signal_strength == 0:
            box_adj = int(safe_float(curr.get('Box_Score_Adj', 0)))
            rs_adj = int(safe_float(curr.get('RS_Score_Adj', 0)))
            if curr['Close'] > curr['MA60'] and (box_adj > 0 or rs_adj > 0):
                return 45 + box_adj + rs_adj + int(safe_float(curr.get('Century_Score_Adj', 0)))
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
        elif curr['Volume'] >= vol_ma5 * TIER2_ATTACK_VOL_RATIO:
            vol_coefficient = 1.05
        elif curr['Volume'] >= vol_ma5 * TIER1_ATTACK_VOL_RATIO:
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

        # 乖離過熱理性扣分與 v11.0~v11.6 結構因子加減分
        ma60_bias = safe_float(curr.get('MA60_Bias', 0))
        gain_20d = safe_float(curr.get('Gain_20D', 0))
        if score > 0:
            if bool(curr.get('Is_Overheat_LimitUp_Risk', False)):
                # 🌟 v11.6【佳世達/智原條款】：高乖離 (>=20%) 且單日急拉漲停 (>=8.5%)，防隔日沖多殺多扣減 30 分
                score -= OVERHEAT_CLIMAX_PENALTY
            elif ma60_bias > 18.0 or gain_20d > 25.0:
                score -= 20
            # 🌟 v11.6【遠傳/統一/彰銀條款】：大盤逆風時，低乖離 (<=10%) 逆勢抗跌良駒/鎖碼股給予 +20 分避風港加權
            if bool(curr.get('Is_Storm_Safe_Carrier', False)):
                score += STORM_SAFE_CARRIER_BONUS
            # 🌟 v10.9, v11.4 & v11.5 漸進式套牢風險折價 vs【謝氏良性換手過峰豁免權】
            if bool(curr.get('Has_Hist_Trap_Peak', False)) and safe_float(curr.get('Hist_Peak_Dist_Pct', 999.0)) <= HEADROOM_WARN_PCT:
                if bool(curr.get('Is_Benign_Peak_Handover', False)):
                    # 滿足謝佳穎「>=0.618左峰量＋主控攻擊量＋站上套牢AVWAP＋法人5日鎖碼」：豁免 75 分封頂，僅微調 -10 分提醒前高換手！
                    score = max(int(score) - 10, 85)
                else:
                    score = min(max(int(score) - 30, 45), 75)
                    if bool(curr.get('Is_Weak_Right_Peak', False)):
                        score = min(max(int(score) - 15, 35), 65)
            # 🌟 v11.0 & v11.4 模組一：近 40 日箱型位階加減分
            score += int(safe_float(curr.get('Box_Score_Adj', 0)))
            # 🌟 v11.0 模組二：重大整數關卡緩衝扣分
            score += int(safe_float(curr.get('Century_Score_Adj', 0)))
            # 🌟 v11.0 模組四：大盤氣候與個股相對強度 RS 加減分
            score += int(safe_float(curr.get('RS_Score_Adj', 0)))
            score = max(int(score), 15)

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
        self.df['Pattern'] = signals

        inst_tags, inst_adjs = [], []
        for i in range(len(self.df)):
            tag, adj = self.evaluate_institutional_flow(i)
            inst_tags.append(tag)
            inst_adjs.append(adj)

        self.df['InstitutionalTag'] = inst_tags
        self.df['Inst_Status'] = inst_tags

        scores = []
        for i in range(len(self.df)):
            base_score = self.calculate_recommendation_score(i)
            inst_5d_adj = int(safe_float(self.df['Inst_5D_Score_Adj'].iloc[i], 0))
            if base_score > 0:
                final_score = min(155, max(10, base_score + inst_adjs[i] + inst_5d_adj))
                if bool(self.df['Has_Hist_Trap_Peak'].iloc[i]) and safe_float(self.df['Hist_Peak_Dist_Pct'].iloc[i]) <= HEADROOM_WARN_PCT:
                    if bool(self.df['Is_Benign_Peak_Handover'].iloc[i]):
                        # 良性換手過峰豁免 80 分硬封頂，保留真實主升分數 (最高 155 分)
                        final_score = min(final_score, 155)
                    elif bool(self.df['Is_Weak_Right_Peak'].iloc[i]):
                        final_score = min(final_score, 65)
                    else:
                        final_score = min(final_score, 80)
                # 🌟 v11.6【佳世達/智原條款】：高乖離 (>=20%) 單日漲停/急漲股，於大盤逆風或缺乏投信波段鎖碼時，強制封頂 85 分 (退居觀察區、不佔 TOP 3 核心席次)
                if bool(self.df['Is_Overheat_LimitUp_Risk'].iloc[i]):
                    m_reg_i = str(self.df['Market_Regime_Tag'].iloc[i])
                    t5d_i = safe_float(self.df['Trust_5D_Lots'].iloc[i], 0.0) if 'Trust_5D_Lots' in self.df.columns else 0.0
                    if m_reg_i == "🔴 逆風" or t5d_i < 300:
                        final_score = min(final_score, STORM_OVERHEAT_CAP_SCORE)
            else:
                final_score = base_score
            scores.append(final_score)

        self.df['RecommendationScore'] = scores
        self.df['Score'] = scores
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

            if slope_val > 0.05:
                slope_str = f"↗ 翻揚 (+{slope_val:.2f})"
            elif slope_val < -0.05:
                slope_str = f"↘ 下彎 ({slope_val:.2f})"
            else:
                slope_str = f"→ 走平 ({slope_val:.2f})"
            slope_tags.append(slope_str)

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
        self.df['Wave_Stage'] = wave_tags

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
            is_climax_i = bool(curr.get('Is_Overheat_LimitUp_Risk', False))
            if is_climax_i:
                overheat_note = f" 🚨【佳世達/智原條款：季線乖離+{bias:.1f}%且單日急漲，嚴防隔日沖多殺多！嚴禁早盤A軌追高，次日壓在VWAP水下強制放棄B-1接刀】"
            elif bias > 18.0:
                overheat_note = f" (⚠️ 季線正乖離+{bias:.1f}%過大，嚴禁開盤追高，限回測防守)"
            else:
                overheat_note = ""
            century_note = " ⚠️ 逼近整數大關 (嚴禁早盤追高，限回測支撐掛單)" if bool(curr.get('Is_Near_Century_Hurdle', False)) else ""
            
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
                if bool(curr.get('Is_Benign_Peak_Handover', False)):
                    flow = "新起漲先鋒"
                    strat = f"🔥 謝氏帶量良性換手挑戰前高 (右峰量>=左峰0.618倍且法人鎖碼，B-1回測守穩VWAP或A軌帶量真突破狙擊){overheat_note}{century_note}"
                else:
                    flow = "多頭蓄勢/觀察"
                    if bool(curr.get('Is_Weak_Right_Peak', False)):
                        r_pct = int(round(safe_float(curr.get('Right_Peak_Vol_Ratio_Pct', 50.0))))
                        strat = f"🛑 逼近前高且右峰量縮背離 (5日均量僅左峰{r_pct}% < 61.8%，無量撞頂嚴禁早盤追高，待帶量實質突破前高){overheat_note}{century_note}"
                    else:
                        strat = f"⚠️ 逼近前高套牢區 (嚴禁早盤追高，僅限回測均線守穩小量試單){overheat_note}{century_note}"
            elif sig == "多頭蓄勢 (突破後回測支撐)":
                flow = "主升段續抱"
                if bool(curr.get('Is_Daily_Cave_Volume', False)):
                    strat = f"🐊 軌道 B-1：謝氏凹洞量洗盤止穩 (突破後量縮留腳守支撐，09:30~10:15確認站穩VWAP伏擊低接，防守設突破紅K低點){overheat_note}{century_note}"
                else:
                    strat = f"📈 軌道 A：持股續抱 / 回測頸線守穩低接 (防守設突破紅K低點){overheat_note}{century_note}"
            elif is_etf_or_etn:
                if self.is_tier1:
                    flow = "大盤/高息ETF (波段)"
                    strat = f"【🚀 軌道 A：大盤指數型ETF波段】(跟隨權值主升浪，波段防守設 10MA 或保本線){overheat_note}{century_note}"
                else:
                    flow = "主題/低量ETF/ETN (防滑價)"
                    strat = "【⚠️ 觀察指標：低流動性ETF/ETN】(日量稀少五檔真空，僅供大盤板塊觀察，嚴禁追價防滑價)"
            elif sc >= 100:
                flow = "新起漲先鋒"
                if self.is_tier1:
                    haven_tag = " 🛡️【逆風低乖離避風港】" if bool(curr.get('Is_Storm_Safe_Carrier', False)) else ""
                    strat = f"🚀 軌道 A：波段推進{haven_tag} (明日09:30站穩當日VWAP水上試單；在手良駒遇早盤急殺待縮量站回VWAP可買1張子單做T降成本){overheat_note}{century_note}"
                else:
                    strat = f"⚡ 軌道 B：敏捷狙擊 (B-1回測發動K 1/2 且站穩當日VWAP承接，早盤浮盈+1.2%~1.5%觸發晶技條款鎖利/移保本){overheat_note}{century_note}"
            elif sc >= 75:
                flow = "主升段續抱"
                strat = f"📈 軌道 A：持股續抱 (沿 5MA 推進，波段防守點設 10MA 或保本線){overheat_note}{century_note}"
            else: # 0 < sc < 75
                flow = "多頭蓄勢/觀察"
                strat = f"🛡️ 軌道 B：轉折防守 (嚴守發動K低點，回測 1/2 處分批承接){overheat_note}{century_note}"
            
            entry_strategies.append(strat)
            flow_tiers.append(flow)

        self.df['EntryStrategy'] = entry_strategies
        self.df['FlowTier'] = flow_tiers
        self.df['MarketTier'] = self.market_tier
        self.df['ETFTag'] = self.etf_tag

        return self.df

    # 相容別名
    run_all = run_analysis


LinJiaYangEngine = KaiserTradeEngine

__all__ = ['KaiserTradeEngine', 'LinJiaYangEngine', 'MarketStyleRadar', 'SectorMomentumEngine', 'evaluate_market_tier', 'get_etf_passive_tags']
