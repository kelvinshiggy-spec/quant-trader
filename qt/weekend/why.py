"""Why did the rejected strategies fail? (item 7) + regime-conditional price action (item 8) + champion stats (item 9).

  python -m qt.weekend.why
Writes data-local/weekend/results/why_*.csv and champion_*.csv.

Regime test protocol (fixed before running): regimes from PRIOR-day information only, per instrument:
  trend  = 20-session efficiency ratio of session closes >= 0.30, else range
  hi-vol = ATR14 / close above its trailing 252-session median, else lo-vol
A family x asset-class x regime cell is ALLOWED if in DEVELOPMENT (<= 2022) it has >= 200 trades, mean net > 0 at
2x costs and t >= 2. The allowed cells are then evaluated once in the HOLDOUT (2023-2026-12-04): pass = mean net > 0
at 1x and 2x, PF >= 1.10, one-sided p < 0.05 / (number of allowed cells).
"""
from __future__ import annotations
import glob
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

RES = Path("data-local/weekend/results")
TR = Path("data-local/weekend/trades")
BARS = Path("data-local/weekend/bars")
SESS = {"alpaca": 570, "crypto": 570}
CLASS = {"etf_index": "index ETF", "etf": "sector/commodity ETF", "stock": "mega-cap stock", "crypto": "crypto"}


def daily_from_minutes(src, sym, start):
    fs = sorted((BARS / src / sym).glob("1m_*.parquet"))
    df = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    et = df["t"].dt.tz_convert("America/New_York")
    m = et.dt.hour * 60 + et.dt.minute - start
    df = df[(m >= 0) & (m < 390)]
    d = df.groupby(et[(m >= 0) & (m < 390)].dt.date).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"),
                                                          c=("c", "last"))
    d.index = pd.to_datetime(d.index)
    er = ((d.c - d.c.shift(20)).abs() / d.c.diff().abs().rolling(20).sum())
    pc = d.c.shift(1)
    tr = np.maximum(d.h - d.l, np.maximum((d.h - pc).abs(), (d.l - pc).abs()))
    atrp = tr.rolling(14).mean() / d.c
    med = atrp.rolling(252, min_periods=120).median()
    reg = pd.DataFrame({"trend": (er >= 0.30).map({True: "trend", False: "range"}),
                        "vol": (atrp > med).map({True: "hi-vol", False: "lo-vol"})}).shift(1)   # prior day only
    reg.loc[er.shift(1).isna() | med.shift(1).isna(), :] = np.nan
    return reg


def tstat(x):
    return float(stats.ttest_1samp(x, 0).statistic) if len(x) > 2 and np.std(x) > 0 else np.nan


def cell(g):
    r = g["net"].to_numpy()
    gp, gl = r[r > 0].sum(), -r[r < 0].sum()
    return pd.Series(dict(trades=len(g), win=(r > 0).mean(), gross_bps=g["gross"].mean() * 1e4,
                          cost_bps=(g["gross"] - g["net"]).mean() * 1e4, net_bps=r.mean() * 1e4,
                          net2x_bps=g["net2x"].mean() * 1e4, pf=gp / gl if gl > 0 else np.inf, t=tstat(r),
                          avg_win_bps=r[r > 0].mean() * 1e4 if (r > 0).any() else np.nan,
                          avg_loss_bps=r[r < 0].mean() * 1e4 if (r < 0).any() else np.nan))


def main():
    T = pd.concat([pd.read_parquet(f) for f in sorted(TR.glob("alpaca__*.parquet")) + sorted(TR.glob("crypto__*.parquet"))],
                  ignore_index=True)
    T["date"] = pd.to_datetime(T["date"])
    T["cls"] = T["cost_key"].map(CLASS)
    T["period"] = np.where(T.date <= "2022-12-31", "dev", "holdout")
    # ---- item 7: decomposition
    dec = T.groupby(["family", "cls", "period"]).apply(cell).reset_index()
    dec.to_csv(RES / "why_decomposition.csv", index=False)
    fam = T.groupby(["family", "period"]).apply(cell).reset_index()
    fam.to_csv(RES / "why_by_family.csv", index=False)
    var = T.groupby(["variant", "period"]).apply(cell).reset_index()
    var.to_csv(RES / "why_by_variant.csv", index=False)
    yr = T.groupby(["family", T.date.dt.year]).apply(lambda g: g["gross"].mean() * 1e4).unstack()
    yr.to_csv(RES / "why_gross_bps_by_year.csv")
    exits = T.groupby(["family", "how"]).size().unstack(fill_value=0)
    exits.to_csv(RES / "why_exit_mix.csv")
    # ---- item 8: regimes
    regs = []
    for (src, sym), g in T.groupby(["source", "symbol"]):
        R = daily_from_minutes(src, sym, SESS[src])
        x = g.join(R, on="date")
        regs.append(x)
    X = pd.concat(regs, ignore_index=True).dropna(subset=["trend", "vol"])
    X["regime"] = X["trend"] + "/" + X["vol"]
    rc = X.groupby(["family", "cls", "regime", "period"]).apply(cell).reset_index()
    rc.to_csv(RES / "why_regime_cells.csv", index=False)
    dv = rc[rc.period == "dev"]
    allowed = dv[(dv.trades >= 200) & (dv.net2x_bps > 0) & (dv.t >= 2)][["family", "cls", "regime"]]
    k = max(len(allowed), 1)
    out = []
    for _, a in allowed.iterrows():
        h = X[(X.family == a.family) & (X.cls == a.cls) & (X.regime == a.regime) & (X.period == "holdout")]
        c = cell(h)
        p = stats.ttest_1samp(h["net"], 0).pvalue / 2 if len(h) > 2 else 1.0
        p = p if c.net_bps > 0 else 1 - p
        c["p_one"] = p
        c["pass"] = bool(c.net_bps > 0 and c.net2x_bps > 0 and c.pf >= 1.10 and p < 0.05 / k)
        out.append(dict(family=a.family, cls=a.cls, regime=a.regime, **c.to_dict()))
    pd.DataFrame(out).to_csv(RES / "why_regime_holdout.csv", index=False)
    print("regime cells allowed in dev:", len(allowed), "pass holdout:", sum(o["pass"] for o in out))
    # ---- item 9: champion stats (QQQ proxy, 1 MNQ, Dec 2 cost model)
    C = pd.read_csv(RES / "champion_qqq_mnq_trades.csv", parse_dates=["date"])
    T0 = T[(T.variant == "noise_champion") & (T.symbol == "QQQ")].reset_index(drop=True)
    C["risk_usd"] = T0["risk"].to_numpy() * C["entry"] * 82      # 2 band widths in $ per MNQ
    C["R"] = C["pnl_usd"] / C["risk_usd"]
    sess = pd.read_csv(RES / "qqq_sessions.csv", parse_dates=["date"])["date"]

    def st(g, ndays):
        p = g["pnl_usd"].to_numpy()
        eq = g.groupby("date")["pnl_usd"].sum().cumsum()
        return pd.Series(dict(trades=len(g), sessions=ndays, trades_per_week=len(g) / max(ndays, 1) * 5,
                              days_with_trade=g.date.nunique() / max(ndays, 1), win_rate=(p > 0).mean(),
                              net_usd=p.sum(), pf=p[p > 0].sum() / -p[p < 0].sum(),
                              avg_win=p[p > 0].mean(), avg_loss=p[p < 0].mean(),
                              realized_rr=p[p > 0].mean() / -p[p < 0].mean(), avg_R=g["R"].mean(),
                              max_dd_usd=(eq - eq.cummax()).min() if len(eq) else 0.0))
    yrs = pd.DataFrame({y: st(g, int((sess.dt.year == y).sum())) for y, g in C.groupby(C.date.dt.year)}).T
    yrs.loc["all"] = st(C, len(sess))
    yrs.to_csv(RES / "champion_yearly.csv")
    d = C.groupby("date")["pnl_usd"].sum().reindex(sess, fill_value=0.0)
    mo = d.groupby(d.index.to_period("M")).agg(["sum", "count"])
    mo["trades"] = C.groupby(C.date.dt.to_period("M")).size().reindex(mo.index, fill_value=0)
    mo.to_csv(RES / "champion_monthly.csv")
    wk = d.groupby(d.index.to_period("W-FRI")).sum()
    wk.to_csv(RES / "champion_weekly.csv")
    print(yrs.round(2).to_string())
    print("months positive", (mo["sum"] > 0).mean(), "weeks positive", (wk > 0).mean(), "worst week", wk.min(),
          "worst month", mo["sum"].min())


if __name__ == "__main__":
    main()
