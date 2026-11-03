# ⚡ Kaiser 量化交易系統：v11.6 ➔ v11.7 極速渦輪引擎改版規格與效能剖析記憶檔

- **改版日期**：2026-11-02
- **系統版本**：Kaiser-K-Trade Engine v11.7 極速渦輪旗艦版 (Turbo-Charged Engine v11.7)
- **核心目標**：在 **100.00% 不改變任何選股準則、不減少任何一欄資料、不差任何一分推薦分數** 的剛性前提下，徹底解決全市場 2,158 檔掃描緩慢之四大瓶頸，實現百倍運算加速與零無效網路請求。

---

## 一、 v11.6 效能瓶頸 `cProfile` 實測診斷紀錄

經 Python `cProfile` 針對 v11.6 進行逐行剖析，定位出導致全市場 2,158 檔掃描耗時逾 2 小時之四大根源：

1. **【元兇 1：CPU 運算空轉 260 倍】`analysis_engine.py` 單檔觸發 4,954,572 次函數呼叫（耗時 `~4.4 秒/檔`）**
   - `k_radar.py` 批次掃描時僅取最後一列 `result_df.iloc[-1]`，但 `KaiserTradeEngine` 在 `_prepare_indicators()` 與 `run_analysis()` 中使用 12 個逐列 Python `for` 迴圈，對過去 400 天（約 260 個交易日）的**每一天**都重複執行 `self.df.iloc[idx]`、60 日套牢區 `Peak_AVWAP` DataFrame 切片、`is_base_consolidation_breakout(i)` 與 `has_overhead_supply_wall(i)`（每次切 250 天做兩次 DataFrame 布林篩選）。
   - 受限於 Python GIL（全域直譯器鎖），多執行緒在執行純 CPU 的 Pandas 切片迴圈時無法多核平行，2,158 檔光在記憶體算「過去 259 天丟進垃圾桶的歷史分數」就耗掉近 `9,000 秒`。
2. **【元兇 2：上櫃股 `.TWO` 三連敗盲試】`scan_orchestrator.py` 浪費逾 2,550 次跨國請求**
   - 第 `502` 行固定跑 `for suffix in [".TW", ".TWO"]:`，且失敗時連試 3 種方法 (`yf.download` ➔ `tk.history(start,end)` ➔ `tk.history('1y')`)。全市場約 850 檔上櫃股每一檔都要先拿 `.TW` 撞牆失敗 3 次才換 `.TWO`。
3. **【元兇 3：FinMind 投信 60 日鎖碼「假熔斷」漏洞】**
   - `get_trust_60d_accum()` 原本只抓 `timeout / connect` 例外才累計熔斷，未捕捉免費配額用盡時回傳之 HTTP `402 / 429` 狀態碼，導致配額耗盡後剩餘 1,700 多檔股票仍逐一發送無效 HTTP 請求。
4. **【元兇 4：多執行緒開局搶抓官方大表 ＋ UI 高頻重繪】**
   - 開局未在主執行緒預載 `get_institutional_data_for_date()`，且停牌股因最後一根 K 棒日期不同會觸發舊日期重複爬蟲；每完成 1 檔就呼叫 `progress_bar.progress()` 觸發 4,316 次 WebSocket 前端重繪。

---

## 二、 v11.7 四大零損耗極速架構改進方案

| 升級模組 | 修改檔案 | 具體技術實作細節 | 實測加速效果 |
| :--- | :--- | :--- | :--- |
| **⚡ 引擎一：NumPy 1D 陣列化 ＋ `latest_only` 通道** | `analysis_engine.py` | 1. 新增 `_sync_numpy_views()` 將所有基礎欄位轉為 1D NumPy `float64`/`bool` 陣列，以 `np.argmax`、`np.argmin` 與零拷貝陣列切片取代 DataFrame 布林過濾。<br>2. 新增 `latest_only=True` 參數：基礎均線（MA5/10/20/60、MACD、MVWAP20、Box40）全序列照算，複雜視窗標籤與推薦分數僅算最新 K 棒。 | 單檔運算由 **`4,400 ms` ➔ `45 ms`**（**提速約 100 倍**），且 52 個欄位 **100.00% 零誤差**！ |
| **🎯 引擎二：上市 `.TW` / 上櫃 `.TWO` 智慧直連路由** | `scan_orchestrator.py` | 直接讀取開局預載之 `self.official_quotes[stock_id]['source']`：若為 `'TPEx'` 第一順位直接抓 `.TWO`；若為 `'TWSE'` 直接抓 `.TW`，且非主後綴不重複跑 3 次 `Ticker.history` 備援。 | 消除 **2,550+ 次** 無效 404 請求，上櫃股抓取速度提升 3 倍。 |
| **🏛️ 引擎三：法人大表預載 ＋ 執行緒安全快取鎖** | `scan_orchestrator.py`<br>`k_radar.py` | 1. 新增 `_quotes_lock`、`_inst_lock`、`_finmind_lock` 與 `default_inst_date` 鎖定。<br>2. 於 `k_radar.py` 開局 spinner 單次預載收盤大表與三大法人大表。<br>3. 全實例共用 `HTTPAdapter(pool_connections=25, pool_maxsize=25)` 連線池，進度條改為每 10 檔批次更新。 | 執行緒內法人配對耗時 **`0 ms`**（零網路請求），消除前端卡頓。 |
| **🛡️ 引擎四：FinMind 真熔斷 ＋ 多頭潛力股按需查詢** | `scan_orchestrator.py` | 1. 捕捉 HTTP `402/429/403/5xx` 與 JSON `limit` 訊息立即啟動 `self.finmind_blocked = True`。<br>2. 僅針對「今日投信買賣超 `!= 0`、外資買超 `>= 500 張` 或收盤價 `>= MA60 * 0.95`」之多頭潛力股查詢 FinMind 60 日鎖碼。 | 省下 **70%+** 免費配額，確保真正推薦買進標的不漏失籌碼數據。 |
