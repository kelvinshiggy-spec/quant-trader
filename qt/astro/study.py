"""Vectorized astro-signal tests with randomized-calendar (placebo) controls, BH correction and holdout validation."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

N_PLACEBO = 200
MIN_SHIFT = 126
TBINS = np.linspace(0, 30, 3001)          # |t| histogram bins for placebo quantiles
PBINS = np.r_[0, np.logspace(-40, 0, 4001)]


def add_pools(ret: pd.DataFrame, info: dict, rt: pd.Series) -> tuple[pd.DataFrame, dict, pd.Series]:
    cats = pd.Series({s: info[s]["category"] for s in ret.columns})
    pools, rt2, info2 = {}, {}, {}
    for c, syms in cats.groupby(cats):
        if len(syms) < 3:
            continue
        key = f"POOL:{c}"
        pools[key] = ret[list(syms.index)].mean(axis=1, skipna=True).where(ret[list(syms.index)].notna().sum(axis=1) >= 3)
        rt2[key] = float(rt[list(syms.index)].median())
        info2[key] = {"category": "pool_" + c, "asset_type": "pool", "status": "pool", "shortable": True,
                      "n_members": int(len(syms)), "rt_cost": rt2[key]}
    if not pools:
        return ret, info, rt
    P = pd.DataFrame(pools).astype("float32")
    return pd.concat([ret, P], axis=1), {**info, **info2}, pd.concat([rt, pd.Series(rt2)])


def episodes(S: np.ndarray) -> np.ndarray:
    prev = np.vstack([np.zeros((1, S.shape[1]), bool), S[:-1]])
    return (S & ~prev).sum(0)


def _moments(S: np.ndarray, R0: np.ndarray, M: np.ndarray, R2: np.ndarray):
    St = S.T.astype(np.float32)
    return St @ M, St @ R0, St @ R2


def tstats(S, R0, M, R2, tot):
    n_all, s_all, q_all = tot
    n_on, s_on, q_on = _moments(S, R0, M, R2)
    n_off, s_off, q_off = n_all - n_on, s_all - s_on, q_all - q_on
    with np.errstate(divide="ignore", invalid="ignore"):
        m_on, m_off = s_on / n_on, s_off / n_off
        v_on = (q_on - n_on * m_on ** 2) / (n_on - 1)
        v_off = (q_off - n_off * m_off ** 2) / (n_off - 1)
        t = (m_on - m_off) / np.sqrt(v_on / n_on + v_off / n_off)
    return t, n_on, n_off, m_on, m_off, v_on, v_off


def run_panel(ret: pd.DataFrame, S: pd.DataFrame, rt: pd.Series, cats: pd.Series, period: np.ndarray,
              min_ep: int, min_bars: int, seed: int, n_placebo: int = N_PLACEBO, label: str = "") -> dict:
    """Stage-1 statistics on rows `period` (bool). Returns per-test frame + placebo histograms."""
    R = ret.to_numpy(np.float32)[period]
    Sb = S.to_numpy(bool)[period]
    M = (~np.isnan(R)).astype(np.float32)
    R0 = np.nan_to_num(R).astype(np.float32)
    R2 = R0 * R0
    tot = (M.sum(0), R0.sum(0), R2.sum(0))
    ep = episodes(Sb)
    ok_sig = ep >= min_ep
    sig_names = S.columns[ok_sig]
    Sb = Sb[:, ok_sig]
    ep = ep[ok_sig]
    bars = Sb.sum(0)
    t, n_on, n_off, m_on, m_off, v_on, v_off = tstats(Sb, R0, M, R2, tot)
    valid = (n_on >= min_bars) & (n_off >= min_bars) & np.isfinite(t)
    m_all = tot[1] / np.maximum(tot[0], 1)
    direction = np.sign(t)
    cost_rate = rt.reindex(ret.columns).to_numpy()[None, :] * (ep / np.maximum(bars, 1))[:, None]
    edge_net = direction * (m_on - m_all[None, :]) - cost_rate
    abs_net = direction * m_on - cost_rate
    p = 2 * stats.t.sf(np.abs(np.where(valid, t, 0)), df=np.maximum(np.minimum(n_on, n_off) - 1, 1))
    p = np.where(valid, p, np.nan)
    # placebo calendars: circular shifts of the real state matrix
    rng = np.random.default_rng(seed)
    T = Sb.shape[0]
    cat_codes, cat_names = pd.factorize(cats.reindex(ret.columns).fillna("unknown"))
    hist_t = np.zeros((len(cat_names), len(TBINS) - 1), np.int64)
    hist_p = np.zeros((n_placebo, len(PBINS) - 1), np.int64)
    maxabs = np.zeros(n_placebo)
    for i in range(n_placebo):
        k = int(rng.integers(MIN_SHIFT, max(MIN_SHIFT + 1, T - MIN_SHIFT)))
        Sp = np.roll(Sb, k, axis=0)
        tp, np_on, np_off, *_ = tstats(Sp, R0, M, R2, tot)
        vp = (np_on >= min_bars) & (np_off >= min_bars) & np.isfinite(tp) & valid
        at = np.abs(tp)
        for c in range(len(cat_names)):
            sel = at[:, cat_codes == c][vp[:, cat_codes == c]]
            hist_t[c] += np.histogram(np.minimum(sel, 29.99), TBINS)[0]
        pp = 2 * stats.t.sf(at[vp], df=np.maximum(np.minimum(np_on, np_off)[vp] - 1, 1))
        hist_p[i] = np.histogram(pp, PBINS)[0]
        maxabs[i] = at[vp].max() if vp.any() else 0
    real_hist_p = np.histogram(p[valid], PBINS)[0]
    rows = np.nonzero(valid)
    df = pd.DataFrame({
        "panel": label, "signal": sig_names[rows[0]], "instrument": ret.columns[rows[1]],
        "category": cats.reindex(ret.columns).to_numpy()[rows[1]],
        "t": t[rows], "p": p[rows], "n_on": n_on[rows], "n_off": n_off[rows], "episodes": ep[rows[0]],
        "mean_on": m_on[rows], "mean_off": m_off[rows], "mean_all": m_all[rows[1]],
        "direction": direction[rows], "cost_rate": cost_rate[rows], "edge_net": edge_net[rows], "abs_net": abs_net[rows],
    })
    return {"tests": df, "hist_t": hist_t, "cat_names": list(cat_names), "hist_p": hist_p, "real_hist_p": real_hist_p,
            "maxabs": maxabs, "n_signals": int(ok_sig.sum()), "signals_dropped": list(S.columns[~ok_sig])}


def bh_threshold(p: np.ndarray, q: float = 0.05) -> float:
    p = np.sort(p[np.isfinite(p)])
    m = len(p)
    if m == 0:
        return 0.0
    ok = p <= q * np.arange(1, m + 1) / m
    return float(p[np.nonzero(ok)[0].max()]) if ok.any() else 0.0


def bh_count_from_hist(h: np.ndarray, q: float = 0.05) -> int:
    """BH discoveries from a histogram over PBINS (approximate: bin upper edges)."""
    m = h.sum()
    if m == 0:
        return 0
    cum = np.cumsum(h)
    edges = PBINS[1:]
    ok = cum >= edges * m / q
    return int(cum[np.nonzero(ok)[0].max()]) if ok.any() else 0


def placebo_quantile(hist_row: np.ndarray, qtl: float) -> float:
    c = np.cumsum(hist_row)
    if c[-1] == 0:
        return float("inf")
    i = np.searchsorted(c, qtl * c[-1])
    return float(TBINS[min(i + 1, len(TBINS) - 1)])


# ------------------------------------------------------------------ holdout
def strategy_series(r: np.ndarray, s: np.ndarray, direction: float, rt: float) -> np.ndarray:
    """Per-bar net return of: hold `direction` while state on (eligible bars), pay rt/2 on each entry and exit."""
    on = s & ~np.isnan(r)
    x = np.where(on, direction * np.nan_to_num(r), 0.0)
    prev = np.r_[False, on[:-1]]
    entries = on & ~prev
    exits = prev & ~on
    return x - (entries.astype(float) + exits.astype(float)) * rt / 2


def perf(x: np.ndarray, idx: pd.DatetimeIndex, bars_per_year: float) -> dict:
    if len(x) == 0:
        return {}
    eq = np.cumsum(x)
    dd = float((eq - np.maximum.accumulate(eq)).min())
    years = max(len(x) / bars_per_year, 1e-9)
    sd = x.std(ddof=1)
    yr = pd.Series(x, index=idx).groupby(idx.year).sum()
    return {"ret_per_year": float(eq[-1] / years), "sharpe": float(x.mean() / sd * math.sqrt(bars_per_year)) if sd > 0 else 0.0,
            "max_dd": dd, "years_pos": int((yr > 0).sum()), "years": int(len(yr)), "by_year": {int(k): float(v) for k, v in yr.items()}}


def holdout_eval(ret: pd.DataFrame, S: pd.DataFrame, rt: pd.Series, period: np.ndarray, surv: pd.DataFrame,
                 bars_per_year: float, seed: int, n_placebo: int = N_PLACEBO, min_ep: int = 3, min_bars: int = 15) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = ret.index[period]
    T = int(period.sum())
    shifts = rng.integers(min(MIN_SHIFT, T // 4), max(T - min(MIN_SHIFT, T // 4), 2), size=n_placebo)
    out = []
    for _, row in surv.iterrows():
        r = ret[row["instrument"]].to_numpy(float)[period]
        s = S[row["signal"]].to_numpy(bool)[period]
        d = float(row["direction"])
        c = float(rt[row["instrument"]])
        ok = ~np.isnan(r)
        on, off = s & ok, ~s & ok
        ep = int(episodes(s[:, None])[0])
        rec = {k: row[k] for k in ("panel", "signal", "instrument", "category", "direction", "t", "p")}
        rec.update({"h_n_on": int(on.sum()), "h_episodes": ep})
        if on.sum() < min_bars or off.sum() < min_bars or ep < min_ep:
            rec["h_status"] = "insufficient holdout events"
            out.append(rec)
            continue
        m_on, m_off, m_all = r[on].mean(), r[off].mean(), r[ok].mean()
        se = math.sqrt(r[on].var(ddof=1) / on.sum() + r[off].var(ddof=1) / off.sum())
        th = d * (m_on - m_off) / se if se > 0 else 0.0
        p1 = float(stats.t.sf(th, df=max(min(on.sum(), off.sum()) - 1, 1)))
        cost_rate = c * ep / max(on.sum(), 1)
        edge1 = d * (m_on - m_all) - cost_rate
        edge2 = d * (m_on - m_all) - 2 * cost_rate
        x1 = strategy_series(r, s, d, c)
        x2 = strategy_series(r, s, d, 2 * c)
        pf = perf(x1, idx, bars_per_year)
        # placebo: same rule with the state calendar shifted
        pl = []
        for k in shifts:
            sp = np.roll(s, int(k))
            onp = sp & ok
            if onp.sum() < min_bars:
                continue
            epp = int(episodes(sp[:, None])[0])
            pl.append(d * (r[onp].mean() - m_all) - c * epp / onp.sum())
        p95 = float(np.quantile(pl, 0.95)) if pl else float("nan")
        yrs = pd.Series(np.where(on, d * (np.nan_to_num(r) - m_all), 0.0) - 0, index=idx)
        yr_cost = pd.Series(x1 - np.where(on, d * np.nan_to_num(r), 0.0), index=idx)
        yr_edge = (yrs + yr_cost).groupby(idx.year).sum()
        rec.update({"h_mean_on": m_on, "h_mean_off": m_off, "h_t_dir": th, "h_p_one_sided": p1, "h_edge_net_1x": edge1,
                    "h_edge_net_2x": edge2, "h_abs_net_1x": float(x1.sum()), "h_abs_net_2x": float(x2.sum()),
                    "h_placebo_p95_edge": p95, "h_years_edge_pos": int((yr_edge > 0).sum()), "h_years": int(len(yr_edge)),
                    "h_ret_per_year": pf["ret_per_year"], "h_sharpe": pf["sharpe"], "h_max_dd": pf["max_dd"],
                    "h_by_year": pf["by_year"]})
        out.append(rec)
    return pd.DataFrame(out)
