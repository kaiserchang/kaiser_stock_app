# -*- coding: utf-8 -*-
"""
Kaiser 量化交易系統 v9.0 - 大盤多空風格雷達探針
"""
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
