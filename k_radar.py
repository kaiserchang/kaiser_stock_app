# -*- coding: utf-8 -*-
"""
================================================================================
Kaiser 全市場掃描雷達 v12.3.2 全域戰情室・北極星雙輪驅動、主流破底翻與皇冠區淨化開源旗艦版 (k_radar.py)
(Kaiser Full-Market Scanner Radar v12.0 Deep Indigo Navy & Gold/Silver War Room UI/UX Flagship)
================================================================================
版本：v12.3.2 北極星雙輪驅動・主流破底翻、季線下雙向做 T 與修正案 A 皇冠區淨化開源旗艦版 (2026-11-13 定版)
核心視覺與工程設計：
1. 【🎨 深藍・黑藍・靛藍底蘊 × 金銀雙金屬相映 (Deep Indigo & Gold/Silver)】：
   - 全域畫布：採用 `#0A0E1A` 深黑海軍藍搭配頂部午夜靛藍微光，沉穩靜謐、純粹高奢。
   - 置頂大橫幅：採用「黑藍 (#0A0F1D) ➔ 深海軍藍 (#101B38) ➔ 午夜靛藍 (#181E4B) ➔ 暗奢金 (#36290C)」多段式 118° 流動漸層底色，配 `2.5px` 奢華金框與 `7px` 金色左冠條。
   - 左側邊欄開始掃描按鈕：升級為「香檳高光 ➔ 奢華金 (#D4AF37) ➔ 深藍底」立體雙金屬漸層，點亮操作核心。
2. 【🌬️ 紅色框區域呼吸空間釋放 (Spatial Breathing Corridor)】：
   - 四格情報列底緣增加至 `margin-bottom: 16px`，並在第二層三大清單按鈕行加入呼吸間距，徹底消除上下元素緊貼壓迫感。
3. 【消除雙層嵌套框、統一 32px 精悍高度與完美比例「✕ 清除」鈕】：
   - 5 大快篩晶片、股票搜尋框、`✕ 清除` 按鈕與 3 顆下載 CSV 按鈕全面統一為 `32px` 高度。
   - 搜尋列五欄比例鎖定 `[1.55, 0.68, 1.05, 1.05, 1.05]`，確保「✕ 清除」四字 100% 完整清晰呈現絕不截斷。
================================================================================
"""

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import zoneinfo
import json
import os
import gc
import time
import random
try:
    import resource
    _s_lim, _h_lim = resource.getrlimit(resource.RLIMIT_NOFILE)
    _t_lim = 10240 if (_h_lim == resource.RLIM_INFINITY or _h_lim >= 10240) else _h_lim
    if _s_lim < _t_lim:
        resource.setrlimit(resource.RLIMIT_NOFILE, (_t_lim, _h_lim))
except Exception:
    pass

from concurrent.futures import ThreadPoolExecutor, as_completed
from analysis_engine import LinJiaYangEngine, normalize_tw_code
from scan_orchestrator import TaiwanStockDataFetcher

# ==========================================
# 1. 系統設定與存檔設定
# ==========================================
st.set_page_config(
    page_title="Kaiser 北極星全市場掃描雷達 v12.3.2｜北極星雙輪驅動・主流破底翻與皇冠區淨化開源旗艦版",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)

CONFIG_FILE = "user_settings.json"

MODE_A_LABEL = "模式 A：自訂關注清單"
MODE_B_LABEL = "模式 B：台灣50成分股掃描"
MODE_C_LABEL = "模式 C：全市場極速掃描 (上市櫃全掃)"
MODE_D_LABEL = "模式 D：上傳 CSV 檔案"

CACHE_FILES = {
    MODE_A_LABEL: "cache_mode_a.csv",
    MODE_B_LABEL: "cache_mode_b.csv",
    MODE_C_LABEL: "cache_mode_c.csv",
    MODE_D_LABEL: "cache_mode_d.csv"
}

META_FILES = {
    MODE_A_LABEL: "cache_mode_a_meta.json",
    MODE_B_LABEL: "cache_mode_b_meta.json",
    MODE_C_LABEL: "cache_mode_c_meta.json",
    MODE_D_LABEL: "cache_mode_d_meta.json"
}

TW50_MAPPING = {
    "0050": "元大台灣50 [ETF]", "1101": "台泥", "1216": "統一", "1301": "台塑", "1303": "南亞", "1326": "台化",
    "1590": "亞德客-KY", "2002": "中鋼", "2207": "和泰車", "2301": "光寶科", "2303": "聯電",
    "2308": "台達電", "2317": "鴻海", "2327": "國巨", "2330": "台積電", "2345": "智邦",
    "2353": "宏碁", "2357": "華碩", "2379": "瑞昱", "2382": "廣達", "2385": "群光",
    "2395": "研華", "2412": "中華電", "2449": "京元電子", "2454": "聯發科", "2603": "長榮",
    "2609": "陽明", "2615": "萬海", "2880": "華南金", "2881": "富邦金", "2882": "國泰金",
    "2883": "開發金", "2884": "玉山金", "2885": "元大金", "2886": "兆豐金", "2887": "台新金",
    "2890": "永豐金", "2891": "中信金", "2892": "第一金", "3008": "大立光", "3034": "聯詠",
    "3037": "欣興", "3231": "緯創", "3293": "鈊象", "3661": "世芯-KY", "3711": "日月光投控",
    "4938": "和碩", "5871": "中租-KY", "5880": "合庫金", "6505": "台塑化", "6669": "緯穎"
}

def load_saved_stocks():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return ["2330", "2317", "2454"]

def save_stocks(stocks):
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(stocks, f)

@st.cache_data
def load_all_stocks_for_dropdown():
    all_options = list(TW50_MAPPING.keys())
    mapping = TW50_MAPPING.copy()
    if os.path.exists("all_stocks.csv"):
        try:
            df = pd.read_csv("all_stocks.csv", dtype=str)
            code_col = [col for col in df.columns if '代碼' in str(col) or 'Ticker' in str(col)]
            name_col = [col for col in df.columns if '名稱' in str(col) or 'Name' in str(col)]
            if code_col:
                codes = df[code_col[0]].astype(str).tolist()
                all_options.extend(codes)
                if name_col:
                    names = df[name_col[0]].astype(str).tolist()
                    for c, n in zip(codes, names):
                        c_str, n_str = str(c).strip(), str(n).strip()
                        if c_str.startswith("00") and "[ETF]" not in n_str:
                            n_str = f"{n_str} [ETF]"
                        elif c_str.startswith("02") and "[ETN]" not in n_str:
                            n_str = f"{n_str} [ETN]"
                        mapping[c_str] = n_str
        except Exception:
            pass
    return list(dict.fromkeys(all_options)), mapping

def normalize_stock_code(code_val, name_val=""):
    return normalize_tw_code(code_val, name_val)

def get_formatted_signal(score, signal, above_ma60):
    if signal == '衝高受阻 (長上影線反壓)':
        return "⚠️ 衝高受阻 (長上影線反壓)"
    elif signal == '跌破上升趨勢線':
        return "⚠️ 跌破趨勢 (波段停利)"
    elif signal == '黑K吞噬' or score < 0:
        return "💣 黑K吞噬 (逃命警示)"
    elif score == 0:
        return "➖ 無明顯型態"
    elif signal == '大底破繭 (長期整理突破)':
        return "👑 大底破繭 (長期整理突破)"
    elif signal == '破底翻強攻 (主流轉折起漲)':
        return "🔥 破底翻強攻 (主流轉折起漲)"
    elif signal == '底部糾結蓄勢 (準備突破)':
        return "🌱 底部糾結蓄勢 (準備突破)"
    elif signal == '挑戰前高 (上方具歷史套牢反壓)':
        return "⚡ 挑戰前高 (上方具歷史套牢反壓)"
    elif signal == '多頭蓄勢 (突破後回測支撐)':
        return "🔋 多頭蓄勢 (突破後回測支撐)"
    elif signal == '攻擊K線 (扭轉突破)':
        return "⚡ 順勢強攻 (扭轉突破)"
    elif signal == '攻擊K線':
        return "🚀 順勢強攻 (突破高點)"
    elif signal == '主升段多頭排列':
        return "📈 主升段多頭排列 (持股續抱)"
    elif signal == '多頭吞噬':
        return "🔥 多頭反轉 (吞噬賣壓)"
    elif score >= 100:
        return "🚀 順勢強攻 (突破高點)"
    elif score >= 75:
        return "📈 主升段多頭排列 (持股續抱)"
    elif signal == '多頭蓄勢 (高檔量縮)' or (0 < score < 75 and above_ma60):
        return "🔋 多頭蓄勢 (蓄力中)"
    elif signal in ('弱勢反彈 (空頭壓制)', '季線下轉折 (雙向做T活水)') or (0 < score < 75 and not above_ma60):
        return "🔄 季線下轉折 (雙向做T活水)"
    else:
        return "➖ 無明顯型態"

# ==========================================
# 2. 初始化 Session State 與本機快取恢復
# ==========================================
if 'active_view' not in st.session_state:
    st.session_state.active_view = "buy"

if 'filter_search_kw' not in st.session_state:
    st.session_state.filter_search_kw = ""

def clear_search_kw():
    st.session_state.filter_search_kw = ""

if 'scan_results' not in st.session_state:
    st.session_state.scan_results = {}
    for mode, csv_path in CACHE_FILES.items():
        meta_path = META_FILES[mode]
        if os.path.exists(csv_path) and os.path.exists(meta_path):
            try:
                df_cached = pd.read_csv(csv_path, dtype={'代碼': str})
                with open(meta_path, 'r', encoding='utf-8') as mf:
                    meta_data = json.load(mf)

                if "模式 A" in mode or "模式 D" in mode:
                    st.session_state.scan_results[mode] = {
                        "type": "single",
                        "data": df_cached.to_dict('records'),
                        "date": meta_data.get("date", "未知日期"),
                        "market_data_date": meta_data.get("market_data_date", "歷史交易日"),
                        "source": "cache",
                        "failed_logs": meta_data.get("failed_logs", []),
                        "market_status": meta_data.get("market_status", None)
                    }
                else:
                    buy_df_path = csv_path.replace(".csv", "_buy.csv")
                    sell_df_path = csv_path.replace(".csv", "_sell.csv")
                    neu_df_path = csv_path.replace(".csv", "_neutral.csv")

                    buy_data = pd.read_csv(buy_df_path, dtype={'代碼': str}).to_dict('records') if os.path.exists(buy_df_path) else []
                    sell_data = pd.read_csv(sell_df_path, dtype={'代碼': str}).to_dict('records') if os.path.exists(sell_df_path) else []
                    neu_data = pd.read_csv(neu_df_path, dtype={'代碼': str}).to_dict('records') if os.path.exists(neu_df_path) else []

                    st.session_state.scan_results[mode] = {
                        "type": "split",
                        "buy": buy_data,
                        "sell": sell_data,
                        "neutral": neu_data,
                        "date": meta_data.get("date", "未知日期"),
                        "market_data_date": meta_data.get("market_data_date", "歷史交易日"),
                        "source": "cache",
                        "failed_logs": meta_data.get("failed_logs", []),
                        "market_status": meta_data.get("market_status", None)
                    }
            except Exception:
                pass

# 第二層三大清單切換鈕：深黑海軍藍與深靛藍基底上的金、銀、紫高奢立體金屬漸層
act_v_global = st.session_state.active_view
if act_v_global == "buy":
    # 強勢買進：奢華金高光漸層配香檳金邊框
    active_list_bg = "linear-gradient(180deg, #E5C158 0%, #D4AF37 45%, #8C6F18 85%, #382B0A 100%)"
    active_list_bdr = "#FFF4D0"
    active_list_btm = "#D4AF37"
    active_list_shd = "rgba(212, 175, 55, 0.45)"
elif act_v_global == "sell":
    # 風控警戒：深靛紫與酒紅漸層配銀紫金屬邊框
    active_list_bg = "linear-gradient(180deg, #9333EA 0%, #7928CA 45%, #4C1D95 85%, #1F0D3D 100%)"
    active_list_bdr = "#E9D5FF"
    active_list_btm = "#D4AF37"
    active_list_shd = "rgba(147, 51, 234, 0.45)"
else:
    # 觀望整理：深靛藍與板岩銀灰漸層
    active_list_bg = "linear-gradient(180deg, #475569 0%, #334155 45%, #1E293B 85%, #0F172A 100%)"
    active_list_bdr = "#CBD5E1"
    active_list_btm = "#94A3B8"
    active_list_shd = "rgba(100, 116, 139, 0.40)"

# ==========================================
# 3. 注入自訂 CSS — 深藍・黑藍・靛藍基底 × 金銀高奢質感 (Deep Indigo Navy & Gold/Silver)
# ==========================================
custom_css = f"""
<style>
:root {{
    --kaiser-black: #0A0E1A;
    --kaiser-navy: #101B38;
    --kaiser-indigo: #181E4B;
    --kaiser-white: #FFFFFF;
    --kaiser-silver: #CBD5E1;
    --kaiser-gray: #707A8A;
    --kaiser-gold: #D4AF37;
    --kaiser-cyan: #00F0FF;
    --kaiser-purple: #8A2BE2;
}}

/* 全域深邃黑藍畫布 (#0A0E1A) ＋ 頂部午夜靛藍/暗金高奢光暈 */
.stApp {{
    background:
        radial-gradient(circle at 18% 0%, rgba(24, 30, 75, 0.55) 0%, transparent 45%),
        radial-gradient(circle at 82% 0%, rgba(16, 27, 56, 0.45) 0%, transparent 40%),
        radial-gradient(circle at 50% 20%, rgba(212, 175, 55, 0.08) 0%, transparent 45%),
        #0A0E1A !important;
    background-color: #0A0E1A !important;
    color: #FFFFFF !important;
}}

/* 1. 消除 Streamlit 頂部原生黑框，保留並美化左上角側邊欄展開鈕 */
.stAppDeployButton,
[data-testid="stAppDeployButton"],
#MainMenu,
[data-testid="stMainMenu"],
[data-testid="stStatusWidget"],
[data-testid="stDecoration"],
footer {{
    display: none !important;
}}

header[data-testid="stHeader"] {{
    background: transparent !important;
    height: 0px !important;
    min-height: 0px !important;
    border: none !important;
    box-shadow: none !important;
}}

[data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"] {{
    display: flex !important;
    visibility: visible !important;
    pointer-events: auto !important;
    position: fixed !important;
    top: 8px !important;
    left: 8px !important;
    z-index: 999999 !important;
    background: linear-gradient(180deg, #1A2342 0%, #0F172E 100%) !important;
    border: 1.5px solid #D4AF37 !important;
    border-radius: 9px !important;
    padding: 3px 7px !important;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.8), 0 0 10px rgba(212, 175, 55, 0.40) !important;
}}
[data-testid="collapsedControl"] svg,
[data-testid="stExpandSidebarButton"] svg {{
    fill: #D4AF37 !important;
    color: #D4AF37 !important;
}}

/* 2. 全域容器與預設間距控制 */
.block-container {{
    padding-top: 0.55rem !important;
    padding-bottom: 1.2rem !important;
    padding-left: 1.3rem !important;
    padding-right: 1.3rem !important;
    max-width: 100% !important;
}}
div[data-testid="stVerticalBlock"] {{
    gap: 0.4rem !important;
}}
.element-container {{
    margin-bottom: 0px !important;
}}

h1, h2, h3, h4, h5, h6 {{
    color: #D4AF37 !important;
    font-weight: 800 !important;
}}

/* 3. 左側邊欄：深黑海軍藍底色 (#0D1326 ➔ #090D1A) ＋ 奢華金分割線 */
section[data-testid="stSidebar"] {{
    background: linear-gradient(180deg, #101A36 0%, #0B1124 45%, #070B17 100%) !important;
    border-right: 1.5px solid rgba(212, 175, 55, 0.55) !important;
    box-shadow: 4px 0 24px rgba(0, 0, 0, 0.75) !important;
}}
section[data-testid="stSidebar"] * {{
    color: #FFFFFF !important;
}}
section[data-testid="stSidebar"] .stCaptionContainer *,
section[data-testid="stSidebar"] small {{
    color: #94A3B8 !important;
}}
[data-testid="stSidebarHeader"] {{
    height: 2.1rem !important;
    min-height: 2.1rem !important;
    padding: 0.25rem 0.5rem 0rem 0.5rem !important;
    margin-bottom: 0rem !important;
}}
[data-testid="stSidebarUserContent"] {{
    padding-top: 0.15rem !important;
    padding-bottom: 0.6rem !important;
}}
section[data-testid="stSidebar"] h4 {{
    margin-top: 0.3rem !important;
    margin-bottom: 0.2rem !important;
    padding-top: 0rem !important;
    color: #D4AF37 !important;
}}

/* 4. 置頂全寬「📡 Kaiser 全市場掃描雷達」：深藍・黑藍・靛藍金之深邃高奢流動漸層 (118°) */
.kaiser-hero-banner {{
    background: linear-gradient(118deg, #0A0F1D 0%, #101B38 35%, #181E4B 68%, #36290C 100%) !important;
    border: 2.5px solid #D4AF37 !important;
    border-left: 7px solid #D4AF37 !important;
    border-radius: 14px !important;
    padding: 11px 20px !important;
    margin-bottom: 16px !important;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.85), 0 0 24px rgba(24, 30, 75, 0.45), 0 0 16px rgba(212, 175, 55, 0.25), inset 0 1px 2px rgba(255, 255, 255, 0.18) !important;
}}
.kaiser-hero-title {{
    font-size: 1.64rem;
    font-weight: 900;
    color: #FFFFFF;
    margin: 0;
    line-height: 1.15;
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
    text-shadow: 0 2px 10px rgba(0, 0, 0, 0.85);
}}
/* 皇家徽章：香檳金到黃金的金屬漸層配深黑字 */
.kaiser-royal-badge {{
    font-size: 0.84rem;
    background: linear-gradient(135deg, #F3E5AB 0%, #D4AF37 55%, #B8860B 100%);
    color: #0A0F1D !important;
    padding: 3px 14px;
    border-radius: 999px;
    font-weight: 900;
    border: 1.5px solid #FFFFFF;
    text-shadow: none !important;
    box-shadow: 0 0 12px rgba(212, 175, 55, 0.45);
}}
.kaiser-hero-sub {{
    color: #CBD5E1;
    font-size: 0.84rem;
    font-weight: 700;
    margin-top: 4px;
}}
.kaiser-hud-readout {{
    background: linear-gradient(180deg, #131A2E 0%, #0C101D 100%);
    border: 1px solid #283552;
    border-left: 3.5px solid #D4AF37;
    padding: 6px 14px;
    border-radius: 9px;
    font-size: 0.82rem;
    color: #FFFFFF;
    line-height: 1.42;
    text-align: right;
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.65);
}}

/* ==========================================================================
   5. 第一層四大 Folder 標籤頁 ＆ 主面板：
      - 未選取 (暗部)：黑藍深海軍漸層 (#141C33 ➔ #0C101E) ＋ #94A3B8 銀灰字
      - 選取中 (亮部)：奢華金、深靛紫、深海科技青同色系相近漸層
   ========================================================================== */
.stTabs [data-baseweb="tab-list"],
[data-baseweb="tab-list"],
div[role="tablist"] {{
    background: transparent !important;
    border: none !important;
    border-radius: 0px !important;
    padding: 4px 0px 0px 0px !important;
    gap: 8px !important;
    display: flex !important;
    align-items: flex-end !important;
    width: 100% !important;
    margin-bottom: 0px !important;
    box-shadow: none !important;
    position: relative !important;
    z-index: 10 !important;
}}
.stTabs [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"],
[data-baseweb="tab-highlight"],
[data-baseweb="tab-border"] {{
    display: none !important;
}}

/* 未啟用之 Folder 頁籤 (暗部：深黑海軍藍冷調漸層) */
[data-baseweb="tab"],
div[data-baseweb="tab"],
button[data-baseweb="tab"],
[role="tab"] {{
    flex: 1 1 0% !important;
    justify-content: center !important;
    background: linear-gradient(180deg, #141C33 0%, #0C101E 100%) !important;
    border: 1.5px solid #24304D !important;
    border-bottom: 2px solid #D4AF37 !important;
    border-radius: 13px 13px 0px 0px !important;
    padding: 11px 18px !important;
    min-height: 48px !important;
    color: #94A3B8 !important;
    font-weight: 800 !important;
    font-size: 1.06rem !important;
    white-space: nowrap !important;
    margin: 0 !important;
    position: relative !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
    cursor: pointer !important;
}}
[data-baseweb="tab"]:nth-child(1), [role="tab"]:nth-child(1) {{ border-top: 2.5px solid rgba(212, 175, 55, 0.50) !important; }}
[data-baseweb="tab"]:nth-child(2), [role="tab"]:nth-child(2) {{ border-top: 2.5px solid rgba(138, 43, 226, 0.50) !important; }}
[data-baseweb="tab"]:nth-child(3), [role="tab"]:nth-child(3) {{ border-top: 2.5px solid rgba(0, 240, 255, 0.45) !important; }}
[data-baseweb="tab"]:nth-child(4), [role="tab"]:nth-child(4) {{ border-top: 2.5px solid rgba(203, 213, 225, 0.55) !important; }}

[data-baseweb="tab"]:hover,
div[data-baseweb="tab"]:hover,
button[data-baseweb="tab"]:hover,
[role="tab"]:hover {{
    background: linear-gradient(180deg, #1C2747 0%, #10162A 100%) !important;
    color: #FFFFFF !important;
    border-color: #D4AF37 !important;
}}

[data-baseweb="tab"] *,
div[data-baseweb="tab"] *,
button[data-baseweb="tab"] *,
[role="tab"] * {{
    font-size: 1.06rem !important;
    font-weight: 900 !important;
    color: inherit !important;
    margin: 0 !important;
    letter-spacing: 0.3px !important;
}}
[data-baseweb="tab"][aria-selected="true"] *,
[role="tab"][aria-selected="true"] * {{
    font-size: 1.12rem !important;
    color: #FFFFFF !important;
    text-shadow: 0 2px 8px rgba(0, 0, 0, 0.85) !important;
}}

/* 👑 主題 1 (Tab 1 實戰掃描雷達)：奢華金同色系相近漸層 */
[data-baseweb="tab"]:nth-child(1)[aria-selected="true"],
[role="tab"]:nth-child(1)[aria-selected="true"] {{
    background: linear-gradient(180deg, #D4AF37 0%, #8A6D1B 48%, #2B2108 100%) !important;
    border: 2px solid #D4AF37 !important;
    border-top: 4px solid #F3E5AB !important;
    border-bottom: 3px solid #1A160D !important;
    padding: 13px 20px 11px 20px !important;
    min-height: 54px !important;
    margin-bottom: -2px !important;
    color: #FFFFFF !important;
    box-shadow: 0 -6px 22px rgba(212, 175, 55, 0.42), inset 0 1px 6px rgba(255, 255, 255, 0.30) !important;
    z-index: 20 !important;
}}
.stTabs [data-baseweb="tab-panel"],
[data-baseweb="tab-panel"],
div[role="tabpanel"] {{
    background: linear-gradient(180deg, #1A1726 0%, #0F1426 18%, #0A0E1A 100%) !important;
    border: 2px solid #D4AF37 !important;
    border-radius: 0px 14px 14px 14px !important;
    padding: 14px 18px 16px 18px !important;
    margin-top: -2px !important;
    box-shadow: 0 0 28px rgba(212, 175, 55, 0.24), 0 14px 36px rgba(0, 0, 0, 0.85) !important;
    position: relative !important;
    z-index: 5 !important;
}}

/* 🟣 主題 2 (Tab 2 系統強大之處)：深靛紫同色系相近漸層 */
[data-baseweb="tab"]:nth-child(2)[aria-selected="true"],
[role="tab"]:nth-child(2)[aria-selected="true"] {{
    background: linear-gradient(180deg, #8A2BE2 0%, #5B189A 48%, #1D0B33 100%) !important;
    border: 2px solid #8A2BE2 !important;
    border-top: 4px solid #D4AF37 !important;
    border-bottom: 3px solid #1A0C2E !important;
    padding: 13px 20px 11px 20px !important;
    min-height: 54px !important;
    margin-bottom: -2px !important;
    color: #FFFFFF !important;
    box-shadow: 0 -6px 22px rgba(138, 43, 226, 0.45), inset 0 1px 6px rgba(255, 255, 255, 0.25) !important;
    z-index: 20 !important;
}}
.stTabs:has([role="tab"]:nth-child(2)[aria-selected="true"]) [role="tab"][aria-selected="false"] {{
    border-bottom-color: #8A2BE2 !important;
}}
.stTabs:has([role="tab"]:nth-child(2)[aria-selected="true"]) [data-baseweb="tab-panel"],
.stTabs:has([role="tab"]:nth-child(2)[aria-selected="true"]) div[role="tabpanel"] {{
    background: linear-gradient(180deg, #1C122F 0%, #0F1326 18%, #0A0E1A 100%) !important;
    border: 2px solid #8A2BE2 !important;
    border-radius: 14px 14px 14px 14px !important;
    box-shadow: 0 0 28px rgba(138, 43, 226, 0.28), 0 14px 36px rgba(0, 0, 0, 0.85) !important;
}}

/* 🔵 主題 3 (Tab 3 善用指南與戰術手冊)：科技青同色系相近漸層 */
[data-baseweb="tab"]:nth-child(3)[aria-selected="true"],
[role="tab"]:nth-child(3)[aria-selected="true"] {{
    background: linear-gradient(180deg, #00B8D4 0%, #006E82 48%, #08232B 100%) !important;
    border: 2px solid #00F0FF !important;
    border-top: 4px solid #D4AF37 !important;
    border-bottom: 3px solid #092129 !important;
    padding: 13px 20px 11px 20px !important;
    min-height: 54px !important;
    margin-bottom: -2px !important;
    color: #FFFFFF !important;
    box-shadow: 0 -6px 22px rgba(0, 240, 255, 0.38), inset 0 1px 6px rgba(255, 255, 255, 0.25) !important;
    z-index: 20 !important;
}}
.stTabs:has([role="tab"]:nth-child(3)[aria-selected="true"]) [role="tab"][aria-selected="false"] {{
    border-bottom-color: #00F0FF !important;
}}
.stTabs:has([role="tab"]:nth-child(3)[aria-selected="true"]) [data-baseweb="tab-panel"],
.stTabs:has([role="tab"]:nth-child(3)[aria-selected="true"]) div[role="tabpanel"] {{
    background: linear-gradient(180deg, #091F2C 0%, #0D1627 18%, #0A0E1A 100%) !important;
    border: 2px solid #00F0FF !important;
    border-radius: 14px 14px 14px 14px !important;
    box-shadow: 0 0 28px rgba(0, 240, 255, 0.24), 0 14px 36px rgba(0, 0, 0, 0.85) !important;
}}

/* ⚪ 主題 4 (Tab 4 免責聲明與版本日誌)：板岩銀灰同色系相近漸層 */
[data-baseweb="tab"]:nth-child(4)[aria-selected="true"],
[role="tab"]:nth-child(4)[aria-selected="true"] {{
    background: linear-gradient(180deg, #64748B 0%, #475569 48%, #1E293B 100%) !important;
    border: 2px solid #94A3B8 !important;
    border-top: 4px solid #D4AF37 !important;
    border-bottom: 3px solid #1E293B !important;
    padding: 13px 20px 11px 20px !important;
    min-height: 54px !important;
    margin-bottom: -2px !important;
    color: #FFFFFF !important;
    box-shadow: 0 -6px 22px rgba(148, 163, 184, 0.42), inset 0 1px 6px rgba(255, 255, 255, 0.25) !important;
    z-index: 20 !important;
}}
.stTabs:has([role="tab"]:nth-child(4)[aria-selected="true"]) [role="tab"][aria-selected="false"] {{
    border-bottom-color: #94A3B8 !important;
}}
.stTabs:has([role="tab"]:nth-child(4)[aria-selected="true"]) [data-baseweb="tab-panel"],
.stTabs:has([role="tab"]:nth-child(4)[aria-selected="true"]) div[role="tabpanel"] {{
    background: linear-gradient(180deg, #172033 0%, #0E1424 18%, #0A0E1A 100%) !important;
    border: 2px solid #94A3B8 !important;
    border-radius: 14px 0px 14px 14px !important;
    box-shadow: 0 0 28px rgba(148, 163, 184, 0.26), 0 14px 36px rgba(0, 0, 0, 0.85) !important;
}}

/* ==========================================================================
   6. 靜態情報層：四格深黑海軍藍漸層卡片 ＆ 釋放呼吸空間 (margin-bottom: 16px)
   ========================================================================== */
.telemetry-strip {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
    width: 100%;
    box-sizing: border-box;
    background: transparent;
    margin-bottom: 16px !important; /* 釋放紅色框區域的呼吸空間 */
}}
.telemetry-cell {{
    min-width: 0;
    overflow: hidden;
    padding: 8px 14px;
    background: linear-gradient(180deg, #131A30 0%, #0B1020 100%);
    border: 1px solid #222D47;
    border-radius: 9px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    box-sizing: border-box;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.60);
}}
.telemetry-cell-1 {{ border-left: 3.5px solid #D4AF37; }}
.telemetry-cell-2 {{ border-left: 3.5px solid #00F0FF; }}
.telemetry-cell-3 {{ border-left: 3.5px solid #D4AF37; }}
.telemetry-cell-4 {{ border-left: 3.5px solid #8A2BE2; }}
.telemetry-label {{
    font-size: 0.72rem;
    font-weight: 700;
    color: #94A3B8;
    margin-bottom: 2px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}
.telemetry-val {{
    font-size: 0.92rem;
    font-weight: 800;
    color: #FFFFFF;
    line-height: 1.25;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}
.telemetry-meta {{
    font-size: 0.72rem;
    color: #94A3B8;
    margin-top: 2px;
    line-height: 1.25;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}

/* ==========================================================================
   7. 第二層三大清單切換頁籤 (包含上下呼吸外隔、奢華金屬漸層與強烈明暗對比)
   ========================================================================== */
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) {{
    margin-top: 2px !important;
    margin-bottom: 12px !important;
}}

.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[kind="primary"],
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[data-testid="baseButton-primary"],
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[data-testid="stBaseButton-primary"] {{
    background: {active_list_bg} !important;
    color: #FFFFFF !important;
    border: 2px solid {active_list_bdr} !important;
    border-bottom: 4px solid {active_list_btm} !important;
    border-radius: 9px !important;
    font-weight: 900 !important;
    font-size: 1.0rem !important;
    min-height: 42px !important;
    height: 42px !important;
    padding: 4px 14px !important;
    width: 100% !important;
    box-shadow: 0 5px 18px {active_list_shd}, inset 0 1px 4px rgba(255, 255, 255, 0.35) !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[kind="secondary"],
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[data-testid="baseButton-secondary"],
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[data-testid="stBaseButton-secondary"] {{
    background: linear-gradient(180deg, #141C33 0%, #0C101E 100%) !important;
    color: #94A3B8 !important;
    border: 1.5px solid #222D47 !important;
    border-bottom: 3px solid #2E3B5C !important;
    border-radius: 9px !important;
    font-weight: 800 !important;
    font-size: 0.96rem !important;
    min-height: 42px !important;
    height: 42px !important;
    padding: 4px 14px !important;
    width: 100% !important;
    transition: all 0.18s ease !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[kind="secondary"]:hover,
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[data-testid="baseButton-secondary"]:hover,
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button[data-testid="stBaseButton-secondary"]:hover {{
    background: linear-gradient(180deg, #1C2647 0%, #10162A 100%) !important;
    border-color: #D4AF37 !important;
    color: #FFFFFF !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:not(:has(div[data-testid="stTextInput"])) div[data-testid="stButton"] > button p {{
    font-size: 0.96rem !important;
    font-weight: 900 !important;
    color: inherit !important;
    margin: 0 !important;
    text-shadow: 0 1px 4px rgba(0, 0, 0, 0.7) !important;
}}

/* ==========================================================================
   8. 快篩與工具列：全部元件統一 32px 精悍高度 ＋ 海軍藍金銀同色系漸層！
   ========================================================================== */
.stTabs label[data-testid="stWidgetLabel"],
.stTabs div[data-testid="InputInstructions"] {{
    display: none !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stCheckbox"]) {{
    margin-top: 2px !important;
    margin-bottom: 4px !important;
    display: flex !important;
    flex-wrap: wrap !important;
    justify-content: flex-start !important;
    align-items: center !important;
    gap: 10px !important;
    width: 100% !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stCheckbox"]) > div,
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stCheckbox"]) > div[data-testid="stColumn"],
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stCheckbox"]) > div[data-testid="column"] {{
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
    max-width: max-content !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stTextInput"]) {{
    margin-top: 0px !important;
    margin-bottom: 2px !important;
    align-items: center !important;
}}

/* (A) 左靠緊湊型快篩晶片 (Checkbox)：深黑海軍藍未選、金屬漸層選中，自動依文字寬度緊湊排列 */
.stTabs div[data-testid="stCheckbox"] {{
    background: linear-gradient(180deg, #131A30 0%, #0B1020 100%) !important;
    border: 1px solid #24304D !important;
    border-radius: 7px !important;
    padding: 0px 12px !important;
    min-height: 32px !important;
    height: 32px !important;
    width: max-content !important;
    display: inline-flex !important;
    align-items: center !important;
    margin: 0px !important;
    transition: all 0.18s ease !important;
}}
.stTabs div[data-testid="stCheckbox"] > label {{
    min-height: 30px !important;
    height: 30px !important;
    padding: 0px !important;
    margin: 0px !important;
    display: inline-flex !important;
    align-items: center !important;
    width: max-content !important;
}}
.stTabs div[data-testid="stCheckbox"]:hover {{
    border-color: #D4AF37 !important;
    background: linear-gradient(180deg, #1C2647 0%, #10162A 100%) !important;
}}
.stTabs div[data-testid="stCheckbox"]:has(input:checked) {{
    background: linear-gradient(180deg, #B89024 0%, #785A10 55%, #3B2C07 100%) !important;
    border: 1.5px solid #D4AF37 !important;
    box-shadow: 0 0 12px rgba(212, 175, 55, 0.40) !important;
}}
.stTabs div[data-testid="stCheckbox"] label p {{
    font-size: 0.84rem !important;
    font-weight: 700 !important;
    color: #CBD5E1 !important;
    white-space: nowrap !important;
    margin: 0px !important;
    line-height: 1 !important;
}}
.stTabs div[data-testid="stCheckbox"]:hover label p {{
    color: #FFFFFF !important;
}}
.stTabs div[data-testid="stCheckbox"]:has(input:checked) label p {{
    color: #FFFFFF !important;
    font-weight: 900 !important;
}}

/* (B) 特定股票搜尋打字區 (高度 32px，深邃黑藍底、#D4AF37 聚焦金框) */
div[data-testid="stTextInput"] input {{
    background: linear-gradient(180deg, #0B0F1D 0%, #10172D 100%) !important;
    border: 1px solid #2B3859 !important;
    border-radius: 7px !important;
    color: #FFFFFF !important;
    padding: 2px 10px !important;
    height: 32px !important;
    min-height: 32px !important;
    font-size: 0.82rem !important;
}}
div[data-testid="stTextInput"] input::placeholder {{
    color: #94A3B8 !important;
}}
div[data-testid="stTextInput"] input:focus {{
    border-color: #D4AF37 !important;
    box-shadow: 0 0 8px rgba(212, 175, 55, 0.40) !important;
}}

/* (C) 清晰完整顯示之「✕ 清除」按鈕 (高度 32px、加寬欄位 0.68、海軍銀灰相近漸層) */
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stTextInput"]) div[data-testid="stButton"] > button {{
    background: linear-gradient(180deg, #24304D 0%, #131A2E 100%) !important;
    border: 1px solid #94A3B8 !important;
    border-radius: 7px !important;
    color: #FFFFFF !important;
    font-size: 0.8rem !important;
    font-weight: 800 !important;
    min-height: 32px !important;
    height: 32px !important;
    padding: 0px 8px !important;
    width: 100% !important;
    box-shadow: none !important;
    transition: all 0.18s ease !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stTextInput"]) div[data-testid="stButton"] > button:hover {{
    background: linear-gradient(180deg, #3A4C78 0%, #1A2440 100%) !important;
    border-color: #D4AF37 !important;
    color: #FFFFFF !important;
    box-shadow: 0 0 10px rgba(212, 175, 55, 0.35) !important;
}}
.stTabs div[data-testid="stHorizontalBlock"]:has(div[data-testid="stTextInput"]) div[data-testid="stButton"] > button p {{
    font-size: 0.8rem !important;
    font-weight: 800 !important;
    color: inherit !important;
    white-space: nowrap !important;
    margin: 0px !important;
}}

/* (D) 精悍 32px「📥 下載 CSV」工具按鈕 (深海軍青同色系漸層) */
div[data-testid="stDownloadButton"] > button {{
    background: linear-gradient(180deg, #0C3847 0%, #08242E 100%) !important;
    color: #E0FCFF !important;
    border: 1px solid rgba(0, 240, 255, 0.55) !important;
    border-radius: 7px !important;
    font-weight: 800 !important;
    font-size: 0.78rem !important;
    min-height: 32px !important;
    height: 32px !important;
    padding: 0px 8px !important;
    width: 100% !important;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.45) !important;
    transition: all 0.18s ease !important;
}}
div[data-testid="stDownloadButton"] > button:hover {{
    background: linear-gradient(180deg, #0F4E63 0%, #0B3342 100%) !important;
    border-color: #D4AF37 !important;
    color: #FFFFFF !important;
    box-shadow: 0 3px 12px rgba(0, 240, 255, 0.35) !important;
}}
div[data-testid="stDownloadButton"] > button p {{
    font-size: 0.78rem !important;
    font-weight: 800 !important;
    color: inherit !important;
    white-space: nowrap !important;
    margin: 0px !important;
}}

/* 9. 報表標題狀態列 */
.table-header-bar {{
    background: linear-gradient(90deg, #241C0A 0%, #131A30 45%, #0B0E1A 100%);
    border: 1px solid #222D47;
    border-left: 4px solid #D4AF37;
    border-radius: 7px;
    padding: 5px 14px;
    margin-top: 6px !important;
    margin-bottom: 6px !important;
    font-size: 0.86rem;
    color: #CBD5E1;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
}}

/* ==========================================================================
   10. 左側邊欄：開始全新批次掃描（綠色框區域）——「金銀雙光立體金屬漸層」躍升！
   ========================================================================== */
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"],
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="baseButton-primary"],
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="stBaseButton-primary"] {{
    background: linear-gradient(180deg, #F3E5AB 0%, #D4AF37 46%, #8A6612 84%, #141B33 100%) !important;
    color: #0A0F1D !important;
    border: 2.2px solid #FEF08A !important;
    border-radius: 12px !important;
    font-size: 1.24rem !important;
    font-weight: 900 !important;
    min-height: 54px !important;
    padding: 11px 18px !important;
    margin-top: 4px !important;
    margin-bottom: 4px !important;
    box-shadow: 0 6px 22px rgba(212, 175, 55, 0.55), 0 0 15px rgba(254, 240, 138, 0.42), inset 0 1px 3px rgba(255, 255, 255, 0.65) !important;
    text-shadow: none !important;
    transition: all 0.2s ease !important;
}}
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"] p,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="baseButton-primary"] p,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="stBaseButton-primary"] p,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"] span,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="baseButton-primary"] span,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="stBaseButton-primary"] span {{
    color: #0A0F1D !important;
    font-size: 1.22rem !important;
    font-weight: 900 !important;
    letter-spacing: 0.5px !important;
    text-shadow: none !important;
}}
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"]:hover,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="baseButton-primary"]:hover,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="stBaseButton-primary"]:hover {{
    filter: brightness(1.15) !important;
    box-shadow: 0 8px 24px rgba(212, 175, 55, 0.70), 0 0 18px rgba(254, 240, 138, 0.6) !important;
    transform: translateY(-1px) !important;
}}
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"],
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="baseButton-secondary"],
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="stBaseButton-secondary"] {{
    background: linear-gradient(180deg, #17223D 0%, #0E1528 100%) !important;
    color: #94A3B8 !important;
    border: 1.5px solid #2B3859 !important;
    border-radius: 8px !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
    min-height: 36px !important;
}}
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="secondary"]:hover,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="baseButton-secondary"]:hover,
section[data-testid="stSidebar"] div[data-testid="stButton"] > button[data-testid="stBaseButton-secondary"]:hover {{
    border-color: #D4AF37 !important;
    color: #FFFFFF !important;
}}

section[data-testid="stSidebar"] div[data-testid="stCheckbox"] {{
    background: linear-gradient(180deg, #131A30 0%, #0B1020 100%) !important;
    border: 1.5px solid #D4AF37 !important;
    border-radius: 9px !important;
    padding: 5px 10px !important;
    margin: 2px 0 !important;
    box-shadow: 0 0 10px rgba(212, 175, 55, 0.20) !important;
}}

/* 護城河與手冊資訊卡片 */
.feature-card {{
    background: linear-gradient(180deg, #131A30 0%, #0A0E1A 100%);
    border: 1.5px solid #222D47;
    border-top: 4px solid #D4AF37;
    border-radius: 12px;
    padding: 16px 18px;
    margin-bottom: 12px;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.65);
}}
.feature-card h3 {{
    margin-top: 0 !important;
    font-size: 1.2rem !important;
    color: #D4AF37 !important;
}}

div[data-testid="stDataFrame"], div[data-testid="stTable"], table {{
    background-color: #0A0E1A !important;
    color: #FFFFFF !important;
}}

/* 📱 手機與平板 RWD 響應式適配 */
@media (max-width: 960px) {{
    .telemetry-strip {{
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }}
}}
@media (max-width: 768px) {{
    .block-container {{
        padding-top: 2.2rem !important;
        padding-left: 0.5rem !important;
        padding-right: 0.5rem !important;
    }}
    .kaiser-hero-banner {{
        padding: 10px 12px !important;
    }}
    .kaiser-hero-title {{
        font-size: 1.22rem;
    }}
    .kaiser-royal-badge {{
        font-size: 0.74rem;
        padding: 2px 8px;
    }}
    .kaiser-hud-readout {{
        text-align: left;
        width: 100%;
    }}
    .stTabs [data-baseweb="tab-list"],
    [data-baseweb="tab-list"] {{
        overflow-x: auto !important;
        flex-wrap: nowrap !important;
    }}
    [data-baseweb="tab"],
    div[data-baseweb="tab"],
    button[data-baseweb="tab"],
    [role="tab"] {{
        flex: 0 0 auto !important;
        padding: 8px 14px !important;
        font-size: 0.9rem !important;
    }}
}}
</style>
"""
st.markdown(custom_css, unsafe_allow_html=True)

def highlight_signals(row):
    status = str(row.get('最新形態', ''))
    probe = str(row.get('大戶前期探針', ''))
    try:
        score = int(float(row.get('推薦分數', 0)))
    except Exception:
        score = 0

    if "大底破繭" in status:
        color = '#D4AF37'
    elif "底部糾結蓄勢" in status:
        color = '#00F0FF'
    elif "🐸" in probe or "🦅" in probe:
        color = '#00F0FF'
    elif "順勢強攻" in status or "扭轉突破" in status or "破底翻強攻" in status:
        color = '#38BDF8'
    elif "主升段多頭排列" in status:
        color = '#E5C158'
    elif "多頭反轉" in status:
        color = '#5EEAD4'
    elif "多頭蓄勢" in status:
        color = '#C084FC'
    elif "跌破趨勢" in status:
        color = '#F59E0B'
    elif "弱勢反彈" in status:
        color = '#707A8A'
    elif "黑K吞噬" in status or score < 0:
        color = '#F87171'
    elif score > 0:
        color = '#E5C158'
    else:
        color = '#FFFFFF'

    return [f'background-color: #0A0E1A; color: {color}; font-weight: bold'] * len(row)

@st.cache_data(ttl=1800)
def get_market_regime():
    try:
        import yfinance as yf
        tz_taipei = zoneinfo.ZoneInfo("Asia/Taipei")
        end_d = (datetime.now(tz_taipei) + timedelta(days=1)).strftime('%Y-%m-%d')
        start_d = (datetime.now(tz_taipei) - timedelta(days=400)).strftime('%Y-%m-%d')
        df_twii = yf.download("^TWII", start=start_d, end=end_d, progress=False)
        if df_twii.empty:
            return None
        if isinstance(df_twii.columns, pd.MultiIndex):
            df_twii.columns = df_twii.columns.get_level_values(0)
        df_twii['MA20'] = df_twii['Close'].rolling(window=20).mean()
        df_twii['MA60'] = df_twii['Close'].rolling(window=60).mean()
        latest = df_twii.iloc[-1]
        prev = df_twii.iloc[-2] if len(df_twii) >= 2 else latest

        close = float(latest['Close'])
        prev_close = float(prev['Close'])
        ma20 = float(latest['MA20'])
        ma60 = float(latest['MA60'])
        pct = float(((close - prev_close) / prev_close) * 100)

        if pct >= 1.5 and close < ma20:
            status = "BULL_NORMAL"
            msg = f"加權指數強彈收 {close:,.1f}點 (大漲 {pct:+.2f}%)，展開破底翻強勢反攻！資金高度集中權值電子與土洋連買破底翻主流股，嚴防防禦牛皮股遭吸星大法抽水！"
        elif close < ma20 or pct <= -1.0:
            status = "BEAR_DEFENSE"
            cond_desc = f"實體跌破 20MA月線 ({ma20:,.1f}點)" if close < ma20 else f"單日跌幅達 {pct:.2f}%"
            msg = f"加權指數收 {close:,.1f}點 (漲跌 {pct:+.2f}%)，{cond_desc}。建議提高防禦意識、控管持股成數並嚴守停損紀律，切忌盲目追高；優先鎖定逆勢抗跌與大戶溫水吸籌良駒！"
        elif close >= ma20 and close >= ma60:
            status = "BULL_NORMAL"
            msg = f"加權指數收 {close:,.1f}點 (漲跌 {pct:+.2f}%)，穩居月線 ({ma20:,.1f}點) 與季線 ({ma60:,.1f}點) 之上，多頭順風，可依雙軌準則順勢佈局！"
        else:
            status = "NEUTRAL"
            msg = f"加權指數收 {close:,.1f}點 (漲跌 {pct:+.2f}%)，處於月線 ({ma20:,.1f}點) 與季線 ({ma60:,.1f}點) 震盪區，建議精選低乖離破繭或大戶換手標的。"

        regime_tag = "🔴 逆風" if status == "BEAR_DEFENSE" else ("🟢 順風" if status == "BULL_NORMAL" else "🟡 震盪")
        return {'close': close, 'ma20': ma20, 'ma60': ma60, 'pct': pct, 'status': status, 'regime_tag': regime_tag, 'msg': msg}
    except Exception:
        return None

# ==========================================
# 4. 左側邊欄：深黑海軍藍底色 ＋ 金銀雙光金屬漸層主按鈕
# ==========================================
tw50_list = list(TW50_MAPPING.keys())
target_stocks = []

all_stock_codes, full_mapping = load_all_stocks_for_dropdown()
dynamic_name_mapping = full_mapping.copy()

if 'watch_list' not in st.session_state:
    st.session_state.watch_list = load_saved_stocks()

def sync_watch_list_to_file():
    save_stocks(st.session_state.watch_list)

with st.sidebar:
    st.markdown("""
    <div style="background: linear-gradient(135deg, #16203D 0%, #0E1629 52%, #2E2209 100%); border: 1.5px solid #D4AF37; border-radius: 11px; padding: 9px 12px; margin-top: 0px; margin-bottom: 14px; text-align: center; box-shadow: 0 6px 18px rgba(0, 0, 0, 0.7), 0 0 14px rgba(212, 175, 55, 0.25);">
        <div style="font-size: 0.68rem; color: #94A3B8; font-weight: 800; letter-spacing: 1.2px;">DARK LUXURY WAR ROOM</div>
        <div style="font-size: 1.08rem; color: #FFFFFF; font-weight: 900; margin: 2px 0; text-shadow: 0 2px 8px rgba(0, 0, 0, 0.75);"><span style="color:#D4AF37;">👑 Kaiser</span> v12.3.2 開源旗艦版</div>
        <div style="font-size: 0.72rem; color: #CBD5E1; font-weight: 700;">主流破底翻・子母單專武・34欄旗艦</div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("#### ⚙️ 1. 選擇掃描模式")
    scan_mode = st.radio(
        "請選擇掃描範圍：",
        (MODE_A_LABEL, MODE_B_LABEL, MODE_C_LABEL, MODE_D_LABEL),
        index=2 if os.path.exists("cache_mode_c.csv") else 0,
        label_visibility="collapsed"
    )

    if scan_mode == MODE_A_LABEL:
        options = list(dict.fromkeys(all_stock_codes + st.session_state.watch_list))
        st.multiselect(
            "🔍 選擇或輸入自選股代碼",
            options=options,
            key="watch_list",
            on_change=sync_watch_list_to_file,
            format_func=lambda x: f"{x} {dynamic_name_mapping.get(x, '')}".strip()
        )
        target_stocks = st.session_state.watch_list

    elif scan_mode == MODE_B_LABEL:
        st.caption(f"✅ 已載入台灣 50 大權值股清單 (共 {len(tw50_list)} 檔，預計 8～15 秒完成)。")
        target_stocks = tw50_list

    elif scan_mode == MODE_C_LABEL:
        if os.path.exists("all_stocks.csv"):
            try:
                all_df = pd.read_csv("all_stocks.csv", dtype=str)
                code_col = [col for col in all_df.columns if '代碼' in str(col) or 'Ticker' in str(col)]
                name_col = [col for col in all_df.columns if '名稱' in str(col) or 'Name' in str(col)]
                if code_col:
                    target_stocks = all_df[code_col[0]].astype(str).tolist()
                    if name_col:
                        new_mapping = dict(zip(all_df[code_col[0]], all_df[name_col[0]]))
                        for k_code, k_name in new_mapping.items():
                            c_str, n_str = str(k_code).strip(), str(k_name).strip()
                            if c_str.startswith("00") and "[ETF]" not in n_str:
                                n_str = f"{n_str} [ETF]"
                            elif c_str.startswith("02") and "[ETN]" not in n_str:
                                n_str = f"{n_str} [ETN]"
                            new_mapping[k_code] = n_str
                        dynamic_name_mapping.update(new_mapping)
                    st.caption(f"⚡ 極速渦輪就緒：共 **{len(target_stocks):,} 檔**上市櫃標的（直連 `.TW/.TWO` 並預載 5 日法人，約 1.5～3 分鐘完掃）。")
                else:
                    st.error("❌ 找不到「代碼」欄位，請檢查 all_stocks.csv 格式。")
            except Exception as e:
                st.error(f"❌ 讀取檔案失敗: {e}")
        else:
            st.error("❌ 找不到 `all_stocks.csv`，改載入 54 檔預設清單。")
            target_stocks = tw50_list + ["2301", "2337", "2344", "2408", "3006"]

    elif scan_mode == MODE_D_LABEL:
        uploaded_file = st.file_uploader("📂 上傳含「代碼」欄位之 CSV", type=["csv"])
        if uploaded_file is not None:
            try:
                uploaded_df = pd.read_csv(uploaded_file, dtype=str)
                code_col = [col for col in uploaded_df.columns if '代碼' in str(col) or 'Ticker' in str(col)]
                name_col = [col for col in uploaded_df.columns if '名稱' in str(col) or 'Name' in str(col)]
                if code_col:
                    target_stocks = uploaded_df[code_col[0]].astype(str).tolist()
                    if name_col:
                        new_mapping = dict(zip(uploaded_df[code_col[0]], uploaded_df[name_col[0]]))
                        dynamic_name_mapping.update(new_mapping)
                    st.caption(f"✅ 成功載入 {len(target_stocks)} 檔自訂股票代碼！")
                else:
                    st.error("❌ 找不到「代碼」欄位，請檢查 CSV 格式。")
            except Exception as e:
                st.error(f"❌ 讀取檔案失敗: {e}")

    st.markdown("#### 🎯 2. 籌碼引擎與掃描執行")
    enable_inst = st.checkbox(
        "🏛️ 啟用三大法人與大戶探針",
        value=True,
        help="預設開啟：自動預載證交所/櫃買中心近 5 日三大法人買賣超序列、外資持股與大戶前期三大探針。若於境外雲端主機遭遇 403 阻擋，系統將自動極速熔斷或可手動關閉改跑純技術面模式。"
    )
    if enable_inst:
        st.caption("🟢 **全功能矩陣**：含近5日法人序列、溫水吃貨與假外資隔日沖濾網")
    else:
        st.caption("⚡ **純技術極速**：略過法人連線，適用盤中或境外雲端環境")

    analyze_btn = st.button("🚀 開始全新批次掃描", type="primary", key="btn_run_scan", width="stretch")

    resume_btn = False
    if os.path.exists("backup_temp_results.csv"):
        st.warning("⚠️ 偵測到未完成掃描備份！")
        resume_btn = st.button("▶️ 接續未完成掃描 (斷點續傳)", key="btn_resume_scan", width="stretch")
        with open("backup_temp_results.csv", "rb") as f:
            st.download_button("📥 下載目前已備份進度 (CSV)", f, file_name="中斷備份檔.csv", width="stretch")

    if st.button("🧹 強制清除系統快取", type="secondary", key="btn_clear_cache", width="stretch"):
        st.cache_data.clear()
        st.session_state.scan_results = {}
        for mode, csv_f in CACHE_FILES.items():
            for f_path in [csv_f, csv_f.replace(".csv", "_buy.csv"), csv_f.replace(".csv", "_sell.csv"), csv_f.replace(".csv", "_neutral.csv")]:
                if os.path.exists(f_path):
                    try:
                        os.remove(f_path)
                    except Exception:
                        pass
        for mode, meta_f in META_FILES.items():
            if os.path.exists(meta_f):
                try:
                    os.remove(meta_f)
                except Exception:
                    pass
        if os.path.exists("backup_temp_results.csv"):
            try:
                os.remove("backup_temp_results.csv")
            except Exception:
                pass
        st.success("✅ 所有快取已徹底清除！")
        time.sleep(0.4)
        st.rerun()

    st.markdown("""
    <div style="background: linear-gradient(180deg, #131A30 0%, #0A0E1A 100%); border: 1px solid #222D47; border-left: 3.5px solid #D4AF37; border-radius: 8px; padding: 7px 10px; margin-top: 6px; font-size: 0.75rem; color: #94A3B8; line-height: 1.45; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.45);">
        <b style="color: #D4AF37;">⏰ 盤後黃金掃描時程：</b><br>
        • <b style="color: #00F0FF;">15:30 後</b>：當日收盤價與外資/投信買賣超結算<br>
        • <b style="color: #D4AF37;">17:00 後</b>：外資持股總數與持股率完整更新
    </div>
    """, unsafe_allow_html=True)

# ==========================================
# 5. 批次運算與持久化儲存核心
# ==========================================
all_results = []
buy_signals = []
sell_signals = []
neutral_signals = []

if analyze_btn or resume_btn:
    st.session_state.scan_results.pop(scan_mode, None)

    if not target_stocks:
        st.warning("請至少選擇或提供一檔股票！")
    else:
        target_stocks = list(dict.fromkeys([str(x).strip() for x in target_stocks if str(x).strip() and str(x) != 'nan']))

        if resume_btn and os.path.exists("backup_temp_results.csv"):
            try:
                backup_df = pd.read_csv("backup_temp_results.csv", dtype={'代碼': str})
                processed_sids = backup_df['代碼'].astype(str).tolist()
                all_results = backup_df.to_dict('records')
                for res in all_results:
                    r_score = int(res.get('推薦分數', 0))
                    r_sig = str(res.get('最新形態', ''))
                    if r_score > 0:
                        buy_signals.append(res)
                    elif r_score < 0 or '黑K' in r_sig or '跌破' in r_sig:
                        sell_signals.append(res)
                    else:
                        neutral_signals.append(res)
                target_stocks = [s for s in target_stocks if s not in processed_sids]
                st.info(f"🔄 讀取備份成功！跳過已完成的 {len(processed_sids)} 檔，剩餘 {len(target_stocks)} 檔即將接續掃描...")
            except Exception as e:
                st.error(f"備份檔讀取失敗，請考慮使用全新掃描: {e}")
        elif analyze_btn:
            if os.path.exists("backup_temp_results.csv"):
                os.remove("backup_temp_results.csv")

        tz_taipei = zoneinfo.ZoneInfo("Asia/Taipei")
        scan_date_str = datetime.now(tz_taipei).strftime('%Y-%m-%d %H:%M')
        end_date_str = (datetime.now(tz_taipei) + timedelta(days=1)).strftime('%Y-%m-%d')
        start_date_str = (datetime.now(tz_taipei) - timedelta(days=400)).strftime('%Y-%m-%d')
        fetcher = TaiwanStockDataFetcher(enable_institutional=enable_inst)

        if not enable_inst:
            st.info("⚡ **【純技術面極速模式運行中】**：已略過三大法人籌碼連線，專注型態與量價結構運算！")
        elif fetcher.twse_blocked:
            st.warning("☁️ **【境外雲端主機自動保護已觸發】**：偵測到境外 IP 受限 (403 阻擋)，已自動啟動極速熔斷防護！")
        else:
            with st.spinner("🏛️ 正在連線證交所 (TWSE) 與櫃買中心 (TPEx) 預載全市場最新收盤行情與近 5 日三大法人籌碼序列..."):
                try:
                    fetcher.load_official_latest_quotes()
                    q_dt_str = fetcher.official_quotes_date.replace("-", "") if getattr(fetcher, 'official_quotes_date', None) else None
                    fetcher.preload_recent_institutional_5d(q_dt_str, num_days=5)
                except Exception:
                    pass
            if getattr(fetcher, 'official_quotes_date', None):
                inst_cnt = len(fetcher.institutional_cache.get(fetcher.default_inst_date, {})) if getattr(fetcher, 'default_inst_date', None) else 0
                days_cnt = len(getattr(fetcher, 'recent_5d_inst_dates', [])) or 1
                st.success(f"🏛️ **【v12.3.2 官方雙核校正 ＆ 近 {days_cnt} 日三大法人序列預載完成】**：已同步最新交易日【`{fetcher.official_quotes_date}`】，預載 {len(fetcher.official_quotes):,} 檔上市/上櫃行情（啟動 `.TW`/`.TWO` 智慧直連）與 {inst_cnt:,} 檔近 {days_cnt} 日三大法人買賣超序列！")

        pre_scan_market = get_market_regime() or {}
        cur_market_pct = float(pre_scan_market.get("pct", 0.0))
        cur_market_regime = str(pre_scan_market.get("regime_tag", "🟡 震盪"))

        def process_single_stock(stock_id):
            time.sleep(random.uniform(0.04, 0.12))
            stock_name = dynamic_name_mapping.get(stock_id, "")
            try:
                sid_str = normalize_tw_code(stock_id, stock_name)
                if not stock_name:
                    stock_name = dynamic_name_mapping.get(sid_str, "")
                stock_id = sid_str
                if sid_str.startswith("00") and "[ETF]" not in stock_name:
                    stock_name = f"{stock_name} [ETF]" if stock_name else f"{sid_str} [ETF]"
                elif sid_str.startswith("02") and "[ETN]" not in stock_name:
                    stock_name = f"{stock_name} [ETN]" if stock_name else f"{sid_str} [ETN]"
                df = fetcher.get_stock_daily_data(stock_id, start_date_str, end_date_str)
                if not df.empty and len(df) >= 20:
                    engine = LinJiaYangEngine(df, stock_code=stock_id, stock_name=stock_name, market_pct=cur_market_pct, market_regime=cur_market_regime, latest_only=True)
                    result_df = engine.run_analysis()
                    latest = result_df.iloc[-1]
                    score = int(latest['RecommendationScore'])
                    raw_signal = latest['Signal']
                    above_ma60 = latest['Above_MA60']
                    formatted_signal = get_formatted_signal(score, raw_signal, above_ma60)

                    market_date_val = str(df.index[-1]).split(' ')[0] if len(df) > 0 else '未知'
                # 🛡️ v12.3.2 停牌/下市殭屍股與當日停牌舊K棒雙重防呆 (2867三商壽/4174浩鼎條款)
                ref_mkt_date = getattr(fetcher, 'official_quotes_date', None)
                is_halted_today = False
                if ref_mkt_date and market_date_val != '未知':
                    try:
                        _lag_days = (pd.Timestamp(ref_mkt_date) - pd.Timestamp(market_date_val)).days
                        if _lag_days > 5:
                            return {"代碼": stock_id, "名稱": stock_name, "狀態": "失敗", "原因": f"已停止交易或長期停牌舊股 (最後交易日: {market_date_val})"}
                        elif _lag_days >= 1:
                            is_halted_today = True
                            score = 0
                            formatted_signal = f"⏸️ 停牌/非當日行情 ({market_date_val})"
                    except Exception:
                        pass

                    if not enable_inst:
                        inst_tag = '⚡ 未啟用法人 (純技術面)'
                        foreign_lots = '-'
                        trust_lots = '-'
                        foreign_hold_lots = '-'
                        f_pct_str = '-'
                        trust_accum_val = '-'
                    elif fetcher.twse_blocked:
                        inst_tag = '☁️ 境外受限 (自動熔斷)'
                        foreign_lots = '-'
                        trust_lots = '-'
                        foreign_hold_lots = '-'
                        f_pct_str = '-'
                        trust_accum_val = '-'
                    else:
                        inst_tag = latest.get('InstitutionalTag', '➖ 一般籌碼')
                        foreign_lots = int(round(latest.get('Foreign_Buy', 0) / 1000.0)) if 'Foreign_Buy' in latest else 0
                        trust_lots = int(round(latest.get('Trust_Buy', 0) / 1000.0)) if 'Trust_Buy' in latest else 0

                        f_hold_shares = latest.get('Foreign_Hold_Shares', None)
                        if f_hold_shares is not None and not pd.isna(f_hold_shares) and str(f_hold_shares).strip() not in ['None', '', '-']:
                            try:
                                foreign_hold_lots = int(round(float(f_hold_shares) / 1000.0))
                            except Exception:
                                foreign_hold_lots = '-'
                        else:
                            foreign_hold_lots = '-'

                        f_pct_val = latest.get('Foreign_Hold_Pct', None)
                        if f_pct_val is not None and not pd.isna(f_pct_val) and str(f_pct_val).strip() not in ['None', '', '-']:
                            try:
                                f_pct_str = f"{float(f_pct_val):.2f}%"
                            except Exception:
                                f_pct_str = "-"
                        else:
                            f_pct_str = "-"

                        t_accum_val = latest.get('Trust_60D_Accum', None)
                        if t_accum_val is not None and not pd.isna(t_accum_val) and str(t_accum_val).strip() not in ['None', '', '-']:
                            try:
                                trust_accum_val = int(round(float(t_accum_val)))
                            except Exception:
                                trust_accum_val = 0
                        else:
                            trust_accum_val = trust_lots if trust_lots != 0 else 0

                    entry_strat = latest.get('EntryStrategy', '🛡️ 軌道 B：轉折防守 (回測 1/2 處分批承接)')
                    t_mode_out = str(latest.get('Trade_Mode_Tag', '➖ 觀望整理'))
                    if is_halted_today:
                        entry_strat = f"⏸️ 觀望：最後交易日為 {market_date_val}（非當日最新行情或當日停牌），已強制歸零移出推薦買進榜！"
                        t_mode_out = "⏸️ 停牌或行情未更新 (禁當沖/禁追高)"
                    return {
                        '代碼': stock_id,
                        '名稱': stock_name if stock_name else "-",
                        '收盤價': latest['Close'],
                        '成交量': int(latest['Volume']),
                        '三大法人狀態': inst_tag,
                        '外資買賣(張)': foreign_lots,
                        '投信買賣(張)': trust_lots,
                        '外資持股(張)': foreign_hold_lots,
                        '外資持股率%': f_pct_str,
                        '投信波段累積鎖碼張數（近 60 日推估）': trust_accum_val,
                        '進場策略指引': entry_strat,
                        '最新形態': formatted_signal,
                        '推薦分數': score,
                        '波段主升位階': str(latest.get('Wave_Position_Tag', '-')),
                        '季線5日斜率': str(latest.get('MA60_Slope_Tag', '-')),
                        '季線(MA60)': latest['MA60'],
                        '季線之上': "✅" if above_ma60 else "❌",
                        '資料來源': df['Data_Source'].iloc[-1] if 'Data_Source' in df.columns else '未知',
                        '行情日期': market_date_val,
                        '20日MVWAP': float(latest.get('MVWAP_20', latest['Close'])),
                        '60日套牢AVWAP': float(latest.get('Peak_AVWAP', latest['Close'])),
                        '籌碼套牢狀態': str(latest.get('Supply_Status', '-')),
                        '箱型位階%': round(float(latest.get('Box_Pos_Pct', 50.0)), 1),
                        '箱型結構標籤': str(latest.get('Box_Structure_Tag', '✅ 正常位階區')),
                        '整數關卡狀態': str(latest.get('Century_Hurdle_Tag', '✅ 無整數關卡反壓')),
                        '法人5日籌碼狀態': str(latest.get('Inst_5D_Tag', '➖ 法人籌碼中性')),
                        '大戶前期探針': str(latest.get('BigPlayer_Probe_Tag', '➖ 無特殊前期訊號')) if (enable_inst and not fetcher.twse_blocked) else '-',
                        '籌碼純度與連買': str(latest.get('Inst_Purity_Tag', '✅ 籌碼正常')) if (enable_inst and not fetcher.twse_blocked) else '-',
                        '大盤氣候': str(latest.get('Market_Regime_Tag', cur_market_regime)),
                        '相對強度(RS)': f"{float(latest.get('RS_Value', 0.0)):+.2f}%",
                        '主控量態': str(latest.get('Master_Vol_Tag', '➖ 一般量能')),
                        '建議股性': str(latest.get('Suggested_Category_Tag', '🎯 精密轉折部隊 (PIVOT)')),
                        '5日平均振幅%': round(float(latest.get('ATR_5D_Pct', 0.0)), 2),
                        '作戰模式與當沖適性': t_mode_out
                    }
            except Exception as e:
                return {"代碼": stock_id, "名稱": stock_name, "狀態": "失敗", "原因": f"程式執行錯誤: {str(e)}"}

            return {"代碼": stock_id, "名稱": stock_name, "狀態": "失敗", "原因": "API無回傳資料或日線不足20天"}

        total_stocks = len(target_stocks)
        completed_count = 0
        BATCH_SIZE = 100

        progress_bar = st.progress(0)
        status_text = st.empty()
        save_status = st.empty()
        failed_logs = []

        ui_update_step = 1 if total_stocks <= 60 else 10
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = {executor.submit(process_single_stock, sid): sid for sid in target_stocks}

            for future in as_completed(futures):
                sid = futures[future]
                try:
                    res = future.result()
                    if res:
                        if res.get("狀態") == "失敗":
                            failed_logs.append(res)
                        else:
                            all_results.append(res)
                            r_score = int(res.get('推薦分數', 0))
                            r_sig = str(res.get('最新形態', ''))
                            if r_score > 0:
                                buy_signals.append(res)
                            elif r_score < 0 or '黑K' in r_sig or '跌破' in r_sig:
                                sell_signals.append(res)
                            else:
                                neutral_signals.append(res)
                except Exception as e:
                    failed_logs.append({"代碼": sid, "狀態": "失敗", "原因": f"執行緒崩潰: {e}"})

                completed_count += 1
                if completed_count % ui_update_step == 0 or completed_count == total_stocks:
                    progress_bar.progress(completed_count / total_stocks)
                    status_text.text(f"🚀 v12.3.2 全域戰情室極速掃描進度 ({completed_count} / {total_stocks})...")

                if completed_count % BATCH_SIZE == 0 or completed_count == total_stocks:
                    if all_results:
                        pd.DataFrame(all_results).to_csv("backup_temp_results.csv", index=False, encoding="utf-8-sig")
                        save_status.success(f"💾 系統存檔點建立：已備份至第 {completed_count} 筆。")

        save_status.empty()

        if completed_count == total_stocks and os.path.exists("backup_temp_results.csv"):
            try:
                os.remove("backup_temp_results.csv")
            except Exception:
                pass

        if hasattr(fetcher, "close_sessions"):
            fetcher.close_sessions()
        gc.collect()

        def _buy_sort_key(x):
            sc = int(x.get('推薦分數', 0))
            tm = str(x.get('作戰模式與當沖適性', ''))
            vp = str(x.get('富邦分價量表與POC', ''))
            is_sub_mother = 1 if '20~60元' in tm else 0
            is_poc_iron = 1 if ('🎯 POC' in vp or '✅ POC' in vp or '🔥 POC' in vp) else (0 if '⚠️ POC' not in vp else -1)
            return (sc, is_poc_iron, is_sub_mother, int(x.get('成交量', 0)))
        buy_signals.sort(key=_buy_sort_key, reverse=True)
        sell_signals.sort(key=lambda x: (int(x.get('推薦分數', 0)), -int(x.get('成交量', 0))))
        neutral_signals.sort(key=lambda x: int(x.get('成交量', 0)), reverse=True)
        all_results.sort(key=lambda x: (int(x.get('推薦分數', 0)), int(x.get('成交量', 0))), reverse=True)

        curr_csv = CACHE_FILES[scan_mode]
        curr_meta = META_FILES[scan_mode]

        latest_market_date = "未知交易日"
        if getattr(fetcher, 'official_quotes_date', None):
            latest_market_date = fetcher.official_quotes_date
        elif all_results and '行情日期' in all_results[0]:
            latest_market_date = all_results[0]['行情日期']
        elif all_results:
            latest_market_date = "最新盤後結算"

        scan_market_status = get_market_regime()
        with open(curr_meta, 'w', encoding='utf-8') as mf:
            json.dump({
                "date": scan_date_str,
                "market_data_date": latest_market_date,
                "failed_logs": failed_logs,
                "market_status": scan_market_status
            }, mf, ensure_ascii=False)

        if "模式 A" in scan_mode or "模式 D" in scan_mode:
            pd.DataFrame(all_results).to_csv(curr_csv, index=False, encoding="utf-8-sig")
            st.session_state.scan_results[scan_mode] = {
                "type": "single",
                "data": all_results,
                "date": scan_date_str,
                "market_data_date": latest_market_date,
                "source": "fresh",
                "failed_logs": failed_logs,
                "market_status": scan_market_status
            }
        else:
            buy_df_path = curr_csv.replace(".csv", "_buy.csv")
            sell_df_path = curr_csv.replace(".csv", "_sell.csv")
            neu_df_path = curr_csv.replace(".csv", "_neutral.csv")
            pd.DataFrame(all_results).to_csv(curr_csv, index=False, encoding="utf-8-sig")
            pd.DataFrame(buy_signals).to_csv(buy_df_path, index=False, encoding="utf-8-sig")
            pd.DataFrame(sell_signals).to_csv(sell_df_path, index=False, encoding="utf-8-sig")
            pd.DataFrame(neutral_signals).to_csv(neu_df_path, index=False, encoding="utf-8-sig")

            st.session_state.scan_results[scan_mode] = {
                "type": "split",
                "buy": buy_signals,
                "sell": sell_signals,
                "neutral": neutral_signals,
                "date": scan_date_str,
                "market_data_date": latest_market_date,
                "source": "fresh",
                "failed_logs": failed_logs,
                "market_status": scan_market_status
            }

        status_text.success("🎉 掃描完成！正在更新戰情室報表...")
        st.rerun()

# ==========================================
# 6. 置頂全寬「📡 Kaiser 全市場掃描雷達」深藍黑金流動高奢大橫幅
# ==========================================
current_cache = st.session_state.scan_results.get(scan_mode, None)
m_stat_banner = (current_cache.get("market_status") if current_cache else None) or get_market_regime() or {}
banner_regime_tag = m_stat_banner.get("regime_tag", "🟡 震盪")
banner_close = m_stat_banner.get("close", 0.0)
banner_pct = m_stat_banner.get("pct", 0.0)
banner_date = current_cache.get("market_data_date", "待掃描") if current_cache else "待掃描"
banner_index_str = f"加權指數 <b style='color:#FFFFFF;'>{banner_close:,.1f}</b> ({banner_pct:+.2f}%) ｜ <span style='color:#D4AF37;font-weight:900;'>{banner_regime_tag}</span>" if banner_close else f"大盤氣候：<span style='color:#D4AF37;font-weight:900;'>{banner_regime_tag}</span>"

st.markdown(f"""
<div class="kaiser-hero-banner">
    <div>
        <div class="kaiser-hero-title">
            <span>📡 Kaiser 北極星全市場掃描雷達</span>
            <span class="kaiser-royal-badge">👑 v12.3.2 北極星雙輪・主流破底翻與皇冠區淨化開源旗艦版</span>
        </div>
        <div class="kaiser-hero-sub">
            <span style="color:#D4AF37;">⚡ 北極星雙輪(波段+當沖雙棲探針)</span> ｜ <span style="color:#00F0FF;">🐸 雷老闆大戶前期三大探針</span> ｜ <span style="color:#FFFFFF;">🔥 謝佳穎主控量價 ＆ NumPy 百倍渦輪</span>
        </div>
    </div>
    <div class="kaiser-hud-readout">
        <div>🌡️ {banner_index_str}</div>
        <div style="color:#94A3B8;">📅 數據基準日：<b style="color:#00F0FF;">{banner_date}</b> ｜ 🎯 目前範圍：<b style="color:#D4AF37;">{scan_mode.split('：')[0]}</b></div>
    </div>
</div>
""", unsafe_allow_html=True)

# 格式化工具與標準 32 欄定義 (匯出 CSV 100% 嚴格遵守 desired_cols 順序)
def fmt_price(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']:
            return '-'
        return f"{float(x):.2f}"
    except (ValueError, TypeError):
        return str(x)

def fmt_volume(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']:
            return '-'
        return f"{int(float(x)):,}"
    except (ValueError, TypeError):
        return str(x)

def fmt_lots(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']:
            return '-'
        val = int(round(float(x)))
        return "0" if val == 0 else f"{val:+,}"
    except (ValueError, TypeError):
        return str(x)

def fmt_score(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']:
            return '-'
        return f"{int(float(x))} 分"
    except (ValueError, TypeError):
        return str(x)

format_dict = {
    '行情日期': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '收盤價': fmt_price,
    '成交量': fmt_volume,
    '外資買賣(張)': fmt_lots,
    '投信買賣(張)': fmt_lots,
    '外資持股(張)': fmt_volume,
    '外資持股率%': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '投信波段累積鎖碼張數（近 60 日推估）': fmt_lots,
    '進場策略指引': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '波段主升位階': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '季線5日斜率': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '20日MVWAP': fmt_price,
    '60日套牢AVWAP': fmt_price,
    '籌碼套牢狀態': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '季線(MA60)': fmt_price,
    '推薦分數': fmt_score,
    '箱型位階%': lambda x: f"{float(x):.1f}%" if x is not None and not pd.isna(x) and str(x).strip() not in ['未知', '-', 'None', ''] else '-',
    '箱型結構標籤': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '整數關卡狀態': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '法人5日籌碼狀態': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '大戶前期探針': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '籌碼純度與連買': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '大盤氣候': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '相對強度(RS)': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '主控量態': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '建議股性': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-',
    '5日平均振幅%': lambda x: f"{float(x):.2f}%" if x is not None and not pd.isna(x) and str(x).strip() not in ['未知', '-', 'None', ''] else '-',
    '作戰模式與當沖適性': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-'
}

desired_cols = [
    '行情日期', '名稱', '收盤價', '成交量', '最新形態', '進場策略指引', '推薦分數',
    '主控量態', '建議股性', '5日平均振幅%', '作戰模式與當沖適性',
    '波段主升位階', '季線5日斜率',
    '三大法人狀態', '外資買賣(張)', '投信買賣(張)', '外資持股(張)', '外資持股率%',
    '投信波段累積鎖碼張數（近 60 日推估）',
    '20日MVWAP', '60日套牢AVWAP', '籌碼套牢狀態',
    '箱型位階%', '箱型結構標籤', '整數關卡狀態',
    '法人5日籌碼狀態', '大戶前期探針', '籌碼純度與連買', '大盤氣候', '相對強度(RS)',
    '季線(MA60)', '季線之上', '資料來源'
]

screen_full_cols = [
    '名稱', '收盤價', '推薦分數', '最新形態', '作戰模式與當沖適性', '5日平均振幅%',
    '大戶前期探針', '籌碼純度與連買',
    '主控量態', '建議股性', '進場策略指引',
    '外資買賣(張)', '投信買賣(張)', '法人5日籌碼狀態', '三大法人狀態',
    '箱型位階%', '箱型結構標籤', '整數關卡狀態', '相對強度(RS)',
    '成交量', '20日MVWAP', '季線(MA60)', '60日套牢AVWAP', '籌碼套牢狀態',
    '波段主升位階', '季線5日斜率', '投信波段累積鎖碼張數（近 60 日推估）',
    '外資持股(張)', '外資持股率%', '大盤氣候', '季線之上', '行情日期', '資料來源'
]

def normalize_stock_code(code_val, name_val=""):
    c = str(code_val).strip()
    if c.endswith(".0"):
        c = c[:-2]
    n = str(name_val).strip()
    is_etf = ("[ETF]" in n) or ("ETF" in n.upper())
    is_etn = ("[ETN]" in n) or ("ETN" in n.upper())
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

def prepare_Standard_df(data_list, sort_mode="buy"):
    if not data_list:
        return pd.DataFrame()
    df = pd.DataFrame(data_list)
    if '代碼' in df.columns:
        names_col = df['名稱'] if '名稱' in df.columns else [""] * len(df)
        df['代碼'] = [normalize_stock_code(c, n) for c, n in zip(df['代碼'], names_col)]
    if '投信持股(張)' in df.columns and '投信波段累積鎖碼張數（近 60 日推估）' not in df.columns:
        df['投信波段累積鎖碼張數（近 60 日推估）'] = df['投信持股(張)'].replace('官方未公開*', '0')
    if '推薦分數' in df.columns:
        df['_score_num'] = pd.to_numeric(df['推薦分數'], errors='coerce').fillna(0)
    else:
        df['_score_num'] = 0
    if '成交量' in df.columns:
        df['_vol_num'] = pd.to_numeric(df['成交量'], errors='coerce').fillna(0)
    else:
        df['_vol_num'] = 0

    if sort_mode == "buy":
        df = df.sort_values(by=['_score_num', '_vol_num'], ascending=[False, False])
    elif sort_mode == "sell":
        df = df.sort_values(by=['_score_num', '_vol_num'], ascending=[True, False])
    else:
        df = df.sort_values(by=['_vol_num'], ascending=[False])

    df = df.drop(columns=['_score_num', '_vol_num'], errors='ignore')
    if '行情日期' in df.columns and len(df) > 1:
        try:
            valid_dates = pd.to_datetime(df['行情日期'], errors='coerce').dropna()
            if not valid_dates.empty:
                max_dt = valid_dates.max()
                row_dts = pd.to_datetime(df['行情日期'], errors='coerce')
                df = df[row_dts.isna() | ((max_dt - row_dts).dt.days <= 5)]
        except Exception:
            pass
    if '代碼' in df.columns:
        df = df.drop_duplicates(subset=['代碼'], keep='first')
        df = df.set_index('代碼')
    if not df.index.is_unique:
        df = df[~df.index.duplicated(keep='first')]
    df = df.reindex(columns=desired_cols, fill_value='-')
    # 🌟 v12.3 根治 PyArrow ArrowInvalid (混合 int 與 '-' 字串導致 Streamlit 序列化報錯)：
    _int_cols = ['成交量', '推薦分數', '外資買賣(張)', '投信買賣(張)', '外資持股(張)', '投信波段累積鎖碼張數（近 60 日推估）']
    _flt_cols = ['收盤價', '5日平均振幅%', '20日MVWAP', '60日套牢AVWAP', '箱型位階%', '季線(MA60)']
    for _c in df.columns:
        if _c in _int_cols:
            _s = df[_c].astype(str).str.replace(',', '', regex=False).str.replace('分', '', regex=False).str.replace('+', '', regex=False).str.strip()
            df[_c] = pd.to_numeric(_s, errors='coerce').fillna(0).round(0).astype('int64')
        elif _c in _flt_cols:
            _s = df[_c].astype(str).str.replace(',', '', regex=False).str.replace('%', '', regex=False).str.strip()
            df[_c] = pd.to_numeric(_s, errors='coerce').fillna(0.0).astype('float64')
        else:
            df[_c] = df[_c].fillna('-').astype(str)
    df.index = df.index.astype(str)
    return df

def apply_quick_filters(df, search_kw, hide_etf, only_high_score, only_breakout, only_probe, only_inst_lock, only_daytrade=False, only_sub_mother=False):
    if df.empty:
        return df
    out = df.copy()
    if hide_etf:
        idx_str = out.index.astype(str)
        name_str = out['名稱'].astype(str)
        mask_etf = idx_str.str.startswith('00') | idx_str.str.startswith('02') | name_str.str.contains('ETF|ETN', case=False, na=False)
        out = out[~mask_etf]
    if only_high_score:
        scores = pd.to_numeric(out['推薦分數'], errors='coerce').fillna(0)
        out = out[scores >= 85]
    if only_breakout:
        sig_str = out['最新形態'].astype(str) + " " + out['主控量態'].astype(str) + " " + out['進場策略指引'].astype(str)
        out = out[sig_str.str.contains('大底破繭|底部糾結|凹洞量|扭轉突破|破底翻強攻', na=False)]
    if only_probe:
        probe_str = out['大戶前期探針'].astype(str)
        out = out[probe_str.str.contains('🐸|🦅|溫水|換手', na=False)]
    if only_inst_lock:
        inst_str = out['籌碼純度與連買'].astype(str) + " " + out['法人5日籌碼狀態'].astype(str) + " " + out['三大法人狀態'].astype(str)
        out = out[inst_str.str.contains('💎|實質鎖碼|土洋合擊|投信鎖碼', na=False)]
    if only_daytrade:
        t_mode_str = out['作戰模式與當沖適性'].astype(str) if '作戰模式與當沖適性' in out.columns else pd.Series("", index=out.index)
        atr_num = pd.to_numeric(out['5日平均振幅%'], errors='coerce').fillna(0.0) if '5日平均振幅%' in out.columns else pd.Series(0.0, index=out.index)
        mask_dt = t_mode_str.str.contains('☯️|⚡|🔄|波段當沖雙棲|當沖高周轉獵靶|做T池', na=False) | (atr_num >= 3.2)
        out = out[mask_dt]
    if only_sub_mother:
        t_mode_str = out['作戰模式與當沖適性'].astype(str) if '作戰模式與當沖適性' in out.columns else pd.Series("", index=out.index)
        strat_str = out['進場策略指引'].astype(str) if '進場策略指引' in out.columns else pd.Series("", index=out.index)
        p_num = pd.to_numeric(out['收盤價'], errors='coerce').fillna(0.0) if '收盤價' in out.columns else pd.Series(0.0, index=out.index)
        mask_sm = t_mode_str.str.contains('20~60元|子母單專武', na=False) | strat_str.str.contains('20~60元', na=False) | ((p_num >= 15.0) & (p_num <= 65.0) & t_mode_str.str.contains('☯️|⚡', na=False))
        out = out[mask_sm]
    if search_kw and str(search_kw).strip():
        kw = str(search_kw).strip()
        t_mode_col = out['作戰模式與當沖適性'].astype(str) if '作戰模式與當沖適性' in out.columns else ""
        combined = (
            out.index.astype(str) + " " +
            out['名稱'].astype(str) + " " +
            out['最新形態'].astype(str) + " " +
            t_mode_col + " " +
            out['大戶前期探針'].astype(str) + " " +
            out['籌碼純度與連買'].astype(str) + " " +
            out['建議股性'].astype(str) + " " +
            out['進場策略指引'].astype(str)
        )
        out = out[combined.str.contains(kw, case=False, na=False)]
    return out

# 建立第一層四大 Folder 標籤頁
tab_radar, tab_strengths, tab_manual, tab_disclaimer = st.tabs([
    "📊 實戰掃描雷達 (主戰情室)",
    "🔥 系統強大之處 (四大護城河)",
    "📖 善用指南與戰術手冊",
    "⚖️ 免責聲明與版本日誌"
])

# ==========================================
# TAB 1: 📊 實戰掃描雷達 (主戰情室)
# ==========================================
with tab_radar:
    if current_cache:
        scan_time = current_cache.get("date", "未知時間")
        safe_date = scan_time.replace(":", "").replace(" ", "_")
        market_data_date = current_cache.get("market_data_date", "最新交易日")
        is_fresh = current_cache.get("source") == "fresh"
        m_stat = current_cache.get("market_status") or m_stat_banner or {}

        first_inst_tag = ''
        if current_cache.get('data'):
            first_inst_tag = str(current_cache['data'][0].get('三大法人狀態', ''))
        elif current_cache.get('buy'):
            first_inst_tag = str(current_cache['buy'][0].get('三大法人狀態', ''))
        is_pure_tech_mode = ('未啟用' in first_inst_tag) or ('境外受限' in first_inst_tag) or (not enable_inst)

        if current_cache["type"] == "split":
            buy_list = current_cache.get("buy", [])
            sell_list = current_cache.get("sell", [])
            neu_list = current_cache.get("neutral", [])
            probe_cnt = sum(1 for r in buy_list if ('🐸' in str(r.get('大戶前期探針', '')) or '🦅' in str(r.get('大戶前期探針', ''))))
            chrysalis_cnt = sum(1 for r in buy_list if any(k in str(r.get('最新形態', '')) + str(r.get('主控量態', '')) for k in ['大底破繭', '底部糾結', '凹洞量']))
            dt_cnt = sum(1 for r in buy_list if any(k in str(r.get('作戰模式與當沖適性', '')) for k in ['☯️', '⚡']))
        else:
            single_list = current_cache.get("data", [])
            buy_list = [r for r in single_list if int(r.get('推薦分數', 0)) > 0]
            sell_list = [r for r in single_list if int(r.get('推薦分數', 0)) < 0 or '黑K' in str(r.get('最新形態', '')) or '跌破' in str(r.get('最新形態', ''))]
            neu_list = [r for r in single_list if r not in buy_list and r not in sell_list]
            probe_cnt = sum(1 for r in single_list if ('🐸' in str(r.get('大戶前期探針', '')) or '🦅' in str(r.get('大戶前期探針', ''))))
            chrysalis_cnt = sum(1 for r in single_list if any(k in str(r.get('最新形態', '')) + str(r.get('主控量態', '')) for k in ['大底破繭', '底部糾結', '凹洞量']))
            dt_cnt = sum(1 for r in single_list if any(k in str(r.get('作戰模式與當沖適性', '')) for k in ['☯️', '⚡']))

        failed_cnt = len(current_cache.get("failed_logs", []))

        # --- Row 1: 4 張深黑海軍藍高奢情報卡 (底下具備 16px 呼吸空間) ---
        r_tag = m_stat.get("regime_tag", "🟡 震盪")
        r_close = m_stat.get("close", 0.0)
        r_pct = m_stat.get("pct", 0.0)
        r_ma20 = m_stat.get("ma20", 0.0)
        r_color = "#F87171" if "逆風" in r_tag else ("#00F0FF" if "順風" in r_tag else "#D4AF37")
        src_badge = "✨ 即時掃描" if is_fresh else "📁 快取載入"
        mode_title = "⚡ 純技術面基底模式" if is_pure_tech_mode else "🏛️ 技術＋三大法人矩陣"
        mode_color = "#D4AF37" if is_pure_tech_mode else "#FFFFFF"

        st.markdown(f"""
        <div class="telemetry-strip">
            <div class="telemetry-cell telemetry-cell-1">
                <div class="telemetry-label">🌡️ 大盤氣候與指數</div>
                <div class="telemetry-val" style="color:{r_color};">{r_tag} ｜ <span style="color:#FFFFFF;">{r_close:,.1f}</span> ({r_pct:+.2f}%)</div>
                <div class="telemetry-meta">20MA：{r_ma20:,.1f} ｜ {"逆風嚴控部位・精選抗跌" if "逆風" in r_tag else "順勢操作・守穩VWAP推進"}</div>
            </div>
            <div class="telemetry-cell telemetry-cell-2">
                <div class="telemetry-label">📅 數據基準與雙核狀態</div>
                <div class="telemetry-val" style="color:#00F0FF;">{market_data_date} 盤後結算</div>
                <div class="telemetry-meta">{src_badge} ({scan_time}) ｜ TWSE/TPEx 同步</div>
            </div>
            <div class="telemetry-cell telemetry-cell-3">
                <div class="telemetry-label">📊 多空信號與探針亮點</div>
                <div class="telemetry-val"><span style="color:#D4AF37;">買進 {len(buy_list)}</span> ｜ <span style="color:#C084FC;">警戒 {len(sell_list)}</span> ｜ <span style="color:#CBD5E1;">觀望 {len(neu_list)}</span></div>
                <div class="telemetry-meta">👑 破繭/凹洞：<b style="color:#D4AF37;">{chrysalis_cnt} 檔</b> ｜ 🐸 探針：<b style="color:#00F0FF;">{probe_cnt} 檔</b> ｜ ⚡ 雙棲/當沖：<b style="color:#E5C158;">{dt_cnt} 檔</b></div>
            </div>
            <div class="telemetry-cell telemetry-cell-4">
                <div class="telemetry-label">🏛️ 評分引擎與完整性</div>
                <div class="telemetry-val" style="color:{mode_color};">{mode_title}</div>
                <div class="telemetry-meta">{"未計法人加減分" if is_pure_tech_mode else f"近5日法人與純度濾網 ｜ 略過 {failed_cnt} 檔"}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # 準備資料表
        if current_cache["type"] == "split":
            df_buy_full = prepare_Standard_df(buy_list, sort_mode="buy")
            df_sell_full = prepare_Standard_df(sell_list, sort_mode="sell")
            df_neu_full = prepare_Standard_df(neu_list, sort_mode="neutral")
        else:
            df_single_full = prepare_Standard_df(current_cache.get("data", []), sort_mode="buy")

        # --- Row 2: 第二層三大清單切換頁籤 (強勢買進 / 風控警戒 / 觀望整理) ---
        if current_cache["type"] == "split":
            act_v = st.session_state.active_view
            v_c1, v_c2, v_c3 = st.columns(3)
            with v_c1:
                if st.button(
                    f"🚀 強勢買進與續抱清單 ({len(buy_list)} 檔)",
                    key="btn_view_buy",
                    type="primary" if act_v == "buy" else "secondary",
                    width="stretch"
                ):
                    st.session_state.active_view = "buy"
                    st.rerun()
            with v_c2:
                if st.button(
                    f"🛡️ 風控警戒與停損清單 ({len(sell_list)} 檔)",
                    key="btn_view_sell",
                    type="primary" if act_v == "sell" else "secondary",
                    width="stretch"
                ):
                    st.session_state.active_view = "sell"
                    st.rerun()
            with v_c3:
                if st.button(
                    f"⏳ 觀望整理清單 ({len(neu_list)} 檔)",
                    key="btn_view_neu",
                    type="primary" if act_v == "neu" else "secondary",
                    width="stretch"
                ):
                    st.session_state.active_view = "neu"
                    st.rerun()

        # --- Row 3 & Row 4: 精悍 32px 快篩晶片列 (含 20~60元子母單專武與破底翻強攻) ＋ 完美比例「搜尋框＋✕ 清除＋三顆下載 CSV 鈕」 ---
        fc1, fc2, fc3, fc4, fc5, fc6, fc7 = st.columns(7)
        with fc1:
            only_daytrade = st.checkbox("⚡ 當沖/雙棲獵靶", value=False, help="篩選『☯️ 波段當沖雙棲』與『⚡ 當沖高周轉獵靶』(5日平均振幅≥3.2%且具日內T+0空間)")
        with fc2:
            only_sub_mother = st.checkbox("🎯 20~60元子母單", value=False, help="【v12.2新增】篩選股價20~60元、五檔流動性充沛且適合15萬額度買進3~6張執行『先鋒單鎖利+收割單抱紫線』之子母單專武")
        with fc3:
            only_high_score = st.checkbox("🔥 高分 ≥ 85分", value=False, help="篩選推薦分數 ≥ 85 分之 A 級強勢標的")
        with fc4:
            only_breakout = st.checkbox("👑 破繭/破底翻/凹量", value=False, help="篩選大底破繭首根起漲、主流破底翻強攻、底部糾結蓄勢待發、謝氏凹洞量洗盤止穩")
        with fc5:
            only_probe = st.checkbox("🐸 溫水/換手承接", value=False, help="篩選雷老闆大戶溫水煮青蛙壓價吃貨、洗盤後大戶換手承接")
        with fc6:
            only_inst_lock = st.checkbox("💎 法人波段連買", value=False, help="篩選外資或投信連續買超 ≥ 3 日之真波段鎖碼股")
        with fc7:
            hide_etf = st.checkbox("🚫 排除 ETF/ETN", value=False, help="一鍵隱藏 00/02 開頭之 ETF 與 ETN，僅顯示純個股（不影響下方完整 CSV 匯出）")

        if current_cache["type"] == "split":
            s_in_col, s_clr_col, dl_c1, dl_c2, dl_c3 = st.columns([1.55, 0.68, 1.05, 1.05, 1.05])
            with s_in_col:
                search_kw = st.text_input(
                    "🔍 搜尋股票",
                    key="filter_search_kw",
                    placeholder="🔍 輸入代碼、名稱、破繭、溫水...",
                    label_visibility="collapsed"
                )
            with s_clr_col:
                st.button("✕ 清除", key="btn_clear_search", on_click=clear_search_kw, help="清除搜尋文字", width="stretch")
            with dl_c1:
                if not df_buy_full.empty:
                    st.download_button(
                        label=f"📥 下載買進 CSV ({len(df_buy_full)})",
                        data=df_buy_full.to_csv(index=True).encode('utf-8-sig'),
                        file_name=f"推薦買進_{safe_date}.csv",
                        mime="text/csv",
                        key="dl_top_buy",
                        width="stretch"
                    )
            with dl_c2:
                if not df_sell_full.empty:
                    st.download_button(
                        label=f"📥 下載警戒 CSV ({len(df_sell_full)})",
                        data=df_sell_full.to_csv(index=True).encode('utf-8-sig'),
                        file_name=f"警戒賣出_{safe_date}.csv",
                        mime="text/csv",
                        key="dl_top_sell",
                        width="stretch"
                    )
            with dl_c3:
                if not df_neu_full.empty:
                    st.download_button(
                        label=f"📥 下載觀望 CSV ({len(df_neu_full)})",
                        data=df_neu_full.to_csv(index=True).encode('utf-8-sig'),
                        file_name=f"觀望整理_{safe_date}.csv",
                        mime="text/csv",
                        key="dl_top_neu",
                        width="stretch"
                    )
        else:
            s_in_col, s_clr_col, dl_single_col = st.columns([2.4, 0.72, 1.8])
            with s_in_col:
                search_kw = st.text_input(
                    "🔍 搜尋股票",
                    key="filter_search_kw",
                    placeholder="🔍 輸入代碼、名稱、破繭、溫水...",
                    label_visibility="collapsed"
                )
            with s_clr_col:
                st.button("✕ 清除", key="btn_clear_search", on_click=clear_search_kw, help="清除搜尋文字", width="stretch")
            with dl_single_col:
                if not df_single_full.empty:
                    st.download_button(
                        label=f"📥 下載完整紀錄 CSV ({len(df_single_full)})",
                        data=df_single_full.to_csv(index=True).encode('utf-8-sig'),
                        file_name=f"{scan_mode.split('：')[0]}_完整紀錄_{safe_date}.csv",
                        mime="text/csv",
                        key="dl_top_single",
                        width="stretch"
                    )

        # --- Row 5: 100% 全寬度報表渲染 ---
        def render_war_room_table(df_source, title_label, empty_msg):
            if df_source.empty:
                st.info(empty_msg)
                return
            df_filtered = apply_quick_filters(df_source, search_kw, hide_etf, only_high_score, only_breakout, only_probe, only_inst_lock, only_daytrade, only_sub_mother)
            st.markdown(
                f"<div class='table-header-bar'>"
                f"<div><b style='color:#FFFFFF; font-size:0.98rem;'>{title_label}</b></div>"
                f"<div>篩選後共 <b style='color:#00F0FF; font-size:0.96rem;'>{len(df_filtered)} 檔</b>（原始 {len(df_source)} 檔 ｜ 預設依 <code style='color:#D4AF37;'>推薦分數</code> 排序，點擊任一欄標題可自由升降冪排序）</div>"
                f"</div>",
                unsafe_allow_html=True
            )
            if df_filtered.empty:
                st.warning("🔍 目前篩選條件下無符合標的，請點擊搜尋框旁「✕ 清除」或放寬快篩勾選。")
                return
            cols_to_show = list(dict.fromkeys([c for c in screen_full_cols if c in df_filtered.columns]))
            df_display = df_filtered[cols_to_show].copy()
            if not df_display.index.is_unique:
                df_display = df_display[~df_display.index.duplicated(keep='first')]
            if not df_display.columns.is_unique:
                df_display = df_display.loc[:, ~df_display.columns.duplicated(keep='first')]
            styled_df = df_display.style.format(format_dict).apply(highlight_signals, axis=1)
            st.dataframe(styled_df, width="stretch", height=640)

        if current_cache["type"] == "single":
            render_war_room_table(
                df_single_full,
                f"📋 {scan_mode.split('：')[0]} 掃描結果",
                "目前清單尚無掃描資料。"
            )
        else:
            if st.session_state.active_view == "buy":
                render_war_room_table(
                    df_buy_full,
                    "🚀 今日強勢買進與續抱清單",
                    "今日尚無強勢買進股票紀錄。"
                )
            elif st.session_state.active_view == "sell":
                render_war_room_table(
                    df_sell_full,
                    "🛡️ 今日風控警戒與停損賣出清單（實質觸發黑K吞噬、跌破趨勢或負分之標的）",
                    "🟢 今日無觸發實質出貨或破線賣出訊號之標的！"
                )
            else:
                render_war_room_table(
                    df_neu_full,
                    "⏳ 今日無明顯型態／觀望整理清單（推薦分數 = 0）",
                    "目前無觀望整理標的。"
                )

        if current_cache.get("failed_logs"):
            with st.expander(f"ℹ️ 檢視略過之無資料或未滿 20 日新股/ETN 明細 (共 {len(current_cache['failed_logs'])} 檔)", expanded=False):
                st.dataframe(pd.DataFrame(current_cache['failed_logs']), width="stretch")
    else:
        st.warning("⚠️ 目前此模式尚無掃描紀錄，請點擊左側邊欄的「🚀 開始全新批次掃描」按鈕來產生戰情室報表。")

# ==========================================
# TAB 2: 🔥 系統強大之處 (四大護城河與架構優勢)
# ==========================================
with tab_strengths:
    st.markdown("""
    <div class="feature-card" style="border-top-color: #D4AF37;">
        <h3>⚡ 護城河一：NumPy 1D 零拷貝極速渦輪、官方雙核智慧直連 ＆ v12.3.2 皇冠區四大淨化條款 (v11.7 ~ v12.3.2 核心)</h3>
        <p style="color: #FFFFFF; line-height: 1.65; font-size: 0.96rem;">
            傳統開源選股程式掃描台股全市場 2,158 檔往往需耗時 15～25 分鐘，且常因 Yahoo Finance 漏抓最新 K 棒或 FinMind 限流而失真。Kaiser v12.3.2 從底層徹底重構四大效能引擎與皇冠區防呆濾網（含停牌舊行情自動歸零、高乖離/禁當沖封頂 85 分、跌破 POC 反壓與當日法人轉賣封頂、以及在手庫存收站 POC 鐵底跨日 T 優先瘦身指引）：
        </p>
        <ul style="color: #CBD5E1; line-height: 1.7; font-size: 0.94rem;">
            <li><b style="color:#D4AF37;">NumPy 1D 陣列化與 <code>latest_only</code> 極速通道</b>：保留完整 400 天歷史 K 線計算均線、20日 MVWAP、60日套牢 AVWAP 與近 40 日箱型，但將逐列 <code>.iloc</code> 全面改寫為 NumPy 1D 零拷貝陣列，單檔純 CPU 運算由 <code>4,400 ms</code> 驟降至 <code>&lt; 45 ms</code>（<b>純運算提速逾 100 倍</b>，且與全序列模式 100.00% 零誤差對齊）。</li>
            <li><b style="color:#00F0FF;">上市 <code>.TW</code> ／ 上櫃 <code>.TWO</code> 智慧直連路由</b>：開局先預載證交所 (TWSE) 與櫃買中心 (TPEx) 官方收盤大表，自動識別市場別，徹底消除全市場 850 檔上櫃股先拿 <code>.TW</code> 撞牆失敗 3 次（省下逾 2,550 次無效跨國請求）之延遲。</li>
            <li><b style="color:#D4AF37;">官方雙核自動補齊最新日 K 棒</b>：當 Yahoo Finance 尚未更新當日收盤 K 棒時，自動以 TWSE/TPEx 官方收盤價量無縫補齊（標註 <code>Yahoo+官方雙核校正</code>），確保 15:30 後掃描永遠是當日最新行情。</li>
            <li><b style="color:#00F0FF;">近 5 日官方三大法人大表批次預載</b>：開局單次預載最近 5 個交易日之證交所 <code>T86</code> 與櫃買 <code>3itrade</code> 法人大表並加上執行緒安全快取鎖，不需消耗單檔 API 配額即可為全市場 2,158 檔注入完整 5 日外資與投信買賣超序列。</li>
        </ul>
    </div>

    <div class="feature-card" style="border-top-color: #8A2BE2;">
        <h3>🐸 護城河二：雷老闆大戶前期三大探針 — 專抓「起漲前溫水吸籌」與「過濾假外資隔日沖」 (v11.9 核心)</h3>
        <p style="color: #FFFFFF; line-height: 1.65; font-size: 0.96rem;">
            散戶最怕「看到長紅去追結果隔天被隔日沖倒貨」，或「大戶默默吃貨時完全沒發現」。系統內建三大籌碼顯微鏡欄位（<code>大戶前期探針</code> 與 <code>籌碼純度與連買</code>）：
        </p>
        <ul style="color: #CBD5E1; line-height: 1.7; font-size: 0.94rem;">
            <li><b style="color:#00F0FF;">🐸 模組 A【大戶溫水煮青蛙吃貨探針 (<code>Stealth_Accumulation</code>)】</b>：自動掃描近 5 日有 <code>&ge; 3 天</code> 單日漲跌幅壓在 <code>-1.5% ~ +3.5%</code> 之間（刻意不拉漲停驚動市場）、收盤守穩 20 日 MVWAP 大戶成本線與季線之上、且 5 日三大法人累積買超 <code>&ge; 300 張</code>（或連買 <code>&ge; 3 日</code>）之標的，直接賦予 <b>88～98 分高分</b>保送黃金買進池！</li>
            <li><b style="color:#D4AF37;">🕵️ 模組 B【籌碼純度與假外資隔日沖濾網 (<code>Inst_Purity_Filter</code>)】</b>：當個股單日急拉漲停或大漲 <code>&ge; 6.5%</code> 且外資單日大買，但前 4 日外資合計為賣超/零買盤且無投信連買護航時，自動識破並標記 <code>⚠️ 疑似隔日沖外資點火</code>，<b>強制扣 25 分並封頂 85 分踢出 TOP 3</b>，保護實戰資金不當隔日沖提款機！反之，外資或投信近 5 日買超 <code>&ge; 4 天</code> 則標記 <code>💎 真波段連買鎖碼 (+15分)</code>。</li>
            <li><b style="color:#00F0FF;">🦅 模組 C【大戶接手隔日沖浮額訊號 (<code>DayTrade_Washout_Takeover</code>)】</b>：針對前 1～3 日曾帶量急漲、隨後 1～2 日量縮拉回（洗掉隔日沖浮額）但守住紅 K 低點與 20 日 MVWAP，且當日外資或投信回頭買超承接之標的，精準標記 <code>🦅 大戶換手承接 (洗盤結束 +20分)</code>，鎖定隔日 B-1 軌右側伏擊買點！</li>
        </ul>
    </div>

    <div class="feature-card" style="border-top-color: #00F0FF;">
        <h3>🔥 護城河三：謝佳穎主控盤量價心法 ＆ 自動股性定錨引擎 (v11.5 ~ v11.6 核心)</h3>
        <ul style="color: #CBD5E1; line-height: 1.7; font-size: 0.94rem;">
            <li><b style="color:#D4AF37;">依股性分級主控攻擊量門檻 (<code>1.20x</code> vs <code>1.382x</code>)</b>：系統自動將全市場股票定錨為三大股性——<code>⚓ 穩健大航母 (CARRIER)</code> 要求攻擊量 <code>&ge; 1.20x</code> 5日均量；<code>🎯 精密轉折部隊 (PIVOT)</code> 與 <code>🐎 波動烈馬 (VOLATILE)</code> 嚴格要求黃金分割攻擊量 <code>&ge; 1.382x</code> 5日均量。</li>
            <li><b style="color:#00F0FF;">0.618 右峰量縮背離 vs 良性換手過峰豁免權</b>：挑戰 20 日左峰天量前高時，若右峰量 <code>&lt; 0.618 左峰量</code> 判定為無量撞頂封頂 65 分；但若右峰量 <code>&ge; 0.618 左峰量</code>、無長上影線且法人 5 日鎖碼為正，啟動「良性換手過峰豁免權」，滿分保送 TOP 3！</li>
            <li><b style="color:#D4AF37;">🐊 謝氏日 K 級凹洞量洗盤止穩 (<code>+25 分</code>)</b>：突破後拉回守穩季線與 20日 MVWAP，且成交量急縮至 5日均量 <code>&le; 55%</code> 並收紅或留長下影線，自動加 25 分並推入 B-1 軌伏擊池。</li>
        </ul>
    </div>

    <div class="feature-card" style="border-top-color: #D4AF37;">
        <h3>👑 護城河四：林家洋大底破繭、底部糾結蓄勢 ＆ 四大砲灰防線 (v11.0 ~ v11.8 核心)</h3>
        <ul style="color: #CBD5E1; line-height: 1.7; font-size: 0.94rem;">
            <li><b style="color:#D4AF37;">👑 大底破繭 (長期整理突破) ＆ 🌱 底部糾結蓄勢 (準備突破)</b>：自動發掘 30～40 日橫盤收斂（振幅 <code>&le; 24%</code>）、均線糾結（<code>&le; 4.5%</code>）後首根帶量突破箱頂之起漲股（130～155 分），以及兵臨箱頂頸線城下、法人悄悄鎖碼之準突破好股（95～115 分）。</li>
            <li><b style="color:#00F0FF;">台泥/合庫金條款（告別高箱型老牛追高）</b>：無攻擊量之「主升段多頭排列」或位處 40 日箱型高檔（<code>&ge; 78%</code>）卻未帶量突破前高之老牛，強制封頂 <b>82 分</b>歸入持股續抱區，嚴禁混入 TOP 3 新買進池。</li>
            <li><b style="color:#D4AF37;">緯創箱型中軸條款 ＆ 精成科整數大關緩衝</b>：落入 40 日箱型中軸無險可守區（<code>35% ~ 65%</code>）扣 15 分；由下往上逼近 <code>100 / 200 / 500 / 1000 元</code> 整數大關前 <code>&le; 4.0%</code> 扣 15 分並強制標註「嚴禁早盤追高，限回測支撐掛單」。</li>
            <li><b style="color:#707A8A;">博大流動性否決條款 ＆ 萬海三維冤魂套牢隔離</b>：中小型股 5日均量 <code>&lt; 1,500 張</code> 或日均成交額 <code>&lt; 1.5 億元</code> 直接一票否決歸零；同時跌破季線、60日套牢 AVWAP 與 20日 MVWAP 之重度套牢股嚴格隔離。</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)

# ==========================================
# TAB 3: 📖 善用指南與戰術手冊 (How to Use & Manual)
# ==========================================
with tab_manual:
    st.markdown("""
    <div class="feature-card" style="border-top-color: #00F0FF;">
        <h3>🚀 一、 如何發揮本系統最大威力？（每日黃金三步 SOP）</h3>
        <ol style="color: #FFFFFF; line-height: 1.75; font-size: 0.96rem;">
            <li><b style="color:#D4AF37;">步驟 1｜掌握盤後兩大黃金掃描時點</b>：
                <ul style="color:#CBD5E1;">
                    <li><b>15:30 後（初篩定錨）</b>：證交所與櫃買中心已結算當日收盤價與外資/投信買賣超流量，可執行全市場極速掃描（約 1.5～3 分鐘）搶先掌握當日型態與三大法人動向。</li>
                    <li><b>17:00 後（完整定錨）</b>：外資持股總數與持股比率更新完畢，此時掃描並點擊篩選區內的「<b>下載買進 / 警戒 / 觀望 CSV</b>」按鈕，即可取得最完整的 32 欄戰情資料。</li>
                </ul>
            </li>
            <li><b style="color:#00F0FF;">步驟 2｜善用戰情室「5 大快篩晶片與搜尋框」3 秒鎖定明日 TOP 3</b>：
                <ul style="color:#CBD5E1;">
                    <li><b>抓第一根起漲與埋伏好股</b>：勾選 <code>🔥 高分 &ge; 85分</code> ＋ <code>👑 破繭/糾結/凹量</code> 或 <code>🐸 溫水/換手承接</code>，立即過濾出基期最低、大戶正在吸籌或剛破繭的精銳標的。</li>
                    <li><b>嚴格避開隔日沖與追高陷阱</b>：檢查 <code>籌碼純度與連買</code> 欄位，凡標示 <code>⚠️ 疑似隔日沖外資點火</code> 或 <code>整數關卡狀態</code> 標示 <code>⚠️ 逼近百元大關</code> 者，絕不於次日早盤追高！</li>
                </ul>
            </li>
            <li><b style="color:#D4AF37;">步驟 3｜次日盤中「09:15 開盤八法冷卻鎖」與雙軌掛單執行</b>：
                <ul style="color:#CBD5E1;">
                    <li><b>09:00 ～ 09:15 觀察期</b>：開盤前 15 分鐘優先觀察大盤與個股是否守穩當日 <b>VWAP（成交量加權均價線）</b>，避開早盤隔日沖倒貨亂流。</li>
                    <li><b>🚀 軌道 A（波段推進）</b>：適用 <code>⚓ 穩健大航母 (CARRIER)</code> 或 <code>👑 大底破繭</code> 標的，09:15 後確認站穩當日 VWAP 水上順勢試單，沿 5MA 續抱波段。</li>
                    <li><b>🛡️ 軌道 B / B-1（轉折伏擊與凹洞量）</b>：適用 <code>🎯 精密轉折部隊 (PIVOT)</code>、<code>🐊 凹洞量洗盤止穩</code> 與 <code>🦅 大戶換手承接</code> 標的，嚴禁早盤追高！耐心等待 09:30～10:15 量縮回測支撐不破、重新站回當日 VWAP 時右側伏擊。</li>
                    <li><b>🔄 在手良駒做 T 與微摸魚鎖利</b>：在手良駒若早盤急殺跌破 VWAP 後縮量重新站回 VWAP，可買進子單做 T 賺取價差降成本；轉折股若早盤衝高浮盈達 <code>+1.2% ~ +1.5%</code> 無力續攻，可先執行微摸魚鎖利落袋。</li>
                </ul>
            </li>
        </ol>
    </div>

    <div class="feature-card" style="border-top-color: #D4AF37;">
        <h3>🎯 二、 核心型態與大戶探針速查表</h3>
        <table style="width: 100%; border-collapse: collapse; font-size: 0.92rem; margin-top: 8px; background: #0A0E1A;">
            <thead>
                <tr style="background: linear-gradient(180deg, #1A2342 0%, #0F162B 100%); color: #D4AF37; text-align: left;">
                    <th style="padding: 10px; border: 1px solid #24304D;">標籤名稱</th>
                    <th style="padding: 10px; border: 1px solid #24304D;">量化觸發條件</th>
                    <th style="padding: 10px; border: 1px solid #24304D;">實戰操作策略</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #D4AF37; font-weight: bold;">👑 大底破繭 (長期整理突破)</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">30~40日箱型收斂(&le;24%)、月季線糾結(&le;4.5%)後首根帶量突破箱頂</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">期望值最高之第一根起漲點，次日站穩 VWAP 優先佈局 (軌道 A)</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #00F0FF; font-weight: bold;">🌱 底部糾結蓄勢 (準備突破)</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">近25日箱型極度收斂(&le;15%)、均線糾結(&le;3.8%)、法人鎖碼且距箱頂頸線 &le;3%</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">突破前夕埋伏池，設好頸線突破價位警示或低接卡位</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #00F0FF; font-weight: bold;">🐸 大戶溫水吃貨</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">近5日 &ge;3天漲幅壓在 -1.5%~+3.5% 不驚動散戶，守穩 MVWAP 且法人累積買超 &ge;300張</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">大戶底倉吸籌完畢前兆，逢盤中回測 MVWAP 支撐分批低接</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #00F0FF; font-weight: bold;">🦅 大戶換手承接</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">前1~3日急漲後量縮拉回守住紅K低點與 MVWAP，且今日外資/投信回頭買超接走浮額</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">隔日沖洗盤結束之 B-1 黃金買點，次日站穩 VWAP 右側進場</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #D4AF37; font-weight: bold;">🐊 謝氏凹洞量洗盤止穩</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">突破後拉回守穩季線與 MVWAP，成交量急縮至 5日均量 &le;55% 且收紅/留腳</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">洗盤浮額見底訊號 (+25分)，09:30~10:15 確認止穩承接</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #D4AF37; font-weight: bold;">☯️ 波段當沖雙棲</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">推薦分數 &ge;75、5日均量 &ge;2,500張、5日平均振幅 &ge;3.2% (或今日 &ge;3.5%) 且尾盤強勢</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">波段與當沖雙棲首選！09:15站穩紫線VWAP買2張（先鋒跳2~4檔鎖利+收割抱紫線）</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #00F0FF; font-weight: bold;">⚡ 當沖高周轉獵靶</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">5日均幅 &ge;3.5% (或今日 &ge;3.8%)、放量 &ge;1.20x 且流動性充沛（含高箱型波段封頂股）</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">不留倉過夜！專供盤中突破或回測守穩紫線 VWAP 日內 T+0 賺取日薪價差，13:20 必平</td>
                </tr>
                <tr>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #C084FC; font-weight: bold;">⚠️ 疑似隔日沖外資點火</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #FFFFFF;">單日急漲 &ge;6.5% 外資暴買，但前4日外資賣超/無買盤且無投信波段保護</td>
                    <td style="padding: 9px; border: 1px solid #202A44; color: #CBD5E1;">強制封頂 85 分踢出 TOP 3！次日早盤嚴禁追高，防隔日沖倒貨</td>
                </tr>
            </tbody>
        </table>
    </div>
    """, unsafe_allow_html=True)

# ==========================================
# TAB 4: ⚖️ 免責聲明與版本日誌 (Disclaimer & Changelog)
# ==========================================
with tab_disclaimer:
    st.markdown("""
    <div class="feature-card" style="border-top-color: #94A3B8;">
        <h3>⚖️ 開源專案免責聲明與投資風險預告書 (Legal & Investment Risk Disclaimer)</h3>
        <p style="color: #FFFFFF; line-height: 1.7; font-size: 0.95rem;">
            歡迎使用 <b>Kaiser 全市場掃描雷達 (<code>kaiser_stock_app</code>)</b>。在使用本開源軟體、原始碼、量化指標與產出之任何報表前，請您務必詳閱並同意以下聲明：
        </p>
        <ol style="color: #CBD5E1; line-height: 1.75; font-size: 0.93rem;">
            <li><b style="color:#D4AF37;">非證券投資顧問與非勸誘買賣聲明</b>：本專案為基於 Python 與統計量化模型開發之<b>開源技術研究與教育學習工具</b>，所有顯示之「推薦分數」、「最新形態」、「大戶前期探針」、「進場策略指引」及相關分類，均為歷史價量與公開籌碼數據經由客觀數學公式運算後之自動化統計結果，<b>絕不構成任何形式之證券投資顧問建議、個股買賣招攬、要約或獲利保證</b>。</li>
            <li><b style="color:#D4AF37;">第三方公開資料源之延遲與誤差風險</b>：本系統所引用之行情與籌碼數據取自台灣證券交易所 (TWSE)、證券櫃檯買賣中心 (TPEx)、Yahoo Finance 及 FinMind 等第三方公開介面。當上述外部資料源發生網路中斷、API 限流、延遲更新、除權息未還原或資料異常時，系統運算結果可能產生偏差。使用者於實盤決策前，應以證券商看盤軟體與交易所官方公告之最終數據為準。</li>
            <li><b style="color:#D4AF37;">歷史回測與模型侷限性</b>：量化模型係根據過往市場統計規律設計（包含主控盤量價、箱型位階、溫水吸籌與隔日沖濾網等），惟金融市場受總體經濟、突發地緣政治、產業政策與流動性變化影響極大，<b>過去之統計勝率與歷史表現絕不代表未來之必然結果</b>。</li>
            <li><b style="color:#D4AF37;">自負盈虧與嚴格風控義務</b>：股市投資具有高度風險，可能導致本金之部分或全部損失。任何依據本軟體資訊所進行之實盤交易行為，其投資風險與最終盈虧均由使用者本人 100% 自行承擔，專案作者與貢獻者概不負任何法律或財務賠償責任。請務必建立個人停損紀律，量力而為。</li>
        </ol>
    </div>

    <div class="feature-card" style="border-top-color: #D4AF37;">
        <h3>📜 系統版本演進日誌 (Changelog v10.0 ~ v12.3.2)</h3>
        <ul style="color: #CBD5E1; line-height: 1.75; font-size: 0.93rem;">
            <li><b style="color:#D4AF37;">👑 v12.3.2 修正案A皇冠區淨化條款・停牌歸零與當日法人轉賣封頂開源旗艦版 (2026-11-13)</b>：
                <ul>
                    <li><b>條款 ①【4174 浩鼎條款 — 停牌/非當日最新行情自動歸零移入觀望】</b>：自動比對批次最新交易基準日 (<code>market_latest_date</code>)，凡個股行情日期落後 1～5 天（當日停牌或未更新），推薦分數強制歸零 (<code>0分</code>)、標記 <code>⏸️ 停牌/非當日行情</code> 並自動移回觀望清單。</li>
                    <li><b>條款 ②【8089 康全電訊 / 4720 德淵條款 — 極端高乖離 &ge;35% 強制封頂降級】</b>：季線正乖離 <code>&ge;35.0%</code> 之極端高空過熱股強制封頂 <code>&le; 85 分</code>，徹底踢出 155 分皇冠區。</li>
                    <li><b>條款 ③【3029 零壹 / 友達條款 — 當日法人實質轉賣 &le;-500 張封頂退出滿分區】</b>：當日外資＋投信合計賣超 <code>&le;-500 張</code>（且投信未買超 <code>&ge;100張</code>），即使 5 日累計仍為正數，強制標註 <code>⚠️ 當日法人逢高調節 (-15分)</code> 並封頂 <code>&le;120分</code>；同時優化買進榜同分排序優先序（優先排入 <code>🎯 20~60元子母單專武</code>）。全量通過 42 項自動化單元測試！</li>
                </ul>
            </li>
            <li><b style="color:#00F0FF;">🛡️ v12.3.1 殭屍股過濾与正負號淨化版 (2026-11-12)</b>：
                <ul>
                    <li>新增 5 日 K 棒新鮮度硬鎖（剔除 2867 三商壽、2456 奇力新等下市/長期停牌股）並根治 <code>+-</code> 雙重正負號顯示。</li>
                </ul>
            </li>
            <li><b style="color:#D4AF37;">🔄 v12.3 守護季線下雙向做 T 活水・破底翻溫和分流與 18 萬動態張數旗艦版 (2026-11-10)</b>：
                <ul>
                    <li><b>3702 大聯大雙向做 T 條款</b>：完整守護季線下轉折做 T 活水（正名為 <code>🔄 季線下轉折 (雙向做T活水)</code>），並在進場指引同時提供「順向低接日K重心 POC」與「反向高拋 MVWAP 先賣母單、急殺接回」雙向錨點。</li>
                    <li><b>破底翻位階溫和分流 ＆ 18 萬動態張數</b>：放寬核心 ETF/權值破底翻門檻防漏接（3042 晶技、0050/0052），將季線下彎之破底翻溫和封頂於 <code>118 分</code>；依單筆 18 萬額度動態計算建議買進張數，並根治 PyArrow <code>ArrowInvalid</code> 序列化錯誤。</li>
                </ul>
            </li>
            <li><b style="color:#00F0FF;">🔥 v12.2 主流破底翻強攻・20~60 元子母單專武與日 K 重心 POC 定錨旗艦版 (2026-11-09)</b>：
                <ul>
                    <li>新增「<code>🔥 破底翻強攻 (主流轉折起漲)</code>」型態、惜售鎖漲停豁免、大盤暴漲日吸星大法牛皮股 78 分封頂、108 檔冷門主題 ETF 強制歸零防污染，以及第 7 顆快篩晶片「<code>🎯 20~60元子母單專武</code>」。</li>
                </ul>
            </li>

            <li><b style="color:#00F0FF;">⚡ v12.1 北極星雙輪驅動・波段當沖雙棲探針旗艦版 (2026-11-06)</b>：
                <ul>
                    <li>新增向量化 <code>5日平均振幅% (ATR_5D_Pct)</code>、<code>當日振幅% (Intraday_Range_Pct)</code> 與 <code>⚡ 北極星當沖與雙棲適性探針 (DayTrade_Suitability_Probe)</code>，將匯出與戰情室報表由 32 欄擴充為 <b>34 欄</b>。</li>
                    <li>自動識別四大實戰模式：<code>☯️ 波段當沖雙棲</code>（攻守兼備）、<code>⚡ 當沖高周轉獵靶</code>（高箱型封頂股日內活水再利用）、<code>🛡️ 良駒波段+做T池</code>（破底翻做T降成本）與 <code>🌊 波段溫水潛伏</code>。</li>
                    <li>快篩列升級為 6 顆高奢晶片，新增「<code>⚡ 當沖/雙棲獵靶</code>」一鍵過濾，並於進場策略指引自動鑲嵌「09:15 站穩紫線 VWAP 1+1 子母雙單戰術」。</li>
                </ul>
            </li>
            <li><b style="color:#D4AF37;">👑 v12.0 深藍黑金與銀光高奢旗艦版 (2026-11-06)</b>：
                <ul>
                    <li>導入深藍、黑藍、靛藍基底與金銀雙金屬相映美學：置頂大橫幅採用「黑藍 ➔ 深海軍藍 ➔ 午夜靛藍 ➔ 暗奢金」118° 流動漸層底色，配 2.5px 亮金外框與金色左冠條。</li>
                    <li>左側邊欄開始掃描按鈕升級為立體金銀雙光漸層（香檳高光配深藍底），點亮操作核心。</li>
                    <li>釋放四格情報列與第二層三大清單切換按鈕之呼吸間距 (<code>margin-bottom: 16px</code>)，消除視覺擠壓感。</li>
                </ul>
            </li>
            <li><b style="color:#00F0FF;">🐸 v11.9 溫水獵手與大戶前期探針旗艦版 (2026-11-04)</b>：
                <ul>
                    <li>新增雷老闆大戶前期三大探針：模組 A「🐸 大戶溫水煮青蛙吃貨」、模組 B「🕵️ 籌碼純度與假外資隔日沖濾網（單日急拉假外資強制封頂 85 分）」、模組 C「🦅 大戶換手承接洗盤訊號」。</li>
                    <li>升級 <code>scan_orchestrator.py</code> 開局批次預載近 5 日 TWSE/TPEx 官方三大法人買賣超大表，100% 免除單檔 API 額度消耗。</li>
                </ul>
            </li>
            <li><b style="color:#D4AF37;">🌱 v11.8 破繭獵手與告別追高旗艦版 (2026-11-03)</b>：
                <ul>
                    <li>解封「👑 大底破繭 (長期整理突破)」250 日套牢牆死鎖、新增「🌱 底部糾結蓄勢 (準備突破)」偵測引擎，並導入「台泥/合庫金條款（無攻擊量或高箱型 &ge;78% 老牛強制封頂 82 分歸入續抱區）」。</li>
                </ul>
            </li>
            <li><b style="color:#00F0FF;">⚡ v11.7 極速渦輪引擎旗艦版 (2026-11-02)</b>：
                <ul>
                    <li>底層全面改採 NumPy 1D 零拷貝陣列與 <code>latest_only</code> 通道（純 CPU 提速 100 倍），搭配上市 <code>.TW</code> / 上櫃 <code>.TWO</code> 官方大表智慧直連路由與 FinMind HTTP 402/429 真熔斷修復。</li>
                </ul>
            </li>
            <li><b style="color:#94A3B8;">🛡️ v11.6 防隔日沖封頂與逆風良駒加權版 (2026-10-30)</b>：新增佳世達/智原高乖離漲停防隔日沖封頂 85 分條款、遠傳/統一逆風低乖離避風港 +20 分加權、微星/0050 良駒站回 VWAP 做 T 與晶技微摸魚鎖利指引。</li>
            <li><b style="color:#94A3B8;">🔥 v11.5 謝佳穎主控盤量價旗艦版 (2026-10-22)</b>：導入分級主控攻擊量門檻 (<code>1.20x</code> / <code>1.382x</code>)、0.618 右峰量縮背離、良性換手過峰豁免權與日 K 級「🐊 凹洞量洗盤止穩 (+25分)」。</li>
            <li><b style="color:#94A3B8;">📦 v11.0 ~ v11.4 四大砲灰防線與雙核校正版 (2026-10-15)</b>：導入近 40 日箱型位階因子（緯創條款）、重大整數關卡緩衝（精成科條款）、法人 5 日實質鎖碼權重與大盤相對強度 (RS) 探針。</li>
        </ul>
    </div>
    """, unsafe_allow_html=True)
