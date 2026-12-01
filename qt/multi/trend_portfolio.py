"""Secondary test: cross-asset trend following as a PORTFOLIO, fixed literature parameters, no fitting.

Written 2026-12-01 ~21:33 UTC AFTER the primary per-instrument study (which showed daily trend rules positive but
too few trades per instrument to pass). So this is post-hoc-informed; the parameters are the canonical published
ones, not chosen from our data: (a) Faber 2007 10-month/200-day SMA, long-only, flat otherwise;
(b) Moskowitz-Ooi-Pedersen 2012 12-month time-series momentum, long if 252-day return > 0 else flat (long-only,
since crypto cannot be shorted on Alpaca and a cash account cannot short).
Execution: signal at close t, position held from close t+1 (one extra day of lag, conservative). Costs per side as
in study.COST charged on every position change. Equal weight across instruments, daily rebalanced weights.
Compared with equal-weight buy-and-hold of the same instruments.
PASS (fixed now): on TEST (2023-01..2026-11) Sharpe >= buy-and-hold Sharpe AND max drawdown smaller AND CAGR > 0,
and also Sharpe > 0 on DEV (2016-2022).
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from qt.multi.study import ROOT, CRYPTO, cost_bps

ETFS = ["GLD", "SLV", "GDX", "USO", "UNG", "DBA", "DBC", "CPER", "PPLT", "PALL", "UUP", "FXE", "FXY", "FXB", "FXA",
        "FXC", "SPY", "QQQ", "IWM", "TLT"]   # IAU/GDXJ left out: duplicates of GLD/GDX


def closes(syms):
    return pd.DataFrame({s: pd.read_parquet(ROOT / "daily" / f"{s}.parquet").set_index("t").c for s in syms}).sort_index()


def run(C: pd.DataFrame, rule: str, days_per_year: int):
    ret = C.pct_change()
    if rule == "sma200":
        sig = (C > C.rolling(200).mean()).astype(float)
    else:
        sig = (C / C.shift(252) - 1 > 0).astype(float)
    sig = sig.where(C.notna())
    pos = sig.shift(2)  # decided at close t, held from close t+1
    costs = pd.Series({s: cost_bps(s) / 1e4 for s in C.columns})
    turn = pos.diff().abs().fillna(0)
    avail = C.notna() & C.rolling(253).count().ge(253)  # same start for both rules and the benchmark
    w = avail.astype(float).div(avail.sum(axis=1), axis=0).fillna(0)
    strat = (w * (pos.fillna(0) * ret.fillna(0) - turn * costs)).sum(axis=1)
    bh = (w * ret.fillna(0)).sum(axis=1)
    first = avail.any(axis=1).idxmax()
    return strat[strat.index > first], bh[bh.index > first]


def metrics(r, dpy):
    if len(r) < 20:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / dpy
    return dict(cagr=float(eq.iloc[-1] ** (1 / yrs) - 1), vol=float(r.std() * np.sqrt(dpy)),
                sharpe=float(r.mean() / r.std() * np.sqrt(dpy)) if r.std() > 0 else 0.0,
                maxdd=float((eq / eq.cummax() - 1).min()), total=float(eq.iloc[-1] - 1))


def main(out):
    split = pd.Timestamp("2023-01-01", tz="UTC")
    res = {}
    for name, syms, dpy in (("etf_20", ETFS, 252), ("crypto_3", sorted(CRYPTO), 365)):
        C = closes(syms)
        for rule in ("sma200", "tsmom12"):
            s, b = run(C, rule, dpy)
            row = {}
            for per, m in (("dev", s.index < split), ("test", s.index >= split), ("all", s.index == s.index)):
                row[per] = dict(strategy=metrics(s[m], dpy), buyhold=metrics(b[m], dpy))
            t, d = row["test"], row["dev"]
            row["passed"] = bool(t["strategy"] and t["strategy"]["sharpe"] >= t["buyhold"]["sharpe"]
                                 and t["strategy"]["maxdd"] > t["buyhold"]["maxdd"] and t["strategy"]["cagr"] > 0
                                 and d["strategy"].get("sharpe", -1) > 0)
            res[f"{name}|{rule}"] = row
    json.dump(res, open(out, "w"), indent=1)
    for k, v in res.items():
        print(k, "PASS" if v["passed"] else "FAIL")
        for per in ("dev", "test", "all"):
            s, b = v[per]["strategy"], v[per]["buyhold"]
            if s:
                print(f"  {per:4s} trend cagr {s['cagr']:+.1%} sharpe {s['sharpe']:.2f} dd {s['maxdd']:.1%} | "
                      f"buy&hold cagr {b['cagr']:+.1%} sharpe {b['sharpe']:.2f} dd {b['maxdd']:.1%}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "results" / "trend_portfolio.json"))
