"""Independent re-implementations of strategy ideas found in public GitHub bots (owner request 2026-12-01 21:08 UTC).
No third-party code is copied or executed: rules were read from the repos and rewritten here on our packed minute
bars, with our measured costs and fill rules (see sweep.py). Sources:
  SB  sam-bateman/trading-orb (MIT): 20/30-min opening range, 5-min close beyond it with relvol >= 1.2, entries
      10:00-14:30, target/stop as multiples of the range, optional breakeven, flat 15:45.
  KT  kttalley/orb-bot (no licence; idea only): 5-min range, 1-min close breakout, 3-candle fair value gap >= 0.1%,
      retrace into the gap and a bullish/bearish close that holds the gap, stop beyond the retrace candles,
      2R target, breakeven at 1R, flat 15:59. (Overnight-sweep bias omitted: no premarket bars in the pack.)
  AV  Baseelsalah/atobot (no licence; idea only): VWAP mean-reversion scalp, enter 0.10% beyond VWAP after 35 min,
      take profit 0.5% or VWAP touch in profit, stop 0.30%. Their backtest assumed 1 bp round-trip cost.
"""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
from numba import njit
from .sweep import load, _ret


@njit(cache=True)
def _walk(o, h, l, c, d, i, px, stop, tgt, be, exit_m):
    """Manage from bar i (entry at o[i]). Stop checked first (worst case); breakeven after +be in price units."""
    armed = False
    for j in range(i, exit_m + 1):
        if d == 1:
            if l[j] <= stop:
                return min(stop, o[j]) if j > i else stop, j
            if tgt > 0 and h[j] >= tgt:
                return max(tgt, o[j]) if j > i else tgt, j
            if be > 0 and not armed and h[j] - px >= be:
                stop = max(stop, px); armed = True
        else:
            if h[j] >= stop:
                return max(stop, o[j]) if j > i else stop, j
            if tgt > 0 and l[j] <= tgt:
                return min(tgt, o[j]) if j > i else tgt, j
            if be > 0 and not armed and px - l[j] >= be:
                stop = min(stop, px); armed = True
    return c[exit_m], exit_m


@njit(cache=True)
def k_sb(X, co, cd, or_n, vol_k, tgt_m, stop_m, be_m, start, end, flat):
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c, v = X[r, 0], X[r, 1], X[r, 2], X[r, 3], X[r, 4]
        orh = h[:or_n].max(); orl = l[:or_n].min(); rng = orh - orl
        if rng <= 0 or rng / ((orh + orl) / 2) < 0.003:
            continue
        vs = 0.0; nb = 0
        for i in range(4, end + 1, 5):
            bv = v[i - 4:i + 1].sum()
            rv = bv / (vs / nb) if nb > 0 and vs > 0 else 0.0
            vs += bv; nb += 1
            if i < start - 1 or i + 1 >= flat:
                continue
            d = 0
            if c[i] > orh and rv >= vol_k:
                d = 1
            elif c[i] < orl and rv >= vol_k:
                d = -1
            if d == 0:
                continue
            px = o[i + 1]
            stop = px - d * stop_m * rng; tgt = px + d * tgt_m * rng
            ex, xm = _walk(o, h, l, c, d, i + 1, px, stop, tgt, be_m * rng, flat)
            out[r, 0] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); out[r, 1] = stop_m * rng / px; out[r, 2] = i + 1
            break
    return out


@njit(cache=True)
def k_kt(X, co, cd, fvg_min, cutoff, tgt_r, be_r):
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c = X[r, 0], X[r, 1], X[r, 2], X[r, 3]
        orh = h[:5].max(); orl = l[:5].min()
        b = -1; d = 0
        for j in range(5, cutoff):
            if c[j] > orh:
                b = j; d = 1; break
            if c[j] < orl:
                b = j; d = -1; break
        if b < 0:
            continue
        k = -1
        for m in range(max(b, 2), cutoff):
            if d == 1 and l[m] - h[m - 2] >= fvg_min * c[m]:
                k = m; top = l[m]; bot = h[m - 2]; break
            if d == -1 and l[m - 2] - h[m] >= fvg_min * c[m]:
                k = m; top = l[m - 2]; bot = h[m]; break
        if k < 0:
            continue
        for m in range(k + 1, cutoff):
            if d == 1 and l[m] <= top:
                if c[m] < bot:
                    break
                if c[m] > o[m] and m + 1 < 389:
                    px = o[m + 1]; stop = min(l[m], l[m - 1]) - 0.01
                    risk = px - stop
                    if risk <= 0:
                        break
                    ex, xm = _walk(o, h, l, c, 1, m + 1, px, stop, px + tgt_r * risk, be_r * risk, 389)
                    out[r, 0] = _ret(1, px, ex, m + 1, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = m + 1
                    break
            if d == -1 and h[m] >= bot:
                if c[m] > top:
                    break
                if c[m] < o[m] and m + 1 < 389:
                    px = o[m + 1]; stop = max(h[m], h[m - 1]) + 0.01
                    risk = stop - px
                    if risk <= 0:
                        break
                    ex, xm = _walk(o, h, l, c, -1, m + 1, px, stop, px - tgt_r * risk, be_r * risk, 389)
                    out[r, 0] = _ret(-1, px, ex, m + 1, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = m + 1
                    break
    return out


@njit(cache=True)
def k_av(X, co, cd, dev, tp, sl, start, flat):
    """VWAP scalp; many trades per row. Returns (row, ret) pairs."""
    n = X.shape[0]
    rows = np.empty(n * 60, np.int64); rets = np.empty(n * 60)
    q = 0
    for r in range(n):
        o, h, l, c, v = X[r, 0], X[r, 1], X[r, 2], X[r, 3], X[r, 4]
        pv = 0.0; vv = 0.0
        i = 0
        while i < flat:
            tp_ = (h[i] + l[i] + c[i]) / 3
            pv += tp_ * v[i]; vv += v[i]
            vw = pv / vv if vv > 0 else c[i]
            if i >= start and i + 1 < flat:
                d = 0
                if c[i] <= vw * (1 - dev):
                    d = 1
                elif c[i] >= vw * (1 + dev):
                    d = -1
                if d != 0:
                    px = o[i + 1]; stop = px * (1 - d * sl); tgt = px * (1 + d * tp)
                    ex = c[flat]; xm = flat
                    for j in range(i + 1, flat + 1):
                        tpj = (h[j] + l[j] + c[j]) / 3
                        pv += tpj * v[j]; vv += v[j]
                        vwj = pv / vv if vv > 0 else c[j]
                        if d == 1:
                            if l[j] <= stop:
                                ex = min(stop, o[j]) if j > i + 1 else stop; xm = j; break
                            if h[j] >= tgt:
                                ex = max(tgt, o[j]) if j > i + 1 else tgt; xm = j; break
                            if c[j] >= vwj and c[j] > px:
                                ex = c[j]; xm = j; break
                        else:
                            if h[j] >= stop:
                                ex = max(stop, o[j]) if j > i + 1 else stop; xm = j; break
                            if l[j] <= tgt:
                                ex = min(tgt, o[j]) if j > i + 1 else tgt; xm = j; break
                            if c[j] <= vwj and c[j] < px:
                                ex = c[j]; xm = j; break
                    if q < rows.shape[0]:
                        rows[q] = r; rets[q] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); q += 1
                    i = xm + 1
                    continue
            i += 1
    return rows[:q], rets[:q]


def stats(ret, dates, devmask):
    res = {}
    for name, m in (('dev', devmask), ('test', ~devmask)):
        x = ret[m]
        if len(x) == 0:
            res[name] = dict(n=0); continue
        w, lo = x[x > 0].sum(), -x[x < 0].sum()
        q = pd.Series(x, index=pd.to_datetime(dates[m])).groupby(pd.Grouper(freq='QE')).mean().dropna()
        res[name] = dict(n=int(len(x)), bps=round(float(x.mean() * 1e4), 1), pf=round(float(w / lo), 2) if lo > 0 else 99,
                         win=round(float((x > 0).mean()), 3), t=round(float(x.mean() / (x.std() + 1e-12) * np.sqrt(len(x))), 2),
                         q_pos=round(float((q > 0).mean()), 2))
    return res


def run_all():
    rows = []
    for uni in ('1b', '200m'):
        X, M = load(uni)
        X = X.astype(np.float64)
        co = M['c_open'].to_numpy(); cd = M['c_day'].to_numpy()
        dates = M['date'].astype(str).to_numpy(); dev = M['dev'].to_numpy()
        for (or_n, tg, st, be) in [(30, 1.5, 0.75, 0), (20, 0.75, 0.5, 1.0), (20, 0.75, 0.5, 0), (20, 1.5, 0.75, 0.5),
                                   (30, 1.0, 0.5, 0), (15, 1.5, 0.75, 0)]:
            res = k_sb(X, co, cd, or_n, 1.2, tg, st, be, 30, 300, 375)
            ok = ~np.isnan(res[:, 0])
            rows.append(dict(uni=uni, fam='SB', cfg=f'or{or_n} tgt{tg} stop{st} be{be}',
                             **{f'{k}_{kk}': vv for k, v in stats(res[ok, 0], dates[ok], dev[ok]).items() for kk, vv in v.items()}))
        for (fm, cut, tr) in [(0.001, 120, 2.0), (0.001, 180, 2.0), (0.002, 120, 2.0), (0.001, 120, 3.0), (0.001, 120, 1.0)]:
            res = k_kt(X, co, cd, fm, cut, tr, 1.0)
            ok = ~np.isnan(res[:, 0])
            rows.append(dict(uni=uni, fam='KT', cfg=f'fvg{fm} cut{cut} tgt{tr}R be1R',
                             **{f'{k}_{kk}': vv for k, v in stats(res[ok, 0], dates[ok], dev[ok]).items() for kk, vv in v.items()}))
        for (dv, tp, sl) in [(0.001, 0.005, 0.003), (0.003, 0.005, 0.003), (0.005, 0.01, 0.005), (0.01, 0.01, 0.01)]:
            rr, rt = k_av(X, co, cd, dv, tp, sl, 35, 385)
            rows.append(dict(uni=uni, fam='AV', cfg=f'dev{dv} tp{tp} sl{sl}',
                             **{f'{k}_{kk}': vv for k, v in stats(rt, dates[rr], dev[rr]).items() for kk, vv in v.items()}))
            # gross check (no costs) for the published setting
            if dv == 0.001:
                rr0, rt0 = k_av(X, co * 0, cd * 0, dv, tp, sl, 35, 385)
                rows.append(dict(uni=uni, fam='AV-gross', cfg=f'dev{dv} tp{tp} sl{sl} NO COSTS',
                                 **{f'{k}_{kk}': vv for k, v in stats(rt0, dates[rr0], dev[rr0]).items() for kk, vv in v.items()}))
        print(uni, 'done', file=sys.stderr, flush=True)
    return pd.DataFrame(rows)


if __name__ == '__main__':
    D = run_all()
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
    print(D.to_string())
    D.to_parquet('data/dt/ext_bots.parquet')
