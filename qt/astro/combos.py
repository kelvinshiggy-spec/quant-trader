"""Technical-strategy evaluation and astro x technical combinations (protocol sections 6-8).

    PYTHONPATH=. python -m qt.astro.combos ROOT OUT
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from . import panel as pn
from . import signals as sg
from .run_astro import astro_context
from .study import bh_threshold

N_DRAWS = 2000


def _year(ts) -> pd.Series:
    return pd.to_datetime(ts, utc=True).dt.year


def signal_close_utc(t: pd.DataFrame) -> pd.Series:
    """Close time of the signal bar (UTC): daily = 21:00 UTC of the ET date, 5-min = +5 min, crypto 1h = +1 h."""
    st = pd.to_datetime(t["signal_time"], utc=True)
    daily = t["strategy_name"].isin(["E_trend_following", "M_swing_rsi2", "K_sector_rotation"])
    crypto = t["symbol"].str.contains("/")
    out = st + pd.Timedelta(minutes=5)
    out[crypto] = st[crypto] + pd.Timedelta(hours=1)
    d = st[daily].dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize() + pd.Timedelta(hours=21)
    out[daily] = d.dt.tz_localize("UTC")
    return out


def astro_for_trades(t: pd.DataFrame, root: Path) -> pd.DataFrame:
    """'st:' states at the signal bar's close; 'ev:' windows on the session calendar (US trading days, or UTC days
    for crypto) of the signal date. Same signal set as the astro-only study (daily definitions)."""
    H, evs, voc, brad = astro_context(root)
    close = signal_close_utc(t)
    S_state = sg.states_at(H, pd.DatetimeIndex(close), hourly=False, voc=voc, brad=brad)
    S_state.index = t.index
    from ..markettime import trading_days
    import datetime as dt
    days_us = pd.DatetimeIndex(trading_days(dt.date(2015, 1, 1), dt.date(2027, 1, 31)))
    cal_us = (days_us + pd.Timedelta(hours=21)).tz_localize("UTC")
    cal_cr = pd.date_range("2015-01-01", "2027-01-31", freq="1D", tz="UTC") + pd.Timedelta(days=1)
    E_us, E_cr = sg.event_windows(evs, cal_us), sg.event_windows(evs, cal_cr)
    crypto = t["symbol"].str.contains("/").to_numpy()
    us_day = close.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    i_us = np.searchsorted(days_us.to_numpy(), us_day.to_numpy(), side="right") - 1
    cr_day = close.dt.floor("D")
    i_cr = np.searchsorted(cal_cr.to_numpy(), (cr_day + pd.Timedelta(days=1)).to_numpy(), side="left")
    ev = np.where(crypto[:, None], E_cr.to_numpy()[np.clip(i_cr, 0, len(E_cr) - 1)],
                  E_us.to_numpy()[np.clip(i_us, 0, len(E_us) - 1)])
    S_ev = pd.DataFrame(ev, index=t.index, columns=E_us.columns)
    return pd.concat([S_state, S_ev], axis=1).astype(bool)


def category_of(sym: str, info: dict) -> str:
    if "/" in sym:
        return "crypto"
    return info.get(sym, {}).get("category", "unknown")


def tech_eval(T: pd.DataFrame, out: Path) -> pd.DataFrame:
    """Per (strategy, instrument) dev screen + holdout (protocol 6 and 8)."""
    base = T[T["run"] == "base"].copy()
    x2 = T[T["run"] == "2x"].copy()
    base["entry"] = pd.to_datetime(base["entry_time"], utc=True)
    x2["entry"] = pd.to_datetime(x2["entry_time"], utc=True)
    dev_end = pd.Timestamp(pn.DEV_END, tz="UTC") + pd.Timedelta(days=1)
    rows = []
    for (s, sym), g in base.groupby(["strategy_name", "symbol"]):
        d = g[g["entry"] < dev_end]
        h = g[g["entry"] >= pd.Timestamp(pn.HOLD_START, tz="UTC")]
        r = d["r"].to_numpy(float)
        rec = {"strategy": s, "instrument": sym, "dev_trades": len(d), "dev_mean_r": float(r.mean()) if len(r) else np.nan,
               "dev_net": float(d["pnl"].sum()), "hold_trades": len(h)}
        if len(r) > 1 and r.std(ddof=1) > 0:
            tt = r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))
            rec["dev_t"], rec["dev_p"] = tt, float(2 * stats.t.sf(abs(tt), len(r) - 1))
        rows.append(rec)
    E = pd.DataFrame(rows)
    E["eligible"] = E["dev_trades"] >= 30
    thr = bh_threshold(E.loc[E["eligible"], "dev_p"].to_numpy())
    E["stage1"] = E["eligible"] & (E["dev_p"] <= thr) & (E["dev_mean_r"] > 0)
    nsurv = max(int(E["stage1"].sum()), 1)
    hold = []
    for _, row in E[E["stage1"]].iterrows():
        g = base[(base["strategy_name"] == row["strategy"]) & (base["symbol"] == row["instrument"])]
        h = g[g["entry"] >= pd.Timestamp(pn.HOLD_START, tz="UTC")]
        h2 = x2[(x2["strategy_name"] == row["strategy"]) & (x2["symbol"] == row["instrument"])
                & (x2["entry"] >= pd.Timestamp(pn.HOLD_START, tz="UTC"))]
        r = h["r"].to_numpy(float)
        rec = dict(row)
        if len(r) < 10:
            rec["h_status"] = "fewer than 10 holdout trades"
            hold.append(rec)
            continue
        tt = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if r.std(ddof=1) > 0 else 0
        yr = h.groupby(_year(h["entry_time"]))["pnl"].sum()
        rec.update(trade_perf(h))
        rec.update({"h_mean_r": float(r.mean()), "h_p_one_sided": float(stats.t.sf(tt, len(r) - 1)),
                    "h_net_1x": float(h["pnl"].sum()), "h_net_2x": float(h2["pnl"].sum()),
                    "h_years_pos": int((yr > 0).sum()), "h_years": int(len(yr))})
        rec["validated"] = bool(rec["h_p_one_sided"] < 0.05 / nsurv and rec["h_net_1x"] > 0 and rec["h_net_2x"] > 0
                                and rec["h_years_pos"] >= min(3, rec["h_years"]))
        hold.append(rec)
    H = pd.DataFrame(hold)
    E.to_csv(out / "technical_dev_screen.csv", index=False)
    if len(H):
        H.to_csv(out / "technical_holdout.csv", index=False)
    return E, H, thr


def trade_perf(h: pd.DataFrame) -> dict:
    d = pd.to_datetime(h["exit_time"], utc=True).dt.tz_convert("America/New_York").dt.date
    days = pd.bdate_range(pn.HOLD_START, pn.HOLD_END).date
    daily = h.groupby(d.to_numpy())["pnl"].sum().reindex(days, fill_value=0.0)
    eq = daily.cumsum()
    yrs = len(days) / 252
    sd = daily.std(ddof=1)
    return {"h_net_per_year": float(eq.iloc[-1] / yrs), "h_sharpe": float(daily.mean() / sd * math.sqrt(252)) if sd > 0 else 0.0,
            "h_max_dd": float((eq - eq.cummax()).min()), "h_trades_per_year": float(len(h) / yrs)}


def strategy_summary(T: pd.DataFrame, info: dict) -> pd.DataFrame:
    b = T[T["run"] == "base"].copy()
    b["period"] = np.where(pd.to_datetime(b["entry_time"], utc=True) < pd.Timestamp(pn.HOLD_START, tz="UTC"), "dev", "holdout")
    b["category"] = [category_of(s, info) for s in b["symbol"]]
    g = b.groupby(["strategy_name", "period"]).agg(trades=("r", "size"), instruments=("symbol", "nunique"),
                                                   mean_r=("r", "mean"), net=("pnl", "sum"),
                                                   win=("pnl", lambda x: float((x > 0).mean()))).reset_index()
    return g


def combo_screen(T: pd.DataFrame, S: pd.DataFrame, info: dict, root: Path, out: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    base = T[T["run"] == "base"].reset_index(drop=True)
    base["category"] = [category_of(s, info) for s in base["symbol"]]
    base["year"] = _year(base["entry_time"])
    entry = pd.to_datetime(base["entry_time"], utc=True)
    dev = (entry < pd.Timestamp(pn.DEV_END, tz="UTC") + pd.Timedelta(days=1)).to_numpy()
    hold = (entry >= pd.Timestamp(pn.HOLD_START, tz="UTC")).to_numpy()
    Z = S.loc[base.index].to_numpy(bool)
    names = S.columns
    rows = []
    for (strat, cat), g in base[dev].groupby(["strategy_name", "category"]):
        if len(g) < 60:
            continue
        idx = g.index.to_numpy()
        r = g["r"].to_numpy(float)
        Zg = Z[idx]
        for side in ("in", "out"):
            K = Zg if side == "in" else ~Zg
            k = K.sum(0)
            s_kept = K.T.astype(float) @ r
            mu_e, var_e = np.zeros(K.shape[1]), np.zeros(K.shape[1])
            for y in np.unique(g["year"]):
                m = (g["year"] == y).to_numpy()
                ry = r[m]
                Ny = len(ry)
                ky = K[m].sum(0)
                mu_e += ky * ry.mean()
                if Ny > 1:
                    var_e += ky * ry.var(ddof=1) * (Ny - ky) / (Ny - 1)
            with np.errstate(divide="ignore", invalid="ignore"):
                z = (s_kept - mu_e) / np.sqrt(var_e)
                mean_kept = s_kept / k
            p = stats.norm.sf(z)
            ok = (k >= 30) & (k <= len(g) - 10) & np.isfinite(z)
            for j in np.nonzero(ok)[0]:
                rows.append((strat, cat, names[j], side, int(k[j]), len(g), float(mean_kept[j]), float(r.mean()),
                             float(z[j]), float(p[j])))
    C = pd.DataFrame(rows, columns=["strategy", "category", "signal", "side", "kept", "n", "mean_r_kept", "mean_r_all",
                                    "z", "p_matched_random"])
    thr = bh_threshold(C["p_matched_random"].to_numpy()) if len(C) else 0.0
    C["stage1"] = (C["p_matched_random"] <= thr) & (C["mean_r_kept"] > C["mean_r_all"]) & (C["mean_r_kept"] > 0)
    # holdout
    x2 = T[T["run"] == "2x"].set_index(["symbol", "strategy_name", "signal_time"])["pnl"]
    surv = C[C["stage1"]]
    nsurv = max(len(surv), 1)
    rng = np.random.default_rng(5)
    res = []
    for _, row in surv.iterrows():
        g = base[hold & (base["strategy_name"] == row["strategy"]).to_numpy() & (base["category"] == row["category"]).to_numpy()]
        zc = S.loc[g.index, row["signal"]].to_numpy(bool)
        keep = zc if row["side"] == "in" else ~zc
        rec = dict(row)
        kept = g[keep]
        if len(kept) < 10:
            rec["h_status"] = "fewer than 10 holdout trades"
            res.append(rec)
            continue
        r = g["r"].to_numpy(float)
        obs = kept["r"].mean()
        sims = np.empty(N_DRAWS)
        yrs = g["year"].to_numpy()
        groups = [(r[yrs == y], int(keep[yrs == y].sum())) for y in np.unique(yrs)]
        for i in range(N_DRAWS):
            tot = 0.0
            for arr, kk in groups:
                if kk:
                    tot += arr[rng.choice(len(arr), kk, replace=False)].sum()
            sims[i] = tot / keep.sum()
        k2 = list(zip(kept["symbol"], kept["strategy_name"], kept["signal_time"]))
        net2 = float(x2.reindex(k2).fillna(0).sum())
        yr = kept.groupby("year")["pnl"].sum()
        rec.update(trade_perf(kept))
        rec.update({"h_kept": int(len(kept)), "h_n": int(len(g)), "h_mean_r_kept": float(obs), "h_mean_r_all": float(r.mean()),
                    "h_p_matched_random": float((np.sum(sims >= obs) + 1) / (N_DRAWS + 1)),
                    "h_random_p95": float(np.quantile(sims, 0.95)), "h_net_1x": float(kept["pnl"].sum()), "h_net_2x": net2,
                    "h_years_pos": int((yr > 0).sum()), "h_years": int(len(yr))})
        rec["validated"] = bool(rec["h_p_matched_random"] < 0.05 / nsurv and rec["h_net_1x"] > 0 and net2 > 0
                                and obs > r.mean() and obs > 0 and obs > rec["h_random_p95"]
                                and rec["h_years_pos"] >= min(3, rec["h_years"]))
        res.append(rec)
    R = pd.DataFrame(res)
    C.sort_values("p_matched_random").head(1000).to_csv(out / "combos_dev_top1000.csv", index=False)
    if len(R):
        R.to_csv(out / "combos_holdout.csv", index=False)
    (out / "combos_summary.json").write_text(json.dumps({
        "combos_tested": int(len(C)), "bh_threshold": thr, "stage1": int(C["stage1"].sum()),
        "nominal_p05_share": float((C["p_matched_random"] < 0.05).mean()) if len(C) else None,
        "validated": int(R["validated"].sum()) if len(R) and "validated" in R else 0}, indent=1))
    return C, R


def main(root: Path, out: Path):
    T = pd.read_parquet(out / "technical_trades.parquet")
    info = json.loads((root / "meta" / "daily_info.json").read_text())
    E, H, thr = tech_eval(T, out)
    strategy_summary(T, info).to_csv(out / "technical_by_strategy.csv", index=False)
    base = T[T["run"] == "base"].reset_index(drop=True)
    S = astro_for_trades(base, root)
    combo_screen(T, S, info, root, out)
    print(json.dumps({"tech_pairs": len(E), "tech_stage1": int(E["stage1"].sum()),
                      "tech_validated": int(H["validated"].sum()) if len(H) and "validated" in H else 0}))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
