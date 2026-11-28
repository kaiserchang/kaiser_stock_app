#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Kaiser 北極星掃描雷達本機 A/B 實盤歷史回測腳本 (backtest_v124_vs_v125.py)
================================================================================
用途：
  直接在凱哥 Mac 本機抓取真實 400 天歷史日 K（Yahoo Finance），
  針對過去歷史掃描紀錄（或指定 CSV 資料夾）逐檔重跑：
    - 對照組 (v12.4)：ENABLE_WYCKOFF_ENGINE = False
    - 實驗組 (v12.5)：ENABLE_WYCKOFF_ENGINE = True
  並自動計算未來 T+1 / T+3 / T+5 真實報酬率與 -5% 停損觸發率，
  輸出 `backtest_v124_vs_v125_report.csv` 供凱哥與小K 實證檢驗！

使用方式：
  python3 backtest_v124_vs_v125.py --scans-dir ./daily_scans
  (若未指定 --scans-dir，預設針對內建代表性台股樣本池做近 20 交易日滾動 A/B 回測)
================================================================================
"""
import os
import re
import glob
import argparse
import warnings
import pandas as pd
warnings.filterwarnings('ignore', category=pd.errors.PerformanceWarning)
import numpy as np
import yfinance as yf
import analysis_engine as ae


def fetch_tw_ohlcv(code: str, period: str = "1y") -> pd.DataFrame:
    for suffix in (".TW", ".TWO"):
        try:
            df = yf.download(f"{code}{suffix}", period=period, progress=False, auto_adjust=False)
            if df is not None and not df.empty and len(df) >= 80:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                df = df[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()
                df["Foreign_Buy"] = 0.0
                df["Trust_Buy"] = 0.0
                df["Dealer_Buy"] = 0.0
                return df
        except Exception:
            continue
    return pd.DataFrame()


def collect_candidates(scans_dir: str, max_per_day: int = 12):
    pairs = []
    if scans_dir and os.path.isdir(scans_dir):
        csvs = sorted(glob.glob(os.path.join(scans_dir, "**", "推薦買進_*.csv"), recursive=True))
        for p in csvs:
            m = re.search(r"(202\d-\d{2}-\d{2})", os.path.basename(p))
            if not m:
                continue
            dt_str = m.group(1)
            try:
                df_c = pd.read_csv(p, dtype=str)
                col_code = "代碼" if "代碼" in df_c.columns else df_c.columns[0]
                for code in df_c[col_code].head(max_per_day):
                    c = re.sub(r"[^0-9A-Za-z]", "", str(code))
                    if c:
                        pairs.append((dt_str, c))
            except Exception:
                continue
    return pairs


def evaluate_pair(df_full: pd.DataFrame, target_date: str, code: str):
    idx_dates = df_full.index.strftime("%Y-%m-%d")
    matches = np.where(idx_dates <= target_date)[0]
    if len(matches) < 80:
        return None
    pos = int(matches[-1])
    if pos + 5 >= len(df_full):
        return None

    sub_df = df_full.iloc[: pos + 1].copy()
    entry_c = float(df_full.iloc[pos]["Close"])
    t1_ret = (float(df_full.iloc[pos + 1]["Close"]) - entry_c) / entry_c * 100.0
    t3_ret = (float(df_full.iloc[pos + 3]["Close"]) - entry_c) / entry_c * 100.0
    t5_ret = (float(df_full.iloc[pos + 5]["Close"]) - entry_c) / entry_c * 100.0
    min_5d_low = float(df_full.iloc[pos + 1 : pos + 6]["Low"].min())
    stop_hit = ((min_5d_low - entry_c) / entry_c * 100.0) <= -5.0

    # v12.4 baseline
    ae.ENABLE_WYCKOFF_ENGINE = False
    r124 = ae.KaiserTradeEngine(sub_df.copy(), stock_code=code, latest_only=True).run_analysis().iloc[-1]
    sc124 = int(r124["RecommendationScore"])

    # v12.5 Wyckoff
    ae.ENABLE_WYCKOFF_ENGINE = True
    r125 = ae.KaiserTradeEngine(sub_df.copy(), stock_code=code, latest_only=True).run_analysis().iloc[-1]
    sc125 = int(r125["RecommendationScore"])

    flags = []
    if bool(r125.get("Is_Wyckoff_Effort_Divergence", False)):
        flags.append("巨量滯漲")
    if bool(r125.get("Is_Wyckoff_UTAD", False)):
        flags.append("UTAD")
    if bool(r125.get("Is_Wyckoff_SOW_LPSY", False)):
        flags.append("LPSY")
    if bool(r125.get("Is_Wyckoff_Spring", False)):
        flags.append("Spring")
    if bool(r125.get("Is_Wyckoff_Lock_Markup", False)):
        flags.append("鎖倉拉升")
    if "無底急噴排雷" in str(r125.get("EntryStrategy", "")):
        flags.append("無底急噴")

    return {
        "掃描日": idx_dates[pos],
        "代碼": code,
        "收盤價": round(entry_c, 2),
        "v12.4分數": sc124,
        "v12.5分數": sc125,
        "分數變化": sc125 - sc124,
        "40D區間POC": float(r125.get("Range_POC_40D", 0.0)),
        "因果天數": int(r125.get("Wyckoff_Cause_Days", 0)),
        "威科夫標籤": "、".join(flags) if flags else "-",
        "T+1報酬%": round(t1_ret, 2),
        "T+3報酬%": round(t3_ret, 2),
        "T+5報酬%": round(t5_ret, 2),
        "5日觸損(-5%)": "是" if stop_hit else "否",
    }


def main():
    parser = argparse.ArgumentParser(description="Kaiser v12.4 vs v12.5 本機 A/B 實盤回測腳本")
    parser.add_argument("--scans-dir", default="", help="包含歷史 推薦買進_YYYY-MM-DD_*.csv 的資料夾路徑")
    parser.add_argument("--out", default="backtest_v124_vs_v125_report.csv", help="輸出 CSV 檔名")
    args = parser.parse_args()

    pairs = collect_candidates(args.scans_dir)
    if not pairs:
        print("ℹ️ 未指定 --scans-dir 或查無歷史 CSV，改用內建 10 檔代表性台股近 15 個交易日抽樣回測...")
        sample_codes = ["2330", "2317", "2377", "3702", "1101", "2618", "2610", "2891", "0050", "0052"]
        sample_dates = pd.bdate_range(end=pd.Timestamp.today() - pd.Timedelta(days=8), periods=5).strftime("%Y-%m-%d").tolist()
        pairs = [(d, c) for d in sample_dates for c in sample_codes]

    cache_df = {}
    rows = []
    for dt_str, code in pairs:
        if code not in cache_df:
            cache_df[code] = fetch_tw_ohlcv(code)
        df_full = cache_df[code]
        if df_full.empty:
            continue
        rec = evaluate_pair(df_full, dt_str, code)
        if rec:
            rows.append(rec)

    if not rows:
        print("⚠️ 無有效回測樣本（請確認網路連線或歷史 CSV 路徑）。")
        return

    res_df = pd.DataFrame(rows)
    res_df.to_csv(args.out, index=False, encoding="utf-8-sig")
    print(f"✅ 已產出 A/B 回測報表：{args.out}（共 {len(res_df)} 筆樣本）\n")

    for label, sub in [
        ("v12.4 高分池 (>=100分)", res_df[res_df["v12.4分數"] >= 100]),
        ("v12.5 高分池 (>=100分)", res_df[res_df["v12.5分數"] >= 100]),
        ("v12.5 排雷降分名單 (分數變化 < 0)", res_df[res_df["分數變化"] < 0]),
        ("v12.5 Spring/因果加分名單 (分數變化 > 0)", res_df[res_df["分數變化"] > 0]),
    ]:
        if len(sub) == 0:
            print(f"- {label}: 0 筆")
            continue
        w1 = (sub["T+1報酬%"] > 0).mean() * 100
        w5 = (sub["T+5報酬%"] > 0).mean() * 100
        st_r = (sub["5日觸損(-5%)"] == "是").mean() * 100
        avg5 = sub["T+5報酬%"].mean()
        print(f"- {label} (N={len(sub)}): T+1勝率 {w1:.1f}% | T+5勝率 {w5:.1f}% | T+5均報 {avg5:+.2f}% | 5日觸損率 {st_r:.1f}%")


if __name__ == "__main__":
    main()
