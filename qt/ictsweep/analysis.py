"""Holdout, diagnostics, walk-forward, matched random, Monte Carlo, regimes, sensitivity and Combine sim for the ICT
sweep study. Runs only after selection.json exists (PROTOCOL.md).

    python -m qt.ictsweep.analysis all
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np
import pandas as pd
from scipy import stats as SS

from . import engine as E
from . import run as RN
from . import sim as S

OUT = RN.OUT
HAIRCUTS = (5.0, 10.0)
DEFAULT_EXIT = S.EXITS.index((0, 2.0, 0))          # struct / 2R / none: the canonical ICT exit (reference only)


def frozen():
    return json.loads((OUT / 'selection.json').read_text())['frozen']


def cfg_trades(c, tag='', **kw):
    return RN.trades(c['tf'], c['model'], c['sess'], c['xi'], tag, **kw)


def label(c):
    return f"{c['model']} | {c['tf']}m | {c['sess']} | {S.exit_name(c['xi'])}"


# ------------------------------------------------------------------------------------------------ holdout
def holdout():
    F = frozen()
    rows = []
    for c in F:
        T = cfg_trades(c)
        r = dict(cfg=label(c))
        for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD)):
            st = RN.stats(T, *per)
            r.update({f'{lab}_{k}': v for k, v in st.items()})
        H = T[(T['date'] >= RN.HOLD[0]) & (T['date'] <= RN.HOLD[1])]
        for h in HAIRCUTS:
            r[f'hold_mean_h{int(h)}'] = float(H['usd'].mean() - h) if len(H) else np.nan
        rnd = matched_random(c, T, RN.HOLD, draws=500)
        r.update({f'hold_rand_{k}': v for k, v in rnd.items()})
        rows.append(r)
    D = pd.DataFrame(rows)
    p = D['hold_p'].fillna(1.0).to_numpy()
    o = np.argsort(p); m = len(p)
    holm = np.empty(m)
    run = 0.0
    for rank, i in enumerate(o):
        run = max(run, min(1.0, p[i] * (m - rank)))
        holm[i] = run
    D['hold_p_holm'] = holm
    D['hold_pass'] = ((D['hold_mean'] > 0) & (D['hold_p_holm'] < 0.05) & (D['hold_pf'] >= 1.15) &
                      (D['hold_rand_p_same_dir'] < 0.05) & (D['hold_mean_h5'] > 0))
    return D


# ------------------------------------------------------------------------------------------------ matched random
def matched_random(c, T, per, draws=500, seed=3):
    """Random entry minute in the same session window of the same day; same direction (or a coin flip); same stop
    distance (fraction of price), same target R and management; same costs."""
    B = RN.load_B()
    T = T[(T['date'] >= per[0]) & (T['date'] <= per[1])]
    if len(T) < 5:
        return dict(p_same_dir=np.nan, p_rand_dir=np.nan, mean_same_dir=np.nan, mean_rand_dir=np.nan)
    sk, tg, mg = S.EXITS[c['xi']]
    a, b = RN.SESS[c['sess']]
    rng = np.random.default_rng(seed)
    dstart = B['dstart']
    day = T['day'].to_numpy(); n = len(T)
    # candidate 1-min indices per trade: same day, entry minute in [a, b)
    lo = np.empty(n, np.int64); hi = np.empty(n, np.int64)
    for q in range(n):
        s0, s1 = dstart[day[q]], dstart[day[q] + 1]
        mm = B['mins'][s0:s1]
        lo[q] = s0 + np.searchsorted(mm, a); hi[q] = s0 + np.searchsorted(mm, b)
    frac = (T['risk'].to_numpy() - S.COMM - S.STOP_SLIP * 0.5) / B['notional']
    dirs = T['dir'].to_numpy()
    res = {}
    for mode in ('same_dir', 'rand_dir'):
        means = np.empty(draws)
        for k in range(draws):
            e = lo + (rng.random(n) * np.maximum(hi - lo, 1)).astype(np.int64)
            dd = dirs if mode == 'same_dir' else np.where(rng.random(n) < 0.5, 1, -1)
            means[k] = _rand_mean(B, e, dd, frac, tg, mg)
        actual = float(T['usd'].mean())
        res[f'p_{mode}'] = float((means >= actual).mean())
        res[f'mean_{mode}'] = float(means.mean())
        res[f'p95_{mode}'] = float(np.percentile(means, 95))
    return res


def _rand_mean(B, e, dd, frac, tg, mg):
    tot = 0.0; cnt = 0
    for d in (1, -1):
        m = dd == d
        if not m.any():
            continue
        Sx = B if d == 1 else E.mirror(B)
        ee = e[m]
        o0 = Sx['o'][ee]; tk = np.abs(o0) * B['tickf']; en = o0 + tk
        dist = np.maximum(frac[m] * np.abs(o0), 8 * tk)
        stop = en - dist
        if mg == 3:
            tgt = np.full(len(ee), np.nan)
        else:
            r = tg if tg > 0 else 2.0
            tgt = en + r * dist
        flat = B['flat_idx'][B['day'][ee]]
        mh = np.full(len(ee), 60 if mg == 2 else 240, np.int64)
        xk, px, mae, why, en2 = S._sim(Sx['o'], Sx['h'], Sx['l'], Sx['c'], B['lep'], ee, stop, tgt,
                                       np.full(len(ee), mg, np.int64), dist, flat, mh, B['tickf'])
        usd = (px - en2) / np.abs(o0) * B['notional'] - S.COMM
        tot += usd.sum(); cnt += len(usd)
    return tot / max(cnt, 1)


# ------------------------------------------------------------------------------------------------ diagnostics
def holdout_grid():
    G = pd.read_csv(OUT / 'grid.csv')
    ns = RN.sessions_in(*RN.HOLD)
    rows = []
    for r in G.itertuples():
        T = RN.trades(r.tf, r.model, r.sess, r.xi)
        st = RN.stats(T, *RN.HOLD, nsess=ns)
        rows.append({f'hold_{k}': v for k, v in st.items()})
    G = pd.concat([G, pd.DataFrame(rows)], axis=1)
    G.to_csv(OUT / 'grid_with_holdout.csv', index=False)
    return G


def confirmation_value(G):
    """Do extra confirmations help? Paired comparisons for the same timeframe / session / exit."""
    out = {}
    key = ['tf', 'sess', 'xi']
    pairs = [('M2 sweep+IFVG', 'M5 sweep+HTF FVG+IFVG'), ('M3 sweep+CISD', 'M6 sweep+HTF FVG+CISD'),
             ('M4 sweep+MSS', 'M7 full confluence')]
    for a, b in pairs:
        A = G[G['model'] == a].set_index(key); Bb = G[G['model'] == b].set_index(key)
        J = A.join(Bb, lsuffix='_a', rsuffix='_b')
        r = {}
        for lab in ('is', 'oos', 'hold'):
            d = (J[f'{lab}_mean_b'] - J[f'{lab}_mean_a']).dropna()
            r[lab] = dict(share_better=float((d > 0).mean()), median_gain=float(d.median()),
                          trade_ratio=float((J[f'{lab}_n_b'] / J[f'{lab}_n_a']).median()))
        out[f'{a} -> {b}'] = r
    fam = {}
    for lab in ('is', 'oos', 'hold'):
        g = G.groupby('model')
        fam[lab] = pd.DataFrame(dict(median_mean=g[f'{lab}_mean'].median(), share_pos=g[f'{lab}_mean'].apply(lambda s: (s > 0).mean()),
                                     trades_per_day=g[f'{lab}_per_day'].median(), win=g[f'{lab}_win'].median(),
                                     pf=g[f'{lab}_pf'].median())).round(3).to_dict('index')
    out['by_model'] = fam
    tfx = {}
    for lab in ('is', 'oos', 'hold'):
        tfx[lab] = G.groupby('tf')[f'{lab}_mean'].median().round(2).to_dict()
    out['by_tf'] = tfx
    sx = {}
    for lab in ('is', 'oos', 'hold'):
        sx[lab] = G.groupby('sess')[f'{lab}_mean'].median().round(2).to_dict()
    out['by_sess'] = sx
    # does in-sample rank predict holdout?
    ok = G[['is_mean', 'hold_mean', 'oos_mean']].dropna()
    out['rank_corr_is_hold'] = float(SS.spearmanr(ok['is_mean'], ok['hold_mean']).statistic)
    out['rank_corr_is_oos'] = float(SS.spearmanr(ok['is_mean'], ok['oos_mean']).statistic)
    out['share_pos'] = {lab: float((G[f'{lab}_mean'] > 0).mean()) for lab in ('is', 'oos', 'hold')}
    out['n_pos_all3'] = int(((G['is_mean'] > 0) & (G['oos_mean'] > 0) & (G['hold_mean'] > 0)).sum())
    return out


def by_model_reference():
    """Each model at the canonical exit (structural stop, 2R, no management), per timeframe and reporting session,
    every period: win rate, PF, $/trade, trades/day. Plus the 10:00 window sub-analysis."""
    rows = []
    for tf in RN.TFS:
        for m in RN.MODELS:
            for sname, win in RN.REPORT_SESS.items():
                T = RN.trades(tf, m, 'NY all', DEFAULT_EXIT, sess_win=win)
                for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD)):
                    st = RN.stats(T, *per)
                    rows.append(dict(tf=tf, model=m, sess=sname, period=lab, **st))
            T = RN.trades(tf, m, 'NY AM', DEFAULT_EXIT)
            ten = (T['smin'] >= 585) & (T['smin'] < 615)
            for nm, TT in (('10:00 window', T[ten]), ('NY AM ex 10:00', T[~ten])):
                for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD)):
                    rows.append(dict(tf=tf, model=m, sess=nm, period=lab, **RN.stats(TT, *per)))
    D = pd.DataFrame(rows)
    D.to_csv(OUT / 'reference_by_session.csv', index=False)
    return D


def htf_breakdown():
    rows = []
    for m in ('M5 sweep+HTF FVG+IFVG', 'M6 sweep+HTF FVG+CISD', 'M7 full confluence'):
        for bits, nm in ((1, '15m'), (2, '1h'), (4, '4h'), (7, 'any')):
            T = RN.trades(5, m, 'NY all', DEFAULT_EXIT, htf_bits=bits)
            for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD)):
                rows.append(dict(model=m, htf=nm, period=lab, **RN.stats(T, *per)))
    return pd.DataFrame(rows)


def level_breakdown():
    rows = []
    for m in RN.MODELS:
        T = RN.trades(5, m, 'NY all', DEFAULT_EXIT)
        for bit, nm in E.LEVEL_NAMES.items():
            TT = T[(T['ltyp'] & bit) > 0]
            for lab, per in (('is', RN.IS), ('hold', RN.HOLD)):
                st = RN.stats(TT, *per)
                rows.append(dict(model=m, level=nm, period=lab, n=st['n'], mean=st['mean'], win=st['win']))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------ walk-forward
def walk_forward(years=range(2019, 2027)):
    ALL = {}
    for tf, m, s, xi in RN.configs():
        ALL[(tf, m, s, xi)] = RN.trades(tf, m, s, xi)
    picks, legs = [], []
    for Y in years:
        a, b = '2016-03-01', f'{Y - 1}-12-31'
        ns = RN.sessions_in(a, b)
        best = None
        for k, T in ALL.items():
            st = RN.stats(T, a, b, nsess=ns)
            okr = st['n'] >= 150 and st['mean'] > 0 and st['pf'] >= 1.10
            score = (1 if okr else 0, st['t'] if st['t'] == st['t'] else -9)
            if best is None or score > best[0]:
                best = (score, k, st)
        k = best[1]
        T = ALL[k]
        leg = T[(T['date'] >= f'{Y}-01-01') & (T['date'] <= f'{Y}-12-31')].copy()
        leg['year'] = Y
        legs.append(leg)
        picks.append(dict(year=Y, cfg=f'{k[1]} | {k[0]}m | {k[2]} | {S.exit_name(k[3])}', met_rule=bool(best[0][0]),
                          train_t=round(best[2]['t'], 2), train_mean=round(best[2]['mean'], 2), n=len(leg),
                          mean=round(float(leg['usd'].mean()), 2) if len(leg) else None,
                          total=round(float(leg['usd'].sum()), 0)))
    W = pd.concat(legs)
    st = RN.stats(W, '2019-01-01', '2026-12-18')
    sth = RN.stats(W, *RN.HOLD)
    return dict(picks=picks, all=st, holdout_years=sth), W


# ------------------------------------------------------------------------------------------------ Monte Carlo
def block_mc(T, a, b, paths=5000, block=10, horizon=252, seed=5):
    B = RN.load_B()
    d = pd.to_datetime(pd.Series(B['days']))
    days = d[(d >= a) & (d <= b)].dt.date.to_numpy()
    T = T[(T['date'] >= a) & (T['date'] <= b)]
    dly = T.groupby(T['date'].dt.date)['usd'].sum()
    x = np.array([dly.get(dd, 0.0) for dd in days])
    n = len(x)
    rng = np.random.default_rng(seed)
    tot = np.empty(paths); mdd = np.empty(paths)
    p = 1.0 / block
    for k in range(paths):
        idx = np.empty(horizon, np.int64)
        i = rng.integers(n)
        for t in range(horizon):
            if t > 0 and rng.random() < p:
                i = rng.integers(n)
            else:
                i = (i + 1) % n if t > 0 else i
            idx[t] = i
        path = np.cumsum(x[idx])
        tot[k] = path[-1]
        mdd[k] = (np.maximum.accumulate(np.concatenate([[0], path]))[1:] - path).max()
    return dict(p_loss=float((tot < 0).mean()), median=float(np.median(tot)), p5=float(np.percentile(tot, 5)),
                p95=float(np.percentile(tot, 95)), mdd_median=float(np.median(mdd)), mdd_p95=float(np.percentile(mdd, 95)))


# ------------------------------------------------------------------------------------------------ regimes
def regime_labels():
    B = RN.load_B()
    D = B['A'][1]
    rth = B['mins'] >= 570
    day = B['day']
    o = pd.Series(np.where(rth, B['o'], np.nan)).groupby(day).first()
    c = pd.Series(np.where(rth, B['c'], np.nan)).groupby(day).last()
    ret = c.pct_change()
    vol = ret.rolling(20).std().shift(1)
    sma = c.rolling(50).mean().shift(1)
    gap = (o / c.shift(1) - 1).abs()
    dates = pd.to_datetime(pd.Series(B['days']))
    isd = (dates >= RN.IS[0]) & (dates <= RN.IS[1])
    q1, q2 = vol[isd.to_numpy()].quantile([1 / 3, 2 / 3])
    g1, g2 = gap[isd.to_numpy()].quantile([1 / 3, 2 / 3])
    lab = pd.DataFrame(dict(date=dates, vol=np.where(vol < q1, 'low vol', np.where(vol < q2, 'mid vol', 'high vol')),
                            trend=np.where(c.shift(1) > sma, 'above 50d', 'below 50d'),
                            gap=np.where(gap < g1, 'small gap', np.where(gap < g2, 'mid gap', 'large gap'))))
    return lab


def regimes(T, lab):
    T = T.merge(lab, on='date', how='left')
    T['year'] = T['date'].dt.year
    out = {}
    for k in ('year', 'vol', 'trend', 'gap'):
        g = T.groupby(k)['usd']
        out[k] = pd.DataFrame(dict(n=g.size(), mean=g.mean().round(2), total=g.sum().round(0))).to_dict('index')
    return out


# ------------------------------------------------------------------------------------------------ sensitivity
SENS = {'window 20': dict(window_min=20), 'window 90': dict(window_min=90), 'depth 0.25': dict(depth_atr=0.25),
        'depth 1.0': dict(depth_atr=1.0), 'eq tol 0.05': dict(eq_tol_atr=0.05), 'eq tol 0.2': dict(eq_tol_atr=0.2),
        'disp 1.2': dict(disp=1.2), 'disp 2.0': dict(disp=2.0), 'stop buf 1': dict(stop_buf_ticks=1),
        'stop buf 4': dict(stop_buf_ticks=4)}


def sensitivity():
    F = frozen()
    rows = []
    for nm, ch in [('default', {})] + list(SENS.items()):
        tag = '' if nm == 'default' else '_s' + nm.replace(' ', '').replace('.', '')
        if tag and not (OUT / f'sig{tag}_tf5.parquet').exists():
            p = dict(E.DEFAULT); p.update(ch)
            RN.build(p, tag)
        for c in F:
            T = cfg_trades(c, tag)
            r = dict(param=nm, cfg=label(c))
            for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD)):
                st = RN.stats(T, *per)
                r[f'{lab}_n'] = st['n']; r[f'{lab}_mean'] = st['mean']
            rows.append(r)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------ Combine
STATE_NOW = dict(bal=18.02, peak=18.02, days=4, best=829.76)
STATE_FRESH = dict(bal=0.0, peak=0.0, days=0, best=0.0)


def stream(T, tag):
    return pd.DataFrame(dict(date=T['date'].dt.date, pnl=T['usd'], mae=np.minimum(T['mae'], 0), risk=T['risk'],
                             entry_min=T['emin'] - 570, strategy='noise', tag=tag))


def noise_stream():
    from qt.complement import prop as P
    X = P.load_trades('MNQ', 'N', 'noise')
    return P.to_stream(X, 1.0, 'MNQ Noise'), P.sessions_all()


def random_stream(c, T, seed=11):
    """Zero-edge comparator for the Combine: matched random entries (same days, session, risk, exits), one draw."""
    B = RN.load_B()
    rng = np.random.default_rng(seed)
    sk, tg, mg = S.EXITS[c['xi']]
    a, b = RN.SESS[c['sess']]
    rows = []
    day = T['day'].to_numpy(); frac = (T['risk'].to_numpy() - S.COMM - S.STOP_SLIP * 0.5) / B['notional']
    e = np.empty(len(T), np.int64)
    for q in range(len(T)):
        s0, s1 = B['dstart'][day[q]], B['dstart'][day[q] + 1]
        mm = B['mins'][s0:s1]
        lo, hi = s0 + np.searchsorted(mm, a), s0 + np.searchsorted(mm, b)
        e[q] = lo + int(rng.random() * max(hi - lo, 1))
    dd = np.where(rng.random(len(T)) < 0.5, 1, -1)
    usd = np.empty(len(T)); mae = np.empty(len(T))
    for d in (1, -1):
        m = dd == d
        Sx = B if d == 1 else E.mirror(B)
        ee = e[m]; o0 = Sx['o'][ee]; tk = np.abs(o0) * B['tickf']; en = o0 + tk
        dist = np.maximum(frac[m] * np.abs(o0), 8 * tk)
        tgt = np.full(len(ee), np.nan) if mg == 3 else en + (tg if tg > 0 else 2.0) * dist
        xk, px, mm_, why, en2 = S._sim(Sx['o'], Sx['h'], Sx['l'], Sx['c'], B['lep'], ee, en - dist, tgt,
                                       np.full(len(ee), mg, np.int64), dist, B['flat_idx'][B['day'][ee]],
                                       np.full(len(ee), 60 if mg == 2 else 240, np.int64), B['tickf'])
        usd[m] = (px - en2) / np.abs(o0) * B['notional'] - S.COMM
        mae[m] = np.minimum(mm_, 0) / np.abs(o0) * B['notional'] - S.COMM
    R = T.copy(); R['usd'] = usd; R['mae'] = mae
    return R


def combine(streams: dict, sessions, haircut=0.0):
    from qt.complement import phase3 as P3
    from qt.dual import sim as DS
    out = {}
    for nm, st in streams.items():
        H = DS.prepare(st, sessions)
        H['pnl'] = H['pnl'] - haircut
        r = {}
        for slab, state in (('fresh', STATE_FRESH), ('now', STATE_NOW)):
            for plab, per in (('dev', P3.TS_DEV), ('conf', ('2023-01-01', '2026-11-30'))):
                R = P3.per_start(H, *per, {}, state)
                s = P3.summarize(R)
                s['cost_per_pass'] = round(s['fees'] / s['pass_'], 0) if s['pass_'] > 0 else None
                r[f'{slab}_{plab}'] = s
        out[nm] = r
    return out


def consistency(T, a, b):
    T = T[(T['date'] >= a) & (T['date'] <= b)]
    if not len(T):
        return {}
    m = T.groupby(T['date'].dt.to_period('M'))['usd'].sum()
    d = T.groupby('date')['usd'].sum()
    return dict(pos_months=float((m > 0).mean()), months=int(len(m)),
                best_day_share=float(d.max() / d[d > 0].sum()) if (d > 0).any() else None)


# ------------------------------------------------------------------------------------------------ main
def main():
    res = {}
    D = holdout(); res['holdout'] = D.to_dict('records')
    print(D[['cfg', 'is_mean', 'oos_mean', 'hold_n', 'hold_mean', 'hold_pf', 'hold_p_holm', 'hold_rand_p_same_dir',
             'hold_pass']].to_string(), flush=True)
    G = holdout_grid()
    res['confirm'] = confirmation_value(G)
    print(json.dumps(res['confirm'], indent=1, default=str)[:3000], flush=True)
    by_model_reference()
    res['htf'] = htf_breakdown().to_dict('records')
    res['levels'] = level_breakdown().to_dict('records')
    wf, W = walk_forward(); res['wf'] = wf
    W.to_parquet(OUT / 'wf_trades.parquet')
    print(json.dumps(wf, indent=1, default=str), flush=True)
    lab = regime_labels()
    F = frozen()
    noise, sessions = noise_stream()
    NT = pd.DataFrame(dict(date=pd.to_datetime(noise['date']), usd=noise['pnl'], R=0.0))
    res['mc'] = {'MNQ Noise 1 MNQ': block_mc(NT, *RN.HOLD)}
    res['regimes'] = {'MNQ Noise 1 MNQ': regimes(NT, lab)}
    res['consistency'] = {'MNQ Noise 1 MNQ': consistency(NT, *RN.HOLD)}
    streams = {'MNQ Noise 1 MNQ (baseline)': noise}
    for i, c in enumerate(F):
        T = cfg_trades(c)
        nm = f'F{i + 1} ' + label(c)
        res['mc'][nm] = block_mc(T, *RN.HOLD)
        res['regimes'][nm] = regimes(T, lab)
        res['consistency'][nm] = consistency(T, *RN.HOLD)
        streams[nm] = stream(T, nm)
        if i == 0:
            streams['Noise + ' + nm] = pd.concat([noise, stream(T, nm)], ignore_index=True)
            streams[f'Zero-edge random (matched to F1)'] = stream(random_stream(c, T), 'random')
    WS = stream(W, 'WF'); streams['Walk-forward ICT pick'] = WS
    res['mc']['Walk-forward ICT pick'] = block_mc(W, *RN.HOLD)
    res['combine'] = combine(streams, sessions)
    res['combine_h10'] = combine({k: v for k, v in streams.items() if not k.startswith('Zero')}, sessions, 10.0)
    print(json.dumps(res['combine'], indent=1, default=str)[:4000], flush=True)
    SN = sensitivity(); res['sensitivity'] = SN.to_dict('records')
    print(SN.to_string(), flush=True)
    (OUT / 'results.json').write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == '__main__':
    main()
