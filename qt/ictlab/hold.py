"""Holdout verdict (PROTOCOL.md section 7) for the frozen DEV selection only.

    python -m qt.ictlab.hold     -> data/ict/results/holdout.json, holdout_trades.parquet
Random baselines on the holdout: 2,000 simulated draws (paired coin flip for market/stop entries; resampled
filled mirrors for limit entries) and a timing baseline (same count, random entry minute in the same session
window, same direction, same stop distance and R target, market entry)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import rules as R
from .panel import FUT_PROXY, load
from .run import DEFAULTS, OUT, extras, is_limit, run_one, split_range, stats, trade_frame

RNG = np.random.default_rng(20261206)


def direction_draws(df, limit, n=2000):
    r = df['R'].to_numpy()
    if limit:
        mm = df['mR'].to_numpy(); mm = mm[np.isfinite(mm)]
        if len(mm) < 2:
            return np.nan
        draws = np.array([RNG.choice(mm, len(r)).mean() for _ in range(n)])
    else:
        sr = df['sR'].to_numpy(); m = df['mR'].to_numpy()
        flips = RNG.random((n, len(r))) < 0.5
        draws = np.where(flips, sr, m).mean(axis=1)
    return float((draws >= r.mean()).mean())


def timing_draws(P, df, n=200):
    """random entry minute in the same session (NY window 09:35-15:30 ET, or the 24h window), same direction,
    same stop distance and R multiple; returns p = share of draws with mean R >= the real mean R."""
    a, S = P.a, P.s
    et, o, h, l, c = a['et'], a['o'], a['h'], a['l'], a['c']
    w0 = 575 if P.kind == 'equity' else 120
    means = []
    rows = df[['sess', 'dir', 'entry', 'stop', 'exit', 'risk']].to_numpy()
    tg_r = np.where(np.isfinite(df['tgt_R']), df['tgt_R'], 0.0)
    cand = {}
    for si in np.unique(rows[:, 0].astype(int)):
        a0, a1 = S['s0'][si], S['s1'][si]
        e = et[a0:a1]
        cand[si] = (np.where((e >= w0) & (e < 930))[0] + a0, R.flat_index(et, a0, a1))
    for _ in range(n):
        acc = []
        for (si, d, en, st, ex, rk), tr in zip(rows, tg_r):
            idx, fi = cand[int(si)]
            if len(idx) == 0 or fi < 0:
                continue
            i0 = int(RNG.choice(idx))
            e0 = o[i0]; risk = rk / en * e0
            stp = e0 - d * risk
            tgt = e0 + d * tr * risk if tr > 0 else np.nan
            x, _, _, _, _ = R._sim(i0, False, int(d), e0, stp, tgt, fi, o, h, l, c, P.tick, P.slip)
            acc.append((d * (x - e0) - 2 * P.cost(e0)) / risk)
        means.append(np.mean(acc) if acc else np.nan)
    means = np.array(means)
    return float(np.nanmean(means >= df['R'].mean())), float(np.nanmean(means))


def evaluate(sym, fam, prm, cache):
    if sym not in cache:
        P = load(sym); cache[sym] = (P, extras(P))
    P, X = cache[sym]
    lo, hi = split_range(P, 'hold')
    lim = is_limit(fam, prm)
    tr = run_one(P, X, fam, prm, lo, hi)
    df = trade_frame(P, tr, lim)
    df['tgt_R'] = (tr[:, 12] - df['entry']) * df['dir'] / df['risk'] if len(tr) else []
    st = stats(df)
    if st['n'] == 0:
        return st, df
    st['p_dir_2000'] = direction_draws(df, lim)
    st['p_timing'], st['timing_meanR'] = timing_draws(P, df)
    st['fut_proxy'] = sym in FUT_PROXY
    yr = df.groupby('year')['R'].sum()
    st['years'] = {int(k): float(v) for k, v in yr.items()}
    return st, df


def holm(ps):
    ps = np.asarray(ps, float); n = len(ps); order = np.argsort(ps)
    adj = np.empty(n); run = 0
    for rank, i in enumerate(order):
        run = max(run, (n - rank) * ps[i]); adj[i] = min(1.0, run)
    return adj


def main():
    sel = json.loads((OUT / 'dev_selection.json').read_text())
    cache = {}
    res = []; trades = []
    for c in sel['candidates']:
        st, df = evaluate(c['sym'], c['family'], c['params'], cache)
        st.update(c); res.append(st)
        if len(df):
            df['sym'] = c['sym']; df['cfg'] = c['cfg']; trades.append(df)
        print(c['sym'], c['cfg'], {k: st.get(k) for k in ('n', 'meanR', 'pf', 't', 'p_dir_2000', 'p_timing')},
              flush=True)
    # pooled family candidates: default variant on every instrument of the group
    pooled = []
    for pc in sel['pooled_candidates']:
        fam = pc['family']; prm = DEFAULTS[fam]
        dev = pd.read_parquet(OUT / 'dev_all.parquet')
        syms = sorted(dev[dev['asset_group'] == pc['asset_group']]['sym'].unique())
        daily = []
        for s in syms:
            st, df = evaluate(s, fam, prm, cache)
            if len(df):
                daily.append(df.groupby('date')['R'].sum().rename(s))
        if daily:
            port = pd.concat(daily, axis=1).mean(axis=1)
            t = port.mean() / (port.std(ddof=1) / np.sqrt(len(port)))
            pooled.append(dict(pc, hold_meanR_day=float(port.mean()), hold_t=float(t), days=len(port)))
    sec = []
    for c in sel.get('secondary', []):
        st, df = evaluate(c['sym'], c['family'], c['params'], cache)
        st.update(c); st['track'] = 'secondary'; sec.append(st)
        if len(df):
            df['sym'] = c['sym']; df['cfg'] = c['cfg']; trades.append(df)
        print('SEC', c['sym'], c['cfg'], {k: st.get(k) for k in ('n', 'meanR', 'pf', 't', 'p_dir_2000')}, flush=True)
    for grp in (res, sec):
        _judge(grp)
    out = dict(candidates=res, secondary=sec, pooled=pooled, n_pass=int(sum(r.get('pass', False) for r in res)),
               n_pass_secondary=int(sum(r.get('pass', False) for r in sec)))
    (OUT / 'holdout.json').write_text(json.dumps(out, indent=1, default=float))
    if trades:
        pd.concat(trades).to_parquet(OUT / 'holdout_trades.parquet')
    print('PASS', out['n_pass'], 'of', len(res), '| secondary', out['n_pass_secondary'], 'of', len(sec))


def _judge(res):
    ps = [r.get('p_dir_2000', 1.0) if r.get('n', 0) else 1.0 for r in res]
    adj = holm(ps) if ps else []
    for r, a in zip(res, adj):
        if r.get('n', 0) == 0:
            r['pass'] = False; continue
        yrs = r.get('years', {})
        r['p_dir_holm'] = float(a)
        r['pass'] = bool(r['meanR'] > 0 and r['pf'] >= 1.10 and a < 0.05 and
                         sum(v > 0 for v in yrs.values()) >= 3 and (not r['fut_proxy'] or r['meanR_fut'] > 0))


if __name__ == '__main__':
    main()
