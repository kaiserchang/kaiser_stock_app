# -*- coding: utf-8 -*-
"""
================================================================================
Kaiser 量化交易系統 v12.4 北極星雙輪驅動・季線下雙向做T活水與主流破底翻開源旗艦版
(Kaiser-K-Trade Engine v12.4 North Star Dual-Engine, Bidirectional T-Trade & Crown Purification Open-Source Flagship)
分級主控攻擊量(1.20x/1.382x)、0.618右峰量縮背離、良性換手過峰豁免權、日K凹洞量洗盤止穩、
高箱型老牛封頂續抱(台泥/合庫金條款)、大底破繭死鎖解封、底部糾結蓄勢(準備突破)偵測與百倍極速運算核心
================================================================================
版本：v12.4 Kaiser 北極星雙輪驅動・季線下雙向做T活水與修正案 A 皇冠區淨化開源旗艦版 (2026-11-13 新增【v12.4 修正案A條款：① 4174浩鼎停牌/非當日行情自動歸零；② 8089康全電訊季乖離>=35%封頂85分；③ 3029零壹當日法人轉賣<=-500張標記逢高調節並封頂120分】；2026-11-10 v12.3 守護季線下雙向做T活水；2026-11-09 v12.2 主流破底翻強攻；2026-11-06 v12.1 北極星雙輪驅動)
  1. 台泥/合庫金條款：無攻擊量之『主升段多頭排列』強制封頂 82 分歸入持股續抱區，近 40 日高箱型位階 (>=78%) 未帶量突破前高或連漲末段老牛嚴禁混入 TOP 3 新買進池；5 日法人淨賣超 (>=500張) 強制扣分並取消逆風避風港加權；
  2. 大底破繭死鎖解封與季線首根起漲加權：修正 250 日無差別套牢牆死鎖 Bug，解封『👑 大底破繭 (長期整理突破)』，並對季線旁低乖離 (0%~8.5%) 帶量突破且法人鎖碼之首根起漲股豁免箱型中軸扣分、改授 +10 分起漲加權；
  3. 新增『🌱 底部糾結蓄勢 (準備突破)』偵測引擎：自動發掘近 25 日箱型振幅收斂 (<=15%)、均線高度糾結 (<=3.8%)、法人悄悄鎖碼且兵臨箱頂頸線城下之準突破好股；
  4. 低流動性主題 ETF 封頂 25 分與避雷針全攔截】；完整繼承 v11.7 NumPy 1D 極速渦輪引擎與 latest_only 零誤差通道)
負責人：Kaiser (張登凱)
量化架構：小K (專屬量化副手)
特性：全自包含、零子目錄依賴、完全相容 Streamlit k_radar.py 與富邦哨兵 v3.9 所有資料流與欄位
================================================================================
"""

import os
import sys
import gc
try:
    import resource
    _soft_lim, _hard_lim = resource.getrlimit(resource.RLIMIT_NOFILE)
    _target_lim = 10240 if (_hard_lim == resource.RLIM_INFINITY or _hard_lim >= 10240) else _hard_lim
    if _soft_lim < _target_lim:
        resource.setrlimit(resource.RLIMIT_NOFILE, (_target_lim, _hard_lim))
except Exception:
    pass

import re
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


CORE_LIQUID_ETFS = {"0050", "006208", "0052", "00713", "0056", "00878", "00919", "00929", "00940", "00881", "00882", "00891", "00935"}
CORE_ETF_SHORT_MAP = {"50": "0050", "52": "0052", "56": "0056", "713": "00713", "878": "00878", "881": "00881", "882": "00882", "891": "00891", "919": "00919", "929": "00929", "935": "00935", "940": "00940"}


def normalize_tw_code(code_val, name_val: str = "") -> str:
    c = str(code_val or "").strip()
    if c.endswith(".0"):
        c = c[:-2]
    n = str(name_val or "").strip()
    is_etf = ("[ETF]" in n) or ("ETF" in n.upper())
    is_etn = ("[ETN]" in n) or ("ETN" in n.upper())
    if c in CORE_ETF_SHORT_MAP:
        return CORE_ETF_SHORT_MAP[c]
    if is_etn:
        if not c.startswith("02"):
            c = c.zfill(6)
        return c
    if is_etf:
        if not c.startswith("00"):
            if len(c) <= 2:
                c = c.zfill(4)
            elif len(c) == 4 and c.startswith("0") and not c.startswith("00"):
                c = "0" + c
            elif len(c) in (3, 4):
                c = "00" + c
        return c
    if c.isdigit():
        if len(c) <= 2:
            return c.zfill(4)
        if len(c) == 3:
            return "00" + c
        if len(c) == 4 and c.startswith("0") and not c.startswith("00"):
            return "0" + c
    return c


# ==============================================================================
# 🎛️ 【v10.9 ~ v11.8 核心可微調參數控制台】 (Kaiser Tunable Config)
# ==============================================================================
# --- v10.9 & v11.4 萬海/大成鋼條款 & 歷史套牢冤魂偵測參數 ---
PEAK_MIN_AGE_DAYS = 6             # 參數 1 [時間隔離]：只檢驗至少 6 個交易日以前 (idx-120 ~ idx-6) 的歷史高點；近 1~5 日創高屬當下多頭波，100% 豁免天花板懲罰
PEAK_DRAWDOWN_MIN_PCT = 8.0       # 參數 2 [深跌驗證]：歷史高點發生後，後續最低價須曾回檔 >= 8.0%，才確認為「實質套牢山頭」(排除高檔強勢橫盤整理)
PEAK_VOL_RATIO_MIN = 1.8          # 參數 3 [山頂天量]：歷史山頭頭部區間 (High>=前高*0.94 或 ±5日) 最大量 >= 60日均量之 1.8 倍，確認左峰堆滿套牢冤魂籌碼
HEADROOM_WARN_PCT = 8.0           # 參數 4 [逼近警戒]：現價距離歷史天量山頭 <= 8.0% 時，啟動「逼近前高套牢區」預警與漸進折價
UPPER_SHADOW_REJECT_PCT = 2.5     # 參數 5 [避雷針過濾]：當日上影線幅度 ((High - max(Open, Close))/Close) >= 2.5% 且長於實體 1.2 倍，判定為「衝高受阻」取消攻擊K資格
PURE_PEAK_CEILING_DIST_PCT = 6.0  # 參數 5A [大成鋼條款-純價格前高防呆]：前高曾回檔 >= 8% 且現價距前高 <= 6.0% (未突破) 時，強制檢驗前高天花板
RIGHT_PEAK_WEAK_VOL_RATIO = 0.618 # 參數 5B [謝佳穎0.618黃金分割-右峰量縮背離]：逼近前高時若當下 5日均量與當日量皆 < 左峰最大量之 0.618 (61.8%)，判定為「無量右峰撞頂」，封頂 65 分
BOX_CEILING_WARN_LOW_PCT = 75.0   # 參數 5C [大成鋼條款-箱型前高反壓下界]：箱型位階 75%~95% 且未突破前高者，改標記「⚠️ 箱型前高反壓區 (扣20分)」
BOX_TRUE_BREAKOUT_MIN_PCT = 95.0  # 參數 5D [大成鋼條款-真創高箱型門檻]：箱型位階 >= 95% 且實質突破前高者，方標記為「🚀 箱型創高強勢區」

# --- v11.5 謝佳穎主控盤量價心法參數 (與富邦哨兵 v3.8/v3.9 100% 同步) ---
TIER1_ATTACK_VOL_RATIO = 1.20     # 參數 5E [謝氏分級攻擊量-大航母良駒]：Tier 1 權值/ETF 攻擊K量能門檻 >= 5日均量 × 1.20 倍 (對齊哨兵 CARRIER)
TIER2_ATTACK_VOL_RATIO = 1.382    # 參數 5F [謝氏分級攻擊量-轉折與烈馬]：Tier 2 中小型股黃金分割攻擊K量能門檻 >= 5日均量 × 1.382 倍 (對齊哨兵 PIVOT/VOLATILE)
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

# --- v11.8 破繭獵手・告別高點老牛與底部糾結蓄勢參數 (2026-11-03 實戰進化) ---
HIGH_BOX_EXHAUSTION_PCT = 78.0                 # 參數 23 [台泥/合庫金條款-高箱型警戒門檻]：近 40 日箱型位階 >= 78.0% 且未帶量突破箱頂者，視為高檔末段反壓區
TREND_HOLD_MAX_SCORE = 82                      # 參數 24 [台泥/合庫金條款-純多頭排列續抱封頂]：無當日攻擊K表態之「主升段多頭排列」強制封頂 82 分(歸入持股續抱區，禁入新買進 TOP 3)
HIGH_BOX_NON_BREAKOUT_CAP = 80                 # 參數 25 [台泥/合庫金條款-高箱型未突破封頂]：位處箱型 >= 78% 高檔卻未突破前高或量能不足者，推薦分數強制封頂 80 分
FRESH_LOW_BASE_MAX_BIAS_PCT = 8.5              # 參數 26 [鴻海/華航條款-季線起漲低乖離上限]：季線乖離 0% ~ 8.5% 帶量突破月線與 MVWAP 且法人鎖碼者，豁免箱型中軸扣分並加 10 分
FRESH_BREAKOUT_BONUS = 10                      # 參數 27 [破繭首根起漲加權]：底部或季線附近首根帶量突破起漲加權 +10 分
COILED_BASE_LOOKBACK_DAYS = 25                 # 參數 28 [底部糾結蓄勢視窗]：近 25 日底部橫盤整理收斂視窗
COILED_MAX_RANGE_PCT = 15.0                    # 參數 29 [底部糾結最大振幅]：近 25 日高低振幅 <= 15.0% 視為底部箱型高度收斂
COILED_MAX_MA_DIFF_PCT = 3.8                   # 參數 30 [均線糾結門檻]：月線與季線乖離差 |MA20-MA60|/MA60 <= 3.8% 視為均線糾結
COILED_NECKLINE_BUFFER_PCT = 3.2               # 參數 31 [兵臨頸線距離]：收盤價距離近 25 日收盤箱頂 <= 3.2% 視為蓄勢待發準備突破
COILED_PRE_BREAKOUT_BASE_SCORE = 88            # 參數 32 [底部糾結蓄勢基礎分]：符合底部糾結蓄勢且法人偏多吃貨者，基礎分 88 分(加計籌碼後達 95~115 分)

# --- v11.9 雷老闆大戶前期動作三大探針參數 (師父商學院 EP36 溫水煮青蛙與籌碼純度進化) ---
STEALTH_ACCUM_LOOKBACK_DAYS = 5                # 參數 33 [溫水煮青蛙視窗]：回溯近 5 個交易日檢驗大戶壓價吃貨
STEALTH_ACCUM_MIN_DAYS = 3                     # 參數 34 [溫水吃貨最小天數]：5 日內至少 3 日出現「法人買超且漲幅壓在溫水區」
STEALTH_DAILY_MIN_PCT = -1.2                   # 參數 35 [溫水吃貨單日漲幅下界]：單日漲跌幅 >= -1.2% (抗跌洗盤不破線)
STEALTH_DAILY_MAX_PCT = 3.5                    # 參數 36 [溫水吃貨單日漲幅上界]：單日漲幅 <= +3.5% (雷老闆：大戶買到 3% 就停，絕不買到 9% 墊高成本)
STEALTH_MIN_INST_LOTS = 80                     # 參數 37 [溫水吃貨單日法人門檻]：當日三大法人買超 >= 80 張 或 投信買超 >= 25 張
STEALTH_MAX_BOX_POS_PCT = 68.0                 # 參數 38 [溫水吃貨箱型位階上限]：近 40 日箱型位階 <= 68.0% (確保處於低基期或起漲初期)
STEALTH_ACCUM_BONUS = 15                       # 參數 39 [溫水煮青蛙吃貨加分]：觸發「🐸 大戶溫水吃貨」額外加權 +15 分
INST_PURITY_CONT_MIN_DAYS = 3                  # 參數 40 [真波段連買天數門檻]：外資或投信連續買超 >= 3 日視為真波段大戶鎖碼
INST_PURITY_LOCK_BONUS = 10                    # 參數 41 [真波段連買純度加分]：投信連買 >= 3 日或外資連買 >= 4 日溫水鎖碼加權 +10 分
DAYTRADE_FAKE_FOREIGN_SURGE_PCT = 7.5          # 參數 42 [假外資隔日沖急漲門檻]：前 4 日無買盤/賣超，僅在當日急漲 >= 7.5% 單日暴買，視為疑似隔日沖點火
DAYTRADE_WASHOUT_LOOKBACK_DAYS = 4             # 參數 43 [隔日沖洗盤換手視窗]：回溯前 1~3 日是否曾出現急漲 (>=5.5%) 或爆量洗盤
DAYTRADE_WASHOUT_TAKEOVER_BONUS = 15           # 參數 44 [大戶換手承接洗盤加分]：洗盤後量縮守均線且當日法人由賣轉買/續買承接，額外加權 +15 分

# --- v12.1 北極星雙輪驅動・波段賺月薪＆當沖賺日薪雙棲適性探針參數 (2026-11-06 實戰進化) ---
DAYTRADE_ATR5_MIN_PCT = 3.2                    # 參數 45 [北極星當沖5日均幅門檻]：近 5 日平均振幅 >= 3.2% 具備日內當沖跳動 2~4 檔與扣抵摩擦成本空間
DAYTRADE_TODAY_RANGE_MIN_PCT = 3.5             # 參數 46 [北極星當日振幅門檻]：當日高低振幅 >= 3.5% 視為日內高波動活水
DAYTRADE_HIGH_TURNOVER_ATR_PCT = 3.5           # 參數 47 [純當沖高周轉振幅門檻]：5日均幅 >= 3.5% 或當日振幅 >= 3.8% 且帶量 >= 1.20x，即使波段位階高檔封頂仍列為日內當沖獵靶
DAYTRADE_CARRIER_T0_MIN_PCT = 1.8              # 參數 48 [良駒/ETF日內做T振幅門檻]：Tier 1 大航母良駒或 ETF 5日均幅 >= 1.8% 或當日振幅 >= 2.0% 具備紫線破底翻做 T 價差空間
DAYTRADE_MIN_VOL_LOTS = 2500.0                 # 參數 49 [當沖五檔流動性門檻]：5 日均量 >= 2,500 張 或 5 日均成交額 >= 1.5 億元，確保日內子母單進出零滑價
DAYTRADE_CLOSE_STRENGTH_MIN = 0.50             # 參數 50 [日內收盤強勢度門檻]：(Close - Low) / (High - Low) >= 0.50 確保收盤站穩日內中軸之上
DAYTRADE_PRICE_MIN = 15.0                      # 參數 51 [當沖黃金Tick下界]：股價 >= 15 元
DAYTRADE_PRICE_MAX = 500.0                     # 參數 52 [當沖黃金Tick上界]：股價 <= 500 元 (最佳五檔跳動區間)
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


# --- v12.5 威科夫三大物理印記與 40 日區間 POC 全天候短線排雷模組 (2026-11-28 實戰進化) ---
ENABLE_WYCKOFF_ENGINE = True            # 總開關：啟用威科夫短線排雷與 40 日區間 POC (False 可一鍵切回純 v12.4 基準做 A/B 回測)
ENABLE_FUBON_40D_POC = True             # Pro 專屬開關：Stage 2 呼叫富邦歷史 60 分 K 聚合精準 40D POC（失敗/429 自動降級日 K 分桶）
WYCKOFF_RANGE_LOOKBACK = 40             # 40 日短線區間視窗（對齊既有 40 日箱體，符合短線操作節奏）
WYCKOFF_VOL_MA_DAYS = 20                # 努力與結果量能基準：20 日均量
WYCKOFF_EFFORT_VOL_RATIO = 1.50         # 巨量窄實體門檻：>= 1.5x 20日均量
WYCKOFF_NARROW_BODY_RATIO = 0.30        # 窄實體門檻：|Close - Open| / (High - Low) <= 0.30
WYCKOFF_EFFORT_PENALTY = 20             # 巨量窄實體滯漲扣分
WYCKOFF_EFFORT_CAP = 85                 # 巨量窄實體滯漲封頂
WYCKOFF_UTAD_PENALTY = 15               # v12.5.1 UTAD 假突破回落加扣分
WYCKOFF_UTAD_CAP = 75                   # UTAD 假突破回落封頂
WYCKOFF_LPSY_CAP = 65                   # SOW 破冰後 LPSY 無量弱彈封頂
WYCKOFF_SPRING_BONUS = 18               # Spring 彈簧黃金坑加分（保守溫和）
WYCKOFF_CAUSE_MIN_DAYS = 15             # 短線因果堆積天數門檻（15~20 交易日）
WYCKOFF_CAUSE_BAND_HALF_PCT = 0.09      # 橫盤箱體半寬（±9%，總振幅 <= 18%）
WYCKOFF_CAUSE_BONUS = 10                # 因果飽滿加分（v12.5.1 收緊為強勢收紅且站穩40D POC）
WYCKOFF_NO_CAUSE_PENALTY = 15           # v12.5.1 無底急噴排雷扣分（因果 < 5日且高檔追價）
WYCKOFF_NO_CAUSE_CAP = 95               # v12.5.1 無底急噴排雷封頂

# 🌟 v12.6 權證小哥 EP86 布林位階・壓縮蓄勢・地板爆量・KD過熱分流常數（2年雙軌實證定案）
ENABLE_EP86_ENGINE = True               # 總開關：啟用 EP86 布林／地板股／KD 輔助濾網
EP86_BB_SQUEEZE_BONUS = 8               # 壓縮蓄勢加分（實證 T+1/T+3 勝率 55.6%、觸損降 23.1%）
EP86_BB_OVERHEAT_RANK = 8.5             # 布林過熱位階門檻（與哨兵 v5.4.0 對齊）
EP86_KD_FIRST_OVERBOUGHT_PENALTY = 10   # 剛進 KD>80（未滿3日鈍化）扣分（實證觸損率 70%）
EP86_FLOOR_VOL_MULT = 2.0               # 地板股急殺爆量倍數（實證 2.0x 全面勝過 1.8x）
EP86_FLOOR_QUANTILE = 0.05              # 月線負乖離 95% 極端地板分位（優先2年480日、不足退1年240日）

# 🌟 v12.7 230 筆歷史戰令實證「攻擊股低接兩刀切 ＆ 破底翻降權 ＆ 健康主升段解封」常數（2026-12-12 定案）
REBOUND_BELOW_MA60_CAP_SCORE = 88       # 季線下非 ETF 破底翻封頂 88 分（實證 T+5 勝率僅 7.1%、觸損 68.2%；退居短打觀察池不霸佔 TOP 3+2）
REBOUND_ABOVE_MA60_CAP_SCORE = 115      # 季線上非 ETF 破底翻溫和封頂 115 分（實證 T+5 勝率僅 27.3%，不再搶走 120~155 皇冠區）
MAIN_UPTREND_HEALTHY_CAP_SCORE = 125    # 健康主升段多頭排列（季線上、乖離<=18%、法人未賣超、無 UTAD/LPSY）豁免高檔箱頂 82 分鎖，解封至 125 分
MAIN_UPTREND_HEALTHY_BASE_BOOST = 22    # 健康主升段基礎分加權（補足 base=80 過低問題，使其能與多頭蓄勢/大底破繭公平競爭）

# 🌟 v12.8 實戰精準校準補丁（藥華藥/信邦條款・5日過熱快閃・盤前預期回測甜價帶・在手庫存收站/收貼POC語意精準化，2026-12-20 定案）
MAIN_UPTREND_MIN_MA60_SLOPE = -0.05     # [P0 藥華藥/信邦條款] 健康主升段豁免 82 分鎖與 +22 加權，必備「季線5日斜率 >= -0.05」（防季線仍明顯下彎之反彈誤解封）
RET_5D_APPEND_MIN_PCT = 15.0            # [P1 5日累計漲幅標註門檻] 近 5 日累計漲幅 >= 15.0% 時，於箱型結構標籤補掛「｜5日+XX.X%」
RET_5D_OVERHEAT_FLASH_PCT = 20.0        # [P1 過熱快閃禁留倉門檻] 近 5 日累計漲幅 >= 20.0%（對齊哨兵 v5.4.5+ 升級#6）
BB_RANK_OVERHEAT_FLASH_MIN = 9.0        # [P1 過熱快閃布林門檻] BB_Rank >= +9.0（極端布林過熱，對齊哨兵升級#6）
INV_POC_WARM_BUFFER_PCT = 0.003         # [P2 收站/收貼POC語意精準化] 收盤 >= POC 稱「收站POC鐵底」；低於 POC 但於 -0.3% 內稱「收貼POC溫水區」


def _round_tw_tick_v128(price: float) -> float:
    """依台股升降單位對齊甜價帶數值，確保掛單價位可直接對接哨兵"""
    if price <= 0 or not np.isfinite(price):
        return 0.0
    if price < 10.0:
        step = 0.01
    elif price < 50.0:
        step = 0.05
    elif price < 100.0:
        step = 0.1
    elif price < 500.0:
        step = 0.5
    elif price < 1000.0:
        step = 1.0
    else:
        step = 5.0
    return round(round(price / step) * step, 2)


def _compute_b1_sweet_zone(
    close_p: float,
    ma5_p: float = 0.0,
    mvwap20_p: float = 0.0,
    poc_day_p: float = 0.0,
    poc_40d_p: float = 0.0,
    bar_low_p: float = 0.0,
    bar_open_p: float = 0.0,
):
    """
    🌟 v12.8 [P1] 自動估算「盤前預期回測甜價帶」(low, high)：
    對齊哨兵 v5.4.5+ 升級#4 / Bug#19，為 [🎯B-1優先池] 與 [🔋蓄力觀察池] 標的，
    結合當日 POC / 40D 區間 POC / 20日 MVWAP / MA5 / 當日低點與紅K中軸，
    推算次日溫和回測 -0.5% ~ -3.5% 之實戰承接帶，避免早盤跳空追高。
    """
    if close_p <= 0 or not np.isfinite(close_p):
        return 0.0, 0.0

    min_bound = close_p * 0.945
    max_bound = close_p * 0.996

    candidates = []
    for v in (poc_day_p, poc_40d_p, mvwap20_p, ma5_p, bar_low_p):
        if v and np.isfinite(v) and (min_bound <= v <= max_bound):
            candidates.append(float(v))
    if bar_open_p and np.isfinite(bar_open_p) and close_p > bar_open_p * 1.015:
        mid_p = 0.5 * (float(bar_open_p) + float(close_p))
        if min_bound <= mid_p <= max_bound:
            candidates.append(mid_p)

    if len(candidates) >= 2:
        # 優先取最靠近收盤價的前 3 個有效支撐錨點，避免極端遠離的單一均線拉寬區間
        candidates_sorted = sorted(candidates, reverse=True)[:3]
        raw_high = min(close_p * 0.994, max(candidates_sorted))
        raw_low = max(close_p * 0.960, min(candidates_sorted))
        if raw_high - raw_low < close_p * 0.006:
            raw_low = max(close_p * 0.960, raw_high * 0.986)
    elif len(candidates) == 1:
        a = candidates[0]
        if a >= close_p * 0.985:
            raw_high = min(close_p * 0.994, a)
            raw_low = max(close_p * 0.965, a * 0.985)
        else:
            raw_low = max(close_p * 0.960, a)
            raw_high = min(close_p * 0.994, max(a * 1.012, close_p * 0.988))
    else:
        # 無均線/POC落於近端支撐窗內時，採標準溫和回測帶 (-2.5% ~ -1.0%)
        raw_low = close_p * 0.975
        raw_high = close_p * 0.990

    low_p = _round_tw_tick_v128(raw_low)
    high_p = _round_tw_tick_v128(raw_high)
    if high_p >= close_p:
        high_p = _round_tw_tick_v128(close_p * 0.993)
    if low_p >= high_p:
        low_p = _round_tw_tick_v128(high_p * 0.985)
    if low_p >= high_p:
        low_p = round(max(0.01, high_p - 0.05), 2)
    return low_p, high_p


def _compute_daily_range_poc(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, vols: np.ndarray, bins: int = 24):
    """
    🌟 v12.5 方案 A（零 API 消耗・純日 K 分桶法）：
    將近 40 日每日成交量依當日 [Low, High] 區間分配至價格格點（收盤價加權），
    輸出 (range_poc_price, poc_concentration_pct)。
    """
    if len(closes) == 0:
        return 0.0, 0.0
    p_min = float(np.nanmin(lows))
    p_max = float(np.nanmax(highs))
    if not np.isfinite(p_min) or not np.isfinite(p_max) or p_max <= 0:
        return 0.0, 0.0
    if p_max - p_min < 1e-6:
        return round(float(closes[-1]), 2), 100.0

    edges = np.linspace(p_min, p_max, bins + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    hist = np.zeros(bins, dtype=np.float64)
    for h_v, l_v, c_v, v_v in zip(highs, lows, closes, vols):
        if v_v <= 0 or not (np.isfinite(h_v) and np.isfinite(l_v) and np.isfinite(c_v)):
            continue
        mask = (centers >= l_v) & (centers <= h_v)
        if not np.any(mask):
            idx_c = int(np.argmin(np.abs(centers - c_v)))
            hist[idx_c] += float(v_v)
        else:
            # 三角權重：貼近收盤價的價位權重較高
            dist = np.abs(centers[mask] - c_v)
            span = max(float(h_v - l_v), 1e-6)
            w = np.maximum(0.25, 1.0 - (dist / span) * 0.75)
            w_sum = float(np.sum(w))
            hist[mask] += float(v_v) * (w / w_sum)

    tot = float(np.sum(hist))
    if tot <= 0:
        return round(float(closes[-1]), 2), 0.0
    peak_idx = int(np.argmax(hist))
    lo_b = max(0, peak_idx - 1)
    hi_b = min(bins, peak_idx + 2)
    conc_pct = round(float(np.sum(hist[lo_b:hi_b]) / tot * 100.0), 1)
    return round(float(centers[peak_idx]), 2), conc_pct


def get_etf_passive_tags(stock_code: str, stock_name: str = "") -> dict:
    code = normalize_tw_code(stock_code, stock_name)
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
def evaluate_market_tier(stock_code: str, latest_row: dict = None, stock_name: str = "") -> dict:
    code_str = normalize_tw_code(stock_code, stock_name)
    etf_info = get_etf_passive_tags(stock_code=code_str, stock_name=stock_name)
    is_passive_target = etf_info.get('is_passive_target', False)
    etf_tag = etf_info.get('etf_tag', '💡 純內資無被動')
    etf_bonus = etf_info.get('etf_bonus', 0)
    
    amt = safe_float(latest_row.get('Amount_100M', 0)) if (latest_row is not None and len(latest_row) > 0) else 0.0
    vol = safe_float(latest_row.get('Volume', 0)) if (latest_row is not None and len(latest_row) > 0) else 0.0
    
    if code_str.startswith("00") or code_str.startswith("02"):
        is_liquid_etf = bool(code_str in CORE_LIQUID_ETFS)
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
# 核心引擎類別：KaiserTradeEngine (v11.8 破繭獵手與極速渦輪旗艦版)
# ==============================================
class KaiserTradeEngine:
    """
    Kaiser 量化交易核心分析引擎 (v11.8 破繭獵手・告別追高與極速渦輪旗艦版)
    - 採用 NumPy 1D 零拷貝陣列運算核心取代傳統逐列 Pandas .iloc 與 DataFrame 切片，消滅單檔近 500 萬次函數呼叫。
    - 支援 latest_only=True 極速雷達掃描模式（僅針對最新收盤 K 棒計算複雜視窗標籤與分數），單檔耗時 <5ms！
    - v11.8 強化：攔截高箱型無量老牛混入新買進池、解鎖「👑 大底破繭 (長期整理突破)」、新增「🌱 底部糾結蓄勢 (準備突破)」偵測。
    """

    def __init__(self, df, stock_code="", stock_name="", market_pct=0.0, market_regime="🟡 震盪", inst_data=None, latest_only=False):
        self.df = df.copy()
        self.stock_name = str(stock_name).strip() if stock_name else ""
        self.stock_code = normalize_tw_code(stock_code, self.stock_name) if stock_code else ""
        self.market_pct = safe_float(market_pct, 0.0)
        self.market_regime = str(market_regime).strip() if market_regime else "🟡 震盪"
        self.inst_data = inst_data
        self.latest_only = bool(latest_only)
        
        if not self.stock_code and 'Stock_ID' in self.df.columns and len(self.df) > 0:
            self.stock_code = str(self.df['Stock_ID'].iloc[-1]).strip().zfill(4)
        if not self.stock_name and 'Stock_Name' in self.df.columns and len(self.df) > 0:
            self.stock_name = str(self.df['Stock_Name'].iloc[-1]).strip()

        self._weekly_initialized = False
        if not self.latest_only:
            self._prepare_weekly_indicators()
        self._prepare_indicators()

    def _sync_numpy_views(self):
        """將核心欄位同步為 NumPy 1D 陣列，供各判斷函數以 O(1) 零拷貝速度存取"""
        n = len(self.df)
        if n == 0:
            return
        self._o = self.df['Open'].to_numpy(dtype=float)
        self._h = self.df['High'].to_numpy(dtype=float)
        self._l = self.df['Low'].to_numpy(dtype=float)
        self._c = self.df['Close'].to_numpy(dtype=float)
        self._v = self.df['Volume'].to_numpy(dtype=float)
        self._ma5 = self.df['MA5'].to_numpy(dtype=float)
        self._ma10 = self.df['MA10'].to_numpy(dtype=float)
        self._ma20 = self.df['MA20'].to_numpy(dtype=float)
        self._ma60 = self.df['MA60'].to_numpy(dtype=float)
        self._ma60_slope = self.df['MA60_Slope'].fillna(0.0).to_numpy(dtype=float)
        self._ma60_bias = self.df['MA60_Bias'].fillna(0.0).to_numpy(dtype=float)
        self._ma_diff = self.df['MA_Diff_Pct'].fillna(0.0).to_numpy(dtype=float)
        self._gain_20d = self.df['Gain_20D'].fillna(0.0).to_numpy(dtype=float)
        self._vol_ma5 = self.df['Vol_MA5'].fillna(0.0).to_numpy(dtype=float)
        self._vol_ma5_ratio = self.df['Vol_MA5_Ratio'].fillna(1.0).to_numpy(dtype=float)
        self._amt_100m = self.df['Amount_100M'].fillna(0.0).to_numpy(dtype=float)
        self._amt_ma5_100m = self.df['Amount_MA5_100M'].fillna(0.0).to_numpy(dtype=float)
        self._body = self.df['Body'].fillna(0.0).to_numpy(dtype=float)
        self._pct_chg = self.df['Pct_Change'].fillna(0.0).to_numpy(dtype=float)
        self._range_pct = self.df['Intraday_Range_Pct'].fillna(0.0).to_numpy(dtype=float) if 'Intraday_Range_Pct' in self.df.columns else np.zeros(n)
        self._atr5_pct = self.df['ATR_5D_Pct'].fillna(0.0).to_numpy(dtype=float) if 'ATR_5D_Pct' in self.df.columns else np.zeros(n)
        self._close_str = self.df['Close_Strength_Ratio'].fillna(0.5).to_numpy(dtype=float) if 'Close_Strength_Ratio' in self.df.columns else np.full(n, 0.5)
        self._mvwap20 = self.df['MVWAP_20'].fillna(0.0).to_numpy(dtype=float)
        self._dif = self.df['DIF'].fillna(0.0).to_numpy(dtype=float)
        self._macd_sig = self.df['MACD_Signal'].fillna(0.0).to_numpy(dtype=float)
        self._macd_hist = self.df['MACD_Hist'].fillna(0.0).to_numpy(dtype=float)
        self._up_rej = self.df['Is_Upper_Shadow_Reject'].fillna(False).to_numpy(dtype=bool)
        self._low_sh_ratio = self.df['Lower_Shadow_Ratio'].fillna(0.0).to_numpy(dtype=float)
        self._box_pos = self.df['Box_Pos_Pct'].fillna(50.0).to_numpy(dtype=float)
        self._box_rng = self.df['Box_Range_Pct'].fillna(0.0).to_numpy(dtype=float)
        self._box_h40 = self.df['Box_High_40'].fillna(0.0).to_numpy(dtype=float)
        self._box_l40 = self.df['Box_Low_40'].fillna(0.0).to_numpy(dtype=float)
        self._rs_val = self.df['RS_Value'].fillna(0.0).to_numpy(dtype=float)
        self._i5d = self.df['Inst_5D_Lots'].fillna(0.0).to_numpy(dtype=float)
        self._t5d = self.df['Trust_5D_Lots'].fillna(0.0).to_numpy(dtype=float)
        self._t5d_days = self.df['Trust_5D_Buy_Days'].fillna(0).to_numpy(dtype=int)
        self._max_vol = float(np.max(self._v)) if n > 0 else 0.0

    def _prepare_indicators(self):
        """計算基礎技術指標、均線指標、MVWAP/AVWAP、季線斜率/MACD、箱型位階、整數關卡、謝氏主控量價與大盤RS"""
        n = len(self.df)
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
        max_vol = self.df['Volume'].max() if n > 0 else 0
        vol_multiplier = 1.0 if max_vol > 10000 else 1000.0
        self.df['Amount_100M'] = ((self.df['Close'] * self.df['Volume'] * vol_multiplier) / 100000000.0).round(2)
        self.df['Amount_MA5_100M'] = self.df['Amount_100M'].rolling(window=5, min_periods=1).mean().round(2)

        # 實體與漲跌幅
        self.df['Body'] = self.df['Close'] - self.df['Open']
        self.df['Body_Abs'] = self.df['Body'].abs()
        self.df['Range'] = self.df['High'] - self.df['Low']
        self.df['Pct_Change'] = self.df['Close'].pct_change().fillna(0.0) * 100

        # 🌟 v12.1 新增：當日振幅% (Intraday_Range_Pct)、5日平均振幅% (ATR_5D_Pct) 與日內收盤強勢度 (Close_Strength_Ratio)
        prev_close_s = self.df['Close'].shift(1).fillna(self.df['Open']).replace(0, 1.0)
        self.df['Intraday_Range_Pct'] = ((self.df['High'] - self.df['Low']) / prev_close_s * 100.0).round(2)
        self.df['ATR_5D_Pct'] = self.df['Intraday_Range_Pct'].rolling(window=5, min_periods=1).mean().round(2)
        self.df['Close_Strength_Ratio'] = ((self.df['Close'] - self.df['Low']) / self.df['Range'].replace(0, 1.0)).clip(0.0, 1.0).round(2)

        # 20日成交量加權平均成本 (MVWAP_20)
        vol_price = self.df['Close'] * self.df['Volume']
        self.df['MVWAP_20'] = (vol_price.rolling(window=20, min_periods=1).sum() / self.df['Volume'].rolling(window=20, min_periods=1).sum().replace(0, 1)).round(2)
        self.df['MVWAP20'] = self.df['MVWAP_20']

        # 先準備 Market Tier 與法人 5 日鎖碼指標
        self._prepare_market_tier()
        self._prepare_institutional_indicators()

        # 🌟 任務 1.16 (v11.0 模組一): 近 40 日箱型位階因子
        self.df['Box_High_40'] = self.df['High'].rolling(window=BOX_LOOKBACK_DAYS, min_periods=5).max()
        self.df['Box_Low_40'] = self.df['Low'].rolling(window=BOX_LOOKBACK_DAYS, min_periods=5).min()
        box_span = (self.df['Box_High_40'] - self.df['Box_Low_40']).replace(0, 1.0)
        self.df['Box_Range_Pct'] = ((self.df['Box_High_40'] - self.df['Box_Low_40']) / self.df['Box_Low_40'].replace(0, 1.0) * 100.0).round(2)
        self.df['Box_Pos_Pct'] = (((self.df['Close'] - self.df['Box_Low_40']) / box_span) * 100.0).clip(0.0, 100.0).round(1)

        # 🌟 任務 1.19 & v12.2 升級: 大盤氣候與個股相對強度探針 (新增大盤強彈 >=+1.5% 破底翻順風識別，杜絕暴漲日誤判為逆風)
        if self.market_pct >= 1.5 or "破底翻" in self.market_regime:
            norm_regime = "🟢 順風"
        elif "逆風" in self.market_regime or "BEAR" in self.market_regime.upper() or self.market_pct <= -1.0:
            norm_regime = "🔴 逆風"
        elif "順風" in self.market_regime or "BULL" in self.market_regime.upper() or self.market_pct >= 0.5:
            norm_regime = "🟢 順風"
        else:
            norm_regime = "🟡 震盪"
        self.norm_regime = norm_regime
        self.df['Market_Regime_Tag'] = norm_regime
        self.df['RS_Value'] = (self.df['Pct_Change'] - self.market_pct).round(2)

        # 上影線避雷針、下影線留腳指標
        upper_top = np.maximum(self.df['Open'].to_numpy(dtype=float), self.df['Close'].to_numpy(dtype=float))
        lower_bot = np.minimum(self.df['Open'].to_numpy(dtype=float), self.df['Close'].to_numpy(dtype=float))
        self.df['Upper_Shadow'] = (self.df['High'] - upper_top).clip(lower=0.0)
        self.df['Lower_Shadow'] = (lower_bot - self.df['Low']).clip(lower=0.0)
        self.df['Upper_Shadow_Pct'] = (self.df['Upper_Shadow'] / self.df['Close'].replace(0, 1) * 100).round(2)
        self.df['Lower_Shadow_Ratio'] = (self.df['Lower_Shadow'] / self.df['Range'].replace(0, 1)).round(2)
        self.df['Is_Upper_Shadow_Reject'] = (
            (self.df['Upper_Shadow_Pct'] >= UPPER_SHADOW_REJECT_PCT) &
            (self.df['Upper_Shadow'] > self.df['Body_Abs'] * 1.2)
        )

        # 同步 NumPy 1D 陣列
        self._sync_numpy_views()

        if n == 0:
            return

        c_arr = self._c
        o_arr = self._o
        h_arr = self._h
        l_arr = self._l
        v_arr = self._v
        ma20_arr = self._ma20
        ma60_arr = self._ma60
        vol_ma5_arr = self._vol_ma5
        vol_ratio_arr = self._vol_ma5_ratio
        mvwap20_arr = self._mvwap20
        up_rej_arr = self._up_rej
        low_sh_arr = self._low_sh_ratio
        box_pos_arr = self._box_pos
        box_rng_arr = self._box_rng
        rs_arr = self._rs_val
        pct_arr = self._pct_chg
        bias_arr = self._ma60_bias
        gain20_arr = self._gain_20d
        i5d_arr = self._i5d
        t5d_arr = self._t5d

        # 決定要執行精細視窗迴圈的索引範圍 (latest_only=True 時僅算最後 2 根 K 棒，提速百倍)
        eval_start = max(0, n - 2) if self.latest_only else 0

        # 🌟 任務 1.17 (v11.0 模組二): 重大跳動整數關卡緩衝機制 (NumPy 極速版)
        max_5_c_arr = self.df['Close'].rolling(window=5, min_periods=1).max().to_numpy(dtype=float)
        near_hurdles = [False] * n
        hurdle_tags = ["✅ 無整數關卡反壓"] * n
        hurdle_adjs = [0] * n
        for idx in range(eval_start, n):
            curr_c = c_arr[idx]
            max_5_c = max_5_c_arr[idx]
            for h_val in MAJOR_INTEGER_HURDLES:
                if 0 < curr_c < h_val:
                    d_pct = (h_val - curr_c) / h_val * 100.0
                    if d_pct <= CENTURY_BUFFER_PCT and max_5_c < h_val:
                        near_hurdles[idx] = True
                        hurdle_tags[idx] = f"⚠️ 逼近{int(h_val)}元整數大關 (距{d_pct:.1f}%/扣15分)"
                        hurdle_adjs[idx] = -15
                        break
        self.df['Is_Near_Century_Hurdle'] = near_hurdles
        self.df['Century_Hurdle_Tag'] = hurdle_tags
        self.df['Century_Score_Adj'] = hurdle_adjs

        # 🌟 任務 1.19 (v11.0 模組四): RS 標籤與分數調整
        rs_tags = ["➖ 與大盤同步 (+0.00%)"] * n
        rs_adjs = [0] * n
        for idx in range(eval_start, n):
            rs_v = rs_arr[idx]
            c_val = c_arr[idx]
            ma20_v = ma20_arr[idx]
            if norm_regime == "🔴 逆風" and rs_v >= 2.0 and c_val >= ma20_v:
                rs_tags[idx] = f"🛡️ 逆勢突圍 (RS {rs_v:+.2f}%)"
                rs_adjs[idx] = RS_ALPHA_BONUS
            elif norm_regime == "🔴 逆風" and rs_v <= -1.5 and c_val < ma20_v:
                rs_tags[idx] = f"⚠️ 隨盤破線轉弱 (RS {rs_v:+.2f}%)"
                rs_adjs[idx] = -RS_BREAKDOWN_PENALTY
            elif rs_v >= 1.5:
                rs_tags[idx] = f"📈 強於大盤 (RS {rs_v:+.2f}%)"
            elif rs_v <= -1.5:
                rs_tags[idx] = f"📉 弱於大盤 (RS {rs_v:+.2f}%)"
            else:
                rs_tags[idx] = f"➖ 與大盤同步 (RS {rs_v:+.2f}%)"
        self.df['RS_Status_Tag'] = rs_tags
        self.df['RS_Score_Adj'] = rs_adjs

        # 🌟 任務 1.11 & v10.9 & v11.5 & v11.8: Peak_AVWAP、左右峰 0.618 比對、良性換手過峰豁免、日K凹洞量、低位階首根起漲與高檔未突破偵測
        peak_avwaps = [0.0] * n
        supply_statuses = ["✅ 籌碼換手完畢 (突破套牢均價)"] * n
        has_hist_trap_peaks = [False] * n
        hist_peak_dist_pcts = [999.0] * n
        is_recent_pullbacks = [False] * n
        is_daily_cave_vols = [False] * n
        is_weak_right_peaks = [False] * n
        is_benign_peak_handovers = [False] * n
        right_peak_vol_ratios = [100.0] * n
        is_fresh_low_base_breakouts = [False] * n
        is_high_box_stagnants = [False] * n

        req_atk_ratio = TIER1_ATTACK_VOL_RATIO if self.is_tier1 else TIER2_ATTACK_VOL_RATIO
        atk_pct_thresh = 1.2 if self.is_tier1 else 3.0
        cv_prod_arr = c_arr * v_arr

        for idx in range(eval_start, n):
            start_i = max(0, idx - 59)
            sub_len = idx - start_i + 1
            h_sub = h_arr[start_i : idx + 1]
            l_sub = l_arr[start_i : idx + 1]
            c_sub = c_arr[start_i : idx + 1]
            o_sub = o_arr[start_i : idx + 1]
            v_sub = v_arr[start_i : idx + 1]
            cv_sub = cv_prod_arr[start_i : idx + 1]

            curr_o = o_arr[idx]
            curr_c = c_arr[idx]
            curr_h = h_arr[idx]
            curr_l = l_arr[idx]
            curr_v = v_arr[idx]
            curr_vol_ma5 = vol_ma5_arr[idx]
            curr_mvwap20 = mvwap20_arr[idx]
            curr_ma20 = ma20_arr[idx]
            curr_ma60 = ma60_arr[idx]
            curr_upper_rej = bool(up_rej_arr[idx])
            curr_low_sh_ratio = low_sh_arr[idx]
            curr_i5d = i5d_arr[idx]
            curr_t5d = t5d_arr[idx]
            curr_bias = bias_arr[idx]
            curr_pct = pct_arr[idx]
            curr_bpos = box_pos_arr[idx]
            curr_brng = box_rng_arr[idx]

            v_sub_sum = float(np.sum(v_sub))
            # (A) 計算傳統 60 日最高點錨定均價 Peak_AVWAP
            if sub_len > 0 and v_sub_sum > 0:
                p_rel = int(np.argmax(h_sub))
                v_from_p = float(np.sum(v_sub[p_rel:]))
                if v_from_p > 0:
                    p_avwap = float(np.sum(cv_sub[p_rel:]) / v_from_p)
                else:
                    p_avwap = curr_c
            else:
                p_avwap = curr_c

            # (B) 檢驗近 1~5 日剛帶量突破後之量縮良性回測與 v11.5【謝氏日K級凹洞量洗盤止穩】
            is_recent_breakout_pullback = False
            is_daily_cave_vol = False
            if sub_len >= 10:
                recent_h = h_sub[-PEAK_MIN_AGE_DAYS:]
                prior_h = h_sub[:-PEAK_MIN_AGE_DAYS]
                recent_v = v_sub[-PEAK_MIN_AGE_DAYS:]
                recent_max_h = float(np.max(recent_h))
                prior_max_h = float(np.max(prior_h)) if len(prior_h) > 0 else 0.0
                recent_max_v = float(np.max(recent_v))
                vol_ma20 = float(np.mean(v_sub[-20:])) or 1.0
                is_pullback_pct_zone = (-3.2 <= curr_pct <= 3.8)
                if is_pullback_pct_zone and (recent_max_h >= prior_max_h) and (recent_max_v >= vol_ma20 * 1.5) and (not curr_upper_rej):
                    if (curr_c < recent_max_h) and (curr_c >= min(curr_mvwap20, curr_ma20) * 0.99) and (curr_v < recent_max_v * 0.85):
                        is_recent_breakout_pullback = True
                        if (curr_c >= curr_ma60) and ((curr_v <= curr_vol_ma5 * DAILY_CAVE_VOL_RATIO) or (curr_v <= recent_max_v * 0.45)):
                            if (curr_c >= curr_o) or (curr_low_sh_ratio >= 0.30) or (abs(curr_c - curr_o) / max(curr_o, 1.0) * 100.0 <= 2.2):
                                is_daily_cave_vol = True

                if is_pullback_pct_zone and (not is_daily_cave_vol) and sub_len >= 12 and (not curr_upper_rej):
                    w10_start = idx - 9
                    w10_end = idx
                    c_w10 = c_arr[w10_start:w10_end]
                    o_w10 = o_arr[w10_start:w10_end]
                    v_w10 = v_arr[w10_start:w10_end]
                    vma5_w10 = vol_ma5_arr[w10_start:w10_end]
                    pct_w10 = pct_arr[w10_start:w10_end]
                    atk_mask = (c_w10 > o_w10) & (v_w10 >= vma5_w10 * req_atk_ratio) & (pct_w10 >= atk_pct_thresh)
                    if np.any(atk_mask):
                        last_atk_rel = int(np.flatnonzero(atk_mask)[-1])
                        atk_idx = w10_start + last_atk_rel
                        atk_low = l_arr[atk_idx]
                        atk_high = h_arr[atk_idx]
                        atk_vol = v_arr[atk_idx]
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

            if sub_len > PEAK_MIN_AGE_DAYS and v_sub_sum > 0:
                hist_len = sub_len - PEAK_MIN_AGE_DAYS
                h_hist = h_sub[:hist_len]
                v_hist = v_sub[:hist_len]
                if hist_len > 0 and float(np.sum(v_hist)) > 0:
                    pos_in_sub = int(np.argmax(h_hist))
                    hist_peak_high = float(h_hist[pos_in_sub])

                    v_win_5d = v_sub[max(0, pos_in_sub - 5) : min(hist_len, pos_in_sub + 6)]
                    vol_5d_max = float(np.max(v_win_5d)) if len(v_win_5d) > 0 else 0.0
                    band_mask_hist = h_hist >= (hist_peak_high * 0.94)
                    vol_band_max = float(np.max(v_hist[band_mask_hist])) if np.any(band_mask_hist) else 0.0
                    hist_peak_vol = max(vol_5d_max, vol_band_max)
                    avg_vol_60 = (v_sub_sum / sub_len) or 1.0

                    l_after = l_sub[pos_in_sub:]
                    min_low_after = float(np.min(l_after)) if len(l_after) > 0 else hist_peak_high
                    drawdown_pct = ((hist_peak_high - min_low_after) / hist_peak_high * 100.0) if hist_peak_high > 0 else 0.0

                    recent_closes_max = float(np.max(c_sub[-PEAK_MIN_AGE_DAYS:]))
                    not_broken_out = (curr_c < hist_peak_high * 0.995) and (recent_closes_max < hist_peak_high * 0.995)
                    raw_dist_pct = ((hist_peak_high - curr_c) / curr_c * 100.0) if curr_c > 0 else 999.0

                    is_vol_trap_peak = (hist_peak_vol >= avg_vol_60 * PEAK_VOL_RATIO_MIN)
                    is_pure_price_ceiling = (0.0 <= raw_dist_pct <= PURE_PEAK_CEILING_DIST_PCT)

                    if (drawdown_pct >= PEAK_DRAWDOWN_MIN_PCT) and not_broken_out and (is_vol_trap_peak or is_pure_price_ceiling):
                        has_hist_trap = True
                        dist_to_hist_peak = raw_dist_pct
                        zone_mask_all = h_sub >= (hist_peak_high * 0.94)
                        if np.any(zone_mask_all):
                            v_zone_sum = float(np.sum(v_sub[zone_mask_all]))
                            if v_zone_sum > 0:
                                p_avwap = float(np.sum(cv_sub[zone_mask_all]) / v_zone_sum)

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
                                is_benign_handover = True

            # (C2) 🌟 v11.8 【鴻海/華航條款：季線低位階首根帶量起漲偵測】vs【台泥/合庫金條款：高箱型未突破或連漲末段偵測】
            is_fresh_low_base = False
            if idx >= 15 and (not has_hist_trap) and (not curr_upper_rej):
                prev_10_c_max = float(np.max(c_arr[idx - 10 : idx]))
                if (
                    (0.0 <= curr_bias <= FRESH_LOW_BASE_MAX_BIAS_PCT)
                    and (curr_c > curr_o)
                    and (curr_pct >= atk_pct_thresh)
                    and (curr_v >= curr_vol_ma5 * req_atk_ratio)
                    and (curr_c >= curr_ma20)
                    and (curr_c >= curr_mvwap20)
                    and (curr_c >= prev_10_c_max)
                    and (curr_i5d >= 500 or curr_t5d >= 100)
                ):
                    is_fresh_low_base = True

            is_high_stagnant = False
            if idx >= 20 and curr_brng >= BOX_MIN_AMPLITUDE_PCT and curr_bpos >= HIGH_BOX_EXHAUSTION_PCT:
                prev_40_h_max = float(np.max(h_arr[max(0, idx - 40) : idx]))
                prev_40_c_max = float(np.max(c_arr[max(0, idx - 40) : idx]))
                bpos_5d_ago = box_pos_arr[max(0, idx - 5)]
                broke_box_top = (curr_c >= prev_40_c_max) and (curr_h >= prev_40_h_max * 0.995) and (curr_v >= curr_vol_ma5 * req_atk_ratio) and (curr_c > curr_o)
                # 若位處箱型 >= 78% 高位，但未帶量突破前高，或 5 日前早已位處箱型 >= 70% 高位且當日無 >=1.5x 強攻量，判定為高檔老牛/末升段
                if (not broke_box_top) and (not is_benign_handover) and (not is_daily_cave_vol):
                    is_high_stagnant = True
                elif (bpos_5d_ago >= 72.0) and (curr_v < curr_vol_ma5 * 1.50) and (not is_benign_handover) and (not is_daily_cave_vol):
                    is_high_stagnant = True

            peak_avwaps[idx] = round(p_avwap, 2)
            has_hist_trap_peaks[idx] = has_hist_trap
            hist_peak_dist_pcts[idx] = round(dist_to_hist_peak, 2)
            is_recent_pullbacks[idx] = is_recent_breakout_pullback
            is_daily_cave_vols[idx] = is_daily_cave_vol
            is_weak_right_peaks[idx] = is_weak_right_peak
            is_benign_peak_handovers[idx] = is_benign_handover
            right_peak_vol_ratios[idx] = round(right_vol_ratio * 100.0, 1)
            is_fresh_low_base_breakouts[idx] = is_fresh_low_base
            is_high_box_stagnants[idx] = is_high_stagnant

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
            supply_statuses[idx] = status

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

        # (E) 🌟 v11.4 & v11.5 & v11.8：結合前高狀態、季線首根起漲與高箱型未突破二次校準 Box_Structure_Tag 與 Box_Score_Adj
        refined_box_tags = ["✅ 正常位階區 (50.0%)"] * n
        refined_box_adjs = [0] * n
        for idx in range(eval_start, n):
            b_pos = box_pos_arr[idx]
            b_rng = box_rng_arr[idx]
            c_val = c_arr[idx]
            ma60_v = ma60_arr[idx]
            has_trap = has_hist_trap_peaks[idx]
            trap_dist = hist_peak_dist_pcts[idx]
            is_pb = is_recent_pullbacks[idx]
            is_benign = is_benign_peak_handovers[idx]
            is_fresh_lb = is_fresh_low_base_breakouts[idx]
            is_high_stag = is_high_box_stagnants[idx]

            if b_rng >= BOX_MIN_AMPLITUDE_PCT and (BOX_MIDLINE_LOW_PCT <= b_pos <= BOX_MIDLINE_HIGH_PCT):
                if is_fresh_lb:
                    refined_box_tags[idx] = f"🌱 季線低位階起漲區 ({b_pos:.1f}%/+10分)"
                    refined_box_adjs[idx] = FRESH_BREAKOUT_BONUS
                else:
                    refined_box_tags[idx] = f"⚠️ 箱型中軸區 ({b_pos:.1f}%/扣15分)"
                    refined_box_adjs[idx] = -15
            elif b_rng >= BOX_MIN_AMPLITUDE_PCT and (b_pos <= BOX_BOTTOM_SUPPORT_PCT) and (c_val >= ma60_v):
                refined_box_tags[idx] = f"🛡️ 箱型下緣支撐 ({b_pos:.1f}%/+10分)"
                refined_box_adjs[idx] = 10
            elif (BOX_CEILING_WARN_LOW_PCT <= b_pos < BOX_TRUE_BREAKOUT_MIN_PCT) and has_trap and (trap_dist <= HEADROOM_WARN_PCT) and (not is_pb) and (not is_benign):
                refined_box_tags[idx] = f"⚠️ 箱型前高反壓區 ({b_pos:.1f}%/扣20分)"
                refined_box_adjs[idx] = -20
            elif is_high_stag:
                refined_box_tags[idx] = f"⚠️ 高檔箱頂警戒區 ({b_pos:.1f}%/扣20分・禁追高)"
                refined_box_adjs[idx] = -20
            elif b_pos >= BOX_TRUE_BREAKOUT_MIN_PCT or (b_pos >= 80.0 and (not has_trap or is_benign)):
                refined_box_tags[idx] = f"🚀 箱型上緣強勢區 ({b_pos:.1f}%)"
                refined_box_adjs[idx] = 0
            elif is_fresh_lb:
                refined_box_tags[idx] = f"🌱 季線低位階起漲區 ({b_pos:.1f}%/+10分)"
                refined_box_adjs[idx] = FRESH_BREAKOUT_BONUS
            else:
                refined_box_tags[idx] = f"✅ 正常位階區 ({b_pos:.1f}%)"
                refined_box_adjs[idx] = 0
        self.df['Box_Structure_Tag'] = refined_box_tags
        self.df['Box_Score_Adj'] = refined_box_adjs

        # (F) 🌟 v11.5 新增：謝佳穎【主控量態標籤 (Master_Vol_Tag)】與哨兵 v3.9【建議股性標籤 (Suggested_Category_Code / Tag)】
        master_vol_tags = ["➖ 一般量能 (1.00x均量)"] * n
        cat_codes = ["PIVOT"] * n
        cat_tags = ["🎯 精密轉折部隊 (PIVOT)"] * n
        for idx in range(eval_start, n):
            is_red = c_arr[idx] > o_arr[idx]
            v_ratio = vol_ratio_arr[idx]
            is_cave = is_daily_cave_vols[idx]
            is_weak_rp = is_weak_right_peaks[idx]
            is_benign_rp = is_benign_peak_handovers[idx]
            is_up_rej = bool(up_rej_arr[idx])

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
            elif is_red and pct_arr[idx] >= 8.5 and self._close_str[idx] >= 0.85:
                m_tag = f"🔥 惜售強鎖漲停量 ({v_ratio:.2f}x均量・籌碼鎖定)"
            elif v_ratio <= DAILY_CAVE_VOL_RATIO:
                m_tag = f"💧 量縮整理 ({v_ratio:.2f}x均量)"
            else:
                m_tag = f"➖ 一般量能 ({v_ratio:.2f}x均量)"
            master_vol_tags[idx] = m_tag

            bias_v = bias_arr[idx]
            gain_v = gain20_arr[idx]
            pct_v = pct_arr[idx]
            if self.is_tier1 or self.is_passive_target:
                cat_codes[idx] = "CARRIER"
                cat_tags[idx] = "🛡️ 大航母良駒 (CARRIER)"
            elif bias_v >= 15.0 or gain_v >= 18.0 or pct_v >= 6.0:
                cat_codes[idx] = "VOLATILE"
                cat_tags[idx] = "⚡ 週期烈馬／神經刀 (VOLATILE)"
            else:
                cat_codes[idx] = "PIVOT"
                cat_tags[idx] = "🎯 精密轉折部隊 (PIVOT)"

        self.df['Master_Vol_Tag'] = master_vol_tags
        self.df['Suggested_Category_Code'] = cat_codes
        self.df['Suggested_Category_Tag'] = cat_tags

        # (G) 🌟 v11.6 & v11.8：【佳世達/智原條款：高乖離單日漲停防隔日沖】與【遠傳/統一/彰銀條款：逆風低乖離良駒避風港(嚴審5日籌碼與位階)】
        overheat_climax_flags = [False] * n
        storm_safe_carrier_flags = [False] * n
        for idx in range(eval_start, n):
            bias_v = bias_arr[idx]
            gain_20_v = gain20_arr[idx]
            pct_v = pct_arr[idx]
            rs_v = rs_arr[idx]
            c_val = c_arr[idx]
            mvwap_v = mvwap20_arr[idx]
            ma60_v = ma60_arr[idx]
            t5d_v = t5d_arr[idx]
            i5d_v = i5d_arr[idx]
            is_high_stag_i = is_high_box_stagnants[idx]

            overheat_climax_flags[idx] = bool((bias_v >= EXTREME_BIAS_WARN_PCT or gain_20_v >= 28.0) and (pct_v >= LIMIT_UP_SURGE_PCT))
            # v11.8 嚴審：逆風低乖離避風港必須 5 日法人累積 >= 0 (排除如 1101 台泥 5日賣超 -4520 張之假避風港) 且非高箱型未突破老牛
            storm_safe_carrier_flags[idx] = bool(
                (norm_regime == "🔴 逆風")
                and (c_val >= ma60_v)
                and (0.0 <= bias_v <= SAFE_CARRIER_BIAS_MAX_PCT)
                and (c_val >= mvwap_v * 0.99)
                and (rs_v >= 1.5)
                and (pct_v < LIMIT_UP_SURGE_PCT)
                and (i5d_v >= 0)
                and (not is_high_stag_i)
                and (self.is_tier1 or t5d_v >= 100 or i5d_v >= 300)
            )

        self.df['Is_Overheat_LimitUp_Risk'] = overheat_climax_flags
        self.df['Is_Storm_Safe_Carrier'] = storm_safe_carrier_flags

        # (H) 🌟 v11.9 新增：【雷老闆大戶前期動作三大探針：🐸 溫水煮青蛙吃貨、🕵️ 假外資隔日沖純度濾網、🦅 大戶換手承接洗盤】
        f_cont_days = [0] * n
        t_cont_days = [0] * n
        stealth_accum_flags = [False] * n
        stealth_accum_days = [0] * n
        fake_foreign_dt_flags = [False] * n
        pure_wave_lock_flags = [False] * n
        washout_takeover_flags = [False] * n
        inst_purity_tags = ["✅ 籌碼正常 (外資中性/投信中性)"] * n
        inst_purity_adjs = [0] * n
        big_player_probe_tags = ["➖ 無特殊前期訊號"] * n

        f_lots_np = self._f_lots_arr
        t_lots_np = self._t_lots_arr
        tot_lots_np = self._tot_lots_arr

        for idx in range(eval_start, n):
            # 1. 計算外資與投信連續買賣超天數 (回溯最多 20 日，確保 latest_only=True 與全序列 100% 零誤差對齊)
            fc = 0
            f_cur = f_lots_np[idx]
            if f_cur > 0:
                for k in range(idx, max(-1, idx - 20), -1):
                    if f_lots_np[k] > 0:
                        fc += 1
                    else:
                        break
            elif f_cur < 0:
                for k in range(idx, max(-1, idx - 20), -1):
                    if f_lots_np[k] < 0:
                        fc -= 1
                    else:
                        break
            f_cont_days[idx] = fc

            tc = 0
            t_cur = t_lots_np[idx]
            if t_cur > 0:
                for k in range(idx, max(-1, idx - 20), -1):
                    if t_lots_np[k] > 0:
                        tc += 1
                    else:
                        break
            elif t_cur < 0:
                for k in range(idx, max(-1, idx - 20), -1):
                    if t_lots_np[k] < 0:
                        tc -= 1
                    else:
                        break
            t_cont_days[idx] = tc

            w5_s = max(0, idx - STEALTH_ACCUM_LOOKBACK_DAYS + 1)
            f_w5 = f_lots_np[w5_s : idx + 1]
            t_w5 = t_lots_np[w5_s : idx + 1]
            tot_w5 = tot_lots_np[w5_s : idx + 1]
            pct_w5 = pct_arr[w5_s : idx + 1]
            up_w5 = up_rej_arr[w5_s : idx + 1]

            curr_c = c_arr[idx]
            curr_o = o_arr[idx]
            curr_h = h_arr[idx]
            curr_l = l_arr[idx]
            curr_v = v_arr[idx]
            curr_ma20 = ma20_arr[idx]
            curr_ma60 = ma60_arr[idx]
            curr_mvwap20 = mvwap20_arr[idx]
            curr_pct = pct_arr[idx]
            curr_bpos = box_pos_arr[idx]
            curr_brng = box_rng_arr[idx]
            curr_bias = bias_arr[idx]
            curr_i5d = i5d_arr[idx]
            curr_t5d = t5d_arr[idx]
            curr_up_rej = bool(up_rej_arr[idx])
            curr_low_sh = low_sh_arr[idx]

            # 2. 模組 B：🕵️ 籌碼純度與假外資隔日沖濾網
            f_prev4 = f_w5[:-1] if len(f_w5) > 1 else np.array([])
            f_prev4_sum = float(np.sum(f_prev4)) if len(f_prev4) > 0 else 0.0
            f_prev4_pos_cnt = int(np.sum(f_prev4 > 50.0)) if len(f_prev4) > 0 else 0

            sig_signs = [1 if v >= 150.0 else (-1 if v <= -150.0 else 0) for v in f_w5]
            nz_signs = [s for s in sig_signs if s != 0]
            sign_flips = sum(1 for a, b in zip(nz_signs[:-1], nz_signs[1:]) if a != b)

            is_single_day_fake_surge = (
                (curr_pct >= DAYTRADE_FAKE_FOREIGN_SURGE_PCT)
                and (f_cur >= 600.0)
                and (f_prev4_sum <= 0.0)
                and (f_prev4_pos_cnt <= 1)
                and (t_cur < 150.0)
                and (curr_t5d < 200.0)
            )
            is_alternating_churn = (
                (len(f_w5) >= 5)
                and (sign_flips >= 3)
                and (f_cur >= 300.0)
                and (curr_t5d < 100.0)
            )
            is_ep86_tofu_fake = (
                ENABLE_EP86_ENGINE
                and (f_cur >= 500.0)
                and (f_prev4_pos_cnt <= 1)
                and (f_prev4_sum <= 0.0)
                and ((t_cur >= 150.0 and curr_pct >= 2.5) or (curr_pct >= 5.0))
            )
            is_fake_dt = bool(is_single_day_fake_surge or is_alternating_churn or is_ep86_tofu_fake)
            fake_foreign_dt_flags[idx] = is_fake_dt

            is_pure_lock = bool(
                (not is_fake_dt)
                and (curr_pct < LIMIT_UP_SURGE_PCT)
                and (curr_i5d >= 300.0 or curr_t5d >= 100.0)
                and (tc >= INST_PURITY_CONT_MIN_DAYS or (fc >= INST_PURITY_CONT_MIN_DAYS and tc >= 1) or (fc >= 4 and curr_i5d >= 1000.0))
            )
            pure_wave_lock_flags[idx] = is_pure_lock

            if is_fake_dt:
                if is_single_day_fake_surge:
                    inst_purity_tags[idx] = "⚠️ 疑似隔日沖外資點火 (前4日未買・單日急拉暴買/次日09:15前禁追)"
                elif is_ep86_tofu_fake:
                    inst_purity_tags[idx] = "⚠️ 疑似假外資吃豆腐隔日沖 (外資突襲大買＋投信同買/急漲・防早盤倒貨)"
                else:
                    inst_purity_tags[idx] = "⚠️ 疑似隔日沖頻繁換手 (近5日外資一買一賣交替/防開高倒貨)"
                inst_purity_adjs[idx] = -15
            elif is_pure_lock:
                inst_purity_tags[idx] = f"💎 真波段連買鎖碼 (外資連買{max(0, fc)}日/投信連買{max(0, tc)}日)"
                inst_purity_adjs[idx] = INST_PURITY_LOCK_BONUS
            else:
                f_s = f"連買{fc}日" if fc > 0 else (f"連賣{abs(fc)}日" if fc < 0 else "中性")
                t_s = f"連買{tc}日" if tc > 0 else (f"連賣{abs(tc)}日" if tc < 0 else "中性")
                inst_purity_tags[idx] = f"✅ 籌碼正常 (外資{f_s}/投信{t_s})"
                inst_purity_adjs[idx] = 0

            # 3. 模組 A：🐸 大戶溫水煮青蛙吃貨探針 (買到 +3.5% 就停、不墊高成本)
            s_days = 0
            for k in range(len(tot_w5)):
                if (tot_w5[k] >= STEALTH_MIN_INST_LOTS or t_w5[k] >= 25.0) and (STEALTH_DAILY_MIN_PCT <= pct_w5[k] <= STEALTH_DAILY_MAX_PCT) and (not bool(up_w5[k])):
                    s_days += 1
            stealth_accum_days[idx] = s_days

            in_low_base_or_tight_box = (curr_bpos <= STEALTH_MAX_BOX_POS_PCT) or (curr_brng <= COILED_MAX_RANGE_PCT and curr_bias <= 7.5)
            is_stealth = bool(
                (s_days >= STEALTH_ACCUM_MIN_DAYS)
                and (curr_i5d >= 200.0 or curr_t5d >= 60.0)
                and in_low_base_or_tight_box
                and (curr_c >= curr_ma60 * 0.985)
                and (-0.8 <= curr_pct <= 5.0)
                and (not curr_up_rej)
                and (not is_fake_dt)
                and (not is_high_box_stagnants[idx])
            )
            stealth_accum_flags[idx] = is_stealth

            # 4. 模組 C：🦅 大戶接手隔日沖浮額訊號 (前 1~3 日急漲/洗盤後，量縮回測守支撐且當日法人買超承接)
            is_washout_takeover = False
            if idx >= 5 and (not curr_up_rej) and (not is_fake_dt):
                w_look = max(0, idx - 3)
                for p_i in range(idx - 1, w_look - 1, -1):
                    p_pct = pct_arr[p_i]
                    p_intraday_surge = ((h_arr[p_i] - o_arr[p_i]) / max(o_arr[p_i], 1.0) * 100.0)
                    p_vol_ratio = v_arr[p_i] / max(vol_ma5_arr[p_i], 1.0)
                    if (p_pct >= 5.0 or (p_intraday_surge >= 5.5 and bool(up_rej_arr[p_i]))) and (p_vol_ratio >= 1.30):
                        surge_h = h_arr[p_i]
                        surge_l = l_arr[p_i]
                        surge_v = v_arr[p_i]
                        if (
                            (curr_c < surge_h * 0.998)
                            and (-2.5 <= curr_pct <= 4.5)
                            and (curr_l >= surge_l * 0.99)
                            and (curr_c >= curr_ma60)
                            and (curr_c >= min(curr_ma20, curr_mvwap20) * 0.985)
                            and (curr_v <= surge_v * 0.78)
                            and ((f_cur >= 150.0) or (t_cur >= 30.0) or (tot_lots_np[idx] >= 120.0))
                            and (curr_i5d > 0.0 or curr_t5d > 0.0)
                            and ((curr_c >= curr_o) or (curr_low_sh >= 0.25) or (curr_pct >= -1.2))
                        ):
                            is_washout_takeover = True
                        break
            washout_takeover_flags[idx] = is_washout_takeover

            # 5. 綜合組裝 BigPlayer_Probe_Tag (大戶前期探針)
            if is_washout_takeover and is_stealth:
                big_player_probe_tags[idx] = f"🦅🐸 溫水吃貨＋洗盤換手承接 (5日{s_days}天壓價吸籌・B-1黃金買點)"
            elif is_washout_takeover:
                big_player_probe_tags[idx] = "🦅 大戶換手承接洗盤 (急漲後量縮守支撐・法人回頭低接/+15分)"
            elif is_stealth:
                big_player_probe_tags[idx] = f"🐸 溫水煮青蛙吃貨 (5日{s_days}天漲<=3.5%壓價吸籌/+15分)"
            elif is_fake_dt:
                big_player_probe_tags[idx] = "🚨 疑似隔日沖點火警戒 (嚴禁次日早盤追高)"
            elif is_fresh_low_base_breakouts[idx]:
                big_player_probe_tags[idx] = "🌱 季線低位階帶量破繭 (大戶點火首根起漲)"
            else:
                big_player_probe_tags[idx] = "➖ 無特殊前期訊號"

        self.df['Foreign_Cont_Days'] = f_cont_days
        self.df['Trust_Cont_Days'] = t_cont_days
        self.df['Is_Stealth_Accum'] = stealth_accum_flags
        self.df['Stealth_Accum_Days'] = stealth_accum_days
        self.df['Is_Fake_Foreign_DayTrade'] = fake_foreign_dt_flags
        self.df['Is_Pure_Wave_Lock'] = pure_wave_lock_flags
        self.df['Is_DayTrade_Washout_Takeover'] = washout_takeover_flags
        self.df['Inst_Purity_Tag'] = inst_purity_tags
        self.df['Inst_Purity_Adj'] = inst_purity_adjs
        self.df['BigPlayer_Probe_Tag'] = big_player_probe_tags

        self._f_cont_arr = f_cont_days
        self._t_cont_arr = t_cont_days
        self._stealth_accum_arr = stealth_accum_flags
        self._stealth_days_arr = stealth_accum_days
        self._fake_dt_arr = fake_foreign_dt_flags
        self._pure_lock_arr = pure_wave_lock_flags
        self._washout_takeover_arr = washout_takeover_flags
        self._inst_purity_adj_arr = inst_purity_adjs
        self._bp_probe_tag_arr = big_player_probe_tags

        # 儲存陣列參照供 run_analysis 快速讀取
        self._has_trap_arr = has_hist_trap_peaks
        self._trap_dist_arr = hist_peak_dist_pcts
        self._recent_pb_arr = is_recent_pullbacks
        self._cave_vol_arr = is_daily_cave_vols
        self._weak_rp_arr = is_weak_right_peaks
        self._benign_rp_arr = is_benign_peak_handovers
        self._rp_ratio_arr = right_peak_vol_ratios
        self._box_adj_arr = refined_box_adjs
        self._century_adj_arr = hurdle_adjs
        self._near_century_arr = near_hurdles
        self._rs_adj_arr = rs_adjs
        self._climax_arr = overheat_climax_flags
        self._safe_haven_arr = storm_safe_carrier_flags
        self._fresh_lb_arr = is_fresh_low_base_breakouts
        self._high_stag_arr = is_high_box_stagnants

        # (I) 🌟 v12.5 新增：【威科夫三大物理印記與 40 日區間 POC 全天候短線排雷模組】
        vol_ma20_arr = self.df['Volume'].rolling(window=WYCKOFF_VOL_MA_DAYS, min_periods=5).mean().fillna(self.df['Volume']).to_numpy(dtype=np.float64)
        range_poc_40d = [0.0] * n
        range_poc_conc = [0.0] * n
        wy_effort_div = [False] * n
        wy_utad = [False] * n
        wy_sow_lpsy = [False] * n
        wy_spring = [False] * n
        wy_spring_low = [0.0] * n
        wy_cause_days = [0] * n
        wy_lock_markup = [False] * n
        wy_ice_level = [0.0] * n

        o_arr_w = self._o
        h_arr_w = self._h
        l_arr_w = self._l
        c_arr_w = self._c
        v_arr_w = self._v
        c_str_w = self._close_str
        box_pos_w = self._box_pos

        for idx in range(eval_start, n):
            if idx < 10:
                continue
            w_start = max(0, idx - WYCKOFF_RANGE_LOOKBACK + 1)
            rpoc_p, rpoc_c = _compute_daily_range_poc(
                h_arr_w[w_start : idx + 1],
                l_arr_w[w_start : idx + 1],
                c_arr_w[w_start : idx + 1],
                v_arr_w[w_start : idx + 1],
                bins=24,
            )
            range_poc_40d[idx] = rpoc_p
            range_poc_conc[idx] = rpoc_c

            v_ma20_i = float(vol_ma20_arr[idx]) if vol_ma20_arr[idx] > 0 else 1.0
            v_ratio_20 = float(v_arr_w[idx]) / v_ma20_i
            o_i, h_i, l_i, c_i = float(o_arr_w[idx]), float(h_arr_w[idx]), float(l_arr_w[idx]), float(c_arr_w[idx])
            prev_c_i = float(c_arr_w[idx - 1]) if idx > 0 else c_i
            day_pct_i = ((c_i - prev_c_i) / prev_c_i * 100.0) if prev_c_i > 0 else 0.0
            bar_range = max(h_i - l_i, 1e-6)
            body_ratio = abs(c_i - o_i) / bar_range
            lower_shadow_ratio = (min(o_i, c_i) - l_i) / bar_range

            # 模組 2A：努力與結果背離（巨量窄實體滯漲）
            is_locked_lu = (day_pct_i >= 8.5 and float(c_str_w[idx]) >= 0.85)
            if (not is_locked_lu) and (v_ratio_20 >= WYCKOFF_EFFORT_VOL_RATIO) and (body_ratio <= WYCKOFF_NARROW_BODY_RATIO):
                if float(box_pos_w[idx]) >= 75.0 or float(bias_arr[idx]) >= 12.0:
                    wy_effort_div[idx] = True

            # 模組 2B：UTAD 假突破回落（近 1~3 日曾創 40 日箱頂新高，今日長黑實體或弱收跌回箱頂下）
            if idx >= 15:
                prior_end = max(1, idx - 3)
                prior_start = max(0, idx - WYCKOFF_RANGE_LOOKBACK)
                if prior_end > prior_start:
                    prior_box_high = float(np.nanmax(h_arr_w[prior_start:prior_end]))
                    recent_high = float(np.nanmax(h_arr_w[max(0, idx - 3) : idx + 1]))
                    if prior_box_high > 0 and recent_high >= prior_box_high * 1.005:
                        bear_body_pct = ((o_i - c_i) / o_i * 100.0) if o_i > 0 else 0.0
                        if c_i < prior_box_high * 0.995 and ((c_i < o_i and bear_body_pct >= 1.5) or float(c_str_w[idx]) < 0.35):
                            wy_utad[idx] = True

            # 模組 3：SOW 破冰後 LPSY 無量弱彈（全市場客觀標記；v12.5.1 排除低波動 ETF 誤觸）
            if idx >= 20 and (not str(getattr(self, 'stock_code', '')).strip().startswith('00')):
                sow_found = False
                sow_vol_ref = 0.0
                ice_ref = 0.0
                for k in range(max(5, idx - 5), idx):
                    p_low_20 = float(np.nanmin(l_arr_w[max(0, k - 20) : k])) if k > 0 else 0.0
                    k_prev_c = float(c_arr_w[k - 1]) if k > 0 else float(c_arr_w[k])
                    k_pct = ((float(c_arr_w[k]) - k_prev_c) / k_prev_c * 100.0) if k_prev_c > 0 else 0.0
                    k_v_ma20 = float(vol_ma20_arr[k]) if vol_ma20_arr[k] > 0 else 1.0
                    ice_candidate = max(p_low_20, rpoc_p * 0.985) if rpoc_p > 0 else p_low_20
                    if (
                        float(c_arr_w[k]) < float(o_arr_w[k])
                        and k_pct <= -2.0
                        and float(v_arr_w[k]) >= 1.20 * k_v_ma20
                        and ice_candidate > 0
                        and float(c_arr_w[k]) < ice_candidate * 0.995
                    ):
                        sow_found = True
                        sow_vol_ref = max(sow_vol_ref, float(v_arr_w[k]))
                        ice_ref = ice_candidate
                if sow_found and ice_ref > 0:
                    if (
                        c_i < ice_ref * 0.998
                        and (-0.5 <= day_pct_i <= 4.5)
                        and (float(v_arr_w[idx]) <= sow_vol_ref * 0.55 or v_ratio_20 <= 0.65)
                    ):
                        wy_sow_lpsy[idx] = True
                        wy_ice_level[idx] = round(ice_ref, 2)

            # 模組 4：威科夫 Spring 彈簧黃金坑（短線 40D 箱底／區間 POC 掃損後 1~3 日強勢收回）
            if idx >= 20 and (not wy_utad[idx]) and (not wy_effort_div[idx]) and (not wy_sow_lpsy[idx]):
                b_start = max(0, idx - WYCKOFF_RANGE_LOOKBACK)
                b_end = max(b_start + 5, idx - 3)
                if b_end > b_start:
                    b_high = float(np.nanmax(h_arr_w[b_start:b_end]))
                    b_low = float(np.nanmin(l_arr_w[b_start:b_end]))
                    if b_low > 0 and ((b_high - b_low) / b_low <= 0.35):
                        floor_ref = min(b_low, rpoc_p) if rpoc_p > 0 else b_low
                        sp_win_low = float(np.nanmin(l_arr_w[max(0, idx - 2) : idx + 1]))
                        pierce_pct = (floor_ref - sp_win_low) / floor_ref * 100.0
                        sp_win_vol_max = float(np.nanmax(v_arr_w[max(0, idx - 2) : idx + 1]))
                        has_washout_force = (sp_win_vol_max >= 1.25 * v_ma20_i) or (lower_shadow_ratio >= 0.40)
                        if (
                            (1.0 <= pierce_pct <= 6.5)
                            and has_washout_force
                            and c_i >= b_low * 0.998
                            and (rpoc_p <= 0 or c_i >= rpoc_p * 0.995)
                            and float(c_str_w[idx]) >= 0.55
                            and (float(i5d_arr[idx]) >= -500.0 or (float(f_arr[idx]) + float(t_arr[idx])) >= 0.0)
                        ):
                            wy_spring[idx] = True
                            wy_spring_low[idx] = round(sp_win_low, 2)

            # 模組 5A：短線因果堆積天數（統計突破前連續落在 40D POC ±9% 箱體內之交易日數）
            if rpoc_p > 0:
                c_days = 0
                for k in range(idx - 1, max(-1, idx - WYCKOFF_RANGE_LOOKBACK - 1), -1):
                    if abs(float(c_arr_w[k]) - rpoc_p) / rpoc_p <= WYCKOFF_CAUSE_BAND_HALF_PCT:
                        c_days += 1
                    else:
                        break
                wy_cause_days[idx] = c_days

            # 模組 5B：主升鎖倉拉升標記（法人連買鎖碼＋沿 5MA 溫和縮量推升，供續抱診斷防誤判背離）
            if (
                c_i > float(ma60_arr[idx])
                and c_i >= float(self._ma20[idx])
                and c_i >= float(self._ma5[idx])
                and c_i >= prev_c_i
                and (0.45 <= v_ratio_20 <= 1.05)
                and float(i5d_arr[idx]) >= 300.0
                and (not bool(self._up_rej[idx]))
                and (not wy_effort_div[idx])
            ):
                wy_lock_markup[idx] = True

        self.df = self.df.copy()
        self.df['Range_POC_40D'] = range_poc_40d
        self.df['Range_POC_40D_Conc_Pct'] = range_poc_conc
        self.df['Is_Wyckoff_Effort_Divergence'] = wy_effort_div
        self.df['Is_Wyckoff_UTAD'] = wy_utad
        self.df['Is_Wyckoff_SOW_LPSY'] = wy_sow_lpsy
        self.df['Is_Wyckoff_Spring'] = wy_spring
        self.df['Wyckoff_Cause_Days'] = wy_cause_days
        self.df['Is_Wyckoff_Lock_Markup'] = wy_lock_markup

        self._vol_ma20_arr = vol_ma20_arr
        self._range_poc_40d_arr = range_poc_40d
        self._wy_effort_div_arr = wy_effort_div
        self._wy_utad_arr = wy_utad
        self._wy_sow_lpsy_arr = wy_sow_lpsy
        self._wy_spring_arr = wy_spring
        self._wy_spring_low_arr = wy_spring_low
        self._wy_cause_days_arr = wy_cause_days
        self._wy_lock_markup_arr = wy_lock_markup
        self._wy_ice_level_arr = wy_ice_level

        # 🌟 v12.6 EP86 布林標準化位階・壓縮蓄勢・日KD(9,3,3)/RSV・2Y/1Y地板爆量訊號（無痛收納進現有34欄）
        _c_s = self.df['Close'].astype(float)
        _h_s = self.df['High'].astype(float)
        _l_s = self.df['Low'].astype(float)
        _v_s = self.df['Volume'].astype(float)
        _ma20_ep = _c_s.rolling(20, min_periods=20).mean()
        _std20_ep = _c_s.rolling(20, min_periods=20).std(ddof=0)
        _bb_rank_arr = np.where((_std20_ep > 0) & _std20_ep.notna(), 10.0 * (_c_s - _ma20_ep) / (2.0 * _std20_ep), 0.0)
        _bb_width_s = pd.Series(np.where((_ma20_ep > 0) & _ma20_ep.notna(), (4.0 * _std20_ep) / _ma20_ep * 100.0, 0.0), index=self.df.index)
        _bb_w_q25 = _bb_width_s.rolling(60, min_periods=20).quantile(0.25).to_numpy(dtype=float)
        _bb_w_prev = _bb_width_s.shift(1).to_numpy(dtype=float)
        _bb_w_np = _bb_width_s.to_numpy(dtype=float)

        bb_state_arr = ["平行震盪"] * n
        for _bi in range(n):
            if np.isnan(_bb_w_q25[_bi]) or np.isnan(_bb_w_prev[_bi]):
                bb_state_arr[_bi] = "平行震盪"
            elif _bb_w_np[_bi] <= _bb_w_q25[_bi]:
                bb_state_arr[_bi] = "壓縮蓄勢"
            elif _bb_w_np[_bi] > _bb_w_prev[_bi] * 1.05 and _bb_rank_arr[_bi] >= 6.0:
                bb_state_arr[_bi] = "開布林向上"
            elif _bb_w_np[_bi] > _bb_w_prev[_bi] * 1.05 and _bb_rank_arr[_bi] <= -6.0:
                bb_state_arr[_bi] = "開布林向下"
            else:
                bb_state_arr[_bi] = "平行震盪"

        _low9 = _l_s.rolling(9, min_periods=9).min()
        _high9 = _h_s.rolling(9, min_periods=9).max()
        _rsv9_np = np.where((_high9 - _low9) > 0, (_c_s - _low9) / (_high9 - _low9) * 100.0, 50.0)
        _rsv9_np = np.nan_to_num(_rsv9_np, nan=50.0)
        _k9_arr = np.zeros(n, dtype=float)
        _d9_arr = np.zeros(n, dtype=float)
        _kp, _dp = 50.0, 50.0
        for _ki in range(n):
            _kc = (2.0 / 3.0) * _kp + (1.0 / 3.0) * float(_rsv9_np[_ki])
            _dc = (2.0 / 3.0) * _dp + (1.0 / 3.0) * _kc
            _k9_arr[_ki] = _kc
            _d9_arr[_ki] = _dc
            _kp, _dp = _kc, _dc

        kd_state_arr = ["中性"] * n
        for _ki in range(n):
            _kc, _dc = _k9_arr[_ki], _d9_arr[_ki]
            _kp2 = _k9_arr[_ki - 1] if _ki > 0 else _kc
            _dp2 = _d9_arr[_ki - 1] if _ki > 0 else _dc
            if _kc < 25.0 and _kc > _dc and _kp2 <= _dp2:
                kd_state_arr[_ki] = "低檔金叉"
            elif _ki >= 2 and _k9_arr[_ki] > 80.0 and _k9_arr[_ki - 1] > 80.0 and _k9_arr[_ki - 2] > 80.0:
                kd_state_arr[_ki] = "高檔鈍化"
            elif _kc > 80.0:
                kd_state_arr[_ki] = "高檔超買"
            elif _kc < 25.0:
                kd_state_arr[_ki] = "低檔超賣"
            else:
                kd_state_arr[_ki] = "中性"

        _bias20_s = pd.Series(np.where((_ma20_ep > 0) & _ma20_ep.notna(), (_c_s - _ma20_ep) / _ma20_ep * 100.0, np.nan), index=self.df.index)
        _f2y_q = _bias20_s.shift(1).rolling(480, min_periods=240).quantile(EP86_FLOOR_QUANTILE)
        _f1y_q = _bias20_s.shift(1).rolling(240, min_periods=120).quantile(EP86_FLOOR_QUANTILE)
        _floor_line_np = _f2y_q.fillna(_f1y_q).to_numpy(dtype=float)
        _bias20_np = _bias20_s.to_numpy(dtype=float)
        _mav20_prev = _v_s.shift(1).rolling(20, min_periods=10).mean().to_numpy(dtype=float)
        _day_ret_ep = (_c_s.pct_change() * 100.0).fillna(0.0).to_numpy(dtype=float)
        _val5_ma = (_c_s * _v_s).rolling(5, min_periods=1).mean().to_numpy(dtype=float)
        _c_np_ep = _c_s.to_numpy(dtype=float)
        _l_np_ep = _l_s.to_numpy(dtype=float)
        _v_np_ep = _v_s.to_numpy(dtype=float)
        _ma20_np_ep = _ma20_ep.fillna(0.0).to_numpy(dtype=float)

        _is_floor_eligible_stock = bool(self.is_tier1 or (str(getattr(self, 'stock_code', '')).strip() in CORE_LIQUID_ETFS))
        floor_buy_flags = np.zeros(n, dtype=bool)
        for _fi in range(n):
            _fl = _floor_line_np[_fi]
            _b20 = _bias20_np[_fi]
            _mv20 = _mav20_prev[_fi]
            if np.isnan(_fl) or np.isnan(_b20) or np.isnan(_mv20) or _mv20 <= 0:
                continue
            _vr20 = _v_np_ep[_fi] / _mv20
            _is_ld = (_day_ret_ep[_fi] <= -9.5) and (abs(_c_np_ep[_fi] - _l_np_ep[_fi]) <= max(0.02, _c_np_ep[_fi] * 0.001))
            _liq_ok = _is_floor_eligible_stock or (_val5_ma[_fi] >= 3e8)
            if _liq_ok and (_b20 <= _fl) and (_vr20 >= EP86_FLOOR_VOL_MULT) and (not _is_ld):
                floor_buy_flags[_fi] = True

        # 🌟 v12.8 [P1] 計算 5 日累計漲幅 (ret_5d)，零新增欄位整合至箱型結構標籤 (>=15%) 與策略過熱快閃警示 (>=20% 或 BB>=+9.0)
        _c_shift5 = _c_s.shift(5)
        _ret5d_arr = np.where((_c_shift5 > 0) & _c_shift5.notna(), (_c_s / _c_shift5 - 1.0) * 100.0, 0.0)
        _ret5d_arr = np.nan_to_num(_ret5d_arr, nan=0.0)

        # 無痛收納進既有「箱型結構標籤」欄位（不增加 CSV 欄數，100% 維持 38/34 欄相容）
        if ENABLE_EP86_ENGINE and 'Box_Structure_Tag' in self.df.columns:
            _base_box_tags = self.df['Box_Structure_Tag'].astype(str).tolist()
            for _bi in range(n):
                if _bi >= max(0, n - 5) or (not getattr(self, 'latest_only', False)):
                    _bbr_v = float(_bb_rank_arr[_bi])
                    _bb_icon = "🔥" if _bbr_v >= EP86_BB_OVERHEAT_RANK else ("🧊" if _bbr_v <= -8.0 else "")
                    _r5_v = float(_ret5d_arr[_bi])
                    _r5_suffix = f"｜5日{_r5_v:+.1f}%" if _r5_v >= RET_5D_APPEND_MIN_PCT else ""
                    _base_box_tags[_bi] = f"{_base_box_tags[_bi]}｜布林{_bb_icon}{_bbr_v:+.1f}({bb_state_arr[_bi]})｜KD({_k9_arr[_bi]:.0f}/{_d9_arr[_bi]:.0f}・{kd_state_arr[_bi]}){_r5_suffix}"
            self.df['Box_Structure_Tag'] = _base_box_tags

        self.df = self.df.copy()
        self.df['BB_Rank'] = np.round(_bb_rank_arr, 2)
        self.df['BB_State'] = bb_state_arr
        self.df['RSV9'] = np.round(_rsv9_np, 1)
        self.df['K9'] = np.round(_k9_arr, 1)
        self.df['D9'] = np.round(_d9_arr, 1)
        self.df['KD_State'] = kd_state_arr
        self.df['Floor_Buy_Signal'] = floor_buy_flags
        self.df['Floor_Bias_Line'] = np.round(np.nan_to_num(_floor_line_np, nan=0.0), 2)

        self._bb_rank_arr = _bb_rank_arr
        self._bb_state_arr = bb_state_arr
        self._k9_arr = _k9_arr
        self._d9_arr = _d9_arr
        self._kd_state_arr = kd_state_arr
        self._floor_buy_arr = floor_buy_flags
        self._floor_line_arr = _floor_line_np
        self._ma20_ep_arr = _ma20_np_ep
        self.df['Ret_5D_Pct'] = np.round(_ret5d_arr, 2)
        self._ret5d_arr = _ret5d_arr

    def _prepare_weekly_indicators(self):
        """合成週K線數據並計算週線趨勢"""
        if getattr(self, "_weekly_initialized", False):
            return
        self._weekly_initialized = True
        try:
            df_temp = self.df[['Open', 'High', 'Low', 'Close', 'Volume']].copy()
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
            self._w_dates = self.weekly_df.index.to_numpy()
            self._w_close = self.weekly_df['Close'].to_numpy(dtype=float)
            self._w_ma5 = self.weekly_df['W_MA5'].to_numpy(dtype=float)
            self._w_slope = self.weekly_df['W_MA5_Slope'].fillna(0.0).to_numpy(dtype=float)
        except Exception:
            self.weekly_df = pd.DataFrame()
            self._w_dates = np.array([])

    def _prepare_institutional_indicators(self):
        """計算三大法人籌碼衍生指標與 v11.0/v11.8 法人 5 日實質鎖碼與調節權重 (NumPy 極速版)"""
        n = len(self.df)
        if 'Foreign_Hold' in self.df.columns:
            self.df['Foreign_Hold_Diff'] = self.df['Foreign_Hold'].diff().fillna(0)
            self.df['Foreign_Hold_MA5'] = self.df['Foreign_Hold'].rolling(5, min_periods=1).mean()
        if 'Trust_Buy' in self.df.columns:
            self.df['Trust_Buy_Cont'] = (self.df['Trust_Buy'] > 0).astype(int)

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
            self._f_lots_arr = f_lots_series.to_numpy(dtype=float)
            self._t_lots_arr = t_lots_series.to_numpy(dtype=float)
            self._d_lots_arr = d_lots_series.to_numpy(dtype=float)
            self._tot_lots_arr = total_daily_lots.to_numpy(dtype=float)
        else:
            self.df['Inst_5D_Lots'] = 0.0
            self.df['Trust_5D_Lots'] = 0.0
            self.df['Trust_5D_Buy_Days'] = 0
            self._f_lots_arr = np.zeros(n, dtype=float)
            self._t_lots_arr = np.zeros(n, dtype=float)
            self._d_lots_arr = np.zeros(n, dtype=float)
            self._tot_lots_arr = np.zeros(n, dtype=float)

        inst_5d_tags = ["➖ 法人籌碼中性"] * n
        inst_5d_adjs = [0] * n
        if has_inst_cols and n > 0:
            i5d_np = self.df['Inst_5D_Lots'].fillna(0.0).to_numpy(dtype=float)
            t5d_np = self.df['Trust_5D_Lots'].fillna(0.0).to_numpy(dtype=float)
            tdays_np = self.df['Trust_5D_Buy_Days'].fillna(0).to_numpy(dtype=int)
            v_np = self.df['Volume'].fillna(0.0).to_numpy(dtype=float)
            vma5_np = self.df['Vol_MA5'].fillna(1.0).to_numpy(dtype=float)
            c_np = self.df['Close'].fillna(0.0).to_numpy(dtype=float)
            o_np = self.df['Open'].fillna(0.0).to_numpy(dtype=float)

            eval_start = max(0, n - 2) if self.latest_only else 0
            for idx in range(eval_start, n):
                i5d = int(round(i5d_np[idx]))
                t5d = int(round(t5d_np[idx]))
                t_days = int(tdays_np[idx])
                if i5d >= 500 and (t_days >= 2 or t5d >= 200 or i5d >= 1500):
                    inst_5d_tags[idx] = f"💎 法人5日實質鎖碼 ({i5d:+,}張)"
                    inst_5d_adjs[idx] = INST_5D_LOCK_BONUS
                elif i5d < 0 and (c_np[idx] > o_np[idx]) and (v_np[idx] >= vma5_np[idx] * 1.3):
                    inst_5d_tags[idx] = f"⚠️ 缺乏法人支撐 (5日{i5d:+,}張/防隔日沖倒貨)"
                    inst_5d_adjs[idx] = -INST_5D_DIVERGENCE_PENALTY
                elif i5d <= -500:
                    inst_5d_tags[idx] = f"📉 法人5日調節 ({i5d:+,}張/扣15分)"
                    inst_5d_adjs[idx] = -15
                elif i5d > 0:
                    inst_5d_tags[idx] = f"📈 法人5日偏多 ({i5d:+,}張)"
                elif i5d < 0:
                    inst_5d_tags[idx] = f"📉 法人5日調節 ({i5d:+,}張)"

        self.df['Inst_5D_Tag'] = inst_5d_tags
        self.df['Inst_5D_Score_Adj'] = inst_5d_adjs
        self._inst_5d_adj_arr = inst_5d_adjs

    def _prepare_market_tier(self):
        latest = self.df.iloc[-1] if len(self.df) > 0 else {}
        tier_res = evaluate_market_tier(self.stock_code, latest, self.stock_name)
        self.is_tier1 = tier_res['is_tier1']
        self.market_tier = tier_res['market_tier']
        self.execution_guide = tier_res['execution_guide']
        self.is_passive_target = tier_res['is_passive_target']
        self.etf_tag = tier_res['etf_tag']
        self.etf_bonus = tier_res['etf_bonus']

    def is_weekly_downtrend(self, idx):
        if not getattr(self, "_weekly_initialized", False):
            self._prepare_weekly_indicators()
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
        """
        🌟 v11.8 修復：解除舊版 250 日無差別 `v > 2.5 * Vol_MA5` 導致大底破繭 100% 死鎖之 Bug。
        僅檢驗過去 120 日內、位於現價上方 +1.5% ~ +12.0% 緊鄰反壓帶之實質歷史天量山頭 (>= 60日均量 3.2 倍且 >= 5日均量 3.8 倍)；
        若近 5 日三大法人實質鎖碼 (>= 500 張) 且股價站上季線，視為籌碼已換手消化。
        """
        if idx < 30:
            return False
        if self._i5d[idx] >= 500 and self._c[idx] >= self._ma60[idx]:
            return False
        lookback = min(idx, 120)
        h_win = self._h[idx - lookback : idx]
        v_win = self._v[idx - lookback : idx]
        c_curr = self._c[idx]
        avg_v60 = float(np.mean(self._v[max(0, idx - 60) : idx])) or 1.0
        v_thresh = max(avg_v60 * 3.2, self._vol_ma5[idx] * 3.8)
        overhead_mask = (h_win > c_curr * 1.015) & (h_win <= c_curr * 1.12) & (v_win > v_thresh)
        return bool(np.any(overhead_mask))

    def is_bearish_engulfing(self, idx):
        if idx < 1:
            return False
        c_curr, o_curr = self._c[idx], self._o[idx]
        c_prev, o_prev = self._c[idx - 1], self._o[idx - 1]
        if not ((c_curr < o_curr) and (c_prev > o_prev)):
            return False
        if not ((o_curr >= c_prev) and (c_curr <= o_prev)):
            return False
        pct_c = self._pct_chg[idx]
        pct_drop = abs(pct_c) if pct_c < 0 else (abs(self._body[idx]) / o_curr * 100.0)
        is_heavy_volume = (self._v[idx] > self._vol_ma5[idx] * 1.2)
        breaks_ma10 = (c_curr < self._ma10[idx])
        return bool(pct_drop >= 1.5 and (is_heavy_volume or breaks_ma10))

    def evaluate_trend_continuation(self, idx):
        if idx < 10:
            return False
        ma5_c, ma10_c, ma20_c, ma60_c = self._ma5[idx], self._ma10[idx], self._ma20[idx], self._ma60[idx]
        aligned = (ma5_c > ma10_c) and (ma10_c > ma20_c) and (ma20_c > ma60_c)
        if not aligned:
            return False
        riding_ma5 = (self._c[idx] >= ma5_c * 0.985)
        ma60_rising = (ma60_c >= self._ma60[idx - 1])
        bias_safe = (self._ma60_bias[idx] < 18.0)
        return bool(riding_ma5 and ma60_rising and bias_safe)

    def is_attack_k(self, idx):
        """
        🌟 任務 1.7 & v12.2 升級：謝佳穎主控盤分級攻擊K門檻 + 惜售鎖漲停豁免與10日中位數抗極端天量失真基準
        """
        if idx < 5:
            return False
        c_curr, o_curr = self._c[idx], self._o[idx]
        if not (c_curr > o_curr) or bool(self._up_rej[idx]):
            return False
        vol_ma5 = float(np.mean(self._v[idx - 5 : idx]))
        vol_med10 = float(np.median(self._v[max(0, idx - 10) : idx])) if idx >= 8 else vol_ma5
        eff_vol_base = min(vol_ma5, vol_med10 * 1.15) if vol_med10 > 0 else vol_ma5
        if self.is_tier1:
            gain_req = 1.2
            vol_req = TIER1_ATTACK_VOL_RATIO
        else:
            gain_req = 3.0
            vol_req = TIER2_ATTACK_VOL_RATIO
        pct_c = self._pct_chg[idx]
        is_lim_lock = (
            (pct_c >= 8.5)
            and (self._close_str[idx] >= 0.85)
            and (self._amt_100m[idx] >= 1.0 or self._amt_ma5_100m[idx] >= 1.0)
            and (self._v[idx] >= eff_vol_base * 0.35)
        )
        vol_ok = (self._v[idx] >= eff_vol_base * vol_req) or is_lim_lock
        ma_ok = (c_curr > self._ma20[idx]) or (
            (c_curr >= self._ma60[idx])
            and (c_curr >= self._ma5[idx])
            and (c_curr >= self._ma10[idx])
            and (pct_c >= 5.0)
            and (self._i5d[idx] >= 200 or (hasattr(self, "_t_cont_arr") and self._t_cont_arr[idx] >= 2) or (hasattr(self, "_f_cont_arr") and self._f_cont_arr[idx] >= 2))
        )
        return bool((pct_c >= gain_req) and vol_ok and ma_ok)

    def is_rebound_turnaround_attack(self, idx):
        """
        🌟 v12.2 / v12.3 升級：【🔥 破底翻強攻 (主流轉折起漲) — 晶技/台玻/宏碁/友達/鴻海/0050條款】
        專治大盤恐慌洗盤後，主流權值、核心ETF與土洋連買強勢股於月線/季線下展開第一根長紅破底翻（或早盤惜售鎖漲停），
        卻因尚未越過 20MA 或前 5 日斷頭天量墊高均量分母而被判 0 分漏網之結構盲點！
        v12.3 微調：放寬核心 ETF (>=1.8%)、Tier 1 權值 (>=2.5%) 與 Tier 2 中小型 (>=3.8%) 門檻，確保 3042 晶技 (+4.81%) 與 0050/0052 (+2.31%) 破底翻不漏接！
        """
        if idx < 10:
            return False
        if bool(self._up_rej[idx]) or (hasattr(self, "_fake_dt_arr") and bool(self._fake_dt_arr[idx])):
            return False
        c_curr, o_curr = self._c[idx], self._o[idx]
        is_core_etf = (self.stock_code in CORE_LIQUID_ETFS)
        if not (c_curr >= self._ma5[idx] and (c_curr > o_curr or (is_core_etf and self._pct_chg[idx] >= 1.8))):
            return False
        c_str_min = 0.38 if is_core_etf else (0.52 if self.is_tier1 else 0.58)
        if self._close_str[idx] < c_str_min:
            return False
        if not (self._amt_100m[idx] >= 1.5 or self._amt_ma5_100m[idx] >= 1.5 or self.is_tier1):
            return False
        pct_c = self._pct_chg[idx]
        gain_min = 1.8 if is_core_etf else (2.5 if self.is_tier1 else 3.8)
        if pct_c < gain_min:
            return False
        vol_ma5 = float(np.mean(self._v[idx - 5 : idx]))
        vol_med10 = float(np.median(self._v[max(0, idx - 10) : idx]))
        eff_base = min(vol_ma5, vol_med10 * 1.15) if vol_med10 > 0 else vol_ma5
        is_lim_lock = (pct_c >= 8.5 and self._close_str[idx] >= 0.85 and self._v[idx] >= eff_base * 0.35)
        vol_mult = 0.40 if is_core_etf else (0.65 if self.is_tier1 else 0.85)
        has_rebound_vol = (self._v[idx] >= eff_base * vol_mult) or is_lim_lock
        if not has_rebound_vol:
            return False
        fc = int(self._f_cont_arr[idx]) if hasattr(self, "_f_cont_arr") else 0
        tc = int(self._t_cont_arr[idx]) if hasattr(self, "_t_cont_arr") else 0
        i5d = float(self._i5d[idx])
        t5d = float(self._t5d[idx])
        has_inst_support = (
            (tc >= 2)
            or (fc >= 2)
            or (i5d >= 300.0)
            or (t5d >= 100.0)
            or (self.is_tier1 and (is_core_etf or pct_c >= 3.5))
        )
        return bool(has_inst_support)

    def is_base_consolidation_breakout(self, idx):
        """
        🌟 v11.8 破繭獵手升級：精準捕捉「長期橫盤整理 (25~40日收斂) 後剛剛帶量突破第一根/第二根」之大底破繭好股！
        - 支援 30~40 日箱型收斂視窗 (收盤箱型振幅 <= 18% 或高低振幅 <= 22%)
        - 必須為剛突破 (3 個交易日前尚未突破箱頂)，杜絕連漲半個月的老牛混充大底破繭
        - 依 Tier 1 (1.20x) / Tier 2 (1.382x) 分級攻擊量門檻檢驗，且未留避雷針長上影線
        """
        if idx < 30:
            return False
        if self._amt_100m[idx] < 0.8 and self._amt_ma5_100m[idx] < 0.8:
            return False
        if bool(self._up_rej[idx]) or self.has_overhead_supply_wall(idx) or self.is_weekly_downtrend(idx):
            return False
        if self._ma60_bias[idx] > 14.0 or self._c[idx] < self._ma60[idx]:
            return False

        win_len = 40 if idx >= 45 else 30
        h_win = self._h[idx - win_len : idx]
        l_win = self._l[idx - win_len : idx]
        c_win = self._c[idx - win_len : idx]

        box_high = float(np.max(h_win))
        box_low = float(np.min(l_win))
        box_range_pct = (box_high - box_low) / max(box_low, 1.0) * 100.0

        # 同時支援近 30 日收盤箱型收斂 (排除單日上下影線毛刺干擾)
        c30_win = self._c[idx - 30 : idx]
        h30_win = self._h[idx - 30 : idx]
        l30_win = self._l[idx - 30 : idx]
        c30_high = float(np.max(c30_win))
        c30_low = float(np.min(c30_win))
        c30_range_pct = (c30_high - c30_low) / max(c30_low, 1.0) * 100.0
        h30_high = float(np.max(h30_win))

        is_tight_40 = (box_range_pct <= 20.0) and (self._c[idx] > box_high)
        is_tight_30 = (c30_range_pct <= 16.0) and (self._c[idx] > c30_high) and (self._c[idx] >= h30_high * 0.995) and (self._c[idx - 3] <= c30_high)

        if not (is_tight_40 or is_tight_30):
            return False

        req_vol_ratio = TIER1_ATTACK_VOL_RATIO if self.is_tier1 else TIER2_ATTACK_VOL_RATIO
        gain_req = 1.2 if self.is_tier1 else 2.2
        c_curr, o_curr = self._c[idx], self._o[idx]
        return bool(
            (c_curr > o_curr)
            and (self._pct_chg[idx] >= gain_req)
            and (self._v[idx] >= self._vol_ma5[idx] * req_vol_ratio)
        )

    def is_coiled_pre_breakout(self, idx):
        """
        🌟 v11.8 新增：【🌱 底部糾結蓄勢 (準備突破)】偵測引擎
        專治「長期整理準備突破卻看不出來」痛點：
        1. 近 25 日收盤箱型振幅 <= 15.0% (底部長期橫盤籌碼沉澱)
        2. 均線高度糾結 (|MA20 - MA60|/MA60 <= 3.8%)，且股價站上季線與 20 日 MVWAP，季線乖離位於 -0.5% ~ +7.5% 低基期
        3. 收盤價兵臨近 25 日收盤箱頂頸線城下 (距離箱頂 -3.2% ~ +0.5% 內)，當日收紅或平盤以上、無長上影線避雷針
        4. 三大法人近 5 日累積買超 >= 200 張 或 投信 5 日買超 >= 50 張 (主力底部悄悄吃貨鎖碼)
        """
        if idx < 30:
            return False
        if bool(self._up_rej[idx]) or bool(self._has_trap_arr[idx]):
            return False
        c_curr, o_curr = self._c[idx], self._o[idx]
        ma20_c, ma60_c = self._ma20[idx], self._ma60[idx]
        mvwap_c = self._mvwap20[idx]
        bias_c = self._ma60_bias[idx]
        ma_diff_c = self._ma_diff[idx]
        slope_c = self._ma60_slope[idx]

        if not (c_curr >= ma60_c * 0.995 and c_curr >= ma20_c * 0.995 and c_curr >= mvwap_c * 0.995):
            return False
        if not (-0.5 <= bias_c <= 7.5 and ma_diff_c <= COILED_MAX_MA_DIFF_PCT and slope_c >= -0.03):
            return False
        if not (c_curr >= o_curr and self._pct_chg[idx] >= 0.0):
            return False

        h_win25 = self._h[idx - COILED_BASE_LOOKBACK_DAYS : idx]
        l_win25 = self._l[idx - COILED_BASE_LOOKBACK_DAYS : idx]
        h25_high = float(np.max(h_win25))
        l25_low = float(np.min(l_win25))
        h25_rng_pct = (h25_high - l25_low) / max(l25_low, 1.0) * 100.0
        if h25_rng_pct > COILED_MAX_RANGE_PCT:
            return False

        # 兵臨頸線城下：距離近 25 日箱頂高點 -1.5% ~ +3.2% 內 (尚未爆出攻擊量突破)
        dist_to_neck_pct = (h25_high - c_curr) / max(c_curr, 1.0) * 100.0
        if not (-1.5 <= dist_to_neck_pct <= COILED_NECKLINE_BUFFER_PCT):
            return False

        # 法人底部悄悄鎖碼吃貨
        i5d_v = self._i5d[idx]
        t5d_v = self._t5d[idx]
        if not (i5d_v >= 200 or t5d_v >= 50):
            return False

        return True

    def is_bullish_engulfing(self, idx):
        if idx < 1:
            return False
        if self._gain_20d[idx] > 20.0 or self._ma60_bias[idx] > 18.0:
            return False
        c_curr, o_curr = self._c[idx], self._o[idx]
        c_prev, o_prev = self._c[idx - 1], self._o[idx - 1]
        if not ((c_curr > o_curr) and (c_prev < o_prev)):
            return False
        engulfs = (c_curr >= o_prev) and (o_curr <= c_prev)
        has_real_body = (abs(self._body[idx]) / o_curr * 100.0 >= 1.2)
        has_volume = (self._v[idx] >= self._vol_ma5[idx] * TIER1_ATTACK_VOL_RATIO)
        return bool(engulfs and has_real_body and has_volume)

    def is_harami(self, idx):
        if idx < 1:
            return False
        return bool((self._h[idx] < self._h[idx - 1]) and (self._l[idx] > self._l[idx - 1]))

    def is_uptrend_line_break(self, idx):
        if idx < 20:
            return False
        l_win = self._l[idx - 20 : idx]
        t1, t2 = l_win[:10], l_win[10:]
        pos_t1_rel = int(np.argmin(t1))
        pos_t2_rel = int(np.argmin(t2))
        l1 = float(t1[pos_t1_rel])
        l2 = float(t2[pos_t2_rel])
        pos_t1 = (idx - 20) + pos_t1_rel
        pos_t2 = (idx - 10) + pos_t2_rel
        if pos_t2 <= pos_t1 or l2 <= l1:
            return False
        slope = (l2 - l1) / (pos_t2 - pos_t1)
        trendline_val = l2 + slope * (idx - pos_t2)
        break_line = (self._c[idx] < trendline_val) and (self._c[idx - 1] >= (trendline_val - slope))
        is_weak = (self._body[idx] < 0) or (self._pct_chg[idx] < 0)
        return bool(break_line and is_weak)

    def is_downtrend_reversal_attack(self, idx):
        if idx < 20:
            return False
        if self._amt_100m[idx] < 1.0:
            return False
        prev_swing_high = float(np.max(self._h[idx - 20 : idx]))
        c_curr = self._c[idx]
        return bool(
            (c_curr > prev_swing_high)
            and (c_curr > self._o[idx])
            and (self._v[idx] > self._vol_ma5[idx] * TIER2_ATTACK_VOL_RATIO)
            and (not bool(self._up_rej[idx]))
        )

    def evaluate_institutional_flow(self, idx):
        """
        🌟 任務 1.1 & 籌碼判定：三大法人狀態與動能加減分 (精確張數校準版)
        """
        f_buy_shares = float(self._f_buy_arr[idx]) if hasattr(self, '_f_buy_arr') else 0.0
        t_buy_shares = float(self._t_buy_arr[idx]) if hasattr(self, '_t_buy_arr') else 0.0
        t_60d_val = float(self._t_60d_arr[idx]) if hasattr(self, '_t_60d_arr') else 0.0
        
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
        elif (f_lots + t_lots) <= -500 and t_lots < 100:
            tag = "⚠️ 當日法人逢高調節"
            bonus = -15
        return tag, bonus

    def calculate_recommendation_score(self, idx):
        """計算推薦指數 (v11.8 破繭獵手與告別高點老牛版)"""
        if idx < 5:
            return 0
        code_str = str(self.stock_code).strip()
        is_etf_or_etn = code_str.startswith("00") or code_str.startswith("02")

        # 🌟 v12.2 修復：低流動性主題 ETF/ETN (Tier 2 ETF) 若處於季線下或無明確突破型態，強制歸 0 分移入觀望整理（徹底消滅 108 檔弱勢 ETF 混入買進清單之 Bug）
        if is_etf_or_etn and not self.is_tier1:
            sig_chk = self._signals_arr[idx] if hasattr(self, '_signals_arr') else self.df['Signal'].iloc[idx]
            if (self._c[idx] <= self._ma60[idx]) or (sig_chk not in ('大底破繭 (長期整理突破)', '攻擊K線 (扭轉突破)', '攻擊K線', '底部糾結蓄勢 (準備突破)')):
                return 0
            return 15

        # 🌟 任務 1.12: 【博大條款】流動性連續性與五檔深度剛性濾網
        if not self.is_tier1 and code_str not in CORE_LIQUID_ETFS:
            vol_thresh = 1000 * 1000.0 if (self._max_vol > 10000) else 1000.0
            vol_ma5_val = self._vol_ma5[idx]
            amt_ma5_val = self._amt_ma5_100m[idx]
            if vol_ma5_val < vol_thresh and amt_ma5_val < 1.0:
                return 0
            if vol_ma5_val < (1500 * 1000.0 if (self._max_vol > 10000) else 1500.0) and amt_ma5_val < 1.5:
                return 0

        signal = self._signals_arr[idx] if hasattr(self, '_signals_arr') else self.df['Signal'].iloc[idx]
        c_curr = self._c[idx]
        ma60_curr = self._ma60[idx]
        box_adj = int(self._box_adj_arr[idx])
        century_adj = int(self._century_adj_arr[idx])
        rs_adj = int(self._rs_adj_arr[idx])

        if signal == '衝高受阻 (長上影線反壓)' or bool(self._up_rej[idx]):
            return 0
        if signal == '破底翻強攻 (主流轉折起漲)':
            base_reb = 92 if c_curr >= ma60_curr else 84
            if self._pct_chg[idx] >= 8.5 and self._close_str[idx] >= 0.85:
                base_reb += 14
            elif self._pct_chg[idx] >= 5.0:
                base_reb += 8
            elif self._pct_chg[idx] >= 3.0 and self._close_str[idx] >= 0.72:
                base_reb += 6
            fc = int(self._f_cont_arr[idx]) if hasattr(self, '_f_cont_arr') else 0
            tc = int(self._t_cont_arr[idx]) if hasattr(self, '_t_cont_arr') else 0
            if tc >= 3 or fc >= 3:
                base_reb += 8
            elif tc >= 2 or fc >= 2:
                base_reb += 5
            if str(self.stock_code).strip() in CORE_LIQUID_ETFS:
                base_reb += 10
            base_reb += self.etf_bonus + max(0, rs_adj) + century_adj
            return min(max(int(base_reb), 78), 125)
        if signal == '底部糾結蓄勢 (準備突破)':
            base_coiled = COILED_PRE_BREAKOUT_BASE_SCORE + self.etf_bonus + century_adj + max(0, rs_adj)
            return min(max(int(base_coiled), 75), 115)
        if signal == '多頭蓄勢 (突破後回測支撐)':
            base_pb = 50 if c_curr > ma60_curr else 25
            if bool(self._cave_vol_arr[idx]) and c_curr > ma60_curr:
                base_pb += DAILY_CAVE_BONUS
            base_pb += box_adj + century_adj + rs_adj
            return max(base_pb, 15)
        if signal == '內困型態':
            base_hm = 30 if c_curr > ma60_curr else 15
            base_hm += box_adj + century_adj + rs_adj
            return max(base_hm, 10)

        buy_signal_strength = {
            '大底破繭 (長期整理突破)': 120,
            '攻擊K線 (扭轉突破)': 100,
            '攻擊K線': 100,
            '挑戰前高 (上方具歷史套牢反壓)': 95 if bool(self._benign_rp_arr[idx]) else 85,
            '主升段多頭排列': 80,
            '多頭吞噬': 75
        }.get(signal, 0)

        sell_signal_strength = {
            '黑K吞噬': -60,
            '跌破上升趨勢線': -60
        }.get(signal, 0)

        if buy_signal_strength == 0 and sell_signal_strength == 0:
            if c_curr > ma60_curr and (box_adj > 0 or rs_adj > 0):
                return 45 + box_adj + rs_adj + century_adj
            return 0

        ma60_slope = self._ma60_slope[idx]
        is_ma60_falling = (ma60_slope < 0)

        if buy_signal_strength > 0:
            signal_strength = buy_signal_strength
            if c_curr > ma60_curr:
                ma60_coefficient = 0.7 if is_ma60_falling else 1.0
            else:
                ma60_coefficient = 0.5
        else:
            signal_strength = sell_signal_strength
            ma60_coefficient = 1.0 if c_curr < ma60_curr else 0.5

        vol_ma5 = float(np.mean(self._v[idx - 5 : idx]))
        v_curr = self._v[idx]
        if v_curr > vol_ma5 * 2:
            vol_coefficient = 1.2
        elif v_curr >= vol_ma5 * TIER2_ATTACK_VOL_RATIO:
            vol_coefficient = 1.05
        elif v_curr >= vol_ma5 * TIER1_ATTACK_VOL_RATIO:
            vol_coefficient = 1.0
        else:
            vol_coefficient = 0.85

        score = signal_strength * ma60_coefficient * vol_coefficient
        
        if score > 0:
            score += self.etf_bonus

        if buy_signal_strength > 0 and c_curr > ma60_curr and is_ma60_falling:
            score -= 15

        dif_val = self._dif[idx]
        macd_sig = self._macd_sig[idx]
        macd_hist = self._macd_hist[idx]
        if score > 0:
            if dif_val < 0:
                # 🌟 v11.8 破繭豁免：若為大底破繭或季線低位階首根突破且 MACD 柱狀體已翻紅 (>0)，放寬水下封頂至 120 分
                if (signal == '大底破繭 (長期整理突破)' or bool(self._fresh_lb_arr[idx])) and macd_hist > 0:
                    score = min(score, 120)
                else:
                    score = min(score, 90)
            elif dif_val > 0 and macd_sig > 0 and dif_val > macd_sig:
                score += 10

        is_pure_bull = (self._ma5[idx] > self._ma10[idx]) and (self._ma10[idx] > self._ma20[idx]) and (self._ma20[idx] > ma60_curr)
        if score > 0 and is_pure_bull and dif_val > 0:
            score += 15

        ma60_bias = self._ma60_bias[idx]
        gain_20d = self._gain_20d[idx]
        if score > 0:
            if bool(self._climax_arr[idx]):
                score -= OVERHEAT_CLIMAX_PENALTY
            elif ma60_bias > 18.0 or gain_20d > 25.0:
                score -= 20
            if bool(self._safe_haven_arr[idx]):
                score += STORM_SAFE_CARRIER_BONUS
            if bool(self._has_trap_arr[idx]) and self._trap_dist_arr[idx] <= HEADROOM_WARN_PCT:
                if bool(self._benign_rp_arr[idx]):
                    score = max(int(score) - 10, 85)
                else:
                    score = min(max(int(score) - 30, 45), 75)
                    if bool(self._weak_rp_arr[idx]):
                        score = min(max(int(score) - 15, 35), 65)
            score += box_adj + century_adj + rs_adj
            score = max(int(score), 15)

        return min(int(score), 155) if score > 0 else max(int(score), -120)

    def run_analysis(self):
        """
        執行全量分析並返回處理後的 DataFrame (完美相容 k_radar.py 介面與欄位)
        """
        n = len(self.df)
        if n == 0:
            return self.df

        # 重新同步法人欄位陣列（因為外部可能在 __init__ 後才填入 Foreign_Buy / Trust_Buy / Trust_60D_Accum）
        self._f_buy_arr = pd.to_numeric(self.df['Foreign_Buy'], errors='coerce').fillna(0.0).to_numpy(dtype=float) if 'Foreign_Buy' in self.df.columns else np.zeros(n)
        self._t_buy_arr = pd.to_numeric(self.df['Trust_Buy'], errors='coerce').fillna(0.0).to_numpy(dtype=float) if 'Trust_Buy' in self.df.columns else np.zeros(n)
        self._t_60d_arr = pd.to_numeric(self.df['Trust_60D_Accum'], errors='coerce').fillna(0.0).to_numpy(dtype=float) if 'Trust_60D_Accum' in self.df.columns else np.zeros(n)

        eval_start = max(0, n - 2) if self.latest_only else 0

        signals = ["無"] * n
        for i in range(eval_start, n):
            sig = "無"
            has_trap_i = bool(self._has_trap_arr[i])
            trap_dist_i = self._trap_dist_arr[i]
            near_trap_i = has_trap_i and (trap_dist_i <= HEADROOM_WARN_PCT)
            upper_rej_i = bool(self._up_rej[i])
            recent_pb_i = bool(self._recent_pb_arr[i])
            cave_vol_i = bool(self._cave_vol_arr[i])

            if upper_rej_i and (near_trap_i or self._v[i] >= self._vol_ma5[i] * 1.2):
                sig = "衝高受阻 (長上影線反壓)"
            elif self.is_base_consolidation_breakout(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "大底破繭 (長期整理突破)"
            elif self.is_downtrend_reversal_attack(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "攻擊K線 (扭轉突破)"
            elif self.is_attack_k(i):
                sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "攻擊K線"
            elif cave_vol_i:
                sig = "多頭蓄勢 (突破後回測支撐)"
            elif self.is_coiled_pre_breakout(i):
                sig = "底部糾結蓄勢 (準備突破)"
                if self._bp_probe_tag_arr[i] == "➖ 無特殊前期訊號":
                    self._bp_probe_tag_arr[i] = "🌱 底部糾結法人潛伏 (箱型收斂<=15%・準備破繭)"
            elif bool(self._washout_takeover_arr[i]):
                sig = "多頭蓄勢 (突破後回測支撐)"
            elif bool(self._stealth_accum_arr[i]) and (self._c[i] >= self._ma20[i] * 0.99) and (self._c[i] >= self._ma60[i]):
                sig = "底部糾結蓄勢 (準備突破)"
            elif self.is_rebound_turnaround_attack(i):
                sig = "破底翻強攻 (主流轉折起漲)"
                if self._bp_probe_tag_arr[i] == "➖ 無特殊前期訊號":
                    self._bp_probe_tag_arr[i] = "🔥 土洋連買破底翻 (低檔轉折第一根起漲)"
            elif self.is_bullish_engulfing(i):
                if self._amt_100m[i] >= 1.0 and not self.has_overhead_supply_wall(i) and not self.is_weekly_downtrend(i):
                    sig = "挑戰前高 (上方具歷史套牢反壓)" if near_trap_i else "多頭吞噬"
                else:
                    sig = "弱勢反彈 (空頭壓制)"
            elif recent_pb_i and i > 0 and self._c[i] < self._c[i - 1]:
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

            signals[i] = sig

        self._signals_arr = signals
        self.df['Signal'] = signals
        self.df['Pattern'] = signals
        self.df['BigPlayer_Probe_Tag'] = self._bp_probe_tag_arr

        inst_tags = ["➖ 一般籌碼"] * n
        inst_adjs = [0] * n
        for i in range(eval_start, n):
            tag, adj = self.evaluate_institutional_flow(i)
            inst_tags[i] = tag
            inst_adjs[i] = adj

        self.df['InstitutionalTag'] = inst_tags
        self.df['Inst_Status'] = inst_tags

        code_str = str(self.stock_code).strip()
        is_etf_or_etn = code_str.startswith("00") or code_str.startswith("02")

        scores = [0] * n
        for i in range(eval_start, n):
            base_score = self.calculate_recommendation_score(i)
            inst_5d_adj = int(self._inst_5d_adj_arr[i])
            sig_i = signals[i]
            if base_score > 0:
                if is_etf_or_etn and not self.is_tier1:
                    final_score = 15
                else:
                    # 🌟 v11.9 整合雷老闆三大探針加減分 (溫水吃貨 / 大戶換手承接 / 假外資隔日沖過濾)
                    v119_probe_adj = 0
                    if bool(self._fake_dt_arr[i]):
                        v119_probe_adj -= 15
                    else:
                        if bool(self._washout_takeover_arr[i]):
                            v119_probe_adj += DAYTRADE_WASHOUT_TAKEOVER_BONUS
                            if sig_i == '多頭蓄勢 (突破後回測支撐)' and not bool(self._cave_vol_arr[i]):
                                base_score = max(base_score, 70)
                        if bool(self._stealth_accum_arr[i]) and sig_i != '底部糾結蓄勢 (準備突破)':
                            v119_probe_adj += STEALTH_ACCUM_BONUS
                        elif bool(self._stealth_accum_arr[i]) and sig_i == '底部糾結蓄勢 (準備突破)':
                            v119_probe_adj += 8
                        elif bool(self._pure_lock_arr[i]) and sig_i not in ('主升段多頭排列', '底部糾結蓄勢 (準備突破)'):
                            v119_probe_adj += 5

                    eff_inst_5d_adj = inst_5d_adj
                    if sig_i == '破底翻強攻 (主流轉折起漲)' and (self._t_cont_arr[i] >= 2 or self._f_cont_arr[i] >= 2 or code_str in CORE_LIQUID_ETFS):
                        eff_inst_5d_adj = max(0, inst_5d_adj)
                    final_score = min(155, max(10, base_score + inst_adjs[i] + eff_inst_5d_adj + v119_probe_adj))
                    if sig_i == '底部糾結蓄勢 (準備突破)':
                        final_score = min(final_score, 125)
                    # 🌟 v12.7 修正案E【破底翻兩層降權鎖】：230筆實證季線下破底翻T+5勝率僅7.1%(觸損68.2%)、季線上27.3%，非核心ETF強制分層封頂(水下88/水上115)
                    if sig_i == '破底翻強攻 (主流轉折起漲)' and (code_str not in CORE_LIQUID_ETFS):
                        if self._c[i] < self._ma60[i]:
                            final_score = min(final_score, REBOUND_BELOW_MA60_CAP_SCORE)
                        else:
                            final_score = min(final_score, REBOUND_ABOVE_MA60_CAP_SCORE)
                    # 🌟 v12.2 【拔除牛皮死魚股霸榜條款】：當大盤強彈 (>=1.5%) 時，若個股無攻擊量 (<1.25x) 且相對強度嚴重落後 (RS <= -2.5%)，代表遭遇吸星大法抽水，強制封頂 78 分退居靜態觀察區！
                    if (self.market_pct >= 1.5) and (self._rs_val[i] <= -2.5) and (self._vol_ma5_ratio[i] < 1.25):
                        final_score = min(final_score, 78)
                    if bool(self._fake_dt_arr[i]) and self._t5d[i] < 200:
                        final_score = min(final_score, STORM_OVERHEAT_CAP_SCORE)
                    if bool(self._has_trap_arr[i]) and self._trap_dist_arr[i] <= HEADROOM_WARN_PCT:
                        if bool(self._benign_rp_arr[i]):
                            final_score = min(final_score, 155)
                        elif bool(self._weak_rp_arr[i]):
                            final_score = min(final_score, 65)
                        else:
                            final_score = min(final_score, 80)
                    if bool(self._climax_arr[i]):
                        if self.norm_regime == "🔴 逆風" or self._t5d[i] < 300:
                            final_score = min(final_score, STORM_OVERHEAT_CAP_SCORE)
                    _f_sh_i = float(self._f_buy_arr[i]) if hasattr(self, '_f_buy_arr') else 0.0
                    _t_sh_i = float(self._t_buy_arr[i]) if hasattr(self, '_t_buy_arr') else 0.0
                    _f_lt_i = _f_sh_i / 1000.0 if abs(_f_sh_i) > 2000 else _f_sh_i
                    _t_lt_i = _t_sh_i / 1000.0 if abs(_t_sh_i) > 2000 else _t_sh_i
                    _day_pct_i = ((self._c[i] - self._c[i - 1]) / self._c[i - 1] * 100.0) if (i > 0 and self._c[i - 1] > 0) else 0.0
                    _bias60_i = ((self._c[i] - self._ma60[i]) / self._ma60[i] * 100.0) if self._ma60[i] > 0 else 0.0
                    # 🌟 v12.7/v12.8 修正案E【健康主升段豁免高檔箱頂82分死鎖 + P0 藥華藥/信邦條款】：凡季線之上、季線5日斜率>=-0.05(非下彎)、乖離<=18%、法人未賣超且無威科夫派發者豁免82分鎖並補權至125分
                    _is_healthy_main_up_i = False
                    if sig_i == '主升段多頭排列':
                        _no_wy_dist_i = (not bool(self._wy_utad_arr[i])) and (not bool(self._wy_effort_div_arr[i])) and (not bool(self._wy_sow_lpsy_arr[i]))
                        _ma60_slope_ok_i = (float(self._ma60_slope[i]) >= MAIN_UPTREND_MIN_MA60_SLOPE)
                        if (self._c[i] > self._ma60[i]) and _ma60_slope_ok_i and (_bias60_i <= 18.0) and ((_f_lt_i + _t_lt_i) >= 0.0 or self._t_cont_arr[i] >= 1) and _no_wy_dist_i:
                            _is_healthy_main_up_i = True
                            # 若因高檔箱頂被扣過20分，先補回並給予健康主升段加權，封頂125分
                            _box_refund_i = 20 if bool(self._high_stag_arr[i]) else 0
                            final_score = min(MAIN_UPTREND_HEALTHY_CAP_SCORE, final_score + _box_refund_i + MAIN_UPTREND_HEALTHY_BASE_BOOST)
                        else:
                            final_score = min(final_score, TREND_HOLD_MAX_SCORE)
                    elif bool(self._high_stag_arr[i]) and sig_i not in ('大底破繭 (長期整理突破)', '多頭蓄勢 (突破後回測支撐)'):
                        final_score = min(final_score, HIGH_BOX_NON_BREAKOUT_CAP)
                    # 🌟 v12.4 修正案B-②【挑戰前高假突破降溫】：回測T+1勝率僅9.1%，非帶量(>=1.5x)且溫和(<3.5%)者扣12分
                    if '挑戰前高' in sig_i and not (self._vol_ma5_ratio[i] >= 1.5 and _day_pct_i < 3.5):
                        final_score = max(10, final_score - 12)
                    # 🌟 v12.4 修正案B-①【中長紅過熱懲罰閥 ＆ 溫水蓄勢獎勵】：單日漲+3.5%~+8.2%未鎖漲停(非ETF)扣20分封頂122分防隔日沖倒貨；溫水回測(-2%~+2.5%)加8分
                    if (3.5 <= _day_pct_i <= 8.2) and not (code_str in CORE_LIQUID_ETFS):
                        final_score = min(122, max(10, final_score - 20))
                    elif (-2.0 <= _day_pct_i <= 2.5) and (self._c[i] > self._ma60[i]) and sig_i in ('多頭蓄勢 (突破後回測支撐)', '主升段多頭排列', '大底破繭 (長期整理突破)'):
                        final_score = min(155, final_score + 8)
                    # 🌟 v12.3.2 修正案A-②【康全電訊/德淵條款：季線正乖離 >= 35.0% 極端高空過熱股強制封頂 85 分，取消滿分資格】
                    if _bias60_i >= 35.0:
                        final_score = min(final_score, 85)
                    # 🌟 v12.3.2 修正案A-③【零壹/友達條款：當日外資+投信合計實質轉賣 <= -500 張且投信未大買，強制封頂 120 分退出滿分皇冠區】
                    if (_f_lt_i + _t_lt_i) <= -500.0 and _t_lt_i < 100.0 and not (code_str in CORE_LIQUID_ETFS):
                        final_score = min(final_score, 120)

                    # 🌟 v12.5.1 威科夫三大物理印記短線排雷與黃金坑加減權（實盤回測校準版；可透過 ENABLE_WYCKOFF_ENGINE 一鍵開關）
                    if ENABLE_WYCKOFF_ENGINE:
                        _v_ma20_i = float(self._vol_ma20_arr[i]) if self._vol_ma20_arr[i] > 0 else 1.0
                        _v_r20_i = float(self._v[i]) / _v_ma20_i
                        _c_days_sc = int(self._wy_cause_days_arr[i])
                        _rpoc40_sc = float(self._range_poc_40d_arr[i])
                        if bool(self._wy_utad_arr[i]):
                            final_score = min(max(10, final_score - WYCKOFF_UTAD_PENALTY), WYCKOFF_UTAD_CAP)
                        if bool(self._wy_effort_div_arr[i]):
                            final_score = min(max(10, final_score - WYCKOFF_EFFORT_PENALTY), WYCKOFF_EFFORT_CAP)
                        if bool(self._wy_sow_lpsy_arr[i]):
                            final_score = min(final_score, WYCKOFF_LPSY_CAP)
                        if (
                            _c_days_sc < 5
                            and (float(self._box_pos[i]) >= 65.0 or float(self._ma60_bias[i]) >= 10.0)
                            and sig_i != '大底破繭 (長期整理突破)'
                            and (not (is_etf_or_etn and self.is_tier1))
                            and final_score > 0
                        ):
                            final_score = min(max(10, final_score - WYCKOFF_NO_CAUSE_PENALTY), WYCKOFF_NO_CAUSE_CAP)
                        if bool(self._wy_spring_arr[i]) and (not bool(self._wy_utad_arr[i])) and (not bool(self._wy_effort_div_arr[i])) and (not bool(self._wy_sow_lpsy_arr[i])):
                            _sp_cap = 135 if self._c[i] < self._ma60[i] else 155
                            final_score = min(_sp_cap, final_score + WYCKOFF_SPRING_BONUS)
                        if (
                            _c_days_sc >= WYCKOFF_CAUSE_MIN_DAYS
                            and _v_r20_i >= WYCKOFF_EFFORT_VOL_RATIO
                            and sig_i in ('攻擊K線', '攻擊K線 (扭轉突破)', '大底破繭 (長期整理突破)')
                            and self._c[i] > self._o[i]
                            and float(self._close_str[i]) >= 0.65
                            and (_rpoc40_sc <= 0.0 or self._c[i] >= _rpoc40_sc * 1.005)
                            and float(self._ma60_slope[i]) >= -0.05
                            and (not bool(self._wy_utad_arr[i]))
                            and (not bool(self._wy_effort_div_arr[i]))
                        ):
                            final_score = min(155, final_score + WYCKOFF_CAUSE_BONUS)

                    # 🌟 v12.6 EP86 布林壓縮蓄勢加權 ＆ 布林過熱×KD剛進超買/鈍化分流
                    if ENABLE_EP86_ENGINE and final_score > 0:
                        _bbr_sc = float(self._bb_rank_arr[i])
                        _bb_st_sc = str(self._bb_state_arr[i])
                        _kd_st_sc = str(self._kd_state_arr[i])
                        if (
                            _bb_st_sc == "壓縮蓄勢"
                            and (not bool(self._wy_utad_arr[i]))
                            and (not bool(self._wy_effort_div_arr[i]))
                            and (not bool(self._wy_sow_lpsy_arr[i]))
                        ):
                            final_score = min(155, final_score + EP86_BB_SQUEEZE_BONUS)
                        if _bbr_sc >= EP86_BB_OVERHEAT_RANK and _kd_st_sc == "高檔超買":
                            final_score = max(10, final_score - EP86_KD_FIRST_OVERBOUGHT_PENALTY)

                    # 🌟 v12.7 終極封頂護欄（防止威科夫 Spring／布林壓縮加分將非 ETF 破底翻再次推回皇冠區）
                    if sig_i == '破底翻強攻 (主流轉折起漲)' and (code_str not in CORE_LIQUID_ETFS):
                        if self._c[i] < self._ma60[i]:
                            final_score = min(final_score, REBOUND_BELOW_MA60_CAP_SCORE)
                        else:
                            final_score = min(final_score, REBOUND_ABOVE_MA60_CAP_SCORE)
                    elif sig_i == '主升段多頭排列' and _is_healthy_main_up_i:
                        final_score = min(final_score, MAIN_UPTREND_HEALTHY_CAP_SCORE)
            else:
                final_score = base_score
            scores[i] = final_score

        self.df['RecommendationScore'] = scores
        self.df['Score'] = scores
        self.df['Above_MA60'] = (self.df['Close'] > self.df['MA60']).fillna(False)

        slope_tags = ["→ 走平 (0.00)"] * n
        wave_tags = ["➖ 正常整理位階"] * n
        for i in range(eval_start, n):
            slope_val = self._ma60_slope[i]
            c_val = self._c[i]
            ma60_val = self._ma60[i]
            dif_val = self._dif[i]
            is_above = (c_val > ma60_val)

            if slope_val > 0.05:
                slope_str = f"↗ 翻揚 (+{slope_val:.2f})"
            elif slope_val < -0.05:
                slope_str = f"↘ 下彎 ({slope_val:.2f})"
            else:
                slope_str = f"→ 走平 ({slope_val:.2f})"
            slope_tags[i] = slope_str

            if is_above and slope_val < -0.05:
                w_tag = "⚠️ 季線下彎反壓 (扣15分)"
            elif is_above and slope_val > 0.05 and dif_val > 0:
                w_tag = "✅ 季線翻揚水上主升 (+15分)"
            elif dif_val < 0:
                if (signals[i] == '大底破繭 (長期整理突破)' or bool(self._fresh_lb_arr[i])) and self._macd_hist[i] > 0:
                    w_tag = "🌱 MACD水下翻紅破繭 (放寬120分)"
                else:
                    w_tag = "⏳ MACD水下弱反彈 (封頂90分)"
            else:
                w_tag = "➖ 正常整理位階"
            wave_tags[i] = w_tag

        self.df['MA60_Slope_Tag'] = slope_tags
        self.df['Wave_Position_Tag'] = wave_tags
        self.df['Wave_Stage'] = wave_tags

        entry_strategies = ["➖ 觀望 (無明顯型態或量價背離，不符進場標準)"] * n
        flow_tiers = ["觀望整理"] * n
        trade_mode_tags = ["➖ 觀望整理 (5日均幅0.0%)"] * n
        is_dt_ready_flags = [False] * n

        for i in range(eval_start, n):
            sig = signals[i]
            sc = scores[i]
            bias = self._ma60_bias[i]
            is_climax_i = bool(self._climax_arr[i])
            if is_climax_i:
                overheat_note = (
                    f" 🚨【佳世達/智原條款：季線乖離{bias:+.1f}%且單日急漲，嚴防隔日沖多殺多！嚴禁早盤A軌追高，次日壓在VWAP水下強制放棄B-1接刀】"
                    if bias >= EXTREME_BIAS_WARN_PCT
                    else f" 🚨【佳世達/智原條款：20日急彈+{self._gain_20d[i]:.1f}%(季線乖離{bias:+.1f}%)且單日急漲，嚴防隔日沖多殺多！嚴禁早盤A軌追高，次日壓在VWAP水下強制放棄B-1接刀】"
                )
            elif bias > 18.0:
                overheat_note = f" (⚠️ 季線正乖離+{bias:.1f}%過大，嚴禁開盤追高，限回測防守)"
            else:
                overheat_note = ""
            _dp_note = ((self._c[i] - self._c[i - 1]) / self._c[i - 1] * 100.0) if (i > 0 and self._c[i - 1] > 0) else 0.0
            if (3.5 <= _dp_note <= 8.2) and not (code_str in CORE_LIQUID_ETFS):
                overheat_note += f" ⚠️【v12.4中長紅過熱警戒：單日已漲+{_dp_note:.1f}%未鎖漲停，回測隔日沖倒貨率高，嚴禁開盤追高】"
            if sig == '破底翻強攻 (主流轉折起漲)' and (self._c[i] < self._ma60[i]) and (code_str not in CORE_LIQUID_ETFS):
                overheat_note += " ⚡【v12.7水下破底翻封頂88：230筆實證T+5勝率僅7.1%，限T+0短打反彈觀察／嚴禁B-1接刀與波段】"
            century_note = " ⚠️ 逼近整數大關 (嚴禁早盤追高，限回測支撐掛單)" if bool(self._near_century_arr[i]) else ""
            v119_note = ""
            if bool(self._fake_dt_arr[i]):
                v119_note = " 🕵️【假外資隔日沖警戒：單日急拉暴買或頻繁一買一賣，次日09:15前嚴禁追高，待隔日沖倒貨完回測再評估】"
            elif bool(self._washout_takeover_arr[i]):
                v119_note = " 🦅【大戶換手承接：前波急漲洗盤後量縮守支撐・法人回頭買超接走浮額，B-1軌黃金買點】"
            elif bool(self._stealth_accum_arr[i]):
                v119_note = f" 🐸【大戶溫水吃貨：近5日{int(self._stealth_days_arr[i])}天漲<=3.5%壓價吸籌・不墊高成本】"
            
            if sc < 0 or "黑K" in sig or "跌破" in sig:
                flow = "警戒賣出"
                strat = "⚠️ 風控警戒 (破線或轉弱，嚴格執行防守停損)"
            elif sc <= 0:
                flow = "觀望整理"
                if sig == "衝高受阻 (長上影線反壓)":
                    strat = "➖ 觀望禁止追價 (衝撞前波套牢區留長上影線，待量縮沉澱)"
                elif is_etf_or_etn and self.is_tier1:
                    strat = "🛡️ 軌道 A/T+0：大盤/高息核心ETF (季線下破底翻觀察；09:15後站穩當日紫線VWAP且外盤>52%准打日內T+0母子雙單)"
                elif is_etf_or_etn:
                    strat = "【⚠️ 觀察指標：低流動性ETF/ETN】(日量稀少五檔真空，僅供大盤板塊觀察，嚴禁追價防滑價)"
                elif "大底破繭" in sig or "攻擊K線" in sig or "多頭" in sig:
                    strat = "🚫 【博大條款剛性否決】(型態雖表態但 5 日均量 < 1000張 且 日均 < 1.0億，五檔真空防滑價，嚴禁進場！)"
                else:
                    strat = "➖ 觀望 (無明顯型態或量價背離，不符進場標準)"
            elif sig == "破底翻強攻 (主流轉折起漲)":
                flow = "破底翻強攻先鋒"
                if is_etf_or_etn and self.is_tier1:
                    strat = f"🔥 軌道 A/T+0：權值核心ETF破底翻強攻 (站上5MA且投信/權值買盤護航，09:15後站穩當日紫線VWAP准打日內T+0母子雙單；0050跨日子單逢高排隊瘦身){overheat_note}{century_note}"
                else:
                    strat = f"🔥 軌道 T+0觀察：破底翻反彈觀察 (⚠️【v12.7破底翻降權禁接刀：230筆實證T+5勝率僅16%】僅限次日09:15站穩當日紫線VWAP與昨日POC右側短打T+0、13:20必平；若開低壓水下嚴禁轉B-1接刀或改抱波段){overheat_note}{century_note}"
            elif sig == "底部糾結蓄勢 (準備突破)":
                flow = "底部蓄勢待發"
                strat = f"🌱 軌道 B-1/A：底部均線糾結蓄勢 (近25日箱型收斂且法人鎖碼吃貨，兵臨頸線城下！盯緊帶量 >=1.382x 突破頸線第一根紅K狙擊或貼近MVWAP低接){overheat_note}{century_note}"
            elif sig == "挑戰前高 (上方具歷史套牢反壓)":
                if bool(self._benign_rp_arr[i]):
                    flow = "新起漲先鋒"
                    strat = f"🔥 謝氏帶量良性換手挑戰前高 (右峰量>=左峰0.618倍且法人鎖碼，B-1回測守穩VWAP或A軌帶量真突破狙擊){overheat_note}{century_note}"
                else:
                    flow = "多頭蓄勢/觀察"
                    if bool(self._weak_rp_arr[i]):
                        r_pct = int(round(self._rp_ratio_arr[i]))
                        strat = f"🛑 逼近前高且右峰量縮背離 (5日均量僅左峰{r_pct}% < 61.8%，無量撞頂嚴禁早盤追高，待帶量實質突破前高){overheat_note}{century_note}"
                    else:
                        strat = f"⚠️ 逼近前高套牢區 (嚴禁早盤追高，僅限回測均線守穩小量試單){overheat_note}{century_note}"
            elif sig == "多頭蓄勢 (突破後回測支撐)":
                flow = "主升段續抱"
                if bool(self._cave_vol_arr[i]):
                    strat = f"🐊 軌道 B-1：謝氏凹洞量洗盤止穩 (突破後量縮留腳守支撐，09:30~10:15確認站穩VWAP伏擊低接，防守設突破紅K低點){overheat_note}{century_note}"
                else:
                    strat = f"📈 軌道 A：持股續抱 / 回測頸線守穩低接 (防守設突破紅K低點){overheat_note}{century_note}"
            elif is_etf_or_etn:
                if self.is_tier1:
                    flow = "大盤/高息ETF (波段)"
                    strat = f"【🚀 軌道 A：大盤指數型ETF波段】(跟隨權值主升浪，波段防守設 10MA 或保本線；0050做T嚴守向下差3元買進、上限4張鐵律){overheat_note}{century_note}"
                else:
                    flow = "主題/低量ETF/ETN (防滑價)"
                    strat = "【⚠️ 觀察指標：低流動性ETF/ETN】(日量稀少五檔真空，僅供大盤板塊觀察，嚴禁追價防滑價)"
            elif sig == "主升段多頭排列" or bool(self._high_stag_arr[i]):
                flow = "主升段續抱"
                _bias60_st = ((self._c[i] - self._ma60[i]) / self._ma60[i] * 100.0) if self._ma60[i] > 0 else 99.0
                _f_s_i = float(self._f_buy_arr[i]) if hasattr(self, '_f_buy_arr') else 0.0
                _t_s_i = float(self._t_buy_arr[i]) if hasattr(self, '_t_buy_arr') else 0.0
                _f_l_i = _f_s_i / 1000.0 if abs(_f_s_i) > 2000 else _f_s_i
                _t_l_i = _t_s_i / 1000.0 if abs(_t_s_i) > 2000 else _t_s_i
                _no_wy_st = (not bool(self._wy_utad_arr[i])) and (not bool(self._wy_effort_div_arr[i])) and (not bool(self._wy_sow_lpsy_arr[i]))
                if sig == "主升段多頭排列" and (self._c[i] > self._ma60[i]) and (_bias60_st <= 18.0) and ((_f_l_i + _t_l_i) >= 0.0 or self._t_cont_arr[i] >= 1) and _no_wy_st:
                    strat = f"📈 軌道 B-1/A：健康主升段多頭 (四線多頭沿5MA推進、季線乖離{_bias60_st:+.1f}%<=18%且法人護航，T+1溫和回測-3%內守5MA/VWAP可B-1低接，禁開高盲追){overheat_note}{century_note}"
                elif bool(self._high_stag_arr[i]):
                    strat = f"📈 軌道 A：高檔波段續抱區 (位處近40日箱頂 >=78% 反壓或乖離偏高，在手底倉續抱守10MA，新倉嚴禁追高接刀！){overheat_note}{century_note}"
                else:
                    strat = f"📈 軌道 A：持股續抱 (四線多頭排列沿 5MA 推進，待量縮回測守支撐再評估，新倉勿追高){overheat_note}{century_note}"
            elif sc >= 100:
                flow = "新起漲先鋒"
                if sig == "大底破繭 (長期整理突破)":
                    strat = f"👑 軌道 A/B-1：大底破繭第一根起漲 (長期整理箱型突破且量能表態，09:15開盤八法確認站穩VWAP水上試單，防守設突破紅K低點){overheat_note}{century_note}"
                elif self.is_tier1:
                    haven_tag = " 🛡️【逆風低乖離避風港】" if bool(self._safe_haven_arr[i]) else ""
                    fresh_tag = " 🌱【季線低位階首根起漲】" if bool(self._fresh_lb_arr[i]) else ""
                    strat = f"🚀 軌道 T+0/A：權值順勢強攻{haven_tag}{fresh_tag} (⚡【v12.7純動能順勢T+0：僅限09:15後確認站穩當日VWAP水上順勢操作，若開低壓水下嚴禁轉B-1接刀】；在手良駒另依防守雙燈做T){overheat_note}{century_note}"
                else:
                    fresh_tag = " 🌱【季線低位階首根起漲】" if bool(self._fresh_lb_arr[i]) else ""
                    strat = f"⚡ 軌道 T+0：純動能順勢強攻{fresh_tag} (⚠️【v12.7兩刀切禁接刀：230筆實證順勢強攻T+1收黑低接勝率僅13.9%/觸損75%】僅限T+1 09:15後站穩VWAP順勢短打、早盤浮盈+1.2%~1.5%鎖利且13:20必平；若開低壓水下嚴禁轉B-1接刀或改抱波段){overheat_note}{century_note}"
            elif sc >= 75:
                flow = "主升段續抱"
                strat = f"📈 軌道 A：持股續抱 (沿 5MA 推進，波段防守點設 10MA 或保本線){overheat_note}{century_note}"
            else:
                flow = "多頭蓄勢/觀察"
                strat = f"🛡️ 軌道 B：轉折防守 (嚴守發動K低點，回測 1/2 處分批承接){overheat_note}{century_note}"
            
            if sc > 0 and v119_note and v119_note not in strat:
                strat = f"{strat}{v119_note}"

            # 🌟 v12.1 新增：⚡ 北極星當沖與雙棲適性探針 (DayTrade_Suitability_Probe)
            atr5_val = float(self._atr5_pct[i])
            rng_today_val = float(self._range_pct[i])
            c_str_val = float(self._close_str[i])
            v_ratio_val = float(self._vol_ma5_ratio[i])
            c_curr_val = float(self._c[i])
            o_curr_val = float(self._o[i])
            vol_ma5_lots = (float(self._vol_ma5[i]) / 1000.0) if (self._max_vol > 10000) else float(self._vol_ma5[i])
            amt_ma5_val = float(self._amt_ma5_100m[i])
            has_dt_liq = (vol_ma5_lots >= DAYTRADE_MIN_VOL_LOTS) or (amt_ma5_val >= 1.5) or self.is_tier1
            has_dt_amp = (atr5_val >= DAYTRADE_ATR5_MIN_PCT) or (atr5_val >= 2.8 and rng_today_val >= DAYTRADE_TODAY_RANGE_MIN_PCT)
            in_tick_zone = (DAYTRADE_PRICE_MIN <= c_curr_val <= DAYTRADE_PRICE_MAX)
            strong_intraday = (c_str_val >= DAYTRADE_CLOSE_STRENGTH_MIN) and (not bool(self._up_rej[i])) and (c_curr_val >= o_curr_val * 0.995)

            if sc < 0 or "黑K" in sig or "跌破" in sig:
                t_mode_tag = f"⚠️ 空方風控警戒 (5日均幅{atr5_val:.1f}%・禁作多)"
                dt_ready = False
            elif is_etf_or_etn and not self.is_tier1:
                t_mode_tag = f"🚫 低量ETF禁當沖 (5日均幅{atr5_val:.1f}%・防滑價)"
                dt_ready = False
            elif bool(self._fake_dt_arr[i]):
                t_mode_tag = f"🕵️ 隔日沖倒貨警戒 (5日均幅{atr5_val:.1f}%・09:15前禁追)"
                dt_ready = False
            elif bool(self._climax_arr[i]) or (float(self._ma60[i]) > 0 and ((c_curr_val - float(self._ma60[i])) / float(self._ma60[i]) * 100.0) >= 35.0):
                t_mode_tag = f"🚨 高乖離防隔日沖 (5日均幅{atr5_val:.1f}%・禁早盤追高)"
                dt_ready = False
            elif bool(self._weak_rp_arr[i]):
                t_mode_tag = f"🛑 前高量縮背離 (5日均幅{atr5_val:.1f}%・待帶量突破)"
                dt_ready = False
            elif (not is_etf_or_etn) and sc >= 75 and has_dt_liq and has_dt_amp and in_tick_zone and strong_intraday and (not bool(self._high_stag_arr[i])):
                t_mode_tag = f"☯️ 波段當沖雙棲 (5日均幅{atr5_val:.1f}%/今日{rng_today_val:.1f}%・攻守兼備)"
                dt_ready = True
            elif (not is_etf_or_etn) and sc > 0 and has_dt_liq and ((atr5_val >= DAYTRADE_HIGH_TURNOVER_ATR_PCT) or (atr5_val >= 2.8 and rng_today_val >= 3.8)) and (v_ratio_val >= 1.20) and strong_intraday and in_tick_zone:
                t_mode_tag = f"⚡ 當沖高周轉獵靶 (5日均幅{atr5_val:.1f}%/今日{rng_today_val:.1f}%・限日內T+0)"
                dt_ready = True
            elif sc > 0 and (self.is_tier1 or self.is_passive_target or (has_dt_liq and atr5_val >= 2.5)) and ((atr5_val >= DAYTRADE_CARRIER_T0_MIN_PCT) or (rng_today_val >= 2.0)):
                t_mode_tag = f"🛡️ 良駒波段+做T池 (5日均幅{atr5_val:.1f}%/今日{rng_today_val:.1f}%・順向低接+反向高拋雙向做T)"
                dt_ready = True
            elif sc >= 70:
                t_mode_tag = f"🌊 波段溫水潛伏 (5日均幅{atr5_val:.1f}%・低波鎖碼抱波段)"
                dt_ready = False
            elif sc > 0:
                t_mode_tag = f"🛡️ 波段續抱觀察 (5日均幅{atr5_val:.1f}%・守支撐低接)"
                dt_ready = False
            elif sc == 0 and (self.is_tier1 or self.is_passive_target or (has_dt_liq and atr5_val >= 3.2)) and (atr5_val >= 2.2 or rng_today_val >= 2.5) and (not is_etf_or_etn or self.is_tier1):
                if bool(self._up_rej[i]):
                    t_mode_tag = f"🔄 季線下雙向做T池 (5日均幅{atr5_val:.1f}%・上影線受阻優先反向T高拋低接)"
                else:
                    t_mode_tag = f"🔄 季線下雙向做T池 (5日均幅{atr5_val:.1f}%/今日{rng_today_val:.1f}%・順向低接+反向高拋)"
                dt_ready = True
            else:
                t_mode_tag = f"➖ 觀望整理 (5日均幅{atr5_val:.1f}%)"
                dt_ready = False

            if (self.market_pct >= 1.5) and (self._rs_val[i] <= -2.5) and (self._vol_ma5_ratio[i] < 1.25) and sc > 0:
                strat += f" ⚠️【吸星大法抽水警戒：大盤強彈+{self.market_pct:.1f}%但個股RS落後({self._rs_val[i]:+.2f}%)，日內資金集中科技/破底翻主流，切勿早盤追價】"

            poc_est_i = round(float(self._o[i] * 0.35 + self._c[i] * 0.45 + (self._h[i] + self._l[i]) * 0.10), 2)
            mvwap_est_i = round(float(self._mvwap20[i]), 2)
            if sig == "破底翻強攻 (主流轉折起漲)" and (c_curr_val < float(self._ma60[i])) and (float(self._ma60_slope[i]) < -0.05):
                strat += f" ⚡【季線下破底翻活水：適合09:15後守穩昨日POC({poc_est_i:.2f}元)/紫線日內T+0短打，上方遇下彎季線反壓不追高】"

            if sc > 0 and dt_ready:
                if t_mode_tag.startswith("☯️") or t_mode_tag.startswith("⚡"):
                    if (not is_etf_or_etn) and (15.0 <= c_curr_val <= 65.0) and (vol_ma5_lots >= 5000.0):
                        rec_lots = max(2, min(6, int(135000 // max(c_curr_val * 1000.0, 1.0))))
                        p_lots = max(1, (rec_lots + 1) // 2)
                        h_lots = max(1, rec_lots - p_lots)
                        if "20~60元" not in t_mode_tag and c_str_val >= 0.65:
                            t_mode_tag = t_mode_tag.replace(" (", f" [🎯20~60元子母單專武(准買{rec_lots}張)] (", 1)
                        dt_note = f" ⚡【北極星日內T+0・🎯20~60元黃金跳檔專武：5日均幅{atr5_val:.1f}%活水｜日K重心POC {poc_est_i:.2f}元！09:15後站穩紫線VWAP准買{rec_lots}張(先鋒單{p_lots}張跳2~4檔鎖利移保本+收割單{h_lots}張抱紫線，13:20必平)】"
                    elif c_curr_val <= 92.0:
                        rec_lots = max(2, min(4, int(165000 // max(c_curr_val * 1000.0, 1.0))))
                        p_lots = max(1, (rec_lots + 1) // 2)
                        h_lots = max(1, rec_lots - p_lots)
                        dt_note = f" ⚡【北極星日內T+0：5日均幅{atr5_val:.1f}%活水｜日K重心POC {poc_est_i:.2f}元！09:15後站穩紫線VWAP准買{rec_lots}張(先鋒單{p_lots}張跳2~4檔鎖利移保本+收割單{h_lots}張抱紫線，13:20必平)】"
                    elif c_curr_val <= 185.0:
                        dt_note = f" ⚡【北極星日內T+0・百元單兵模式：5日均幅{atr5_val:.1f}%活水｜日K重心POC {poc_est_i:.2f}元！股價逾92元受限18萬額度不拆雙單，09:15後站穩紫線VWAP限買1張(跳2~3檔鎖利移保本或破紫線即跑，13:20必平)】"
                    else:
                        dt_note = f" ⚡【北極星日內T+0・高價股額度提示：5日均幅{atr5_val:.1f}%活水｜日K重心POC {poc_est_i:.2f}元！單張約{c_curr_val/10.0:.1f}萬元逾18萬T+0額度(不拆雙單，僅供波段觀察或盤中零股/單張極短打，13:20必平)】"
                    if "北極星日內T+0" not in strat:
                        strat = f"{strat}{dt_note}"
                elif t_mode_tag.startswith("🛡️ 良駒波段") and "做T" not in strat:
                    dt_note = f" 🔄【良駒雙向做T（大聯大條款）：5日均幅{atr5_val:.1f}%｜順向T待09:15後急殺縮量站回紫線VWAP/守POC({poc_est_i:.2f}元)買子單；反向T遇早盤開高衝撞上軌/MVWAP({mvwap_est_i:.2f}元)受阻先賣1張舊倉母單、回測POC接回賺價差】"
                    strat = f"{strat}{dt_note}"
            elif sc == 0 and dt_ready and t_mode_tag.startswith("🔄"):
                if "核心ETF" in strat:
                    strat += f" 🔄【雙向做T錨點：順向守POC({poc_est_i:.2f}元)/站回紫線買子單；反向遇早盤急拉衝撞MVWAP({mvwap_est_i:.2f}元)受阻可先賣舊倉母單再低接】"
                elif bool(self._up_rej[i]):
                    strat = f"➖ 觀望禁止追高｜🔄【雙向做T・大聯大條款：日K留上影線新倉禁追；在手底倉遇早盤開高衝撞上軌/MVWAP({mvwap_est_i:.2f}元)無量受阻可先賣1張母單反向做T，待盤中急殺回測POC({poc_est_i:.2f}元)/紫線接回賺價差】"
                else:
                    strat = f"➖ 觀望｜🔄【季線下雙向做T活水：5日均幅{atr5_val:.1f}%｜順向T待09:15後回測POC({poc_est_i:.2f}元)縮量站回紫線買子單；反向T遇早盤衝撞MVWAP({mvwap_est_i:.2f}元)反壓受阻先賣母單反向做T再低接】"


            # 🌟 v12.5 威科夫三大物理印記與 40 日區間 POC 戰術標註（融入現有欄位，100% 維持 38/34 欄格式）
            if ENABLE_WYCKOFF_ENGINE:
                _rpoc40_i = float(self._range_poc_40d_arr[i])
                _c_days_i = int(self._wy_cause_days_arr[i])
                _v_ma20_s = float(self._vol_ma20_arr[i]) if self._vol_ma20_arr[i] > 0 else 1.0
                _v_r20_s = float(self._v[i]) / _v_ma20_s
                _dp_wy = ((self._c[i] - self._c[i - 1]) / self._c[i - 1] * 100.0) if (i > 0 and self._c[i - 1] > 0) else 0.0
                if bool(self._wy_utad_arr[i]):
                    strat += " 🚨【v12.5威科夫UTAD假突破派發：近3日創高後長黑跌回箱內，嚴禁追高】"
                if bool(self._wy_effort_div_arr[i]):
                    strat += f" ⚠️【v12.5努力與結果背離：爆量({_v_r20_s:.2f}x 20日均量)但實體極窄滯漲，高檔疑派發】"
                if bool(self._wy_sow_lpsy_arr[i]):
                    _ice_i = float(self._wy_ice_level_arr[i])
                    strat += f" 🚪【v12.5疑LPSY最後逃生門：破冰線({_ice_i:.2f}元)後無量弱彈，嚴禁攤平或抄底】"
                if bool(self._wy_spring_arr[i]):
                    _spl_i = float(self._wy_spring_low_arr[i])
                    strat += f" 🌱【v12.5威科夫Spring黃金坑：破40D箱底/POC({_rpoc40_i:.2f}元)洗盤強勢收回，防守鎖定Spring低點{_spl_i:.2f}元】"
                if _c_days_i >= WYCKOFF_CAUSE_MIN_DAYS and _v_r20_s >= WYCKOFF_EFFORT_VOL_RATIO and sc > 0:
                    strat += f" 🧱【因果飽滿：40D區間POC({_rpoc40_i:.2f}元)附近橫盤整理{_c_days_i}日帶量發動】"
                elif _c_days_i < 5 and (float(self._box_pos[i]) >= 65.0 or float(self._ma60_bias[i]) >= 10.0) and sc > 0 and sig != "大底破繭 (長期整理突破)" and (not (is_etf_or_etn and self.is_tier1)):
                    strat += f" ⚠️【v12.5.1無底急噴排雷(因果僅{_c_days_i}日)：扣15分/封頂95，防短線一日遊】"
                if bool(self._wy_lock_markup_arr[i]):
                    strat += f" 🔒【鎖倉拉升續抱：法人鎖碼縮量沿5MA推升(40D POC {_rpoc40_i:.2f}元)，勿誤判背離賣飛】"

            # 🌟 v12.6 EP86 戰術標註（地板爆量抄底／壓縮蓄勢／布林過熱KD分流）
            if ENABLE_EP86_ENGINE:
                _bbr_s = float(self._bb_rank_arr[i])
                _bb_st_s = str(self._bb_state_arr[i])
                _kd_st_s = str(self._kd_state_arr[i])
                if bool(self._floor_buy_arr[i]):
                    _fl_s = float(self._floor_line_arr[i]) if not np.isnan(self._floor_line_arr[i]) else 0.0
                    _ma20_s = float(self._ma20_ep_arr[i])
                    _v_ma20_f = float(self._vol_ma20_arr[i]) if self._vol_ma20_arr[i] > 0 else 1.0
                    _vr_f = float(self._v[i]) / _v_ma20_f
                    strat += f" 🧲【v12.6 EP86地板爆量抄底：月線負乖離觸95%地板({_fl_s:.1f}%)＋爆量({_vr_f:.1f}x)，20日回月線({_ma20_s:.2f}元)機率93%+・建議30%現金分2批】"
                if _bb_st_s == "壓縮蓄勢" and sc > 0:
                    strat += " 🗜️【v12.6布林壓縮蓄勢(+8分)：2年實證觸損率降23%・優先起漲池】"
                if _bbr_s >= EP86_BB_OVERHEAT_RANK and _kd_st_s == "高檔超買" and sc > 0:
                    strat += f" 🔥【v12.6布林過熱({_bbr_s:+.1f})+KD剛進>80(扣10分)：實證觸損70%，嚴禁開盤追高】"
                elif _bbr_s >= EP86_BB_OVERHEAT_RANK and _kd_st_s == "高檔鈍化" and sc > 0:
                    strat += f" ⚡【v12.6布林過熱({_bbr_s:+.1f})+KD連3日鈍化：隔日易洗盤禁追開高，但T+5強勢限等B-1回測】"

            # 🌟 v12.7 修正案E：230筆歷史戰令實證「攻擊股 T+1 低接兩刀切」統一分流標註
            if sc > 0 and (not (is_etf_or_etn and self.is_tier1)):
                _is_above_ma60_v127 = (c_curr_val > float(self._ma60[i]))
                _is_b1_pool_v127 = _is_above_ma60_v127 and (sig in (
                    "主升段多頭排列",
                    "多頭蓄勢 (突破後回測支撐)",
                    "大底破繭 (長期整理突破)",
                    "底部糾結蓄勢 (準備突破)",
                ))
                _is_pure_mom_v127 = (sig in (
                    "攻擊K線",
                    "攻擊K線 (扭轉突破)",
                    "破底翻強攻 (主流轉折起漲)",
                )) or (not _is_above_ma60_v127)
                if _is_b1_pool_v127:
                    if "[🎯B-1優先池]" not in t_mode_tag:
                        t_mode_tag = f"[🎯B-1優先池] {t_mode_tag}"
                    if "v12.7趨勢蓄勢B-1優先池" not in strat:
                        strat += " 🎯【v12.7趨勢蓄勢B-1優先池：230筆實證唯一正期望值低接池，T+1溫和回測-3%內守支撐/VWAP可低接】"
                elif _is_pure_mom_v127:
                    if "[⚡純動能T+0・禁B-1接刀]" not in t_mode_tag:
                        t_mode_tag = f"[⚡純動能T+0・禁B-1接刀] {t_mode_tag}"
                    if ("禁接刀" not in strat) and ("嚴禁轉B-1接刀" not in strat):
                        strat += " ⚠️【v12.7兩刀切禁接刀：純動能/水下標的僅限T+1站穩VWAP順勢T+0短打，開低壓水下嚴禁轉B-1接刀】"
                else:
                    if "[🔋蓄力觀察池]" not in t_mode_tag:
                        t_mode_tag = f"[🔋蓄力觀察池] {t_mode_tag}"

                # 🌟 v12.8 [P1] 自動估算「盤前預期回測甜價帶」錨點（限 [🎯B-1優先池] 與 [🔋蓄力觀察池]，嚴守兩刀切不給純動能接刀）
                if _is_b1_pool_v127 or (not _is_pure_mom_v127):
                    _est_poc_day_i = float(self._o[i] * 0.35 + self._c[i] * 0.45 + (self._h[i] + self._l[i]) * 0.10)
                    _rpoc40_b1_i = float(self._range_poc_40d_arr[i]) if hasattr(self, '_range_poc_40d_arr') else 0.0
                    _sz_lo, _sz_hi = _compute_b1_sweet_zone(
                        close_p=float(self._c[i]),
                        ma5_p=float(self._ma5[i]),
                        mvwap20_p=float(self._mvwap20[i]),
                        poc_day_p=_est_poc_day_i,
                        poc_40d_p=_rpoc40_b1_i,
                        bar_low_p=float(self._l[i]),
                        bar_open_p=float(self._o[i]),
                    )
                    if _sz_lo > 0 and _sz_hi > _sz_lo and "🎯建議B-1甜價帶" not in strat:
                        strat += f" 🎯建議B-1甜價帶：{_sz_lo:.2f}~{_sz_hi:.2f}"

            # 🌟 v12.8 [P1] 5日累計漲幅過熱(>=20%)或極端布林(BB>=+9.0)快閃禁留倉標記（對齊哨兵升級#6）
            if sc > 0:
                _r5_strat = float(self._ret5d_arr[i]) if hasattr(self, '_ret5d_arr') else 0.0
                _bbr_strat = float(self._bb_rank_arr[i]) if hasattr(self, '_bb_rank_arr') else 0.0
                if (_bbr_strat >= BB_RANK_OVERHEAT_FLASH_MIN or _r5_strat >= RET_5D_OVERHEAT_FLASH_PCT) and "高檔過熱・限極短快閃勿留倉" not in strat:
                    strat += f" 🔥【高檔過熱・限極短快閃勿留倉】(5日{_r5_strat:+.1f}%・布林{_bbr_strat:+.1f})"

            trade_mode_tags[i] = t_mode_tag
            is_dt_ready_flags[i] = dt_ready
            entry_strategies[i] = strat
            flow_tiers[i] = flow

        self.df = self.df.copy()
        self.df['Trade_Mode_Tag'] = trade_mode_tags
        self.df['Is_DayTrade_Ready'] = is_dt_ready_flags
        self.df['EntryStrategy'] = entry_strategies
        self.df['FlowTier'] = flow_tiers
        self.df['MarketTier'] = self.market_tier
        self.df['ETFTag'] = self.etf_tag

        # 🌟 v12.0 Pro 預設擴充欄位 (供單檔エンジン呼叫時直接具備 POC 與紫線站穩率基底欄位)
        poc_prices = np.round((self._o * 0.35 + self._c * 0.45 + (self._h + self._l) * 0.10), 2)
        vwap_holds = np.clip(np.round(45.0 + self._close_str * 42.0, 1), 15.0, 96.0)
        self.df['POC_Price'] = poc_prices
        self.df['VWAP_Hold_Ratio_Pct'] = vwap_holds

        return self.df

    # 相容別名
    run_all = run_analysis


LinJiaYangEngine = KaiserTradeEngine




def get_tw_tick_size(price: float) -> float:
    """台股標準跳動檔位 (Tick Size)"""
    if price < 10:
        return 0.01
    elif price < 50:
        return 0.05
    elif price < 100:
        return 0.10
    elif price < 500:
        return 0.50
    elif price < 1000:
        return 1.00
    return 5.00

__all__ = ['KaiserTradeEngine', 'LinJiaYangEngine', 'MarketStyleRadar', 'SectorMomentumEngine', 'evaluate_market_tier', 'get_etf_passive_tags', 'get_tw_tick_size', 'normalize_tw_code']
