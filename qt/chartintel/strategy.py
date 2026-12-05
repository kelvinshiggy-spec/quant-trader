"""AI_chart: the chart-intelligence engine as an independent, deterministic research strategy.

Rule fixed in qt/chartintel/PROTOCOL.md before validation (not tuned). Long-only (cash account, like the rest of
the stock book). Needs a frame that carries the existing intraday features (bars_left, adv, session) AND the
aligned chart-intelligence columns (5m_*, 15m_*, 1h_*, 1d_*, c_*). Use qt.chartintel.mtf.build + join, or the
helper `attach()` below.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..strategies.base import ExitPlan, Strategy, frame
from . import evaluator as ev

MIN_SCORE = 65.0
MIN_BARS_LEFT = 12          # 12 five-minute bars = no new entries after 15:00 ET


def attach(intraday_feats: pd.DataFrame, chart: pd.DataFrame) -> pd.DataFrame:
    """Join chart-intelligence columns onto an existing intraday feature frame (same index)."""
    cols = [c for c in chart.columns if c[:3] in ("5m_", "1m_", "15m") or c.startswith(("1h_", "1d_", "c_", "p_"))]
    out = intraday_feats.join(chart[cols], how="left", rsuffix="_ci")
    return out


def structural_stop(f: pd.DataFrame, b: str = "5m") -> pd.Series:
    c, a = f["close"], f[f"{b}_atr"]
    base = f[f"{b}_sl_last"]
    dem = f.get(f"{b}_demand_lo")
    if dem is not None:
        base = np.where((f.get(f"{b}_in_demand", 0) > 0) & dem.notna(), np.fmin(base, dem), base)
    st = pd.Series(base, index=f.index) - 0.25 * a
    st = st.where(st < c, c - 0.5 * a)
    return st.clip(lower=c - 3.0 * a, upper=c - 0.5 * a)


@dataclass
class ChartAIStrategy(Strategy):
    name: str = "AI_chart"
    letter: str = "AI"
    version: str = ev.VERSION
    timeframe: str = "5Min"
    description: str = ("Deterministic chart intelligence: BOS / CHoCH / liquidity sweep / reversal candle at demand "
                        "or support, confirmed by the multi-timeframe quality score >= 65.")
    defaults: dict = field(default_factory=lambda: {"min_score": MIN_SCORE, "target_r": 2.0})

    def exit_plan(self) -> ExitPlan:
        return ExitPlan(target_r=self.p("target_r"), flatten_eod=True)

    def signals(self, f: pd.DataFrame) -> pd.DataFrame:
        b = "5m"
        need = [f"{b}_bos", f"{b}_sl_last", "1h_trend"]
        if any(c not in f for c in need):
            return frame(f, pd.Series(False, index=f.index), f["close"] * 0)
        g = lambda c: f[c].fillna(0)  # noqa: E731
        trig = ((g(f"{b}_bos") > 0) | (g(f"{b}_choch") > 0) | (g(f"{b}_sweep") > 0)
                | (((g("c_bull_engulf") > 0) | (g("c_hammer") > 0))
                   & ((g(f"{b}_in_demand") > 0) | (f[f"{b}_sup_dist"].fillna(99) <= 0.5))))
        stop = structural_stop(f, b)
        sc = ev.score_frame(f, 1, f["close"], stop, None, "trend", b)
        ok = (trig & (sc["score"] >= self.p("min_score")) & ~sc["vetoed"] & (f["1h_trend"].fillna(0) >= 0)
              & (f["bars_left"] >= MIN_BARS_LEFT) & (f["minutes"] >= 5))
        return frame(f, ok, stop, strength=sc["score"])

    def explain(self, r):
        return {"5m BOS": r.get("5m_bos"), "5m CHoCH": r.get("5m_choch"), "5m sweep": r.get("5m_sweep"),
                "1h trend": r.get("1h_trend")}
