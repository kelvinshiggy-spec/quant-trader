"""Score the weekend replay per PROTOCOL.md: validation (dev / holdout), reporting windows, adaptive selection,
champion comparison, recent futures/FX conditions. Writes JSON/CSV into data-local/weekend/results/.

  python -m qt.weekend.analyze
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

TR = Path("data-local/weekend/trades")
RES = Path("data-local/weekend/results")
NOTIONAL = 10_000.0
DEV_END = pd.Timestamp("2022-12-31")
HOLD0 = pd.Timestamp("2023-01-01")
LAST = pd.Timestamp("2026-12-04")
NEW_FAMILIES = {"orb_breakout", "pdhl_sweep", "gap_fade"}
WINDOWS = {"1 week": 7, "2 weeks": 14, "1 month": 30, "3 months": 91, "6 months": 182, "1 year": 365,
           "2 years": 730, "5 years": 1826, "full": 10_000}


def load():
    T = pd.concat([pd.read_parquet(f) for f in sorted(TR.glob("*.parquet"))], ignore_index=True)
    T["date"] = pd.to_datetime(T["date"])
    T["usd"] = T["net"] * NOTIONAL
    T["usd2x"] = T["net2x"] * NOTIONAL
    T["long_hist"] = T["source"].isin(["alpaca", "crypto"])
    return T


def summ(x: pd.DataFrame, col="net") -> dict:
    n = len(x)
    if n == 0:
        return dict(trades=0)
    r = x[col].to_numpy()
    win = float((r > 0).mean())
    gp, gl = r[r > 0].sum(), -r[r < 0].sum()
    t, p2 = stats.ttest_1samp(r, 0.0) if n > 2 and r.std() > 0 else (np.nan, np.nan)
    p1 = p2 / 2 if t > 0 else 1 - p2 / 2 if np.isfinite(p2) else np.nan
    daily = x.groupby("date")[col].sum() * NOTIONAL
    eq = daily.cumsum()
    dd = float((eq - eq.cummax()).min()) if len(eq) else 0.0
    sh = float(daily.mean() / daily.std() * np.sqrt(252)) if len(daily) > 5 and daily.std() > 0 else np.nan
    return dict(trades=n, win_rate=round(win, 4), mean_bps=round(float(r.mean()) * 1e4, 2),
                net_usd=round(float(r.sum()) * NOTIONAL, 0), pf=round(float(gp / gl), 3) if gl > 0 else np.inf,
                t=round(float(t), 2) if np.isfinite(t) else None, p_one=float(p1) if np.isfinite(p1) else None,
                max_dd_usd=round(dd, 0), sharpe_daily=round(sh, 2) if np.isfinite(sh) else None,
                days=int(daily.shape[0]))


def holm(p: pd.Series) -> pd.Series:
    p = p.fillna(1.0)
    m = len(p)
    o = p.sort_values()
    adj = np.minimum(1, np.maximum.accumulate(o.to_numpy() * (m - np.arange(m))))
    return pd.Series(adj, index=o.index).reindex(p.index)


def validation(T):
    L = T[T.long_hist]
    rows = []
    for (v, s), g in L.groupby(["variant", "symbol"]):
        dv, ho = g[g.date <= DEV_END], g[g.date >= HOLD0]
        a, b = summ(dv), summ(ho)
        a2, b2 = summ(dv, "net2x"), summ(ho, "net2x")
        yrs = ho.groupby(ho.date.dt.year)["net"].sum()
        rows.append(dict(variant=v, family=g.family.iloc[0], symbol=s, new=g.family.iloc[0] in NEW_FAMILIES,
                         dev_trades=a.get("trades", 0), dev_win=a.get("win_rate"), dev_mean_bps=a.get("mean_bps"),
                         dev_mean2x_bps=a2.get("mean_bps"), dev_pf=a.get("pf"), dev_p=a.get("p_one"),
                         hold_trades=b.get("trades", 0), hold_win=b.get("win_rate"), hold_mean_bps=b.get("mean_bps"),
                         hold_mean2x_bps=b2.get("mean_bps"), hold_pf=b.get("pf"), hold_p=b.get("p_one"),
                         hold_net_usd=b.get("net_usd"), hold_dd_usd=b.get("max_dd_usd"),
                         hold_sharpe=b.get("sharpe_daily"), hold_years_pos=int((yrs > 0).sum()),
                         hold_years=int(len(yrs))))
    V = pd.DataFrame(rows)
    tested = V.dev_trades >= 100
    V["dev_holm"] = np.nan
    V.loc[tested, "dev_holm"] = holm(V.loc[tested, "dev_p"])
    V["stage1"] = (tested & (V.dev_mean_bps > 0) & (V.dev_mean2x_bps > 0) & (V.dev_pf >= 1.10)
                   & (V.dev_holm <= 0.05))
    V["stage2"] = (V.stage1 & (V.hold_mean_bps > 0) & (V.hold_mean2x_bps > 0) & (V.hold_pf >= 1.10)
                   & (V.hold_p < 0.05) & (V.hold_years_pos >= 3))
    V["status"] = np.where(V.stage2 & V.new, "VALIDATED (new)",
                  np.where(V.stage2, "passes again (replication)",
                  np.where(V.stage1, "failed holdout", "failed development")))
    return V


def pooled(T):
    L = T[T.long_hist]
    rows = []
    for v, g in L.groupby("variant"):
        for per, x in (("dev", g[g.date <= DEV_END]), ("holdout", g[g.date >= HOLD0])):
            s = summ(x); s2 = summ(x, "net2x")
            rows.append(dict(variant=v, family=g.family.iloc[0], period=per, instruments=x.symbol.nunique(),
                             **s, mean2x_bps=s2.get("mean_bps")))
    return pd.DataFrame(rows)


def windows(T, keys=("variant",), mask=None):
    X = T if mask is None else T[mask]
    rows = []
    for k, g in X.groupby(list(keys)):
        for w, d in WINDOWS.items():
            x = g[g.date > LAST - pd.Timedelta(days=d)]
            s = summ(x)
            rows.append(dict(zip(keys, k if isinstance(k, tuple) else (k,)), window=w, **s))
    return pd.DataFrame(rows)


def er20(daily_close: pd.Series) -> pd.Series:
    ch = (daily_close - daily_close.shift(20)).abs()
    vol = daily_close.diff().abs().rolling(20).sum()
    return (ch / vol).shift(1)       # known before the session


def adaptive(T, regime_aware=False):
    """Monthly walk-forward selector per instrument (long-history only). Returns the selected trades."""
    L = T[T.long_hist].copy()
    L["month"] = L.date.dt.to_period("M")
    if regime_aware:
        reg = {}
        for s, g in L.groupby("symbol"):
            px = g.groupby("date")["entry"].first()       # proxy close series (first entry price of the day)
            reg[s] = (er20(px) >= 0.3).map({True: "trend", False: "range"})
        L["regime"] = [reg[s].get(d, "range") for s, d in zip(L.symbol, L.date)]
    else:
        L["regime"] = "all"
    look = 24 if regime_aware else 12
    out = []
    months = sorted(L.month.unique())
    for s, g in L.groupby("symbol"):
        for m in months:
            past = g[(g.month < m) & (g.month >= m - look)]
            cur = g[g.month == m]
            if cur.empty or past.month.nunique() < look // 2:
                continue
            for r, cr in cur.groupby("regime"):
                pr = past[past.regime == r]
                st = pr.groupby("variant").agg(n=("net", "size"), m=("net", "mean"), m2=("net2x", "mean"))
                st = st[(st.n >= 20) & (st.m2 > 0)]
                if st.empty:
                    continue
                best = st.m.idxmax()
                out.append(cr[cr.variant == best])
    return pd.concat(out, ignore_index=True) if out else L.iloc[:0]


def champion_mnq(T):
    """Frozen champion on QQQ in MNQ-equivalent dollars, exactly the Dec 2 cost model (1 MNQ, no sizing)."""
    c = T[(T.variant == "noise_champion") & (T.symbol == "QQQ")].copy()
    hs, tick = 0.125 / 41, 0.25 / 41
    c["usd_mnq"] = (c.side * (c.exit - c.entry) - 2 * hs - np.where(c.how == "stop", tick, 0)
                    + np.where(c.how == "target", hs, 0)) * 82 - 1.24
    c["mae_usd"] = c.mae * c.entry * 82 - 2 * hs * 82 - 1.24
    c["mfe_usd"] = c.mfe * c.entry * 82 - 2 * hs * 82 - 1.24
    return c


def periodic(x: pd.DataFrame, col: str):
    d = x.groupby("date")[col].sum()
    w = d.groupby(d.index.to_period("W-FRI")).sum()
    m = d.groupby(d.index.to_period("M")).sum()
    out = {}
    for name, s in (("daily", d), ("weekly", w), ("monthly", m)):
        out[name] = dict(n=int(len(s)), mean=round(float(s.mean()), 1), median=round(float(s.median()), 1),
                         pct_positive=round(float((s > 0).mean()), 3), best=round(float(s.max()), 0),
                         worst=round(float(s.min()), 0))
    out["last_20_days"] = {str(k.date()): round(float(v), 0) for k, v in d.tail(20).items()}
    out["last_12_weeks"] = {str(k): round(float(v), 0) for k, v in w.tail(12).items()}
    out["last_12_months"] = {str(k): round(float(v), 0) for k, v in m.tail(12).items()}
    return out


def main():
    RES.mkdir(parents=True, exist_ok=True)
    T = load()
    cov = (T.groupby(["source", "symbol"]).agg(first=("date", "min"), last=("date", "max"), trades=("net", "size"),
                                               days=("date", "nunique")).reset_index())
    cov.to_csv(RES / "coverage.csv", index=False)
    V = validation(T); V.to_csv(RES / "validation.csv", index=False)
    P = pooled(T); P.to_csv(RES / "pooled.csv", index=False)
    W = windows(T, ("variant",), T.long_hist); W.to_csv(RES / "windows_by_variant.csv", index=False)
    R = T[~T.long_hist]
    recent = pd.DataFrame([dict(variant=v, **summ(g)) for v, g in R.groupby("variant")])
    recent.to_csv(RES / "recent_futures_fx_by_variant.csv", index=False)
    recent_i = pd.DataFrame([dict(variant=v, symbol=s, **summ(g)) for (v, s), g in R.groupby(["variant", "symbol"])])
    recent_i.to_csv(RES / "recent_futures_fx_by_instrument.csv", index=False)
    C = champion_mnq(T)
    C[["date", "side", "entry", "exit", "how", "usd_mnq", "mae_usd", "mfe_usd"]].rename(
        columns={"usd_mnq": "pnl_usd"}).to_csv(RES / "champion_qqq_mnq_trades.csv", index=False)
    champ = {}
    for w, d in WINDOWS.items():
        x = C[C.date > LAST - pd.Timedelta(days=d)]
        dd = x.groupby("date").usd_mnq.sum()
        eq = dd.cumsum()
        champ[w] = dict(trades=len(x), win_rate=round(float((x.usd_mnq > 0).mean()), 3) if len(x) else None,
                        net_usd=round(float(x.usd_mnq.sum()), 0),
                        pf=round(float(x.usd_mnq[x.usd_mnq > 0].sum() / -x.usd_mnq[x.usd_mnq < 0].sum()), 2)
                        if (x.usd_mnq < 0).any() else None,
                        max_dd_usd=round(float((eq - eq.cummax()).min()), 0) if len(eq) else 0)
    ad = {}
    for name, ra in (("adaptive_best_recent", False), ("adaptive_regime", True)):
        A = adaptive(T, ra)
        A.to_parquet(RES / f"{name}_trades.parquet")
        ad[name] = dict(all=summ(A[A.date >= "2018-01-01"]), dev=summ(A[(A.date >= "2018-01-01") & (A.date <= DEV_END)]),
                        holdout=summ(A[A.date >= HOLD0]),
                        holdout_2x=summ(A[A.date >= HOLD0], "net2x"),
                        by_year={int(y): round(float(g.usd.sum()), 0) for y, g in A.groupby(A.date.dt.year)},
                        picks=A.groupby("family").size().to_dict())
    hw = V[(V.hold_trades >= 30) & (V.hold_win >= 0.70)].sort_values("hold_win", ascending=False)
    out = dict(coverage_rows=len(cov), variants=int(T.variant.nunique()), instruments=int(T.symbol.nunique()),
               trades=int(len(T)), validated_new=V[V.status == "VALIDATED (new)"].to_dict("records"),
               replication_pass=V[V.status == "passes again (replication)"].to_dict("records"),
               stage1=V[V.stage1].to_dict("records"), champion_windows=champ,
               champion_periodic=periodic(C, "usd_mnq"), adaptive=ad, win70=hw.head(40).to_dict("records"),
               tested_pairs=int((V.dev_trades >= 100).sum()))
    (RES / "summary.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: out[k] for k in ("variants", "instruments", "trades", "tested_pairs")}, default=str))
    print("validated new:", len(out["validated_new"]), "replication pass:", len(out["replication_pass"]),
          "stage1:", len(out["stage1"]))


if __name__ == "__main__":
    main()
