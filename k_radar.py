import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import zoneinfo
import json
import os
import time
import random

from concurrent.futures import ThreadPoolExecutor, as_completed
from analysis_engine import LinJiaYangEngine
from scan_orchestrator import TaiwanStockDataFetcher

# ==========================================
# 1. 系統設定與存檔設定
# ==========================================
st.set_page_config(page_title="Kaiser 量化交易系統 - 全市場雷達 (v11.9 溫水獵手・大戶前期探針與破繭旗艦版)", layout="wide")

CONFIG_FILE = "user_settings.json"
CACHE_FILES = {
    "模式 A：自訂關注清單": "cache_mode_a.csv",
    "模式 B：台灣50成分股掃描": "cache_mode_b.csv",
    "模式 C：全市場掃描 (⚠️ 高耗時)": "cache_mode_c.csv",
    "模式 D：上傳 CSV 檔案": "cache_mode_d.csv"
}

META_FILES = {
    "模式 A：自訂關注清單": "cache_mode_a_meta.json",
    "模式 B：台灣50成分股掃描": "cache_mode_b_meta.json",
    "模式 C：全市場掃描 (⚠️ 高耗時)": "cache_mode_c_meta.json",
    "模式 D：上傳 CSV 檔案": "cache_mode_d_meta.json"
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
        except: pass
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

def get_formatted_signal(score, signal, above_ma60):
    # 🌟 v11.8 破繭獵手語意嚴格同步：杜絕無攻擊量之『主升段多頭排列』因高分被偽裝為『🚀 順勢強攻』，並新增『🌱 底部糾結蓄勢』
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
    elif signal == '弱勢反彈 (空頭壓制)' or (0 < score < 75 and not above_ma60):
        return "⏳ 弱勢反彈 (空頭壓制)"
    else:
        return "➖ 無明顯型態"

# ==========================================
# 2. 注入自訂 CSS
# ==========================================
custom_css = """
<style>
.stApp {
    background-color: #0B1120;
    color: #FFFFFF !important;
}

h1, h2, h3, h4, h5, h6 {
    color: #FB923C !important;
    font-weight: bold !important;
}
h1 {
    font-size: 2.2rem !important;
}

section[data-testid="stSidebar"] {
    background-color: #0f172a !important;
}
section[data-testid="stSidebar"] * {
    color: #FFFFFF !important;
}

div[data-testid="stExpander"], 
div[data-testid="stExpander"] details {
    background-color: #0f172a !important;
    border: 2px solid #334155 !important;
    border-radius: 8px !important;
}
div[data-testid="stExpander"] details:hover {
    border-color: #EA580C !important;
}
div[data-testid="stExpander"] summary {
    background-color: #1e293b !important;
    color: #FB923C !important;
    font-size: 1.15rem !important;
    font-weight: bold !important;
    padding: 10px 14px !important;
    border-radius: 6px !important;
}
div[data-testid="stExpander"] summary p {
    color: #FB923C !important;
    font-size: 1.15rem !important;
    font-weight: bold !important;
}
div[data-testid="stExpander"] * {
    color: #FFFFFF !important;
}

section[data-testid="stSidebar"] div[data-testid="stExpander"],
section[data-testid="stSidebar"] div[data-testid="stExpander"] details {
    border: 1.2px solid #334155 !important;
    border-radius: 6px !important;
    margin-bottom: 8px !important;
}
section[data-testid="stSidebar"] div[data-testid="stExpander"] summary {
    background-color: #1e293b !important;
    color: #FB923C !important;
    font-size: 0.86rem !important;
    font-weight: 600 !important;
    padding: 6px 10px !important;
    border-radius: 5px !important;
}
section[data-testid="stSidebar"] div[data-testid="stExpander"] summary p {
    color: #FB923C !important;
    font-size: 0.86rem !important;
    font-weight: 600 !important;
    margin: 0 !important;
    line-height: 1.3 !important;
}
section[data-testid="stSidebar"] div[data-testid="stExpander"] div[data-testid="stMarkdownContainer"] {
    font-size: 0.82rem !important;
    line-height: 1.45 !important;
}

div[data-testid="stDataFrame"], div[data-testid="stTable"], table {
    background-color: #0f172a !important;
    color: #FFFFFF !important;
}

div.st-key-btn_run_scan > button,
section[data-testid="stSidebar"] div.st-key-btn_run_scan > button,
button[kind="primary"],
button[data-testid="stBaseButton-primary"] {
    background: linear-gradient(135deg, #FF6B00 0%, #EA580C 45%, #DC2626 100%) !important;
    color: #FFFFFF !important;
    border: 2px solid #FED7AA !important;
    border-radius: 12px !important;
    font-size: 1.28rem !important;
    font-weight: 900 !important;
    letter-spacing: 1px !important;
    min-height: 56px !important;
    padding: 14px 22px !important;
    margin-top: 8px !important;
    margin-bottom: 8px !important;
    box-shadow: 0 4px 20px rgba(234, 88, 12, 0.65), 0 0 16px rgba(255, 107, 0, 0.5) !important;
    transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1) !important;
    cursor: pointer !important;
}

div.st-key-btn_run_scan > button *,
section[data-testid="stSidebar"] div.st-key-btn_run_scan > button *,
button[kind="primary"] * {
    font-size: 1.28rem !important;
    font-weight: 900 !important;
    color: #FFFFFF !important;
    text-shadow: 0 1px 4px rgba(0, 0, 0, 0.5) !important;
    letter-spacing: 0.5px !important;
}

div.st-key-btn_run_scan > button:hover,
section[data-testid="stSidebar"] div.st-key-btn_run_scan > button:hover,
button[kind="primary"]:hover {
    background: linear-gradient(135deg, #FFA040 0%, #FF6B00 50%, #EA580C 100%) !important;
    border-color: #FFFFFF !important;
    transform: translateY(-2px) scale(1.02) !important;
    box-shadow: 0 8px 30px rgba(255, 107, 0, 0.85), 0 0 25px rgba(255, 122, 0, 0.7) !important;
}

div.st-key-btn_clear_cache > button,
section[data-testid="stSidebar"] div.st-key-btn_clear_cache > button,
button[kind="secondary"],
button[data-testid="stBaseButton-secondary"] {
    background: #1e293b !important;
    color: #94A3B8 !important;
    border: 1.5px solid #475569 !important;
    border-radius: 8px !important;
    font-size: 0.95rem !important;
    font-weight: 600 !important;
    min-height: 42px !important;
    padding: 8px 14px !important;
    margin-top: 4px !important;
    box-shadow: none !important;
    transition: all 0.2s ease-in-out !important;
    cursor: pointer !important;
}

div.st-key-btn_clear_cache > button:hover,
section[data-testid="stSidebar"] div.st-key-btn_clear_cache > button:hover,
button[kind="secondary"]:hover {
    background: #334155 !important;
    color: #F87171 !important;
    border-color: #EF4444 !important;
    box-shadow: 0 0 10px rgba(239, 68, 68, 0.25) !important;
}

div.st-key-btn_resume_scan > button,
section[data-testid="stSidebar"] div.st-key-btn_resume_scan > button {
    background: linear-gradient(135deg, #0284C7 0%, #0369A1 100%) !important;
    color: #FFFFFF !important;
    border: 1.5px solid #38BDF8 !important;
    border-radius: 10px !important;
    font-size: 1.05rem !important;
    font-weight: 700 !important;
    min-height: 48px !important;
    box-shadow: 0 0 12px rgba(2, 132, 199, 0.4) !important;
}

div[data-testid="stButton"] > button:not([kind="primary"]):not([kind="secondary"]),
div[data-testid="stDownloadButton"] > button {
    background-color: #EA580C !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: bold !important;
    font-size: 1rem !important;
}

section[data-testid="stSidebar"] div[data-testid="stCheckbox"] {
    background: linear-gradient(145deg, #1e293b 0%, #0f172a 100%) !important;
    border: 2.5px solid #22C55E !important;
    border-radius: 10px !important;
    padding: 12px 16px !important;
    margin-top: 6px !important;
    margin-bottom: 6px !important;
    box-shadow: 0 0 14px rgba(34, 197, 94, 0.35) !important;
    transition: all 0.25s ease-in-out !important;
    cursor: pointer !important;
}

section[data-testid="stSidebar"] div[data-testid="stCheckbox"] label span[data-baseweb="checkbox"] {
    transform: scale(1.45) !important;
    transform-origin: center center !important;
    margin-right: 12px !important;
    cursor: pointer !important;
}

section[data-testid="stSidebar"] div[data-testid="stCheckbox"] input[type="checkbox"] {
    width: 22px !important;
    height: 22px !important;
    cursor: pointer !important;
}

section[data-testid="stSidebar"] div[data-testid="stCheckbox"] label p {
    font-size: 1.12rem !important;
    font-weight: 800 !important;
    color: #FFFFFF !important;
    line-height: 1.4 !important;
    cursor: pointer !important;
}

div[data-testid="stDataFrame"] div[class*="StyledTableCellLabel"] {
    color: #FFFFFF !important;
}
</style>
"""
st.markdown(custom_css, unsafe_allow_html=True)

def highlight_signals(row):
    status = str(row['最新形態'])
    try: score = int(row['推薦分數'])
    except: score = 0
        
    if "大底破繭" in status: color = '#FACC15'
    elif "底部糾結蓄勢" in status: color = '#34D399'
    elif "順勢強攻" in status or "扭轉突破" in status: color = '#22D3EE'
    elif "主升段多頭排列" in status: color = '#A7F3D0'
    elif "多頭反轉" in status: color = '#4ADE80'
    elif "多頭蓄勢" in status: color = '#38BDF8'
    elif "跌破趨勢" in status: color = '#FB923C'
    elif "弱勢反彈" in status: color = '#FDE047'
    elif "黑K吞噬" in status or score < 0: color = '#EF4444'
    elif score > 0: color = '#A7F3D0'
    else: color = '#FFFFFF'
        
    return [f'background-color: #0f172a; color: {color}; font-weight: bold'] * len(row)

# ==========================================
# 3. 初始化 Session State 與本機快取恢復
# ==========================================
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
            except Exception as e:
                pass

@st.cache_data(ttl=1800)
def get_market_regime():
    try:
        import yfinance as yf
        tz_taipei = zoneinfo.ZoneInfo("Asia/Taipei")
        end_d = (datetime.now(tz_taipei) + timedelta(days=1)).strftime('%Y-%m-%d')
        start_d = (datetime.now(tz_taipei) - timedelta(days=400)).strftime('%Y-%m-%d')
        df_twii = yf.download("^TWII", start=start_d, end=end_d, progress=False)
        if df_twii.empty: return None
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
        
        if close < ma20 or pct <= -1.0:
            status = "BEAR_DEFENSE"
            cond_desc = f"實體跌破 20MA月線 ({ma20:,.1f}點)" if close < ma20 else f"單日跌幅達 {pct:.2f}%"
            msg = f"加權指數收 {close:,.1f}點 (漲跌 {pct:+.2f}%)，{cond_desc}。提醒提高防禦意識、謹慎控管持股成數並嚴格執行停損停利，切忌盲目追高；多空行情皆有獲利良機，精選抗跌強勢標的順勢操作！"
        elif close >= ma20 and close >= ma60:
            status = "BULL_NORMAL"
            msg = f"加權指數收 {close:,.1f}點 (漲跌 {pct:+.2f}%)，穩居月線 ({ma20:,.1f}點) 與季線 ({ma60:,.1f}點) 之上，多頭順風，可依準則順勢佈局！"
        else:
            status = "NEUTRAL"
            msg = f"加權指數收 {close:,.1f}點，處於月線與季線震盪整理區，建議縮小部位、嚴選低乖離起漲標的。"
            
        regime_tag = "🔴 逆風" if status == "BEAR_DEFENSE" else ("🟢 順風" if status == "BULL_NORMAL" else "🟡 震盪")
        return {'close': close, 'ma20': ma20, 'ma60': ma60, 'pct': pct, 'status': status, 'regime_tag': regime_tag, 'msg': msg}
    except Exception as e:
        return None

# ==========================================
# 4. 網頁 UI 與 4 大模式切換
# ==========================================
st.markdown("""
<div style="display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; margin: 6px 0 12px 0; padding-bottom: 12px; border-bottom: 2px solid #334155;">
    <div style="display: flex; align-items: center; gap: 14px;">
        <span style="font-size: 2.6rem; filter: drop-shadow(0 0 10px rgba(245, 158, 11, 0.4));">📡</span>
        <div>
            <h1 style="color: #F8FAFC; font-size: 2.25rem; font-weight: 900; margin: 0; padding: 0; line-height: 1.2; letter-spacing: 0.5px;">
                Kaiser 量化交易系統 <span style="font-size: 1.15rem; background: linear-gradient(135deg, #A855F7, #6366F1); color: #FFFFFF; padding: 4px 12px; border-radius: 20px; font-weight: 800; vertical-align: middle; box-shadow: 0 0 12px rgba(168, 85, 247, 0.4);">v11.9 溫水獵手與大戶前期探針旗艦版</span>
            </h1>
            <div style="color: #94A3B8; font-size: 1.02rem; font-weight: 600; margin-top: 4px;">
                全市場多空掃描雷達 ｜ NumPy 1D 極速渦輪核心 ｜ 謝佳穎主控盤量價心法 ＆ 富邦哨兵 v3.9 股性定錨引擎
            </div>
        </div>
    </div>
    <div style="display: flex; align-items: center; gap: 8px; margin-top: 6px;">
        <span style="background: #1E293B; border: 1.5px solid #38BDF8; color: #38BDF8; font-size: 0.85rem; font-weight: 800; padding: 6px 14px; border-radius: 20px; box-shadow: 0 0 8px rgba(56, 189, 248, 0.25);">⚡ 雙軌實戰</span>
        <span style="background: #1E293B; border: 1.5px solid #10B981; color: #10B981; font-size: 0.85rem; font-weight: 800; padding: 6px 14px; border-radius: 20px; box-shadow: 0 0 8px rgba(16, 185, 129, 0.25);">🛡️ 四大防線</span>
    </div>
</div>
""", unsafe_allow_html=True)
st.markdown("""
<div style="background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); border-left: 6px solid #F59E0B; padding: 14px 18px; border-radius: 8px; margin: 8px 0 14px 0; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);">
    <div style="font-size: 1.25rem; font-weight: 800; color: #FBBF24; display: flex; align-items: center; gap: 8px;">
        <span>👑 Kaiser 量化交易系統 v11.9 溫水獵手・大戶前期探針開源旗艦版 (2026-11-04 最新升級：【🐸 大戶溫水煮青蛙吃貨探針】、【🕵️ 假外資隔日沖純度濾網】、【🦅 大戶換手承接洗盤訊號】、【🏛️ 近5日官方法人序列預載】)</span>
    </div>
    <div style="font-size: 0.95rem; color: #E2E8F0; margin-top: 8px; line-height: 1.6;">
        <b style="color: #FDE68A;">【v11.7 九大核心精華說明】</b><br>
        ⚡ <b>零損耗極速渦輪引擎與智慧路由 (v11.7 新增)</b>：底層全面改採 NumPy 1D 零拷貝陣列與 <code>latest_only</code> 極速通道（消滅單檔近 500 萬次 Pandas 呼叫，純運算提速逾 100 倍）、依證交所/櫃買中心官方大表直接對應上市 <code>.TW</code> 與上櫃 <code>.TWO</code>（省去 2,550 次無效撞牆）、開局單次預載三大法人大表並修復 FinMind HTTP 402/429 真熔斷，100.00% 保持 23 項輸出欄位與推薦分數零誤差<br>
        🛡️ <b>高乖離漲停防隔日沖 ＆ 逆風避風港加權 (v11.6 核心)</b>：季線乖離 &ge; 20% 且單日急漲 &ge; 8.5% 之高危隔日沖股扣 30 分並於逆風/無投信鎖碼時強制封頂 85 分（佳世達/智原條款）；大盤逆風時對季線乖離 &le; 10% 且逆勢抗跌之鎖碼良駒加權 +20 分（遠傳/統一/彰銀條款），並全面嵌入「良駒站回 VWAP 做 T 降成本」與「晶技條款早盤微摸魚鎖利」實戰指引<br>
        🔥 <b>謝佳穎主控盤量價心法 (v11.5 核心)</b>：對齊富邦哨兵 v3.8 分級攻擊量門檻（大航母良駒 &ge; 1.20x、中小型轉折與烈馬 &ge; 1.382x 5日均量）、右峰量 &ge; 左峰 0.618 倍且法人鎖碼享「良性換手過峰豁免權（不誤殺緯創與統一）」、日K級「🐊 凹洞量洗盤止穩 (+25分)」自動標記 B-1 軌伏擊買點<br>
        📦 <b>四大砲灰防護 (v11.0~v11.4)</b>：近 40 日箱型中軸區 (35%~65%) 扣 15 分、逼近 100/200/500/1000 元整數大關 &le;4% 扣 15 分禁早盤追高、三大法人 5 日實質鎖碼 (+15分) vs 假突破隔日沖 (-20分)、大盤逆風日個股 RS &ge; +2.0% 逆勢突圍 (+15分)<br>
        🏛️ <b>被動資金矩陣</b>：納入 0050 / 0051 / 高股息 / 科技成長 ETF 權值標籤，精準鎖定投信與被動買盤溢價 (+10~+15分)<br>
        🌊 <b>波段主升位階與季線斜率</b>：5日季線斜率下彎反壓扣 15 分並降階；MACD 水下弱反彈封頂 90 分；水上金叉四線多頭排列加 15 分真主升溢價<br>
        🚫 <b>【博大條款】流動性連續性</b>：Tier 2 中小型股 5日均量 &lt; 1500張 或 5日成交金額 &lt; 1.5億元一票否決推薦分直接歸零<br>
        🌊 <b>族群共振保護傘</b>：同產業雙雄同步發動即啟動共振防護，享 +20 分多頭加權<br>
        🛡️ <b>黑K校準與主升延續</b>：實體跌幅 &ge; 1.5% 始判定出貨賣訊 (過濾假破線)；四線多頭排列沿 5MA 走享 85~95 分高分續抱
    </div>
</div>
""", unsafe_allow_html=True)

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
    <div style="background: linear-gradient(135deg, #2E1065 0%, #0F172A 100%); border: 1.5px solid #A855F7; border-radius: 8px; padding: 8px 10px; margin-bottom: 8px; text-align: center; box-shadow: 0 0 12px rgba(168, 85, 247, 0.25);">
        <div style="font-size: 0.75rem; color: #C084FC; font-weight: 800; letter-spacing: 0.8px;">QUANTITATIVE RADAR</div>
        <div style="font-size: 1.1rem; color: #F59E0B; font-weight: 900; margin: 2px 0; text-shadow: 0 0 6px rgba(245, 158, 11, 0.3);">👑 Kaiser v11.9 溫水獵手旗艦版</div>
        <div style="font-size: 0.75rem; color: #94A3B8;">2026-11-04 溫水獵手・大戶前期探針與破繭</div>
    </div>
    """, unsafe_allow_html=True)
    with st.expander("📋 v11.7 ~ v11.0 升級詳細規範 (極速渦輪引擎/防隔日沖封頂/逆風良駒加權/謝氏量價/四大砲灰防護)", expanded=False):
        st.markdown("""
        **【v11.7 Kaiser 極速渦輪旗艦版 四大零損耗加速升級摘要 (2026-11-02)】**
        * ⚡ **【引擎一：`analysis_engine.py` NumPy 1D 陣列化 ＋ `latest_only` 極速通道】**：保留完整 400 天歷史 K 線計算均線、MVWAP20、60日套牢 AVWAP 與近 40 日箱型，但將逐列 `.iloc` 與 DataFrame 布林切片全面重構為 NumPy 1D 零拷貝陣列，並在批次掃描時僅針對最新收盤 K 棒計算型態與推薦分數，單檔純 CPU 耗時由 `4,400 ms` 驟降至 `< 45 ms`（且輸出之 23 個欄位與分數 100.00% 完全一致）！
        * 🎯 **【引擎二：`scan_orchestrator.py` 上市 `.TW` / 上櫃 `.TWO` 智慧直連路由】**：直接運用開局預載之證交所 (`TWSE`) 與櫃買中心 (`TPEx`) 收盤大表識別市場別，上櫃股第一順位直接抓取 `.TWO`，徹底省去全市場 850 檔上櫃股先拿 `.TW` 撞牆失敗 3 次（逾 2,550 次無效跨國請求）之延遲！
        * 🏛️ **【引擎三：開局單次預載三大法人矩陣 ＋ 執行緒安全快取鎖】**：於啟動掃描時同步預載證交所 `T86`、櫃買中心 `3itrade` 及外資持股 `MI_QFIIS` 大表並鎖定基準日，消除多執行緒同時搶抓與停牌股舊日期重複爬蟲。
        * 🛡️ **【引擎四：FinMind 投信 60 日鎖碼「真熔斷」修復 ＋ 多頭潛力股智慧按需查詢】**：補齊 HTTP `402/429` 限流狀態碼自動熔斷機制，並優先將查詢配額留給「當日投信有買賣、外資大買或股價位於季線支撐區以上」之多頭潛力股，保護配額不被空頭殭屍股耗盡！

        **【v11.6 Kaiser 旗艦版 實戰覆盤進化摘要 (2026-10-30)】**
        * 🚨 **【佳世達/智原條款：高乖離單日漲停防隔日沖封頂 (`STORM_OVERHEAT_CAP_SCORE = 85`)】**：當季線正乖離 `>= 20.0%`（或 20 日漲幅 `>= 28%`）且當日急拉漲停/準漲停（`>= 8.5%`）時，先扣 30 分；若處於 `🔴 逆風` 或缺乏投信 5 日波段鎖碼（`< 300 張`），強制封頂 **85 分**退居觀察區，杜絕高乖離隔日沖高危股霸佔 TOP 3！
        * 🛡️ **【遠傳/統一/彰銀條款：逆風低乖離良駒避風港加權 (`+20 分`)】**：大盤處於 `🔴 逆風` 時，針對季線水上低乖離（`0% ~ 10.0%`）、守穩 20 日 MVWAP、逆勢抗跌（`RS >= +1.5%`）之權值良駒或法人鎖碼股額外加 20 分，保送真正抗跌護城河標的進入 TOP 3！
        * 🔄 **【微星/大聯大/0050 良駒做 T ＆ 晶技微摸魚條款】**：進場策略指引全面嵌入「站穩當日 VWAP 水上」、「在手良駒早盤急殺後縮量站回 VWAP 買 1 張子單做 T 降成本」與「早盤浮盈 +1.2%~1.5% 剛性微摸魚鎖利」。

        **【v11.5 Kaiser 旗艦版 謝佳穎主控盤量價升級摘要 (2026-10-22)】**
        * 🔥 **【依股性分級主控攻擊量門檻 (`1.20x` vs `1.382x`)】**：與富邦哨兵 v3.7 100% 同步！權值與大航母良駒 (`Tier 1 / CARRIER`) 攻擊 K 量能門檻為 `>= 1.20x` 5日均量；中小型轉折與烈馬 (`Tier 2 / PIVOT & VOLATILE`) 嚴格要求黃金分割攻擊量 `>= 1.382x` 5日均量。
        * 🏔️ **【0.618 右峰量縮背離 ＋ 良性換手過峰豁免權】**：逼近 20 日左峰天量前高時，若右峰量 `< 左峰天量 × 0.618` 判定為無量撞頂封頂 65 分（大成鋼條款）；但若右峰量 `>= 0.618 左峰量`（或達 `>= 1.382x` 攻擊量）、無長上影線且法人 5 日鎖碼為正（如緯創 3231、統一 1216），啟動「良性換手過峰豁免權」，不封頂、滿分保送 TOP 3！
        * 🐊 **【謝氏日 K 級凹洞量洗盤止穩 (`+25 分`)】**：近 10 日曾帶量突破、目前拉回守穩季線與 20日 MVWAP 及突破紅 K 低點，且當日成交量急縮至 `<= 55%` 5日均量並留腳/收紅，自動加 25 分並標註 `🐊 軌道 B-1：謝氏凹洞量洗盤止穩`！
        * 🤖 **【新增 CSV 輸出欄位】**：自動輸出 `主控量態` 與 `建議股性` (`CARRIER` / `PIVOT` / `VOLATILE`)，無縫接軌小K盤後分析與富邦哨兵 v3.7。

        **【v11.0 Kaiser 旗艦版 四大砲灰防護升級摘要 (2026-10-15)】**
        * 📦 **【緯創條款：近 40 日箱型位階因子 (`Box_Pos_Pct`)】**：落入 `35% ~ 65%` 箱型中軸無險可守區扣 15 分並標註 `⚠️ 箱型中軸區 (扣15分)`（不封殺視野）；回測 `<= 20%` 箱底且守穩季線之上加 10 分（`🛡️ 箱型下緣支撐`）。
        * 🚧 **【精成科條款：重大跳動整數關卡緩衝 (`Century_Hurdle_Tag`)】**：股價由下往上逼近 `100 / 200 / 500 / 1000` 元大關前 `<= 4.0%` 時扣 15 分，進場指引自動附加 `⚠️ 逼近整數大關 (嚴禁早盤追高，限回測支撐掛單)`。
        * 💎 **【三大法人 5 日實質鎖碼權重 (`Inst_5D_Tag`)】**：5 日三大法人累積買超 `>= 500 張` 且投信鎖碼加 15 分（`💎 法人5日實質鎖碼`）；單日爆量紅 K 但 5 日法人累積為負扣 20 分（`⚠️ 缺乏法人支撐 (防隔日沖倒貨)`）。
        * 🛡️ **【大盤氣候與個股相對強度探針 (`RS_Value`)】**：計算 `個股漲跌幅 - 大盤漲跌幅`，於 `🔴 逆風` 環境下對 `RS >= +2.0%` 逆勢抗跌股加 15 分（`🛡️ 逆勢突圍`）。
        """)
    st.header("⚙️ 掃描模式設定")
    scan_mode = st.radio(
        "請選擇掃描範圍：",
        (
            "模式 A：自訂關注清單", 
            "模式 B：台灣50成分股掃描",
            "模式 C：全市場掃描 (⚠️ 高耗時)",
            "模式 D：上傳 CSV 檔案"
        )
    )
    
    if scan_mode == "模式 A：自訂關注清單":
        options = list(dict.fromkeys(all_stock_codes + st.session_state.watch_list))
        st.multiselect(
            "🔍 請選擇或輸入股票代碼 (支援中英文搜尋)",
            options=options,
            key="watch_list",
            on_change=sync_watch_list_to_file,
            format_func=lambda x: f"{x} {dynamic_name_mapping.get(x, '')}".strip()
        )
        target_stocks = st.session_state.watch_list
            
    elif scan_mode == "模式 B：台灣50成分股掃描":
        st.info(f"系統將自動掃描台灣 50 大權值股 (共 {len(tw50_list)} 檔)。")
        target_stocks = tw50_list
        
    elif scan_mode == "模式 C：全市場掃描 (⚠️ 高耗時)":
        st.warning("⚡ **溫和多執行緒防封鎖機制啟動**：採用 5 個平行 Worker，每檔隨機間隔 0.3 至 0.7 秒。台股全市場掃描預計耗時約 15 至 20 分鐘。")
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
                    st.success(f"✅ 成功載入 {len(target_stocks)} 檔全市場股票代碼！")
                else:
                    st.error("❌ 找不到「代碼」欄位，請檢查 all_stocks.csv 格式。")
            except Exception as e:
                st.error(f"❌ 讀取檔案失敗: {e}")
        else:
            st.error("❌ 找不到 `all_stocks.csv`！目前僅啟動「54檔測試模式」。")
            target_stocks = tw50_list + ["2301", "2337", "2344", "2408", "3006"]
            
    elif scan_mode == "模式 D：上傳 CSV 檔案":
        uploaded_file = st.file_uploader("📂 請上傳 CSV 檔案", type=["csv"])
        st.info("💡 CSV 檔案必須包含名為「代碼」的欄位。")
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
                    st.success(f"成功載入 {len(target_stocks)} 檔股票代碼！")
                else:
                    st.error("❌ 找不到「代碼」欄位，請檢查 CSV 格式。")
            except Exception as e:
                st.error(f"❌ 讀取檔案失敗: {e}")

st.sidebar.markdown("---")

# ==========================================
# 5. 批次運算與持久化儲存核心
# ==========================================
st.sidebar.header("🎯 掃描執行與操作")

enable_inst = st.sidebar.checkbox(
    "🏛️ 啟用三大法人籌碼分析 (TWSE/TPEx)", 
    value=True, 
    help="【境外雲端主機重要提示】：若在 Streamlit Community Cloud (境外主機) 運行，因台灣證交所防火牆阻擋國外 IP (403)，系統已內建自動極速熔斷；您亦可直接取消此勾選，切換為「純技術面極速掃描模式」，大幅提升全市場掃描速度！"
)
if enable_inst:
    st.sidebar.markdown("""
    <div style="background: rgba(34, 197, 94, 0.1); border: 1px solid rgba(34, 197, 94, 0.35); border-radius: 6px; padding: 8px 12px; margin-top: -2px; margin-bottom: 12px;">
        <span style="color: #4ADE80; font-size: 0.92rem; font-weight: bold;">🟢 全功能模式啟動</span>
        <p style="color: #CBD5E1; font-size: 0.84rem; margin: 3px 0 0 0; line-height: 1.35;">
            整合三大法人買賣超、土洋合擊、投信鎖碼與外資持股（適合台灣本地 IP；15:30 買賣超結算，17:00 外資持股完整更新）。
        </p>
    </div>
    """, unsafe_allow_html=True)
else:
    st.sidebar.markdown("""
    <div style="background: rgba(245, 158, 11, 0.1); border: 1px solid rgba(245, 158, 11, 0.35); border-radius: 6px; padding: 8px 12px; margin-top: -2px; margin-bottom: 12px;">
        <span style="color: #FBBF24; font-size: 0.92rem; font-weight: bold;">⚡ 純技術面極速模式</span>
        <p style="color: #CBD5E1; font-size: 0.84rem; margin: 3px 0 0 0; line-height: 1.35;">
            跳過法人連線等待，全市場掃描提速 5～10 倍，避免境外雲端主機逾時！
        </p>
    </div>
    """, unsafe_allow_html=True)

analyze_btn = st.sidebar.button("🚀 開始全新批次掃描", type="primary", key="btn_run_scan", width="stretch")

resume_btn = False
if os.path.exists("backup_temp_results.csv"):
    st.sidebar.warning("⚠️ 系統偵測到前次未完成的掃描備份！")
    resume_btn = st.sidebar.button("▶️ 接續未完成的掃描 (斷點續傳)", key="btn_resume_scan", width="stretch")
    with open("backup_temp_results.csv", "rb") as f:
        st.sidebar.download_button("📥 先下載目前已備份進度 (CSV)", f, file_name="中斷備份檔.csv", width="stretch")

if st.sidebar.button("🧹 強制清除系統快取", type="secondary", key="btn_clear_cache", width="stretch"):
    st.cache_data.clear()
    st.session_state.scan_results = {}
    
    for mode, csv_f in CACHE_FILES.items():
        for f_path in [csv_f, csv_f.replace(".csv", "_buy.csv"), csv_f.replace(".csv", "_sell.csv"), csv_f.replace(".csv", "_neutral.csv")]:
            if os.path.exists(f_path):
                try: os.remove(f_path)
                except: pass
    for mode, meta_f in META_FILES.items():
        if os.path.exists(meta_f):
            try: os.remove(meta_f)
            except: pass
    if os.path.exists("backup_temp_results.csv"):
        try: os.remove("backup_temp_results.csv")
        except: pass
        
    st.sidebar.success("✅ 所有本機與記憶體快取已徹底清除！")
    time.sleep(0.5)
    st.rerun()

st.sidebar.markdown("---")

st.sidebar.info("""
⏰ **盤後資料取得時程指南：**
* 🕒 **15:30 後**：可取得當日收盤與外資/投信買賣超資料 (流量)。
* 🕔 **17:00 後**：證交所結算完畢，可取得當日最完整外資持股總數與持股比率 (存量)。
""")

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
                st.info(f"🔄 讀取備份成功！跳過已完成的 {len(processed_sids)} 檔，剩下 {len(target_stocks)} 檔即將接續掃描...")
            except Exception as e:
                st.error(f"備份檔讀取失敗，請考慮使用全新掃描: {e}")
        elif analyze_btn:
            st.info("🔄 舊有快取已清除，正在重新向市場獲取最新資料...")
            if os.path.exists("backup_temp_results.csv"):
                os.remove("backup_temp_results.csv")

        tz_taipei = zoneinfo.ZoneInfo("Asia/Taipei")
        scan_date_str = datetime.now(tz_taipei).strftime('%Y-%m-%d %H:%M')
        end_date_str = (datetime.now(tz_taipei) + timedelta(days=1)).strftime('%Y-%m-%d')
        start_date_str = (datetime.now(tz_taipei) - timedelta(days=400)).strftime('%Y-%m-%d')
        fetcher = TaiwanStockDataFetcher(enable_institutional=enable_inst)
        if not enable_inst:
            st.info("⚡ **【純技術面極速模式運行中】**：已依設定略過三大法人籌碼連線，專注型態與均線多空共振！")
        elif fetcher.twse_blocked:
            st.warning("☁️ **【境外雲端主機自動保護已觸發】**：系統偵測到境外 IP 受限 (403 阻擋)，已自動啟動極速熔斷防護！")
        else:
            with st.spinner("🏛️ 正在連線證交所 (TWSE) 與櫃買中心 (TPEx) 預載全市場最新收盤行情與三大法人籌碼矩陣..."):
                try:
                    fetcher.load_official_latest_quotes()
                    q_dt_str = fetcher.official_quotes_date.replace("-", "") if getattr(fetcher, 'official_quotes_date', None) else None
                    fetcher.preload_recent_institutional_5d(q_dt_str, num_days=5)
                except Exception as e:
                    pass
            if getattr(fetcher, 'official_quotes_date', None):
                inst_cnt = len(fetcher.institutional_cache.get(fetcher.default_inst_date, {})) if getattr(fetcher, 'default_inst_date', None) else 0
                days_cnt = len(getattr(fetcher, 'recent_5d_inst_dates', [])) or 1
                st.success(f"🏛️ **【v11.9 官方雙核校正 ＆ 近 {days_cnt} 日三大法人序列預載完成】**：已同步最新交易日【`{fetcher.official_quotes_date}`】，預載 {len(fetcher.official_quotes)} 檔上市/上櫃行情（啟動 `.TW`/`.TWO` 智慧直連）與 {inst_cnt} 檔近 {days_cnt} 日三大法人買賣超序列！")
            else:
                st.success("🏛️ **【三大法人籌碼矩陣模式啟動】**：已連線證交所 (TWSE) 與櫃買中心 (TPEx)！")

        pre_scan_market = get_market_regime() or {}
        cur_market_pct = float(pre_scan_market.get("pct", 0.0))
        cur_market_regime = str(pre_scan_market.get("regime_tag", "🟡 震盪"))

        def process_single_stock(stock_id):
            time.sleep(random.uniform(0.04, 0.12))
            stock_name = dynamic_name_mapping.get(stock_id, "")
            sid_str = str(stock_id).strip()
            if sid_str.startswith("00") and "[ETF]" not in stock_name:
                stock_name = f"{stock_name} [ETF]" if stock_name else f"{sid_str} [ETF]"
            elif sid_str.startswith("02") and "[ETN]" not in stock_name:
                stock_name = f"{stock_name} [ETN]" if stock_name else f"{sid_str} [ETN]"
            try:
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
                            try: foreign_hold_lots = int(round(float(f_hold_shares) / 1000.0))
                            except: foreign_hold_lots = '-'
                        else:
                            foreign_hold_lots = '-'

                        f_pct_val = latest.get('Foreign_Hold_Pct', None)
                        if f_pct_val is not None and not pd.isna(f_pct_val) and str(f_pct_val).strip() not in ['None', '', '-']:
                            try: f_pct_str = f"{float(f_pct_val):.2f}%"
                            except: f_pct_str = "-"
                        else:
                            f_pct_str = "-"

                        t_accum_val = latest.get('Trust_60D_Accum', None)
                        if t_accum_val is not None and not pd.isna(t_accum_val) and str(t_accum_val).strip() not in ['None', '', '-']:
                            try: trust_accum_val = int(round(float(t_accum_val)))
                            except: trust_accum_val = 0
                        else:
                            trust_accum_val = trust_lots if trust_lots != 0 else 0

                    entry_strat = latest.get('EntryStrategy', '🛡️ 軌道 B：轉折防守 (回測 1/2 處分批承接)')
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
                        '建議股性': str(latest.get('Suggested_Category_Tag', '🎯 精密轉折部隊 (PIVOT)'))
                    }
            except Exception as e:
                return {"代碼": stock_id, "名稱": stock_name, "狀態": "失敗", "原因": f"程式執行錯誤: {str(e)}"}

            return {"代碼": stock_id, "名稱": stock_name, "狀態": "失敗", "原因": "API無回傳資料或日線不足20天"}

        all_results = []
        buy_signals = []
        sell_signals = []
        neutral_signals = []
        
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
                    status_text.text(f"🚀 v11.9 溫水獵手極速掃描進度 ({completed_count} / {total_stocks})...")

                if completed_count % BATCH_SIZE == 0 or completed_count == total_stocks:
                    if all_results:
                        pd.DataFrame(all_results).to_csv("backup_temp_results.csv", index=False, encoding="utf-8-sig")
                        save_status.success(f"💾 系統存檔點建立：已備份至第 {completed_count} 筆。")

        save_status.empty() 

        if completed_count == total_stocks and os.path.exists("backup_temp_results.csv"):
            os.remove("backup_temp_results.csv")

        curr_csv = CACHE_FILES[scan_mode]
        curr_meta = META_FILES[scan_mode]
        
        latest_market_date = "未知交易日"
        if getattr(fetcher, 'official_quotes_date', None):
            latest_market_date = fetcher.official_quotes_date
        elif all_results and '行情日期' in all_results[0]:
            latest_market_date = all_results[0]['行情日期']
        elif all_results and len(all_results) > 0:
            latest_market_date = "最新盤後結算"
        with open(curr_meta, 'w', encoding='utf-8') as mf:
            scan_market_status = get_market_regime()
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

        status_text.success("🎉 掃描完成！正在更新報表...")
        st.rerun()

# ==========================================
# 6. 說明折疊面板與結果呈現
# ==========================================
st.markdown("""
<div style="background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); border-left: 6px solid #EA580C; padding: 14px 18px; border-radius: 8px; margin: 12px 0 8px 0; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);">
    <div style="font-size: 1.22rem; font-weight: 800; color: #FB923C; display: flex; align-items: center; gap: 8px;">
        <span>📖 Kaiser 量化交易實戰戰術手冊 (v11.8 破繭獵手・告別追高與良駒差3元做T旗艦版)</span>
    </div>
    <div style="font-size: 0.95rem; color: #CBD5E1; margin-top: 4px;">
        涵蓋 <b>大底破繭、順勢強攻、多頭吞噬、謝氏凹洞量洗盤止穩</b> 量化定義，<b>【軌道 A 波段推進 vs 軌道 B 敏捷快打】雙軌實戰進場掛單原則</b>，<b>波段主升位階與季線斜率過濾</b>，以及 <b>四大防線嚴格風控紀律</b>。（預設折疊收合，請點擊下方展開詳細研讀）
    </div>
</div>
""", unsafe_allow_html=True)

with st.expander("👉 點擊展開／收合【完整實戰戰術手冊與量化規則指南】", expanded=False):
    st.markdown('''
        ### 🎯 一、 核心型態判讀與實戰戰術指引 (Kaiser v11.7 極速渦輪・主控量價與審慎樂觀做T戰法)
        * 👑 **大底破繭 (長期整理突破)**：40～60 天以上長期橫盤打底（振幅 <= 22%）、月線與季線緊密糾結（<= 4.0%）後，首度帶量長紅突破箱頂第一根！基期極低、籌碼洗淨，期望值最高。
        * 🚀⚡ **順勢強攻 (突破高點 / 扭轉突破)**：季線之上的攻擊K線（Tier 1 權值良駒量能 >= 1.20x、Tier 2 中小型股黃金分割量能 >= 1.382x），已突破近 20 日高點，或在下降趨勢中出現結構扭轉破底翻起漲。
        * 🐊 **多頭蓄勢 (謝氏凹洞量洗盤止穩)**：長紅突破後拉回守穩季線、20日MVWAP 與突破紅K低點，成交量急縮至 5日均量 <= 55% 且收紅或留長下影線 (+25分加權)，為隔日 09:30～10:15 B-1 軌最佳右側確認伏擊點！
        * 🔥 **多頭反轉 (吞噬賣壓)**：季線之上的多頭吞噬，紅K實體完全包覆前日黑K (60至90 分)。
        * ⚠️ **跌破趨勢 (波段停利)**：上升趨勢中，股價收盤實體跌破上升趨勢線，多頭動能告終，獲利了結點。
        * 💣 **黑K吞噬 (逃命警示)**：長黑K實體完全包覆前日紅K (負分)。多頭防守潰敗，部位果斷停損。

    ---

    ### 🚀 二、 【雙軌進場實戰掛單與防守原則】
    * 🚀 **軌道 A：波段推進 (強攻先鋒)**：適用 Tier 1 權值龍頭、被動 ETF 重倉股或大底破繭標的。次日 09:00～09:15 配合開盤八法三高/二高盤且站穩 VWAP 動態試單買進，沿 5MA 抱牢波段。
    * 🛡️ **軌道 B：敏捷快打 (轉折防守)**：適用 Tier 2 中小型股與凹洞量洗盤標的。嚴禁早盤追高！09:30～10:15 回測發動紅K實體支撐或季線，見凹洞量留腳或站回 VWAP 右側確認承接，發動K低點為唯一停損基準線。

    ---

    ### 🛡️ 三、 實戰買進前置 7 大濾網
    1. 🛑 **短線暴衝與力竭過濾**：近 20 日漲幅 > 25% 或短線急漲過熱扣分懲罰。
    2. 📏 **季線乖離過熱防呆**：季線正乖離率 > 18.0% 時，扣除 20 分風險折價並明確標註「⚠️ 嚴禁早盤追高，限回測防守」，不再粗暴歸零！
    3. 🌊 **波段主升位階與季線斜率**：季線 5 日斜率下彎扣 15 分並警示反壓；MACD 水下弱反彈封頂 90 分；水上金叉四線多頭排列加 15 分真主升溢價！
    4. 🚫 **【博大條款】流動性連續性**：Tier 2 中小型股 5 日均量 < 1,500 張 或 5 日日均金額 < 1.5 億元 ➔ 雙低剛性否決！
    5. 🌊 **族群共振加權**：同產業有 2 檔以上同時表態者優先 (+20 分共振加權)。
    ''')

def fmt_price(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']: return '-'
        return f"{float(x):.2f}"
    except (ValueError, TypeError):
        return str(x)

def fmt_volume(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']: return '-'
        return f"{int(float(x)):,}"
    except (ValueError, TypeError):
        return str(x)

def fmt_lots(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']: return '-'
        val = int(round(float(x)))
        return "0" if val == 0 else f"{val:+,}"
    except (ValueError, TypeError):
        return str(x)

def fmt_score(x):
    try:
        if pd.isna(x) or str(x).strip() in ['未知', '-', 'None', '']: return '-'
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
    '建議股性': lambda x: str(x) if x is not None and not pd.isna(x) and str(x).strip() != '' else '-'
}

desired_cols = [
    '行情日期', '名稱', '收盤價', '成交量', '最新形態', '進場策略指引', '推薦分數', 
    '主控量態', '建議股性',
    '波段主升位階', '季線5日斜率',
    '三大法人狀態', '外資買賣(張)', '投信買賣(張)', '外資持股(張)', '外資持股率%', 
    '投信波段累積鎖碼張數（近 60 日推估）',
    '20日MVWAP', '60日套牢AVWAP', '籌碼套牢狀態',
    '箱型位階%', '箱型結構標籤', '整數關卡狀態',
    '法人5日籌碼狀態', '大戶前期探針', '籌碼純度與連買', '大盤氣候', '相對強度(RS)',
    '季線(MA60)', '季線之上', '資料來源'
]

current_cache = st.session_state.scan_results.get(scan_mode, None)

if current_cache and current_cache.get("failed_logs"):
    with st.expander(f"⚠️ 共有 {len(current_cache['failed_logs'])} 檔股票掃描失敗 (點擊展開查看原因)", expanded=False):
        st.dataframe(pd.DataFrame(current_cache['failed_logs']), width="stretch")

if current_cache:
    scan_time = current_cache.get("date", "未知時間")
    safe_date = scan_time.replace(":", "").replace(" ", "_")
    if current_cache and current_cache.get("market_status"):
        m_stat = current_cache["market_status"]
        if m_stat.get("status") == "BEAR_DEFENSE":
            st.warning(f"⚠️ **【大盤環境提醒：震盪偏弱・審慎操作】** {m_stat.get('msg', '')}")
        elif m_stat.get("status") == "BULL_NORMAL":
            st.success(f"🟢 **【大盤環境：多頭順風】** {m_stat.get('msg', '')}")
        else:
            st.warning(f"🟡 **【大盤環境：震盪整理】** {m_stat.get('msg', '')}")

    is_fresh = current_cache.get("source") == "fresh"
    market_data_date = current_cache.get("market_data_date", "最新交易日")
    
    if is_fresh:
        st.success(f"✨ **【全新即時掃描完成】** ｜ 執行掃描時間：`{scan_time}` ｜ 市場數據基準日：`{market_data_date} 盤後結算` ｜ 官方雙核校正：`🟢 已啟用 (TWSE/TPEx同步)`")
    else:
        st.info(f"📁 **【已自動載入歷史快取】** ｜ 存檔掃描時間：`{scan_time}` ｜ 市場數據基準日：`{market_data_date} 盤後結算`")
    
    first_inst_tag = ''
    if current_cache.get('data'):
        first_inst_tag = str(current_cache['data'][0].get('三大法人狀態', ''))
    elif current_cache.get('buy'):
        first_inst_tag = str(current_cache['buy'][0].get('三大法人狀態', ''))
        
    is_pure_tech_mode = ('未啟用' in first_inst_tag) or ('境外受限' in first_inst_tag) or (not enable_inst)
    
    if is_pure_tech_mode:
        st.info("💡 **【評分標準提示：純技術面模式】** 目前推薦分數為 **100% 純技術面基底分數**，**未包含三大法人籌碼加成 (±10~20分)**。若需作為明日實盤下單決策，請以 **本機環境 17:00 後之完整法人掃描數據** 為最終依據！")
    else:
        st.success("💡 **【評分標準提示：三大法人籌碼矩陣模式】** 目前推薦分數已整合 **「技術面型態分 ＋ 三大法人動能加減分 (最高 +20分 / 最低 -20分)」**。土洋合擊 (+20分) 或投信鎖碼 (+15分) 標的將享有動能加權！")

    if current_cache["type"] == "single":
        st.subheader(f"📋 {scan_mode.split('：')[0]} 掃描結果 (完整列出)")
        data_list = current_cache["data"]
        if data_list:
            df_out = pd.DataFrame(data_list).set_index('代碼')
            if '投信持股(張)' in df_out.columns and '投信波段累積鎖碼張數（近 60 日推估）' not in df_out.columns:
                df_out['投信波段累積鎖碼張數（近 60 日推估）'] = df_out['投信持股(張)'].replace('官方未公開*', '0')
            df_out = df_out.reindex(columns=desired_cols, fill_value='未知')
            styled_out = df_out.style.format(format_dict).apply(highlight_signals, axis=1)
            st.dataframe(styled_out, width="stretch")

            csv_data = df_out.to_csv(index=True).encode('utf-8-sig')
            st.download_button(
                label="📥 下載完整清單 (CSV)",
                data=csv_data,
                file_name=f"{scan_mode.split('：')[0]}_完整紀錄_{safe_date}.csv",
                mime="text/csv",
                key="download_single"
            )
        else:
            st.info("尚無資料。")
    else:
        col1, col2 = st.columns(2)
        with col1:
            st.subheader(f"🟩 今日強勢買進與續抱清單 (共 {len(current_cache.get('buy', []))} 檔)")
            buy_list = current_cache.get("buy", [])
            if buy_list:
                df_buy = pd.DataFrame(buy_list).set_index('代碼')
                if '投信持股(張)' in df_buy.columns and '投信波段累積鎖碼張數（近 60 日推估）' not in df_buy.columns:
                    df_buy['投信波段累積鎖碼張數（近 60 日推估）'] = df_buy['投信持股(張)'].replace('官方未公開*', '0')
                df_buy = df_buy.reindex(columns=desired_cols, fill_value='未知')
                styled_buy = df_buy.style.format(format_dict).apply(highlight_signals, axis=1)
                st.dataframe(styled_buy, width="stretch")

                csv_buy = df_buy.to_csv(index=True).encode('utf-8-sig')
                st.download_button(
                    label="🟩 下載強勢買進清單 (CSV)",
                    data=csv_buy,
                    file_name=f"推薦買進_{safe_date}.csv",
                    mime="text/csv",
                    key="download_buy"
                )
            else:
                st.info("今日尚無強勢買進股票紀錄。")
                
        with col2:
            st.subheader(f"🟥 今日風控警戒與停損賣出 (共 {len(current_cache.get('sell', []))} 檔)")
            st.caption("⚠️ **剛性風控名單**：僅列出實質觸發『黑K吞噬』、『跌破上升趨勢線』或『推薦分數為負分』之轉弱標的！")
            sell_list = current_cache.get("sell", [])
            if sell_list:
                df_sell = pd.DataFrame(sell_list).set_index('代碼')
                if '投信持股(張)' in df_sell.columns and '投信波段累積鎖碼張數（近 60 日推估）' not in df_sell.columns:
                    df_sell['投信波段累積鎖碼張數（近 60 日推估）'] = df_sell['投信持股(張)'].replace('官方未公開*', '0')
                df_sell = df_sell.reindex(columns=desired_cols, fill_value='未知')
                styled_sell = df_sell.style.format(format_dict).apply(highlight_signals, axis=1)
                st.dataframe(styled_sell, width="stretch")

                csv_sell = df_sell.to_csv(index=True).encode('utf-8-sig')
                st.download_button(
                    label="🟥 下載風控警戒清單 (CSV)",
                    data=csv_sell,
                    file_name=f"警戒賣出_{safe_date}.csv",
                    mime="text/csv",
                    key="download_sell"
                )
            else:
                st.success("🟢 今日無觸發實質出貨或破線賣出訊號之標的！")
        
        neu_list = current_cache.get("neutral", [])
        if neu_list:
            with st.expander(f"⚪ 今日無明顯型態／觀望整理清單 (共 {len(neu_list)} 檔，點擊展開)", expanded=False):
                st.caption("💡 此清單為今日無量、無突破、無破線或處於箱型整理之標的 (推薦分數 = 0)。獨立分流，絕不混入賣出名單！")
                df_neu = pd.DataFrame(neu_list).set_index('代碼')
                if '投信持股(張)' in df_neu.columns and '投信波段累積鎖碼張數（近 60 日推估）' not in df_neu.columns:
                    df_neu['投信波段累積鎖碼張數（近 60 日推估）'] = df_neu['投信持股(張)'].replace('官方未公開*', '0')
                df_neu = df_neu.reindex(columns=desired_cols, fill_value='未知')
                styled_neu = df_neu.style.format(format_dict).apply(highlight_signals, axis=1)
                st.dataframe(styled_neu, width="stretch")

                csv_neu = df_neu.to_csv(index=True).encode('utf-8-sig')
                st.download_button(
                    label="⚪ 下載觀望整理清單 (CSV)",
                    data=csv_neu,
                    file_name=f"觀望整理_{safe_date}.csv",
                    mime="text/csv",
                    key="download_neutral"
                )
                
else:
    st.warning("⚠️ 目前此模式尚無掃描紀錄，請點擊左側的「🚀 開始批次掃描」按鈕來產生報表。")
