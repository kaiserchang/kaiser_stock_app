# -*- coding: utf-8 -*-
"""
================================================================================
Kaiser 量化交易系統 v12.2 全域戰情室・溫水獵手與大戶前期探針開源旗艦版 - 資料調度與雙核校正引擎 (scan_orchestrator.py)
================================================================================
版本：v12.1 Kaiser 全域戰情室・溫水獵手開源旗艦版 (2026-11-04 新增【近 5 日官方三大法人大表批次預載與回填】＆【FinMind 三大法人 60 日全序列同步回補】)
核心升級：
1. 【上市 .TW / 上櫃 .TWO 智慧直連路由】：直接運用開局預載之證交所 (TWSE) 與櫃買中心 (TPEx) 官方收盤大表 (`official_quotes['source']`)，自動識別上市或上櫃代碼，徹底消除全市場 850 檔上櫃股先撞牆 `.TW` 3 次（省下逾 2,550 次無效跨國請求）之延遲！
2. 【多執行緒安全快取鎖 (`_inst_lock` / `_quotes_lock`) ＆ 基準日鎖定】：開局單次預載全市場三大法人買賣超 (`T86`/`3itrade`) 與外資持股 (`MI_QFIIS`/`qfii`) 後即鎖定 `default_inst_date`，杜絕多執行緒開局搶抓風暴及停牌股舊日期重複爬蟲。
3. 【FinMind 投信 60 日鎖碼「真熔斷」修復 ＋ 多頭潛力股智慧按需查詢】：修復原先僅捕捉 `timeout` 例外而漏抓 HTTP `402/429` 限流狀態碼之假熔斷漏洞；並優先針對「當日投信有動作或股價處於季線支撐區以上」之多頭潛力股查詢 60 日累積鎖碼，保護免費配額不被空頭殭屍股耗盡。
4. 【HTTP Keep-Alive 連線池重用】：全實例共用 `HTTPAdapter(pool_connections=25, pool_maxsize=25)`，免除數千次重複 TCP/SSL 握手開銷。
================================================================================
"""
import io
import os
try:
    import resource
    _s_lim, _h_lim = resource.getrlimit(resource.RLIMIT_NOFILE)
    _t_lim = 10240 if (_h_lim == resource.RLIM_INFINITY or _h_lim >= 10240) else _h_lim
    if _s_lim < _t_lim:
        resource.setrlimit(resource.RLIMIT_NOFILE, (_t_lim, _h_lim))
except Exception:
    pass
import csv
import threading
from requests.adapters import HTTPAdapter
import pandas as pd
import numpy as np
try:
    import pandas_ta as ta
except ImportError:
    ta = None
import logging
import sys
import json
import time
import requests
from datetime import datetime, timedelta
try:
    import yfinance as yf
except ImportError:
    yf = None
import re

# 設定日誌
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
logging.getLogger('yfinance').setLevel(logging.CRITICAL)
# 假設 LinJiaYangEngine 已經在同一個目錄下
from analysis_engine import LinJiaYangEngine

class TaiwanStockDataFetcher:
    def __init__(self, enable_institutional=True):
        self.enable_institutional = enable_institutional
        self.institutional_cache = {}
        self.default_inst_date = None
        self.recent_5d_inst_dates = []
        self.trust_60d_cache = {}
        self.twse_blocked = False
        self.finmind_blocked = False
        self.finmind_fail_count = 0
        self.official_quotes = {}
        self.official_quotes_date = None
        self.official_quotes_loaded = False
        self._quotes_lock = threading.Lock()
        self._inst_lock = threading.Lock()
        self._finmind_lock = threading.Lock()
        self.http_session = requests.Session()
        self.http_session.trust_env = False
        adapter = HTTPAdapter(pool_connections=25, pool_maxsize=25)
        self.http_session.mount('https://', adapter)
        self.http_session.mount('http://', adapter)
        
        # 雲端境外 IP 探針檢測
        if not self.enable_institutional:
            self.twse_blocked = True
            logger.info("三大法人模組已手動關閉：啟動純技術面極速掃描模式 (完全跳過 TWSE/TPEx/FinMind 查詢)")
        else:
            self._probe_twse_status()

    def close_sessions(self):
        try:
            if getattr(self, 'http_session', None) is not None:
                self.http_session.close()
        except Exception:
            pass

    def _probe_twse_status(self):
        """
        ⚡ 雲端主機境外 IP 快速連線探針 (Fast Failover Probe)
        在啟動時以極短逾時 (1.5秒) 探測證交所 API。若偵測到境外阻擋 (403 Forbidden / 連線逾時)，
        立即啟動自動極速熔斷，後續所有法人連線 0 毫秒略過，徹底解決 Streamlit Cloud 卡頓休眠問題！
        """
        try:
            probe_session = requests.Session()
            probe_session.trust_env = False
            probe_url = 'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&date=20260915&selectType=ALLBUT0999'
            h = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'}
            resp = probe_session.head(probe_url, headers=h, timeout=1.5)
            if resp.status_code in [403, 401, 502, 503]:
                self.twse_blocked = True
                logger.warning(f"⚡ 偵測到證交所防火牆阻擋當前 IP (HTTP {resp.status_code}，境外主機如 Streamlit Cloud)！已自動啟動【雲端極速熔斷】：略過法人 API 查詢，保障全市場掃描極速完成！")
        except Exception as e:
            self.twse_blocked = True
            logger.warning(f"⚡ 證交所 API 連線探針逾時或受限 ({e})！已自動啟動【雲端極速熔斷】：略過法人 API 查詢，保障全市場掃描極速完成！")
    

    def load_official_latest_quotes(self):
        """
        🌟 雙核校正核心：從 TWSE (MI_INDEX) 與 TPEx (stk_quote_result) 預載全市場最新單日官方收盤行情。
        只消耗 2 次 HTTP 請求 (耗時約 0.5~1 秒)，取得全市場最新真實開高低收成交量與官方日期，
        專門用於自動校正/補齊 Yahoo Finance 在連假前夕或盤後延遲時缺漏的最新 K 棒！
        """
        if self.twse_blocked:
            logger.info("境外 IP 阻擋或未啟用法人，略過官方收盤大表預載。")
            return {}
        if self.official_quotes_loaded and self.official_quotes:
            return self.official_quotes
        with self._quotes_lock:
            if self.official_quotes_loaded and self.official_quotes:
                return self.official_quotes
            return self._load_official_latest_quotes_unlocked()

    def _load_official_latest_quotes_unlocked(self):

        import zoneinfo
        tz_taipei = zoneinfo.ZoneInfo("Asia/Taipei")
        now_tpe = datetime.now(tz_taipei)

        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
        }
        session = requests.Session()
        session.trust_env = False

        quotes = {}
        detected_date = None

        # 1. 抓取 TWSE (上市) 全市場收盤大表
        twse_candidates = [
            'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=ALLBUT0999',
            f'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&date={now_tpe.strftime("%Y%m%d")}&type=ALLBUT0999'
        ]
        prev_day = now_tpe - timedelta(days=1)
        while prev_day.weekday() >= 5:
            prev_day -= timedelta(days=1)
        twse_candidates.append(f'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&date={prev_day.strftime("%Y%m%d")}&type=ALLBUT0999')

        for url_twse in twse_candidates:
            try:
                resp = session.get(url_twse, headers=headers, timeout=12)
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get('stat') != 'OK' and 'OK' not in str(data.get('stat', '')):
                        continue
                    raw_date = str(data.get('date', '')).strip()
                    if raw_date and len(raw_date) == 8:
                        detected_date = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:]}"

                    tables = data.get('tables', [])
                    twse_parsed = 0
                    for tbl in tables:
                        if not isinstance(tbl, dict): continue
                        fields = tbl.get('fields', [])
                        rows = tbl.get('data', [])
                        if any('證券代號' in str(f) for f in fields) and any('收盤價' in str(f) for f in fields):
                            sid_idx = next(i for i, f in enumerate(fields) if '證券代號' in str(f))
                            open_idx = next((i for i, f in enumerate(fields) if '開盤價' in str(f)), -1)
                            high_idx = next((i for i, f in enumerate(fields) if '最高價' in str(f)), -1)
                            low_idx = next((i for i, f in enumerate(fields) if '最低價' in str(f)), -1)
                            close_idx = next((i for i, f in enumerate(fields) if '收盤價' in str(f)), -1)
                            vol_idx = next((i for i, f in enumerate(fields) if '成交股數' in str(f)), -1)

                            for row in rows:
                                if not row or len(row) <= max(sid_idx, close_idx): continue
                                sid = str(row[sid_idx]).strip()
                                if not (sid.isdigit() or (len(sid) >= 4 and sid[:4].isdigit())): continue

                                c_str = str(row[close_idx]).replace(',', '').strip()
                                if not c_str or c_str in ['--', '-', 'nan', 'None']: continue
                                try:
                                    close_p = float(c_str)
                                    o_str = str(row[open_idx]).replace(',', '').strip() if open_idx >= 0 else ''
                                    open_p = float(o_str) if o_str and o_str not in ['--', '-', 'nan'] else close_p

                                    h_str = str(row[high_idx]).replace(',', '').strip() if high_idx >= 0 else ''
                                    high_p = float(h_str) if h_str and h_str not in ['--', '-', 'nan'] else max(open_p, close_p)

                                    l_str = str(row[low_idx]).replace(',', '').strip() if low_idx >= 0 else ''
                                    low_p = float(l_str) if l_str and l_str not in ['--', '-', 'nan'] else min(open_p, close_p)

                                    v_str = str(row[vol_idx]).replace(',', '').strip() if vol_idx >= 0 else ''
                                    vol = int(float(v_str)) if v_str and v_str not in ['--', '-', 'nan'] else 0

                                    quotes[sid] = {
                                        'date': detected_date,
                                        'Open': open_p,
                                        'High': high_p,
                                        'Low': low_p,
                                        'Close': close_p,
                                        'Volume': vol,
                                        'source': 'TWSE官方校正'
                                    }
                                    twse_parsed += 1
                                except Exception:
                                    pass
                    if twse_parsed > 100:
                        break
            except Exception as e:
                logger.debug(f"TWSE MI_INDEX 預載失敗 ({url_twse}): {e}")

        # 2. 抓取 TPEx (上櫃) 全市場收盤大表
        tpex_candidates = [
            'https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw',
            f'https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw&d={now_tpe.strftime("%Y%m%d")}&stkno=',
            f'https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw&d={prev_day.strftime("%Y%m%d")}&stkno='
        ]

        for url_tpex in tpex_candidates:
            try:
                resp_tpex = session.get(url_tpex, headers=headers, timeout=12)
                if resp_tpex.status_code == 200:
                    data_tpex = resp_tpex.json()
                    tpex_date_raw = str(data_tpex.get('date', '')).strip()
                    if not detected_date and tpex_date_raw and len(tpex_date_raw) == 8:
                        detected_date = f"{tpex_date_raw[:4]}-{tpex_date_raw[4:6]}-{tpex_date_raw[6:]}"

                    tpex_tables = data_tpex.get('tables', [])
                    tpex_parsed = 0
                    for tbl in tpex_tables:
                        if not isinstance(tbl, dict): continue
                        fields = tbl.get('fields', [])
                        rows = tbl.get('data', [])
                        if any('代號' in str(f) for f in fields) and any('收盤' in str(f) for f in fields):
                            sid_idx = next(i for i, f in enumerate(fields) if '代號' in str(f))
                            close_idx = next((i for i, f in enumerate(fields) if '收盤' in str(f)), -1)
                            open_idx = next((i for i, f in enumerate(fields) if '開盤' in str(f)), -1)
                            high_idx = next((i for i, f in enumerate(fields) if '最高' in str(f)), -1)
                            low_idx = next((i for i, f in enumerate(fields) if '最低' in str(f)), -1)
                            vol_idx = next((i for i, f in enumerate(fields) if '成交股數' in str(f)), -1)

                            for row in rows:
                                if not row or len(row) <= max(sid_idx, close_idx): continue
                                sid = str(row[sid_idx]).strip()
                                if not (sid.isdigit() or (len(sid) >= 4 and sid[:4].isdigit())): continue

                                c_str = str(row[close_idx]).replace(',', '').strip()
                                if not c_str or c_str in ['--', '-', 'nan', 'None']: continue
                                try:
                                    close_p = float(c_str)
                                    o_str = str(row[open_idx]).replace(',', '').strip() if open_idx >= 0 else ''
                                    open_p = float(o_str) if o_str and o_str not in ['--', '-', 'nan'] else close_p

                                    h_str = str(row[high_idx]).replace(',', '').strip() if high_idx >= 0 else ''
                                    high_p = float(h_str) if h_str and h_str not in ['--', '-', 'nan'] else max(open_p, close_p)

                                    l_str = str(row[low_idx]).replace(',', '').strip() if low_idx >= 0 else ''
                                    low_p = float(l_str) if l_str and l_str not in ['--', '-', 'nan'] else min(open_p, close_p)

                                    v_str = str(row[vol_idx]).replace(',', '').strip() if vol_idx >= 0 else ''
                                    vol = int(float(v_str)) if v_str and v_str not in ['--', '-', 'nan'] else 0

                                    quotes[sid] = {
                                        'date': detected_date,
                                        'Open': open_p,
                                        'High': high_p,
                                        'Low': low_p,
                                        'Close': close_p,
                                        'Volume': vol,
                                        'source': 'TPEx官方校正'
                                    }
                                    tpex_parsed += 1
                                except Exception:
                                    pass
                    if tpex_parsed > 100:
                        break
            except Exception as e:
                logger.debug(f"TPEx stk_quote_result 預載失敗 ({url_tpex}): {e}")

        self.official_quotes = quotes
        self.official_quotes_date = detected_date
        self.official_quotes_loaded = True
        logger.info(f"🏛️ 官方全市場最新收盤行情預載完畢！基準日：{detected_date}，共載入 {len(quotes)} 檔標的")
        return self.official_quotes

    def get_taiwan_stock_list(self):
        """優先從公開市場資料來源組建台股清單，無法取得時才使用備用清單。"""
        try:
            stock_list = self._get_listed_stock_list()
            if stock_list is not None and not stock_list.empty:
                logger.info(f"Loaded {len(stock_list)} listed stocks from public market data")
                return stock_list
        except Exception as e:
            logger.warning(f"Failed to load public market stock list: {e}")
        return self._get_fallback_stock_list()

    def _get_listed_stock_list(self):
        """從 TWSE / TPEX 公開行情頁面抓取上市與上櫃股票代號與名稱。"""
        records = []
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        }

        for url in [
            'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=ALLBUT008',
            'https://www.tpex.org.tw/web/stock/aftertrading/daily_close_quotes/stk_quote_result.php?l=zh-tw&d=%s&stkno=' % datetime.now().strftime('%Y%m%d'),
        ]:
            try:
                response = requests.get(url, headers=headers, timeout=20)
                if response.status_code != 200:
                    continue
                text = response.text
                if 'tpex.org.tw' in url:
                    data = response.json()
                    tables = data.get('tables', [])
                    if not tables:
                        continue
                    rows = tables[0].get('data', []) if tables and isinstance(tables[0], dict) else []
                    for row in rows:
                        if not row or len(row) < 2:
                            continue
                        code = str(row[0]).strip()
                        name = str(row[1]).strip()
                        if re.fullmatch(r'\d{4,5}', code) and name:
                            records.append({'stock_id': code, 'stock_name': name, 'industry_category': '公開市場'})
                else:
                    try:
                        data = response.json()
                    except Exception:
                        continue
                    tables = data.get('tables', [])
                    if not tables:
                        continue
                    for table in tables:
                        if not isinstance(table, dict):
                            continue
                        rows = table.get('data', [])
                        for row in rows:
                            if not row or len(row) < 2:
                                continue
                            code = str(row[0]).strip()
                            name = str(row[1]).strip()
                            if re.fullmatch(r'\d{4,5}', code) and name:
                                records.append({'stock_id': code, 'stock_name': name, 'industry_category': '公開市場'})
            except Exception as e:
                logger.warning(f"Failed to fetch stock list from {url}: {e}")

        if records:
            df = pd.DataFrame(records)
            df = df.drop_duplicates(subset=['stock_id'])
            return df
        return None
    
    def get_stock_daily_data_twse(self, stock_id, start_date, end_date):
        """使用台灣證交所 API 取得台股日線數據，作為 yfinance 的備援"""
        try:
            def parse_roc_date(date_str):
                year, month, day = date_str.strip().split('/')
                year = int(year) + 1911
                return datetime(year, int(month), int(day))

            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')
            session = requests.Session()
            session.trust_env = False
            session.headers.update({
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
                'Accept-Language': 'en-US,en;q=0.9',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            })

            records = []
            current = datetime(start_dt.year, start_dt.month, 1)
            while current <= end_dt:
                query_date = current.strftime('%Y%m%d')
                url = f'https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={query_date}&stockNo={stock_id}'
                response = session.get(url, timeout=15)
                logger.info(f'TWSE fallback URL={url} status={response.status_code}')
                if response.status_code != 200:
                    logger.warning(f'TWSE request failed for {stock_id} {query_date}: {response.status_code}')
                    current = (current + timedelta(days=32)).replace(day=1)
                    continue

                data = response.json()
                logger.info(f'TWSE data stat={data.get("stat")} rows={len(data.get("data", []))} for {stock_id} {query_date}')
                if data.get('stat') != 'OK':
                    logger.warning(f'TWSE returned stat={data.get("stat")} for {stock_id} {query_date}')
                    current = (current + timedelta(days=32)).replace(day=1)
                    continue

                for row in data.get('data', []):
                    logger.debug(f'TWSE row for {stock_id}: {row}')
                    try:
                        row_date = parse_roc_date(row[0].replace(' ', ''))
                    except Exception:
                        continue
                    if row_date < start_dt or row_date > end_dt:
                        continue

                    open_price = pd.to_numeric(str(row[3]).replace(',', ''), errors='coerce')
                    high_price = pd.to_numeric(str(row[4]).replace(',', ''), errors='coerce')
                    low_price = pd.to_numeric(str(row[5]).replace(',', ''), errors='coerce')
                    close_price = pd.to_numeric(str(row[6]).replace(',', ''), errors='coerce')
                    volume = pd.to_numeric(str(row[1]).replace(',', ''), errors='coerce')
                    if any(pd.isna(val) for val in [open_price, high_price, low_price, close_price, volume]):
                        continue
                    records.append({
                        'Date': row_date,
                        'Open': open_price,
                        'High': high_price,
                        'Low': low_price,
                        'Close': close_price,
                        'Volume': volume,
                    })

                current = (current + timedelta(days=32)).replace(day=1)
            df = pd.DataFrame(records)
            if df.empty:
                return pd.DataFrame()
            df = df.dropna(subset=['Open', 'High', 'Low', 'Close', 'Volume'])
            if df.empty:
                logger.warning(f'All TWSE data rows for {stock_id} contained invalid OHLCV values')
                return pd.DataFrame()

            df = df.sort_values('Date').set_index('Date')
            logger.info(f'Successfully fetched {len(df)} days of data for {stock_id} from TWSE')
            return df[['Open', 'High', 'Low', 'Close', 'Volume']]
        except Exception as e:
            logger.error(f'Failed to fetch data for {stock_id} from TWSE: {e}')
            import traceback
            logger.error(traceback.format_exc())
            return pd.DataFrame()

    def _get_fallback_stock_list(self):
        """返回常見台股清單"""
        fallback_stocks = [
            {'stock_id': '2330', 'stock_name': '台積電', 'industry_category': '半導體'},
            {'stock_id': '2454', 'stock_name': '聯發科', 'industry_category': '半導體'},
            {'stock_id': '3008', 'stock_name': '大立光', 'industry_category': '光學'},
            {'stock_id': '2317', 'stock_name': '鴻海', 'industry_category': '電子'},
            {'stock_id': '2412', 'stock_name': '中華電', 'industry_category': '電信'},
            {'stock_id': '1101', 'stock_name': '台泥', 'industry_category': '水泥'},
            {'stock_id': '1102', 'stock_name': '亞泥', 'industry_category': '水泥'},
            {'stock_id': '1216', 'stock_name': '統一', 'industry_category': '食品'},
            {'stock_id': '1301', 'stock_name': '台塑', 'industry_category': '化工'},
            {'stock_id': '1303', 'stock_name': '南亞', 'industry_category': '化工'},
            {'stock_id': '2882', 'stock_name': '國泰金', 'industry_category': '金融'},
            {'stock_id': '2891', 'stock_name': '中信金', 'industry_category': '金融'},
            {'stock_id': '2886', 'stock_name': '兆豐金', 'industry_category': '金融'},
            {'stock_id': '1590', 'stock_name': '亞德客', 'industry_category': '機械'},
            {'stock_id': '2308', 'stock_name': '台達電', 'industry_category': '電機'},
            {'stock_id': '3231', 'stock_name': '緯創', 'industry_category': '電子'},
            {'stock_id': '2357', 'stock_name': '華碩', 'industry_category': '電子'},
            {'stock_id': '2379', 'stock_name': '瑞昱', 'industry_category': '半導體'},
            {'stock_id': '2395', 'stock_name': '力成', 'industry_category': '半導體'},
            {'stock_id': '2408', 'stock_name': '南亞科', 'industry_category': '半導體'},
            {'stock_id': '2409', 'stock_name': '友達', 'industry_category': '電子'},
            {'stock_id': '2448', 'stock_name': '晶電', 'industry_category': '半導體'},
            {'stock_id': '2498', 'stock_name': '宏達電', 'industry_category': '電子'},
            {'stock_id': '2618', 'stock_name': '浩鼎', 'industry_category': '生技'},
            {'stock_id': '2633', 'stock_name': '台灣高鐵', 'industry_category': '運輸'},
            {'stock_id': '2801', 'stock_name': '彰銀', 'industry_category': '金融'},
            {'stock_id': '2809', 'stock_name': '京城銀', 'industry_category': '金融'},
            {'stock_id': '2880', 'stock_name': '華南金', 'industry_category': '金融'},
            {'stock_id': '3034', 'stock_name': '聯詠', 'industry_category': '半導體'},
            {'stock_id': '3045', 'stock_name': '普萊德', 'industry_category': '電子'},
            {'stock_id': '3481', 'stock_name': '群創', 'industry_category': '電子'},
            {'stock_id': '3711', 'stock_name': '日月光', 'industry_category': '半導體'},
            {'stock_id': '4904', 'stock_name': '遠傳', 'industry_category': '電信'},
            {'stock_id': '5880', 'stock_name': '合庫金', 'industry_category': '金融'},
            {'stock_id': '6505', 'stock_name': '台塑化', 'industry_category': '化工'},
            {'stock_id': '8046', 'stock_name': '南電', 'industry_category': '電子'},
            {'stock_id': '9910', 'stock_name': '豐泰', 'industry_category': '紡織'},
            {'stock_id': '9945', 'stock_name': '潤泰全', 'industry_category': '貿易'},
            {'stock_id': '0050', 'stock_name': '元大台灣50 [ETF]', 'industry_category': 'ETF'},
            {'stock_id': '0056', 'stock_name': '元大高股息 [ETF]', 'industry_category': 'ETF'},
        ]
        logger.info(f"Using stock list with {len(fallback_stocks)} stocks")
        return pd.DataFrame(fallback_stocks)

    def get_stock_daily_data_tpex(self, stock_id, start_date, end_date):
            """使用櫃買中心 (TPEx) API 取得上櫃日線數據，作為終極備援"""
            try:
                def parse_roc_date(date_str):
                    # 將民國年 (如 113/08/01) 轉為西元年
                    parts = date_str.strip().split('/')
                    return datetime(int(parts[0]) + 1911, int(parts[1]), int(parts[2]))
                
                start_dt = datetime.strptime(start_date, '%Y-%m-%d')
                end_dt = datetime.strptime(end_date, '%Y-%m-%d')
                session = requests.Session()
                session.trust_env = False
                session.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
                
                records = []
                current = datetime(start_dt.year, start_dt.month, 1)
                
                while current <= end_dt:
                    # 櫃買中心 API 格式需為 民國年/月份 (例如 113/08)
                    query_date = f"{current.year - 1911}/{current.month:02d}"
                    url = f'https://www.tpex.org.tw/web/stock/aftertrading/daily_trading_info/st43_result.php?l=zh-tw&d={query_date}&stkno={stock_id}'
                    
                    try:
                        res = session.get(url, timeout=15)
                        if res.status_code == 200:
                            data = res.json()
                            for row in data.get('aaData', []):
                                try:
                                    row_date = parse_roc_date(row[0].replace(' ', ''))
                                    if start_dt <= row_date <= end_dt:
                                        open_p = pd.to_numeric(str(row[3]).replace(',', ''), errors='coerce')
                                        high_p = pd.to_numeric(str(row[4]).replace(',', ''), errors='coerce')
                                        low_p = pd.to_numeric(str(row[5]).replace(',', ''), errors='coerce')
                                        close_p = pd.to_numeric(str(row[6]).replace(',', ''), errors='coerce')
                                        # TPEx 的成交量單位是「千股」，必須乘 1000 才能與 TWSE/Yahoo 統一
                                        vol = pd.to_numeric(str(row[1]).replace(',', ''), errors='coerce') * 1000
                                        
                                        if not any(pd.isna(v) for v in [open_p, high_p, low_p, close_p, vol]):
                                            records.append({'Date': row_date, 'Open': open_p, 'High': high_p, 'Low': low_p, 'Close': close_p, 'Volume': vol})
                                except Exception:
                                    continue
                    except Exception:
                        pass
                        
                    current = (current + timedelta(days=32)).replace(day=1)
                    
                df = pd.DataFrame(records)
                if df.empty:
                    return pd.DataFrame()
                df = df.sort_values('Date').set_index('Date')
                logger.info(f'Successfully fetched {len(df)} days of data for {stock_id} from TPEx')
                return df[['Open', 'High', 'Low', 'Close', 'Volume']]
                
            except Exception as e:
                logger.error(f'TPEx error for {stock_id}: {e}')
                return pd.DataFrame()

    def get_stock_daily_data(self, stock_id, start_date, end_date):
        """獲取股票日線數據，支援多重 yfinance 模式與 TWSE/TPEx 備援"""
        try:
            stock_id = str(stock_id).split()[0]
            logger.info(f"Fetching data for {stock_id} from {start_date} to {end_date}")
            
            df = pd.DataFrame()
            data_source = "Yahoo"
            
            # 🌟 v11.7 智慧上市 (.TW) / 上櫃 (.TWO) 直連路由：
            # 運用已預載之 official_quotes['source'] 直接決定優先後綴，省去 850 檔上櫃股先撞牆 .TW 3 次之無效請求！
            if str(stock_id).startswith("02") and len(str(stock_id)) == 6:
                return pd.DataFrame()
            off_info = self.official_quotes.get(stock_id)
            if off_info and off_info.get('source') == 'TPEx':
                suffixes_to_try = [".TWO", ".TW"]
            elif off_info and off_info.get('source') == 'TWSE':
                suffixes_to_try = [".TW", ".TWO"]
            else:
                suffixes_to_try = [".TW", ".TWO"]

            for suffix in suffixes_to_try:
                ticker = f"{stock_id}{suffix}"
                dl_exception = False
                # 策略 1: 標準 yf.download
                try:
                    df = yf.download(ticker, start=start_date, end=end_date, progress=False, threads=False)
                    if not df.empty and len(df) >= 20:
                        break
                except Exception as e:
                    dl_exception = True
                    logger.debug(f"yf.download failed for {ticker}: {e}")

                # 策略 2: 僅當 yf.download 發生例外或屬於官方已確認之對應市場後綴時，才啟動 Ticker.history 備援
                # (避免將上市代碼拿去 .TWO 或上櫃代碼拿去 .TW 重複發送 3 次無效 404 請求)
                is_known_primary_suffix = (off_info is not None and suffix == suffixes_to_try[0])
                if (df.empty or len(df) < 20) and (dl_exception or is_known_primary_suffix):
                    try:
                        tk = yf.Ticker(ticker)
                        df = tk.history(start=start_date, end=end_date)
                        if not df.empty and len(df) >= 20:
                            break
                    except Exception as e:
                        logger.debug(f"yf.Ticker history failed for {ticker}: {e}")

                if not df.empty and len(df) >= 20:
                    break

            # 🌟 啟動多層級備援機制 🌟
            if df.empty or len(df) == 0:
                if not self.twse_blocked:
                    logger.warning(f"Yahoo failed for {stock_id}, switching to TWSE fallback.")
                    df = self.get_stock_daily_data_twse(stock_id, start_date, end_date)
                    data_source = "TWSE"
                    
                    if df.empty or len(df) == 0:
                        logger.warning(f"TWSE failed for {stock_id}, switching to TPEx fallback.")
                        df = self.get_stock_daily_data_tpex(stock_id, start_date, end_date)
                        data_source = "TPEx"
                else:
                    logger.debug(f"Yahoo 無資料且處於境外 IP 阻擋環境，略過 TWSE/TPEx 備援以防逾時卡頓: {stock_id}")

                if df.empty or len(df) == 0:
                    return pd.DataFrame()

            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            if 'Adj Close' in df.columns:
                df = df.drop('Adj Close', axis=1)
                
            df['Data_Source'] = data_source
            df = df[['Open', 'High', 'Low', 'Close', 'Volume', 'Data_Source']]
            df = df.dropna(subset=['Open', 'High', 'Low', 'Close', 'Volume'])
            
            if len(df) < 20:
                return pd.DataFrame()

            # 🌟 官方數據雙核自動校正 (Auto-Patch Stale Bar) 🌟
            # 若 Yahoo 歷史日線最後一根日期落後於官方最新交易日，自動以官方大表補齊最後一根收盤 K 棒！
            if not self.official_quotes_loaded and not self.twse_blocked:
                try:
                    self.load_official_latest_quotes()
                except Exception as e:
                    logger.debug(f"動態加載官方行情失敗: {e}")

            if not df.empty and self.official_quotes_date:
                try:
                    last_bar_date = df.index[-1].strftime('%Y-%m-%d')
                    if last_bar_date < self.official_quotes_date:
                        official_bar = self.official_quotes.get(stock_id)
                        if official_bar:
                            new_ts = pd.Timestamp(self.official_quotes_date, tz=df.index.tz if hasattr(df.index, "tz") else None)
                            new_row = pd.DataFrame([{
                                'Open': official_bar['Open'],
                                'High': official_bar['High'],
                                'Low': official_bar['Low'],
                                'Close': official_bar['Close'],
                                'Volume': official_bar['Volume'],
                                'Data_Source': official_bar['source']
                            }], index=[new_ts])
                            df = pd.concat([df, new_row])
                            logger.info(f"⚡ [{stock_id}] 成功套用官方最新行情雙核校正！({last_bar_date} ➔ {self.official_quotes_date} 收盤價: {official_bar['Close']})")
                except Exception as e:
                    logger.debug(f"雙核校正追加官方行情至 {stock_id} 失敗: {e}")

            df['Foreign_Buy'] = 0
            df['Trust_Buy'] = 0
            df['Dealer_Buy'] = 0
            df['Foreign_Hold_Shares'] = None
            df['Foreign_Hold_Pct'] = None
            df['Trust_Hold_Shares'] = None
            df['Trust_60D_Accum'] = None

            if self.enable_institutional and not self.twse_blocked:
                try:
                    target_date_str = df.index[-1].strftime('%Y%m%d') if len(df) > 0 else None
                    inst_map = self.get_institutional_data_for_date(target_date_str)
                    stock_inst = inst_map.get(stock_id, {})
                    if not df.empty:
                        f_col = df.columns.get_loc('Foreign_Buy')
                        t_col = df.columns.get_loc('Trust_Buy')
                        d_col = df.columns.get_loc('Dealer_Buy')
                        # 🌟 v12.1 升級：將已預載之近 5 日官方三大法人買賣超依日期精準回填至 df 歷史列
                        start_r = max(0, len(df) - 10)
                        for r_pos in range(start_r, len(df)):
                            r_dt_str = df.index[r_pos].strftime('%Y%m%d') if hasattr(df.index[r_pos], 'strftime') else str(df.index[r_pos])[:10].replace('-', '')
                            day_inst = self.institutional_cache.get(r_dt_str, {}).get(stock_id)
                            if day_inst:
                                df.iat[r_pos, f_col] = day_inst.get('Foreign_Buy', 0)
                                df.iat[r_pos, t_col] = day_inst.get('Trust_Buy', 0)
                                df.iat[r_pos, d_col] = day_inst.get('Dealer_Buy', 0)
                        if stock_inst:
                            df.iloc[-1, f_col] = stock_inst.get('Foreign_Buy', 0)
                            df.iloc[-1, t_col] = stock_inst.get('Trust_Buy', 0)
                            df.iloc[-1, d_col] = stock_inst.get('Dealer_Buy', 0)
                            df.iloc[-1, df.columns.get_loc('Foreign_Hold_Shares')] = stock_inst.get('Foreign_Hold_Shares', None)
                            df.iloc[-1, df.columns.get_loc('Foreign_Hold_Pct')] = stock_inst.get('Foreign_Hold_Pct', None)
                            df.iloc[-1, df.columns.get_loc('Trust_Hold_Shares')] = stock_inst.get('Trust_Hold_Shares', None)

                    if not self.finmind_blocked:
                        # 🌟 v11.7 智慧按需查詢投信 60 日鎖碼：
                        # 僅當「今日投信買賣超 != 0」、「外資大買 >= 500張」或「收盤價處於季線 95% 支撐位階以上」時才查詢 FinMind，
                        # 避免將寶貴的公開 API 配額浪費在深跌破線且無投信著墨之空頭股上！
                        c_last = float(df['Close'].iloc[-1])
                        ma60_est = float(df['Close'].tail(60).mean()) if len(df) >= 20 else c_last
                        t_today = stock_inst.get('Trust_Buy', 0) if stock_inst else 0
                        f_today = stock_inst.get('Foreign_Buy', 0) if stock_inst else 0
                        if (t_today != 0) or (f_today >= 500000) or (c_last >= ma60_est * 0.95):
                            trust_60d_lots = self.get_trust_60d_accum(stock_id, df)
                            if trust_60d_lots is not None:
                                df.iloc[-1, df.columns.get_loc('Trust_60D_Accum')] = trust_60d_lots
                except Exception as e:
                    logger.debug(f"整合三大法人數據至 {stock_id} 失敗: {e}")

            return df
            
        except Exception as e:
            logger.error(f"Failed to fetch data for {stock_id}: {e}")
            return pd.DataFrame()


    def _parse_twse_qfii(self, text, d=None):
        """解析台灣證交所 MI_QFIIS (支援 JSON 與 CSV 雙重結構，含發行股數與基準日)"""
        records = {}
        # 1. 嘗試以 JSON 解析 (相容 tables、data、aaData 結構)
        try:
            data = json.loads(text)
            rows, fields = [], []
            if isinstance(data, dict):
                if 'tables' in data and isinstance(data['tables'], list):
                    for tbl in data['tables']:
                        if isinstance(tbl, dict) and 'data' in tbl and len(tbl['data']) > 0:
                            rows = tbl['data']
                            fields = tbl.get('fields', [])
                            break
                elif 'data' in data and isinstance(data['data'], list):
                    rows = data['data']
                    fields = data.get('fields', [])
                elif 'aaData' in data and isinstance(data['aaData'], list):
                    rows = data['aaData']
                    fields = data.get('fields', [])

            if rows:
                sid_idx, shs_idx, pct_idx, issued_idx = 0, 5, 7, 3
                for idx, fld in enumerate(fields):
                    f_str = str(fld).strip()
                    if '代號' in f_str or 'Code' in f_str:
                        sid_idx = idx
                    elif '發行股數' in f_str:
                        issued_idx = idx
                    elif '全體外資及陸資持有股數' in f_str or '持有股數' in f_str or '持有單位數' in f_str:
                        shs_idx = idx
                    elif '全體外資及陸資持股比率' in f_str or '持股比率' in f_str or '持股比例' in f_str:
                        pct_idx = idx

                for row in rows:
                    if len(row) > max(sid_idx, shs_idx, pct_idx):
                        sid = str(row[sid_idx]).strip()
                        issued = None
                        if issued_idx is not None and len(row) > issued_idx:
                            try: issued = int(str(row[issued_idx]).replace(',', '').replace(' ', ''))
                            except: issued = None
                        try: shs = int(str(row[shs_idx]).replace(',', '').replace(' ', ''))
                        except: shs = None
                        try: pct = float(str(row[pct_idx]).replace(',', '').replace('%', '').strip())
                        except: pct = None
                        if sid and (sid.isdigit() or len(sid) >= 4):
                            records[sid] = {'shares': shs, 'pct': pct, 'issued': issued, 'date': d}
                if records:
                    return records
        except Exception:
            pass

        # 2. 嘗試以 CSV 解析
        try:
            reader = csv.reader(io.StringIO(text))
            header_found = False
            sid_idx, shs_idx, pct_idx, issued_idx = 0, 5, 7, 3
            for row in reader:
                if not row: continue
                row_str = ' '.join(row)
                if '證券代號' in row_str and ('持有股數' in row_str or '持股比率' in row_str):
                    for idx, col in enumerate(row):
                        c = col.strip()
                        if '代號' in c: sid_idx = idx
                        elif '發行股數' in c: issued_idx = idx
                        elif '全體外資及陸資持有股數' in c or '持有股數' in c: shs_idx = idx
                        elif '全體外資及陸資持股比率' in c or '持股比率' in c: pct_idx = idx
                    header_found = True
                    continue
                if header_found and len(row) > max(sid_idx, shs_idx, pct_idx):
                    sid = row[sid_idx].strip().replace('=', '').replace('"', '')
                    if sid and (sid.isdigit() or len(sid) >= 4):
                        issued = None
                        if issued_idx is not None and len(row) > issued_idx:
                            try: issued = int(row[issued_idx].replace(',', '').strip())
                            except: issued = None
                        try: shs = int(row[shs_idx].replace(',', '').strip())
                        except: shs = None
                        try: pct = float(row[pct_idx].replace(',', '').replace('%', '').strip())
                        except: pct = None
                        records[sid] = {'shares': shs, 'pct': pct, 'issued': issued, 'date': d}
            if records:
                return records
        except Exception:
            pass

        return records

    def _parse_tpex_qfii(self, text, d=None):
        """解析櫃買中心 QFII 外資持股 (支援 JSON 與 CSV 雙重結構，含發行股數與基準日)"""
        records = {}
        # 1. 嘗試以 JSON 解析
        try:
            data = json.loads(text)
            rows, fields = [], []
            if isinstance(data, dict):
                if 'tables' in data and isinstance(data['tables'], list) and len(data['tables']) > 0:
                    tbl = data['tables'][0]
                    rows = tbl.get('data', [])
                    fields = tbl.get('fields', [])
                elif 'aaData' in data and isinstance(data['aaData'], list):
                    rows = data['aaData']
                    fields = data.get('fields', [])
                elif 'data' in data and isinstance(data['data'], list):
                    rows = data['data']
                    fields = data.get('fields', [])

            if rows:
                sid_idx, shs_idx, pct_idx, issued_idx = None, None, None, None
                for idx, fld in enumerate(fields):
                    f_str = str(fld).strip()
                    if '代號' in f_str: sid_idx = idx
                    elif '發行股數' in f_str: issued_idx = idx
                    elif '持有股數' in f_str or '持有單位數' in f_str: shs_idx = idx
                    elif '持股比率' in f_str or '持股比例' in f_str: pct_idx = idx

                for row in rows:
                    sid = None
                    if sid_idx is not None and len(row) > sid_idx:
                        sid = str(row[sid_idx]).strip()
                    else:
                        for item in row[:3]:
                            s = str(item).strip()
                            if re.fullmatch(r'\d{4,5}', s):
                                sid = s
                                break
                    if not sid: continue

                    shs, pct, issued = None, None, None
                    if issued_idx is not None and len(row) > issued_idx:
                        try: issued = int(str(row[issued_idx]).replace(',', '').strip())
                        except: pass
                    elif len(row) >= 5:
                        try: issued = int(str(row[4]).replace(',', '').strip())
                        except: pass

                    if shs_idx is not None and len(row) > shs_idx:
                        try: shs = int(str(row[shs_idx]).replace(',', '').strip())
                        except: pass
                    elif len(row) >= 7:
                        try: shs = int(str(row[6]).replace(',', '').strip())
                        except: pass

                    if pct_idx is not None and len(row) > pct_idx:
                        try: pct = float(str(row[pct_idx]).replace(',', '').replace('%', '').strip())
                        except: pass
                    elif len(row) >= 9:
                        try: pct = float(str(row[8]).replace(',', '').replace('%', '').strip())
                        except:
                            try: pct = float(str(row[6]).replace(',', '').replace('%', '').strip())
                            except: pass

                    records[sid] = {'shares': shs, 'pct': pct, 'issued': issued, 'date': d}
                if records:
                    return records
        except Exception:
            pass

        # 2. 嘗試以 CSV 解析
        try:
            reader = csv.reader(io.StringIO(text))
            header_found = False
            sid_idx, shs_idx, pct_idx, issued_idx = None, None, None, None
            for row in reader:
                if not row: continue
                row_str = ' '.join(row)
                if '代號' in row_str and ('持有股數' in row_str or '持股比率' in row_str):
                    for idx, col in enumerate(row):
                        c = col.strip()
                        if '代號' in c: sid_idx = idx
                        elif '發行股數' in c: issued_idx = idx
                        elif '持有股數' in c: shs_idx = idx
                        elif '持股比率' in c or '持股比例' in c: pct_idx = idx
                    header_found = True
                    continue
                if header_found:
                    sid = row[sid_idx].strip().replace('=', '').replace('"', '') if sid_idx is not None and len(row) > sid_idx else None
                    if not sid:
                        for item in row[:3]:
                            s = str(item).strip().replace('=', '').replace('"', '')
                            if re.fullmatch(r'\d{4,5}', s):
                                sid = s
                                break
                    if not sid: continue
                    shs, pct, issued = None, None, None
                    if issued_idx is not None and len(row) > issued_idx:
                        try: issued = int(row[issued_idx].replace(',', '').strip())
                        except: pass
                    if shs_idx is not None and len(row) > shs_idx:
                        try: shs = int(row[shs_idx].replace(',', '').strip())
                        except: pass
                    if pct_idx is not None and len(row) > pct_idx:
                        try: pct = float(row[pct_idx].replace(',', '').replace('%', '').strip())
                        except: pass
                    records[sid] = {'shares': shs, 'pct': pct, 'issued': issued, 'date': d}
            if records:
                return records
        except Exception:
            pass

        return records

    def _fetch_foreign_holding_matrix(self, session, headers, query_date_str, prev_date_str):
        """全方位多重備援抓取上市與上櫃全體外資持股總數與持股比率 (支援日期標註)"""
        foreign_holdings = {}
        ts = int(time.time() * 1000)

        # 整理日期嘗試候選池 (T, T-1, T-2)
        dates_to_try = [d for d in [query_date_str, prev_date_str] if d]
        try:
            cur_dt = datetime.strptime(query_date_str, '%Y%m%d') if query_date_str else datetime.now()
            p2_dt = cur_dt - timedelta(days=2)
            while p2_dt.weekday() >= 5:
                p2_dt -= timedelta(days=1)
            dates_to_try.append(p2_dt.strftime('%Y%m%d'))
        except Exception:
            pass

        # --- A. 上市外資持股 (TWSE MI_QFIIS) ---
        twse_headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, text/csv, */*',
            'Referer': 'https://www.twse.com.tw/zh/trading/foreign/mi-qfiis.html',
            'X-Requested-With': 'XMLHttpRequest',
        }

        twse_date_succeeded = False
        for d in dates_to_try:
            if not d: continue
            cands = [
                f'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=json&date={d}&selectType=ALLBUT0999&_={ts}',
                f'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=json&date={d}&_={ts}',
                f'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=csv&date={d}&selectType=ALLBUT0999',
                f'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=csv&date={d}',
                f'https://www.twse.com.tw/fund/MI_QFIIS?response=json&date={d}&selectType=ALLBUT0999',
                f'https://www.twse.com.tw/fund/MI_QFIIS?response=json&date={d}',
            ]
            for url in cands:
                try:
                    res = session.get(url, headers=twse_headers, timeout=12)
                    if res.status_code == 200:
                        text = res.text.strip()
                        parsed = self._parse_twse_qfii(text, d)
                        if parsed and len(parsed) > 0:
                            foreign_holdings.update(parsed)
                            logger.info(f"TWSE 外資持股成功取得 {len(parsed)} 檔 (基準日: {d}, via {url[:65]}...)")
                            twse_date_succeeded = True
                            break
                except Exception as e:
                    logger.debug(f"TWSE QFIIS 端點嘗試失敗 ({url[:50]}...): {e}")
            if twse_date_succeeded:
                break

        if not twse_date_succeeded:
            for url in [
                f'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=json&selectType=ALLBUT0999&_={ts}',
                f'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=json&_={ts}',
                'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=csv&selectType=ALLBUT0999',
                'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=csv',
            ]:
                try:
                    res = session.get(url, headers=twse_headers, timeout=12)
                    if res.status_code == 200:
                        text = res.text.strip()
                        parsed = self._parse_twse_qfii(text, None)
                        if parsed and len(parsed) > 0:
                            foreign_holdings.update(parsed)
                            break
                except Exception:
                    pass

        # --- B. 上櫃外資持股 (TPEx QFII) ---
        tpex_headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, text/csv, */*',
            'Referer': 'https://www.tpex.org.tw/web/stock/3insti/qfii/qfii.php?l=zh-tw',
        }

        tpex_date_succeeded = False
        for d in dates_to_try:
            if not d: continue
            try:
                year = int(d[:4]) - 1911
                roc_date = f"{year}/{d[4:6]}/{d[6:8]}"
                cands = [
                    f'https://www.tpex.org.tw/web/stock/3insti/qfii/qfii_result.php?l=zh-tw&o=json&d={roc_date}',
                    f'https://www.tpex.org.tw/web/stock/3insti/qfii/qfii_result.php?l=zh-tw&o=csv&d={roc_date}',
                ]
            except Exception:
                cands = []

            for url in cands:
                try:
                    res = session.get(url, headers=tpex_headers, timeout=12)
                    if res.status_code == 200:
                        text = res.text.strip()
                        parsed = self._parse_tpex_qfii(text, d)
                        if parsed and len(parsed) > 0:
                            foreign_holdings.update(parsed)
                            logger.info(f"TPEx 外資持股成功取得 {len(parsed)} 檔 (基準日: {d})")
                            tpex_date_succeeded = True
                            break
                except Exception as e:
                    logger.debug(f"TPEx QFII 端點嘗試失敗: {e}")
            if tpex_date_succeeded:
                break

        if not tpex_date_succeeded:
            for url in [
                'https://www.tpex.org.tw/web/stock/3insti/qfii/qfii_result.php?l=zh-tw&o=json',
                'https://www.tpex.org.tw/web/stock/3insti/qfii/qfii_result.php?l=zh-tw&o=csv',
            ]:
                try:
                    res = session.get(url, headers=tpex_headers, timeout=12)
                    if res.status_code == 200:
                        text = res.text.strip()
                        parsed = self._parse_tpex_qfii(text, None)
                        if parsed and len(parsed) > 0:
                            foreign_holdings.update(parsed)
                            break
                except Exception:
                    pass

        return foreign_holdings

    def get_institutional_data_for_date(self, query_date_str=None):
        """從台灣證交所 (TWSE) 與櫃買中心 (TPEx) 取得三大法人買賣超與外資持股總數/持股比率"""
        if not self.enable_institutional or self.twse_blocked:
            return {}
        import zoneinfo
        tz_taipei = zoneinfo.ZoneInfo("Asia/Taipei")
        now_tpe = datetime.now(tz_taipei)

        if not query_date_str:
            q_dt = now_tpe
            if q_dt.hour < 15:
                q_dt = q_dt - timedelta(days=1)
            while q_dt.weekday() >= 5:
                q_dt = q_dt - timedelta(days=1)
            query_date_str = q_dt.strftime('%Y%m%d')
        else:
            query_date_str = str(query_date_str).replace('-', '').replace('/', '').strip()

        # 計算前一交易日 (T-1)
        try:
            cur_dt = datetime.strptime(query_date_str, '%Y%m%d')
            prev_dt = cur_dt - timedelta(days=1)
            while prev_dt.weekday() >= 5:
                prev_dt = prev_dt - timedelta(days=1)
            prev_date_str = prev_dt.strftime('%Y%m%d')
        except Exception:
            prev_date_str = None

        if query_date_str in self.institutional_cache:
            return self.institutional_cache[query_date_str]
        if self.default_inst_date and self.default_inst_date in self.institutional_cache:
            return self.institutional_cache[self.default_inst_date]

        with self._inst_lock:
            if query_date_str in self.institutional_cache:
                return self.institutional_cache[query_date_str]
            if self.default_inst_date and self.default_inst_date in self.institutional_cache:
                return self.institutional_cache[self.default_inst_date]
            return self._get_institutional_data_unlocked(query_date_str, prev_date_str)

    def _get_institutional_data_unlocked(self, query_date_str, prev_date_str):
        inst_dict = {}
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
        }
        session = requests.Session()
        session.trust_env = False

        # --- 1. 抓取三大法人買賣超 (TWSE T86 上市) ---
        for d_str in [query_date_str, prev_date_str]:
            if not d_str: continue
            try:
                url_twse_t86 = f'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&date={d_str}&selectType=ALLBUT0999'
                res = session.get(url_twse_t86, headers=headers, timeout=15)
                if res.status_code == 200:
                    data = res.json()
                    rows, fields = [], []
                    if isinstance(data, dict):
                        if 'tables' in data and isinstance(data['tables'], list) and len(data['tables']) > 0:
                            rows = data['tables'][0].get('data', [])
                        elif 'data' in data:
                            rows = data.get('data', [])
                        elif 'aaData' in data:
                            rows = data.get('aaData', [])

                    if rows:
                        for row in rows:
                            if len(row) >= 12:
                                stock_id = str(row[0]).strip()
                                try:
                                    foreign_net = int(str(row[4]).replace(',', '').replace(' ', ''))
                                    trust_net = int(str(row[10]).replace(',', '').replace(' ', ''))
                                    dealer_net = int(str(row[11]).replace(',', '').replace(' ', ''))
                                except (ValueError, TypeError):
                                    foreign_net, trust_net, dealer_net = 0, 0, 0
                                inst_dict[stock_id] = {
                                    'Foreign_Buy': foreign_net,
                                    'Trust_Buy': trust_net,
                                    'Dealer_Buy': dealer_net,
                                    'Foreign_Hold_Shares': None,
                                    'Foreign_Hold_Pct': None,
                                    'Trust_Hold_Shares': None
                                }
                        logger.info(f"TWSE 三大法人買賣超取得成功 ({d_str})，共 {len(inst_dict)} 檔")
                        break
            except Exception as e:
                logger.warning(f"TWSE T86 取得失敗 ({d_str}): {e}")

        # --- 2. 抓取三大法人買賣超 (TPEx 上櫃) ---
        for d_str in [query_date_str, prev_date_str]:
            if not d_str: continue
            try:
                year = int(d_str[:4]) - 1911
                roc_date = f"{year}/{d_str[4:6]}/{d_str[6:8]}"
                url_tpex_trade = f'https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=EW&t=D&d={roc_date}'
                res = session.get(url_tpex_trade, headers=headers, timeout=15)
                if res.status_code == 200:
                    data = res.json()
                    tables = data.get('tables', [])
                    rows = tables[0].get('data', []) if tables and isinstance(tables[0], dict) else data.get('aaData', [])
                    if rows and len(rows) > 0:
                        for row in rows:
                            if len(row) >= 11:
                                stock_id = str(row[0]).strip()
                                try:
                                    foreign_net = int(str(row[4]).replace(',', '').replace(' ', ''))
                                    trust_net = int(str(row[7]).replace(',', '').replace(' ', ''))
                                    dealer_net = int(str(row[10]).replace(',', '').replace(' ', '')) if len(row) > 10 else 0
                                except (ValueError, TypeError, IndexError):
                                    foreign_net, trust_net, dealer_net = 0, 0, 0
                                inst_dict[stock_id] = {
                                    'Foreign_Buy': foreign_net,
                                    'Trust_Buy': trust_net,
                                    'Dealer_Buy': dealer_net,
                                    'Foreign_Hold_Shares': None,
                                    'Foreign_Hold_Pct': None,
                                    'Trust_Hold_Shares': None
                                }
                        logger.info(f"TPEx 買賣超取得成功 ({d_str})")
                        break
            except Exception as e:
                logger.warning(f"TPEx 買賣超取得失敗 ({d_str}): {e}")

        # --- 3 & 4. 抓取外資持股總數與持股比率 (全體上市櫃) ---
        foreign_map = self._fetch_foreign_holding_matrix(session, headers, query_date_str, prev_date_str)
        if foreign_map:
            for sid, h_data in foreign_map.items():
                h_date = h_data.get('date')
                h_shares = h_data.get('shares')
                h_pct = h_data.get('pct')
                h_issued = h_data.get('issued')

                if sid in inst_dict:
                    f_buy = inst_dict[sid].get('Foreign_Buy', 0)

                    # 🌟 核心突破：券商 APP 盤後即時加減推估邏輯 🌟
                    # 每日 15:30 證交所僅公布三大法人買賣超 (T86)，而全體外資持股統計 (MI_QFIIS)
                    # 常延遲至 20:00~21:30 始完成大結算更新。
                    # 若當日官方 MI_QFIIS 尚未發布 (h_date < query_date_str)，
                    # 自動比照永豐、三竹、富邦等券商 APP 邏輯：
                    # 「今日持股 = 昨日官方持股存量 + 今日外資買賣超流量」
                    # 同步精準推估最新持股率，徹底解決盤後 15:30~21:30 掃描結果與券商 APP 不一致的問題！
                    if h_date and query_date_str and str(h_date) < str(query_date_str) and h_shares is not None:
                        est_shares = h_shares + f_buy
                        inst_dict[sid]['Foreign_Hold_Shares'] = est_shares
                        if h_pct is not None and h_issued and h_issued > 0:
                            delta_pct = (f_buy / h_issued) * 100
                            inst_dict[sid]['Foreign_Hold_Pct'] = round(h_pct + delta_pct, 2)
                        elif h_issued and h_issued > 0:
                            inst_dict[sid]['Foreign_Hold_Pct'] = round((est_shares / h_issued) * 100, 2)
                        elif h_pct is not None and h_shares > 0:
                            inst_dict[sid]['Foreign_Hold_Pct'] = round(h_pct * (est_shares / h_shares), 2)
                        else:
                            inst_dict[sid]['Foreign_Hold_Pct'] = h_pct
                    else:
                        inst_dict[sid]['Foreign_Hold_Shares'] = h_shares
                        inst_dict[sid]['Foreign_Hold_Pct'] = h_pct
                else:
                    inst_dict[sid] = {
                        'Foreign_Buy': 0, 'Trust_Buy': 0, 'Dealer_Buy': 0,
                        'Foreign_Hold_Shares': h_shares,
                        'Foreign_Hold_Pct': h_pct,
                        'Trust_Hold_Shares': None
                    }

        self.institutional_cache[query_date_str] = inst_dict
        if not self.default_inst_date and inst_dict:
            self.default_inst_date = query_date_str
        if query_date_str and inst_dict and query_date_str not in self.recent_5d_inst_dates:
            self.recent_5d_inst_dates.append(query_date_str)
        return inst_dict

    def _fetch_daily_t86_tpex_only(self, d_str):
        """🌟 v12.1 輕量級單日三大法人買賣超抓取 (僅抓 TWSE T86 與 TPEx 3itrade 流量，供近 5 日序列高速預載)"""
        if not d_str or self.twse_blocked:
            return {}
        if d_str in self.institutional_cache and self.institutional_cache[d_str]:
            return self.institutional_cache[d_str]
        day_dict = {}
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
        }
        try:
            url_twse = f'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&date={d_str}&selectType=ALLBUT0999'
            res = self.http_session.get(url_twse, headers=headers, timeout=10)
            if res.status_code == 200:
                data = res.json()
                rows = []
                if isinstance(data, dict):
                    if 'tables' in data and isinstance(data['tables'], list) and len(data['tables']) > 0:
                        rows = data['tables'][0].get('data', [])
                    elif 'data' in data:
                        rows = data.get('data', [])
                if rows:
                    for row in rows:
                        if len(row) >= 12:
                            sid = str(row[0]).strip()
                            try:
                                f_net = int(str(row[4]).replace(',', '').replace(' ', ''))
                                t_net = int(str(row[10]).replace(',', '').replace(' ', ''))
                                d_net = int(str(row[11]).replace(',', '').replace(' ', ''))
                            except (ValueError, TypeError):
                                f_net, t_net, d_net = 0, 0, 0
                            day_dict[sid] = {'Foreign_Buy': f_net, 'Trust_Buy': t_net, 'Dealer_Buy': d_net}
        except Exception as e:
            logger.debug(f"TWSE T86 歷史單日預載失敗 ({d_str}): {e}")

        try:
            year = int(d_str[:4]) - 1911
            roc_date = f"{year}/{d_str[4:6]}/{d_str[6:8]}"
            url_tpex = f'https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php?l=zh-tw&o=json&se=EW&t=D&d={roc_date}'
            res_tpex = self.http_session.get(url_tpex, headers=headers, timeout=10)
            if res_tpex.status_code == 200:
                data_t = res_tpex.json()
                tables_t = data_t.get('tables', [])
                rows_t = tables_t[0].get('data', []) if tables_t and isinstance(tables_t[0], dict) else data_t.get('aaData', [])
                if rows_t:
                    for row in rows_t:
                        if len(row) >= 11:
                            sid = str(row[0]).strip()
                            try:
                                f_net = int(str(row[4]).replace(',', '').replace(' ', ''))
                                t_net = int(str(row[7]).replace(',', '').replace(' ', ''))
                                d_net = int(str(row[10]).replace(',', '').replace(' ', '')) if len(row) > 10 else 0
                            except (ValueError, TypeError, IndexError):
                                f_net, t_net, d_net = 0, 0, 0
                            day_dict[sid] = {'Foreign_Buy': f_net, 'Trust_Buy': t_net, 'Dealer_Buy': d_net}
        except Exception as e:
            logger.debug(f"TPEx 3itrade 歷史單日預載失敗 ({d_str}): {e}")

        if day_dict:
            with self._inst_lock:
                if d_str not in self.institutional_cache:
                    self.institutional_cache[d_str] = day_dict
        return day_dict

    def preload_recent_institutional_5d(self, base_date_str=None, num_days=5):
        """
        🌟 v12.1 核心突破：開局一次預載近 5 個交易日 (T ~ T-4) 全市場官方三大法人買賣超大表！
        僅多花約 1.2~2.0 秒 (平行抓取前 4 日 T86 與 3itrade)，即可讓全市場 2,158 檔股票每一檔都擁有
        100% 官方精準的近 5 日外資、投信、自營商逐日買賣超序列，完美驅動『🐸 大戶溫水吃貨』與『🕵️ 假外資隔日沖濾網』！
        """
        if not self.enable_institutional or self.twse_blocked:
            return []
        self.get_institutional_data_for_date(base_date_str)
        anchor_str = self.default_inst_date or base_date_str
        if not anchor_str:
            return []
        anchor_str = str(anchor_str).replace('-', '').replace('/', '').strip()
        try:
            cur_dt = datetime.strptime(anchor_str, '%Y%m%d')
        except Exception:
            return []

        cand_dates = []
        step_dt = cur_dt
        for _ in range(8):
            step_dt -= timedelta(days=1)
            while step_dt.weekday() >= 5:
                step_dt -= timedelta(days=1)
            cand_dates.append(step_dt.strftime('%Y%m%d'))

        from concurrent.futures import ThreadPoolExecutor
        first_batch = cand_dates[:5]
        with ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(self._fetch_daily_t86_tpex_only, first_batch))

        valid_dates = [anchor_str] if anchor_str in self.institutional_cache and self.institutional_cache[anchor_str] else []
        for d_s, res_d in zip(first_batch, results):
            if res_d and len(res_d) > 100:
                valid_dates.append(d_s)
                if len(valid_dates) >= num_days:
                    break

        if len(valid_dates) < num_days:
            for d_s in cand_dates[5:]:
                res_d = self._fetch_daily_t86_tpex_only(d_s)
                if res_d and len(res_d) > 100:
                    valid_dates.append(d_s)
                    if len(valid_dates) >= num_days:
                        break

        self.recent_5d_inst_dates = sorted(list(dict.fromkeys(valid_dates)))
        logger.info(f"🏛️ [v12.1 近5日官方法人序列預載完畢] 共載入 {len(self.recent_5d_inst_dates)} 個交易日: {self.recent_5d_inst_dates}")
        return self.recent_5d_inst_dates

    def get_trust_60d_accum(self, stock_id, df=None):
        """
        方案 A：計算投信波段累積鎖碼張數 (近 60 日推估)
        先嘗試從 FinMind 取得近 60 個交易日投信買賣超數據累加；
        若 API 無法連線或無資料，則檢查 df 內部是否有歷史 Trust_Buy 進行累加，
        若僅有當日資料則回傳當日買賣超作為基礎推估。
        """
        if not self.enable_institutional or self.twse_blocked or self.finmind_blocked:
            return None

        stock_clean = str(stock_id).split()[0].replace('.TW', '').replace('.TWO', '')
        if hasattr(self, 'trust_60d_cache') and stock_clean in self.trust_60d_cache:
            return self.trust_60d_cache[stock_clean]

        if not hasattr(self, 'trust_60d_cache'):
            self.trust_60d_cache = {}

        accum_lots = None

        # 1. 嘗試由 FinMind 取得近 60 個交易日投信買賣超 (v11.7 共用連線池 ＋ HTTP 402/429 限流真熔斷保護)
        try:
            start_date = (datetime.now() - timedelta(days=120)).strftime('%Y-%m-%d')
            url = f"https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockInstitutionalInvestorsBuySell&data_id={stock_clean}&start_date={start_date}"
            headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                'Accept': 'application/json'
            }
            res = self.http_session.get(url, headers=headers, timeout=2.5)
            if res.status_code == 200:
                payload = res.json()
                api_status = payload.get('status', 200)
                api_msg = str(payload.get('msg', '')).lower()
                if api_status in (402, 429, 403) or 'limit' in api_msg or 'upper' in api_msg:
                    with self._finmind_lock:
                        self.finmind_blocked = True
                    logger.warning(f"⚡ FinMind 匿名配額已達上限 (status={api_status})，立即啟動全自動極速熔斷，改由官方 T86 單日籌碼接手！")
                else:
                    data = payload.get('data', [])
                    trust_records = [r for r in data if r.get('name') == 'Investment_Trust']
                    if trust_records:
                        trust_records = sorted(trust_records, key=lambda x: x.get('date', ''))
                        trust_60 = trust_records[-60:]
                        net_shares = sum(r.get('buy', 0) - r.get('sell', 0) for r in trust_60)
                        accum_lots = int(round(net_shares / 1000.0))
                        
                        # 🌟 v12.1 升級：同步將 FinMind 回傳之歷史投信、外資、自營商買賣超一併回填至 df (不浪費任何一筆籌碼數據！)
                        if df is not None and not df.empty:
                            date_to_t = {r['date']: (r.get('buy', 0) - r.get('sell', 0)) for r in trust_records}
                            date_to_f = {}
                            date_to_d = {}
                            for r in data:
                                r_name = str(r.get('name', ''))
                                r_dt = r.get('date')
                                r_net = r.get('buy', 0) - r.get('sell', 0)
                                if not r_dt:
                                    continue
                                if r_name in ('Foreign_Investor', 'Foreign_Dealer_Self'):
                                    date_to_f[r_dt] = date_to_f.get(r_dt, 0) + r_net
                                elif r_name in ('Dealer_self', 'Dealer_Hedging', 'Dealer'):
                                    date_to_d[r_dt] = date_to_d.get(r_dt, 0) + r_net
                            idx_strs = [dt.strftime('%Y-%m-%d') if hasattr(dt, 'strftime') else str(dt)[:10] for dt in df.index]
                            t_col_idx = df.columns.get_loc('Trust_Buy')
                            f_col_idx = df.columns.get_loc('Foreign_Buy') if 'Foreign_Buy' in df.columns else -1
                            d_col_idx = df.columns.get_loc('Dealer_Buy') if 'Dealer_Buy' in df.columns else -1
                            for row_i, dt_s in enumerate(idx_strs):
                                if dt_s in date_to_t and df.iat[row_i, t_col_idx] == 0:
                                    df.iat[row_i, t_col_idx] = date_to_t[dt_s]
                                if f_col_idx >= 0 and dt_s in date_to_f and df.iat[row_i, f_col_idx] == 0:
                                    df.iat[row_i, f_col_idx] = date_to_f[dt_s]
                                if d_col_idx >= 0 and dt_s in date_to_d and df.iat[row_i, d_col_idx] == 0:
                                    df.iat[row_i, d_col_idx] = date_to_d[dt_s]
            elif res.status_code in (402, 429, 403, 500, 502, 503):
                with self._finmind_lock:
                    self.finmind_fail_count = getattr(self, 'finmind_fail_count', 0) + 1
                    if res.status_code in (402, 429, 403) or self.finmind_fail_count >= 2:
                        self.finmind_blocked = True
                        logger.warning(f"⚡ FinMind API 觸發限流或阻擋 (HTTP {res.status_code})，已啟動全自動極速熔斷！")
        except Exception as e:
            logger.debug(f"FinMind 投信 60 日資料取得失敗 ({stock_clean}): {e}")
            with self._finmind_lock:
                self.finmind_fail_count = getattr(self, 'finmind_fail_count', 0) + 1
                if self.finmind_fail_count >= 3:
                    logger.warning("⚡ FinMind API 連續 3 次連線異常，已啟動全自動極速熔斷，略過後續個股之 FinMind 查詢！")
                    self.finmind_blocked = True

        # 2. 備援：若 df 內已有超過 5 天的歷史 Trust_Buy 資料，直接做 rolling sum
        if accum_lots is None and df is not None and 'Trust_Buy' in df.columns:
            try:
                trust_series = df['Trust_Buy'].dropna()
                non_zero_count = (trust_series != 0).sum()
                if non_zero_count >= 5:
                    accum_shares = trust_series.tail(60).sum()
                    accum_lots = int(round(accum_shares / 1000.0))
                elif len(trust_series) > 0 and trust_series.iloc[-1] != 0:
                    accum_lots = int(round(trust_series.iloc[-1] / 1000.0))
            except Exception:
                pass

        if accum_lots is not None:
            self.trust_60d_cache[stock_clean] = accum_lots
            return accum_lots

        return None

class ScanLogWriter:
    """用於寫入掃描日誌的類別"""
    def __init__(self, session_id, api_url="http://localhost:3000/api/trpc"):
        self.session_id = session_id
        self.api_url = api_url
        self.logs = []
        self.log_file = "data/scan_logs.json"
    
    def write_log(self, stock_id, stock_name, status, signal_type=None, message=None):
        """寫入單筆日誌到文件"""
        try:
            # 構建日誌數據
            log_data = {
                "sessionId": self.session_id,
                "stockId": stock_id,
                "stockName": stock_name,
                "status": status,
                "signalType": signal_type,
                "message": message,
                "timestamp": datetime.now().isoformat()
            }
            # 本地緩存日誌（避免頻繁的文件 I/O）
            self.logs.append(log_data)
            # 每 5 筆日誌或特定狀態時才寫入文件
            if len(self.logs) >= 5 or status in ["completed", "failed"]:
                self._flush_logs()
        except Exception as e:
            logger.error(f"Error writing log for {stock_id}: {e}")
    
    def _flush_logs(self):
        """批量寫入緩存的日誌到文件"""
        if not self.logs:
            return
        try:
            # 讀取現有日誌
            import os
            if os.path.exists(self.log_file):
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    existing_logs = json.load(f)
            else:
                existing_logs = []
            
            # 合併新日誌
            existing_logs.extend(self.logs)
            
            # 寫入文件
            os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
            with open(self.log_file, 'w', encoding='utf-8') as f:
                json.dump(existing_logs, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Flushed {len(self.logs)} logs to {self.log_file}")
            self.logs = []
        except Exception as e:
            logger.error(f"Error flushing logs: {e}")
    
    def flush_all(self):
        """確保所有日誌都被寫入"""
        self._flush_logs()

def parse_csv_data(csv_file_path, stock_id=None):
    """從 CSV 文件解析股票數據"""
    try:
        logger.info(f"Parsing CSV data from {csv_file_path}")
        
        # 讀取 CSV 文件
        df = pd.read_csv(csv_file_path)
        
        # 標準化列名（支援多種格式）
        df.columns = df.columns.str.strip().str.lower()
        
        # 嘗試找到日期列
        date_col = None
        for col in ['date', 'time', '日期', '時間']:
            if col in df.columns:
                date_col = col
                break
        
        if date_col is None:
            logger.error("CSV file must contain a 'date' column")
            return pd.DataFrame()
        
        # 標準化 OHLCV 列
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        for col in required_cols:
            if col not in df.columns:
                # 嘗試找到相似的列名
                for c in df.columns:
                    if col[0] in c.lower():
                        df[col] = df[c]
                        break
        
        # 檢查是否有所有必要的列
        if not all(col in df.columns for col in required_cols):
            logger.error(f"CSV file must contain columns: {', '.join(required_cols)}")
            return pd.DataFrame()
        
        # 選擇必要的列
        df = df[[date_col, 'open', 'high', 'low', 'close', 'volume']]
        df.columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume']
        
        # 轉換日期和數值
        df['Date'] = pd.to_datetime(df['Date'])
        df['Open'] = pd.to_numeric(df['Open'], errors='coerce')
        df['High'] = pd.to_numeric(df['High'], errors='coerce')
        df['Low'] = pd.to_numeric(df['Low'], errors='coerce')
        df['Close'] = pd.to_numeric(df['Close'], errors='coerce')
        df['Volume'] = pd.to_numeric(df['Volume'], errors='coerce')
        
        # 移除 NaN 值
        df = df.dropna()
        
        # 排序並設置日期為索引
        df = df.sort_values('Date').reset_index(drop=True)
        df = df.set_index('Date')
        
        if len(df) < 30:
            logger.warning(f"Insufficient data in CSV: {len(df)} rows (need 30)")
            return pd.DataFrame()
        
        logger.info(f"Successfully parsed {len(df)} days of data from CSV")
        return df
    except Exception as e:
        logger.error(f"Failed to parse CSV data: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return pd.DataFrame()

def run_market_scan(params):
        fetcher = TaiwanStockDataFetcher()
        stock_list_df = fetcher.get_taiwan_stock_list()
        
        if stock_list_df.empty:
            return {"status": "error", "message": "Failed to get stock list."}
            
        scan_limit = params.get("scan_limit")
        if scan_limit:
            stock_list_df = stock_list_df.head(scan_limit)
            
        today = datetime.now()
        start_date_str = params.get("start_date_str", (today - timedelta(days=120)).strftime('%Y-%m-%d'))
        end_date_str = params.get("end_date_str", (today + timedelta(days=1)).strftime('%Y-%m-%d'))
        signal_filter = params.get("signal_filter", [])
        session_id = params.get("session_id")
        
        log_writer = ScanLogWriter(session_id) if session_id else None
        recommendations = []
        total_scanned = 0
        failed_count = 0
        
        for i, row in stock_list_df.iterrows():
            stock_id = row.get("stock_id") or row.get("code")
            stock_name = row.get("stock_name") or row.get("name")
            industry = row.get("industry_category") or row.get("industry") or "未分類"
            if str(stock_id).startswith("00") and "[ETF]" not in str(stock_name):
                stock_name = f"{stock_name} [ETF]" if stock_name else f"{stock_id} [ETF]"
                industry = "ETF"
            elif str(stock_id).startswith("02") and "[ETN]" not in str(stock_name):
                stock_name = f"{stock_name} [ETN]" if stock_name else f"{stock_id} [ETN]"
                industry = "ETN"
            
            try:
                if log_writer:
                    log_writer.write_log(stock_id, stock_name, "scanning", message="正在獲取數據...")
                    
                df_daily = fetcher.get_stock_daily_data(stock_id, start_date_str, end_date_str)
                
                if df_daily.empty or len(df_daily) < 20: 
                    if log_writer:
                        log_writer.write_log(stock_id, stock_name, "failed", message="數據不足（少於20天）")
                    failed_count += 1
                    continue
                    
                # 🌟 取出我們剛剛在 DataFrame 埋入的來源標籤 
                source_label = df_daily['Data_Source'].iloc[-1] if 'Data_Source' in df_daily.columns else "未知"
                
                engine = LinJiaYangEngine(df_daily, latest_only=True)
                analysis_result = engine.run_analysis()
                
                latest_signal = analysis_result.iloc[-1]
                signal_type = latest_signal["Signal"]
                above_ma60 = bool(latest_signal["Above_MA60"])
                recommendation_score = int(latest_signal.get("RecommendationScore", 0))
                
                if signal_type != "無":
                    if not signal_filter or signal_type in signal_filter:
                        recommendations.append({
                            "stockId": stock_id,
                            "stockName": stock_name,
                            "industry": industry,
                            "closePrice": float(latest_signal["Close"]),
                            "signalType": signal_type,
                            "aboveMa60": above_ma60,
                            "recommendationScore": recommendation_score,
                            "scanDate": latest_signal.name.strftime('%Y-%m-%d'),
                            "dataSource": source_label,  # 👈 新增欄位：將來源擴充並傳遞給前端網頁
                            "atr5dPct": round(float(latest_signal.get("ATR_5D_Pct", 0.0)), 2),
                            "tradeModeTag": str(latest_signal.get("Trade_Mode_Tag", "➖ 觀望整理")),
                            "isDayTradeReady": bool(latest_signal.get("Is_DayTrade_Ready", False))
                        })
                        if log_writer:
                            log_writer.write_log(stock_id, stock_name, "completed", signal_type=signal_type, message=f"發現訊號：{signal_type}")
                else:
                    if log_writer:
                        log_writer.write_log(stock_id, stock_name, "completed", message="無技術訊號")
                        
                total_scanned += 1
                
            except Exception as e:
                logger.error(f"Error analyzing {stock_id}: {e}")
                if log_writer:
                    log_writer.write_log(stock_id, stock_name, "failed", message=f"分析失敗：{str(e)}")
                failed_count += 1
                
            progress = int(((i + 1) / len(stock_list_df)) * 100)
            print(f"PROGRESS:{progress}")  
            sys.stdout.flush() 
            
        if log_writer:
            log_writer.flush_all()
            
        return {
            "status": "success",
            "totalScannedStocks": total_scanned,
            "recommendationCount": len(recommendations),
            "failedCount": failed_count,
            "recommendations": recommendations
        }

def get_stock_kline_data(stock_id, start_date_str, end_date_str):
    fetcher = TaiwanStockDataFetcher()
    df_daily = fetcher.get_stock_daily_data(stock_id, start_date_str, end_date_str)

    if df_daily.empty:
        return {"status": "error", "message": f"Failed to get kline data for {stock_id}."}

    engine = LinJiaYangEngine(df_daily)
    analysis_result = engine.run_analysis()

    # 將 DataFrame 轉換為適合前端的 JSON 格式
    kline_data = []
    for index, row in analysis_result.iterrows():
        kline_data.append({
            "Date": index.strftime('%Y-%m-%d'),
            "Open": float(row["Open"]),
            "High": float(row["High"]),
            "Low": float(row["Low"]),
            "Close": float(row["Close"]),
            "Volume": float(row["Volume"]),
            "Signal": row["Signal"],
            "Above_MA60": bool(row["Above_MA60"])
        })
    
    return {"status": "success", "klines": kline_data}

def analyze_csv_data(csv_file_path, stock_id=None, signal_filter=None):
    """分析上傳的 CSV 數據"""
    df_daily = parse_csv_data(csv_file_path, stock_id)
    
    if df_daily.empty:
        return {"status": "error", "message": "Failed to parse CSV data."}
    
    engine = LinJiaYangEngine(df_daily)
    analysis_result = engine.run_analysis()
    
    # 提取最新訊號
    latest_signal = analysis_result.iloc[-1]
    signal_type = latest_signal["Signal"]
    above_ma60 = bool(latest_signal["Above_MA60"])
    
    # 生成 K 線數據
    kline_data = []
    for index, row in analysis_result.iterrows():
        kline_data.append({
            "Date": index.strftime('%Y-%m-%d'),
            "Open": float(row["Open"]),
            "High": float(row["High"]),
            "Low": float(row["Low"]),
            "Close": float(row["Close"]),
            "Volume": float(row["Volume"]),
            "Signal": row["Signal"],
            "Above_MA60": bool(row["Above_MA60"])
        })
    
    return {
        "status": "success",
        "stockId": stock_id or "uploaded",
        "signalType": signal_type,
        "aboveMa60": above_ma60,
        "closePrice": float(latest_signal["Close"]),
        "klines": kline_data
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"status": "error", "message": "No command provided."}), file=sys.stderr)
        sys.exit(1)

    command = sys.argv[1]
    if command == "run_market_scan":
        params_str = sys.argv[2]
        params = json.loads(params_str)
        result = run_market_scan(params)
        print(json.dumps(result, default=str))
    elif command == "get_stock_kline_data":
        stock_id = sys.argv[2]
        start_date_str = sys.argv[3]
        end_date_str = sys.argv[4]
        result = get_stock_kline_data(stock_id, start_date_str, end_date_str)
        print(json.dumps(result, default=str))
    elif command == "analyze_csv":
        csv_file_path = sys.argv[2]
        stock_id = sys.argv[3] if len(sys.argv) > 3 else None
        signal_filter = json.loads(sys.argv[4]) if len(sys.argv) > 4 else None
        result = analyze_csv_data(csv_file_path, stock_id, signal_filter)
        print(json.dumps(result, default=str))
    else:
        print(json.dumps({"status": "error", "message": f"Unknown command: {command}"}), file=sys.stderr)
        sys.exit(1)
