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


def day_calendars(root: Path):
    """Astro signal matrices on two day calendars: US trading days (state at 21:00 UTC) and UTC days for crypto
    (state at the 24:00 UTC close). Combos look trades up by day so that a placebo shift moves whole days, which keeps
    the same-day clustering of trades (many instruments signal on the same date)."""
    import datetime as dt
    from ..markettime import trading_days
    H, evs, voc, brad = astro_context(root)
    days_us = pd.DatetimeIndex(trading_days(dt.date(2015, 1, 2), dt.date(2026, 12, 31)))
    cal_us = (days_us + pd.Timedelta(hours=21)).tz_localize("UTC")
    days_cr = pd.date_range("2015-01-01", "2026-12-31", freq="1D")
    cal_cr = (days_cr + pd.Timedelta(days=1)).tz_localize("UTC")
    S_us = sg.all_signals(H, evs, voc, brad, cal_us)
    S_cr = sg.all_signals(H, evs, voc, brad, cal_cr)
    return (days_us, S_us), (days_cr, S_cr[S_us.columns])


def trade_day_index(t: pd.DataFrame, cals) -> tuple[np.ndarray, np.ndarray]:
    """(calendar id 0=US / 1=crypto, row index in that calendar) of each trade's signal day."""
    (days_us, _), (days_cr, _) = cals
    close = signal_close_utc(t)
    crypto = t["symbol"].str.contains("/").to_numpy()
    us_day = close.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize().to_numpy()
    i_us = np.clip(np.searchsorted(days_us.to_numpy(), us_day, side="right") - 1, 0, len(days_us) - 1)
    cr_day = (close - pd.Timedelta(seconds=1)).dt.tz_localize(None).dt.normalize().to_numpy()
    i_cr = np.clip(np.searchsorted(days_cr.to_numpy(), cr_day, side="right") - 1, 0, len(days_cr) - 1)
    return crypto.astype(int), np.where(crypto, i_cr, i_us)


def states_for(cal_id, idx, cals, shift: int = 0) -> np.ndarray:
    out = np.zeros((len(idx), cals[0][1].shape[1]), bool)
    for c in (0, 1):
        m = cal_id == c
        if m.any():
            A = cals[c][1].to_numpy(bool)
            out[m] = A[(idx[m] - shift) % len(A)]
    return out


def cluster_t(r: np.ndarray, Z: np.ndarray, day: np.ndarray):
    """Two-sample difference (kept - dropped) with standard errors clustered by signal day (vectorised over
    signals). Returns diff, t, kept count, kept mean."""
    n = len(r)
    k = Z.sum(0).astype(float)
    zf = Z.astype(float)
    m1 = (zf.T @ r) / np.maximum(k, 1)
    m0 = (r.sum() - zf.T @ r) / np.maximum(n - k, 1)
    zbar = k / n
    codes, inv = np.unique(day, return_inverse=True)
    from scipy import sparse
    G = sparse.csr_matrix((np.ones(n), (inv, np.arange(n))), shape=(len(codes), n))
    A = np.asarray(G @ (zf * r[:, None]))
    Zc = np.asarray(G @ zf)
    R = np.asarray(G @ r).ravel()
    nd = np.asarray(G.sum(1)).ravel()
    W = (A - zbar[None, :] * R[:, None]) - m0[None, :] * (Zc - zbar[None, :] * nd[:, None]) \
        - (m1 - m0)[None, :] * (1 - zbar[None, :]) * Zc
    var = (W ** 2).sum(0) / np.maximum(n * zbar * (1 - zbar), 1e-12) ** 2
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (m1 - m0) / np.sqrt(var)
    return m1 - m0, t, k, m1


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


def placebo_z(r: np.ndarray, Z: np.ndarray, Zp_list) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Zp_list may be any iterable (a generator keeps memory flat)."""
    """diff = mean(kept) - mean(dropped) for kept = state on; z against the placebo-calendar distribution of the same
    statistic (whole-day circular shifts keep same-day clustering and event frequency). Returns diff, z, k, m1."""
    def diff_of(Zb):
        zf = Zb.astype(np.float32)
        k = zf.sum(0)
        s1 = zf.T @ r.astype(np.float32)
        m1 = s1 / np.maximum(k, 1)
        m0 = (r.sum() - s1) / np.maximum(len(r) - k, 1)
        return m1 - m0, k, m1
    d, k, m1 = diff_of(Z)
    P = np.stack([diff_of(Zp)[0] for Zp in Zp_list])
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (d - np.nanmean(P, 0)) / np.nanstd(P, 0, ddof=1)
    return d, z, k, m1


def combo_screen(T: pd.DataFrame, cals, info: dict, out: Path, n_placebo: int = 200) -> tuple[pd.DataFrame, pd.DataFrame]:
    base = T[T["run"] == "base"].reset_index(drop=True)
    base["category"] = [category_of(s, info) for s in base["symbol"]]
    base["year"] = _year(base["entry_time"])
    entry = pd.to_datetime(base["entry_time"], utc=True)
    dev = (entry < pd.Timestamp(pn.DEV_END, tz="UTC") + pd.Timedelta(days=1)).to_numpy()
    hold = (entry >= pd.Timestamp(pn.HOLD_START, tz="UTC")).to_numpy()
    cal_id, idx = trade_day_index(base, cals)
    day_key = cal_id * 100000 + idx
    names = cals[0][1].columns
    L = len(cals[0][1])
    rng = np.random.default_rng(11)
    shifts_dev = rng.integers(126, L - 126, size=n_placebo)
    rows = []
    for (strat, cat), g in base[dev].groupby(["strategy_name", "category"]):
        if len(g) < 60:
            continue
        ii = g.index.to_numpy()
        r = g["r"].to_numpy(float)
        Zg = states_for(cal_id[ii], idx[ii], cals)
        Zp = (states_for(cal_id[ii], idx[ii], cals, int(k)) for k in shifts_dev)
        d, z, k, m1 = placebo_z(r, Zg, Zp)
        m0 = m1 - d
        dk = day_key[ii]
        kd_in = np.array([len(np.unique(dk[Zg[:, j]])) for j in range(Zg.shape[1])])
        kd_out = np.array([len(np.unique(dk[~Zg[:, j]])) for j in range(Zg.shape[1])])
        for side in ("in", "out"):
            kk = k if side == "in" else len(r) - k
            mk = m1 if side == "in" else m0
            zz = z if side == "in" else -z
            kd = kd_in if side == "in" else kd_out
            ok = (kk >= 30) & (kk <= len(g) - 10) & (kd >= 10) & np.isfinite(zz)
            p = stats.norm.sf(zz)
            for j in np.nonzero(ok)[0]:
                rows.append((strat, cat, names[j], side, int(kk[j]), int(kd[j]), len(g), float(mk[j]), float(r.mean()),
                             float(zz[j]), float(p[j])))
        del Zp
    C = pd.DataFrame(rows, columns=["strategy", "category", "signal", "side", "kept", "kept_days", "n", "mean_r_kept",
                                    "mean_r_all", "z_placebo", "p_one_sided"])
    thr = bh_threshold(C["p_one_sided"].to_numpy()) if len(C) else 0.0
    C["stage1"] = (C["p_one_sided"] <= thr) & (C["mean_r_kept"] > C["mean_r_all"]) & (C["mean_r_kept"] > 0)
    # holdout: placebo-calibrated z (Bonferroni over survivors) + placebo 95th percentile of kept mean R
    x2 = T[T["run"] == "2x"].set_index(["symbol", "strategy_name", "signal_time"])["pnl"]
    surv = C[C["stage1"]]
    nsurv = max(len(surv), 1)
    res = []
    col = {n: j for j, n in enumerate(names)}
    shifts_h = rng.integers(126, L - 126, size=n_placebo)
    for (strat, cat), sg_ in surv.groupby(["strategy", "category"]):
        gm = hold & (base["strategy_name"] == strat).to_numpy() & (base["category"] == cat).to_numpy()
        g = base[gm]
        ii = g.index.to_numpy()
        if len(g) < 20:
            for _, row in sg_.iterrows():
                res.append({**dict(row), "h_status": "fewer than 20 holdout trades in the group"})
            continue
        r = g["r"].to_numpy(float)
        J = sorted({col[x] for x in sg_["signal"]})
        jpos = {j: q for q, j in enumerate(J)}
        Zh = states_for(cal_id[ii], idx[ii], cals)[:, J]
        Zp = [states_for(cal_id[ii], idx[ii], cals, int(k))[:, J] for k in shifts_h]
        d, z, k, m1 = placebo_z(r, Zh, Zp)
        pm = np.stack([((Zq.T.astype(float) @ r) / np.maximum(Zq.sum(0), 1)) for Zq in Zp])        # placebo kept mean (in)
        pm_out = np.stack([(((~Zq).T.astype(float) @ r) / np.maximum((~Zq).sum(0), 1)) for Zq in Zp])
        for _, row in sg_.iterrows():
            q = jpos[col[row["signal"]]]
            keep = Zh[:, q] if row["side"] == "in" else ~Zh[:, q]
            rec = dict(row)
            if keep.sum() < 10:
                rec["h_status"] = "fewer than 10 holdout trades"
                res.append(rec)
                continue
            zz = z[q] if row["side"] == "in" else -z[q]
            mk = r[keep].mean()
            plc = pm[:, q] if row["side"] == "in" else pm_out[:, q]
            kept = g[keep]
            k2 = list(zip(kept["symbol"], kept["strategy_name"], kept["signal_time"]))
            net2 = float(x2.reindex(k2).fillna(0).sum())
            yr = kept.groupby("year")["pnl"].sum()
            rec.update(trade_perf(kept))
            rec.update({"h_kept": int(keep.sum()), "h_n": int(len(g)), "h_mean_r_kept": float(mk), "h_mean_r_all": float(r.mean()),
                        "h_z_placebo": float(zz), "h_p_one_sided": float(stats.norm.sf(zz)),
                        "h_placebo_p95_mean_r": float(np.nanquantile(plc, 0.95)),
                        "h_net_1x": float(kept["pnl"].sum()), "h_net_2x": net2,
                        "h_years_pos": int((yr > 0).sum()), "h_years": int(len(yr))})
            rec["validated"] = bool(rec["h_p_one_sided"] < 0.05 / nsurv and rec["h_net_1x"] > 0 and net2 > 0
                                    and mk > r.mean() and mk > 0 and mk > rec["h_placebo_p95_mean_r"]
                                    and rec["h_years_pos"] >= min(3, rec["h_years"]))
            res.append(rec)
        del Zp
    R = pd.DataFrame(res)
    C.sort_values("p_one_sided").head(1000).to_csv(out / "combos_dev_top1000.csv", index=False)
    C.groupby(["strategy", "category"]).agg(combos=("p_one_sided", "size"), nominal_p05=("p_one_sided", lambda x: float((x < 0.05).mean())),
                                            stage1=("stage1", "sum")).reset_index().to_csv(out / "combos_by_group.csv", index=False)
    if len(R):
        R.to_csv(out / "combos_holdout.csv", index=False)
    (out / "combos_summary.json").write_text(json.dumps({
        "combos_tested": int(len(C)), "bh_threshold": thr, "stage1": int(C["stage1"].sum()),
        "nominal_p05_share": float((C["p_one_sided"] < 0.05).mean()) if len(C) else None,
        "holdout_evaluated": int(R["h_p_one_sided"].notna().sum()) if len(R) and "h_p_one_sided" in R else 0,
        "holdout_p05_share": float((R["h_p_one_sided"] < 0.05).mean()) if len(R) and "h_p_one_sided" in R else None,
        "holdout_same_direction_share": float((R["h_mean_r_kept"] > R["h_mean_r_all"]).mean()) if len(R) and "h_mean_r_kept" in R else None,
        "validated": int(R["validated"].sum()) if len(R) and "validated" in R else 0}, indent=1))
    return C, R


def main(root: Path, out: Path):
    T = pd.concat([pd.read_parquet(p) for p in sorted(out.glob("technical_trades_*.parquet"))], ignore_index=True)
    info = json.loads((root / "meta" / "daily_info.json").read_text())
    E, H, thr = tech_eval(T, out)
    strategy_summary(T, info).to_csv(out / "technical_by_strategy.csv", index=False)
    cals = day_calendars(root)
    combo_screen(T, cals, info, out)
    print(json.dumps({"tech_pairs": len(E), "tech_stage1": int(E["stage1"].sum()),
                      "tech_validated": int(H["validated"].sum()) if len(H) and "validated" in H else 0}))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
