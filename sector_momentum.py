# -*- coding: utf-8 -*-
"""
Kaiser 量化交易系統 v9.0 - 產業族群與板塊資金流共振引擎
"""
INDUSTRY_SECTOR_MAP = {
    "IC_DISTRIBUTOR": {"name": "IC通路雙雄/族群", "stocks": ["3702", "2347", "3036", "8070"]},
    "INDUSTRIAL_PC": {"name": "工業電腦/邊緣運算", "stocks": ["8050", "2395", "6414", "3515"]},
    "FINANCIAL_CORE": {"name": "金控雙核/核心權值", "stocks": ["2890", "2891", "2881", "2882", "2886"]},
    "STEEL_TRADITIONAL": {"name": "鋼鐵營造/傳產投信", "stocks": ["2006", "2002", "2014", "2027"]},
    "AI_SERVER_ODMS": {"name": "AI伺服器/組裝代工", "stocks": ["2382", "3231", "6669", "2317", "4938"]}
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
