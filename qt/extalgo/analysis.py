"""Holdout, matched random, walk-forward, complementarity with Noise, Topstep Combine + funded simulations and the
published-form appendix (PROTOCOL.md). Run only after selection.json is committed.

    python -m qt.extalgo.analysis      # -> data/extalgo/results.json (+ csv side files)
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd
import scipy.stats as SS

from . import bars as BR
from . import families as F
from . import run as RN
from . import sim as SM

OUT = BR.OUT
HAIRCUT = 10.0
STATE_NOW = dict(bal=18.02, peak=18.02, days=4, best=829.76)       # Combine after Fri Dec 18 2026
STATE_FRESH = dict(bal=0.0, peak=0.0, days=0, best=0.0)
CONF_TS = ('2023-01-01', '2026-11-30')


def frozen():
    return json.loads(RN.SEL.read_text())['frozen']


def holm(p):
    p = np.asarray(p, float); m = len(p); o = np.argsort(p)
    adj = np.empty(m); run = 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, (m - r) * p[i])); adj[i] = run
    return adj


# ------------------------------------------------------------------------------------------------ matched random
def matched_random(T, draws=500, seed=3, same_dir=True):
    """Same days, count, hold length (minutes) and direction; entry minute uniform in the config's entry window."""
    M = BR.minutes()
    key = M['day'] * 1000 + M['mins']
    rng = np.random.default_rng(seed)
    day = T['day'].to_numpy(); hold = np.maximum((T['xmin'] - T['emin']).to_numpy(), 1)
    d0 = T['dir'].to_numpy()
    lo, hi = int(T['emin'].min()), int(T['emin'].max())
    tk, nt = M['tickf'], M['notional']
    means = np.empty(draws)
    for k in range(draws):
        hi_q = np.minimum(hi, 960 - hold)
        em = lo + (rng.random(len(T)) * np.maximum(hi_q - lo + 1, 1)).astype(np.int64)
        em = np.minimum(em, hi_q)
        ie = np.searchsorted(key, day * 1000 + em)
        ix = np.searchsorted(key, day * 1000 + em + hold) - 1
        ie = np.minimum(ie, len(key) - 1); ix = np.clip(ix, ie, len(key) - 1)
        same = M['day'][ix] == day
        ix = np.where(same, ix, M['dstart'][day + 1] - 1)
        dr = d0 if same_dir else np.where(rng.random(len(T)) < (d0 > 0).mean(), 1, -1)
        ep = M['o'][ie] * (1 + dr * tk); xp = M['c'][ix] * (1 - dr * tk)
        means[k] = (dr * (xp - ep) / ep * nt - SM.COMM).mean()
    return means


# ------------------------------------------------------------------------------------------------ holdout
def holdout(F_):
    rows = []
    for c in F_:
        T = F.bar_trades(c)
        h = RN.stats(T, *RN.HOLD)
        H = T[(T['date'] >= RN.HOLD[0]) & (T['date'] <= RN.HOLD[1])]
        rs = matched_random(H); rd = matched_random(H, same_dir=False, seed=4)
        rows.append(dict(label=c['label'], fam=c['fam'], is_mean=c['is_mean'], oos_mean=c['oos_mean'],
                         **{f'hold_{k}': v for k, v in h.items()},
                         hold_mean_h10=h['mean'] - HAIRCUT, rand_same_mean=float(rs.mean()),
                         rand_p_same=float((rs >= h['mean']).mean()), rand_dir_mean=float(rd.mean()),
                         rand_p_dir=float((rd >= h['mean']).mean()),
                         long_share=float((H['dir'] > 0).mean()), eod_share=float((H['why'] == 0).mean())))
    D = pd.DataFrame(rows)
    D['hold_p_holm'] = holm(D['hold_p'].to_numpy())
    D['hold_pass'] = ((D['hold_mean'] > 0) & (D['hold_p_holm'] < 0.05) & (D['hold_pf'] >= 1.10) &
                      (D['rand_p_same'] < 0.05) & (D['hold_mean_h10'] > 0))
    return D


def confirmation_value():
    """Holdout of every IS+OOS qualifier (information: does the in-sample plateau hold up?)."""
    G = pd.read_csv(OUT / 'grid_is_oos.csv')
    C = {c['id']: c for c in F.configs()}
    rows = []
    for i in G[G['is_rule'] & G['oos_rule']]['id']:
        T = F.bar_trades(C[int(i)])
        h = RN.stats(T, *RN.HOLD)
        rows.append(dict(id=int(i), fam=C[int(i)]['fam'], label=F.label(C[int(i)]), hold_mean=h['mean'], hold_t=h['t'],
                         hold_pf=h['pf'], hold_n=h['n']))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------ walk-forward
def yearly_aggregates():
    rows = []
    for c in F.configs():
        T = F.bar_trades(c)
        T = T[T['date'] >= RN.IS[0]]
        d = T.groupby('date')['usd'].sum()
        y = T['date'].dt.year
        g = T.groupby(y)['usd']
        dy = d.groupby(d.index.year)
        a = pd.DataFrame(dict(n=g.size(), s=g.sum(), pos=g.apply(lambda u: u[u > 0].sum()),
                              neg=g.apply(lambda u: -u[u < 0].sum()), nd=dy.size(), sd=dy.sum(),
                              sq=dy.apply(lambda u: (u ** 2).sum())))
        a['id'] = c['id']; a['fam'] = c['fam']
        rows.append(a.reset_index(names='year'))
    return pd.concat(rows, ignore_index=True)


def walk_forward(A, years=range(2019, 2027)):
    C = {c['id']: c for c in F.configs()}
    picks = []; trades = []
    for Y in years:
        W = A[A['year'] < Y].groupby(['id', 'fam'])[['n', 's', 'pos', 'neg', 'nd', 'sd', 'sq']].sum().reset_index()
        mean_d = W['sd'] / W['nd']; var = (W['sq'] - W['nd'] * mean_d ** 2) / (W['nd'] - 1)
        W['t'] = mean_d / np.sqrt(var) * np.sqrt(W['nd'])
        W['pf'] = W['pos'] / W['neg']; W['mean'] = W['s'] / W['n']
        ok = W[(W['n'] >= 150) & (W['mean'] > 0) & (W['pf'] >= 1.10) & (W['t'] >= 2.0)]
        for scope, grp in [('ALL', ok)] + [(f, ok[ok['fam'] == f]) for f in F.FAMILY_NAMES]:
            if not len(grp):
                picks.append(dict(year=Y, scope=scope, id=None)); continue
            best = grp.sort_values('t', ascending=False).iloc[0]
            c = C[int(best['id'])]
            T = F.bar_trades(c)
            T = T[T['date'].dt.year == Y].assign(scope=scope, year=Y, label=F.label(c))
            trades.append(T)
            picks.append(dict(year=Y, scope=scope, id=int(best['id']), label=F.label(c), train_t=float(best['t']),
                              test_n=len(T), test_mean=float(T['usd'].mean()) if len(T) else None,
                              test_total=float(T['usd'].sum())))
    W = pd.concat(trades, ignore_index=True)
    summ = {}
    for scope, g in W.groupby('scope'):
        s = RN.stats(g, '2019-01-01', RN.HOLD[1])
        h = RN.stats(g, *RN.HOLD)
        summ[scope] = dict(all_2019_26={k: s[k] for k in ('n', 'mean', 'pf', 't', 'total', 'maxdd')},
                           hold_2023_26={k: h[k] for k in ('n', 'mean', 'pf', 't', 'total', 'maxdd')})
    return dict(picks=picks, summary=summ), W


# ------------------------------------------------------------------------------------------------ Noise + streams
def noise_trades():
    from qt.complement import prop as P
    X = P.load_trades('MNQ', 'N', 'noise')
    return pd.DataFrame(dict(date=pd.to_datetime(X['date']), usd=X['usd'], mae=np.minimum(X['mae_usd'], 0),
                             emin=570 + X['eb'], xmin=570 + X['xb'], dir=X['side'], day=-1, why=0))


def stream(T, tag, scale=1.0):
    risk = np.maximum(-T['mae'].to_numpy(), 50.0)
    return pd.DataFrame(dict(date=pd.to_datetime(T['date']).dt.date, pnl=T['usd'] * scale,
                             mae=np.minimum(T['mae'], 0) * scale, risk=risk * scale,
                             entry_min=(T['emin'] - 570).to_numpy(), strategy='noise', tag=tag))


def random_like(T, seed=11):
    """One zero-edge draw matched to T (same days, count, hold, direction mix), as a trade table."""
    M = BR.minutes()
    key = M['day'] * 1000 + M['mins']
    rng = np.random.default_rng(seed)
    T = T.copy()
    if (T['day'] < 0).any():
        T['day'] = np.searchsorted(M['days'].to_numpy(), T['date'].to_numpy())
    day = T['day'].to_numpy(); hold = np.maximum((T['xmin'] - T['emin']).to_numpy(), 1)
    lo, hi = int(T['emin'].min()), int(T['emin'].max())
    hi_q = np.minimum(hi, 960 - hold)
    em = np.minimum(lo + (rng.random(len(T)) * np.maximum(hi_q - lo + 1, 1)).astype(np.int64), hi_q)
    ie = np.minimum(np.searchsorted(key, day * 1000 + em), len(key) - 1)
    ix = np.clip(np.searchsorted(key, day * 1000 + em + hold) - 1, ie, len(key) - 1)
    same = M['day'][ix] == day
    ix = np.where(same, ix, M['dstart'][day + 1] - 1)
    dr = np.where(rng.random(len(T)) < 0.5, 1, -1)
    tk, nt = M['tickf'], M['notional']
    ep = M['o'][ie] * (1 + dr * tk); xp = M['c'][ix] * (1 - dr * tk)
    mae = np.empty(len(T))
    for q in range(len(T)):
        seg_l = M['l'][ie[q]:ix[q] + 1]; seg_h = M['h'][ie[q]:ix[q] + 1]
        mae[q] = ((seg_l.min() - ep[q]) / ep[q]) if dr[q] == 1 else ((ep[q] - seg_h.max()) / ep[q])
    usd = dr * (xp - ep) / ep * nt - SM.COMM
    R = T.copy(); R['usd'] = usd; R['mae'] = np.minimum(mae * nt - SM.COMM, usd); R['dir'] = dr
    R['emin'] = M['mins'][ie]
    return R


def daily_series(T, a, b):
    d = BR.minutes()['days']
    idx = d[(d >= a) & (d <= b)]
    s = T.groupby(pd.to_datetime(T['date']))['usd'].sum()
    return s.reindex(idx, fill_value=0.0)


def complementarity(N, T, a, b):
    n = daily_series(N, a, b); x = daily_series(T, a, b)
    nm = n.groupby(n.index.to_period('M')).sum(); xm = x.groupby(x.index.to_period('M')).sum()
    worst = nm <= nm.quantile(1 / 3)
    traded = set(pd.to_datetime(N['date']).dt.normalize())
    flat = ~n.index.isin(list(traded))

    def dd(s):
        e = s.cumsum().to_numpy(); return float((np.maximum.accumulate(np.concatenate([[0], e]))[1:] - e).max())

    def sh(s):
        return float(s.mean() / s.std(ddof=1) * math.sqrt(252)) if s.std() > 0 else 0.0
    return dict(corr_daily=float(n.corr(x)), corr_daily_spearman=float(SS.spearmanr(n, x)[0]),
                corr_monthly=float(nm.corr(xm)), cand_mean_day=float(x.mean()),
                cand_mean_on_noise_loss_days=float(x[n < 0].mean()),
                cand_mean_on_noise_win_days=float(x[n > 0].mean()),
                cand_mean_on_noise_flat_days=float(x[flat].mean()),
                cand_month_mean_in_noise_worst_tercile=float(xm[worst].mean()),
                cand_month_mean_other=float(xm[~worst].mean()),
                noise_maxdd=dd(n), cand_maxdd=dd(x), combo_maxdd=dd(n + x),
                noise_sharpe=sh(n), cand_sharpe=sh(x), combo_sharpe=sh(n + x))


# ------------------------------------------------------------------------------------------------ Topstep
def combine(streams: dict, haircut=0.0):
    from qt.complement import phase3 as P3
    from qt.complement import prop as P
    from qt.dual import sim as DS
    sessions = P.sessions_all()
    out = {}; raw = {}
    for nm, st in streams.items():
        H = DS.prepare(st, sessions)
        H['pnl'] = H['pnl'] - haircut
        r = {}
        for slab, state in (('fresh', STATE_FRESH), ('now', STATE_NOW)):
            for plab, per in (('dev', P3.TS_DEV), ('conf', CONF_TS)):
                R = P3.per_start(H, *per, {}, state)
                raw[(nm, slab, plab)] = R
                r[f'{slab}_{plab}'] = P3.summarize(R)
        if haircut == 0.0:
            pol = DS.pol(1, 0, dps=0.0, consec_L=0, near_x=0.0)
            for plab, per in (('dev', P3.TS_DEV), ('conf', ('2023-01-01', '2026-06-30'))):
                r[f'funded_{plab}'] = DS.funded_all(H, pol, *per)
        out[nm] = r
    base = next(iter(streams))
    for nm in streams:
        if nm == base:
            continue
        for slab in ('fresh', 'now'):
            for plab in ('dev', 'conf'):
                out[nm][f'{slab}_{plab}'].update(P3.boot(raw[(nm, slab, plab)], raw[(base, slab, plab)]))
    return out


# ------------------------------------------------------------------------------------------------ appendix
def published_form():
    """Davey's Backtest-Series K1-K5 in swing form on daily regular-session bars (overnight holds), yearly WF."""
    B = dict(BR.daily())
    B['last'] = np.zeros(len(B['o']), bool); B['last'][-1] = True
    out = []
    for c in F.configs():
        if c['fam'] not in ('K1', 'K2', 'K3', 'K4', 'K5') or c['tf'] != 5:
            continue
        cc = dict(c, tf='D')
        T = F.bar_trades(cc, B=B)
        T['date'] = pd.to_datetime(T['date'])
        out.append((cc, T))
    rows = []
    for Y in range(2019, 2027):
        for fam in ('K1', 'K2', 'K3', 'K4', 'K5'):
            best = None
            for cc, T in out:
                if cc['fam'] != fam:
                    continue
                tr = T[(T['date'] >= RN.IS[0]) & (T['date'].dt.year < Y)]
                if len(tr) < 30:
                    continue
                t = tr['usd'].mean() / tr['usd'].std(ddof=1) * math.sqrt(len(tr))
                if best is None or t > best[0]:
                    best = (t, cc, T)
            if best is None:
                continue
            te = best[2][best[2]['date'].dt.year == Y]
            rows.append(dict(year=Y, fam=fam, label=F.label(best[1]), n=len(te), total=float(te['usd'].sum())))
    R = pd.DataFrame(rows)
    summ = R.groupby('fam').agg(n=('n', 'sum'), total=('total', 'sum')).reset_index()
    summ['per_trade'] = summ['total'] / summ['n']
    hold = R[R['year'] >= 2023].groupby('fam')['total'].sum()
    summ['hold_2023_26'] = summ['fam'].map(hold)
    return summ.to_dict('records')


# ------------------------------------------------------------------------------------------------ main
def main():
    res = {}
    FZ = frozen()
    D = holdout(FZ); res['holdout'] = D.to_dict('records')
    D.to_csv(OUT / 'holdout.csv', index=False)
    print(D[['label', 'is_mean', 'oos_mean', 'hold_n', 'hold_mean', 'hold_pf', 'hold_t', 'hold_p_holm', 'rand_same_mean',
             'rand_p_same', 'rand_p_dir', 'hold_pass']].round(3).to_string(), flush=True)
    CV = confirmation_value(); CV.to_csv(OUT / 'confirmation.csv', index=False)
    res['confirm'] = dict(n=len(CV), hold_mean_median=float(CV['hold_mean'].median()),
                          share_positive=float((CV['hold_mean'] > 0).mean()), share_t2=float((CV['hold_t'] >= 2).mean()),
                          by_fam=CV.groupby('fam')['hold_mean'].agg(['count', 'median']).reset_index().to_dict('records'))
    pub = next(c for c in F.configs() if c['fam'] == 'K6' and c['tf'] == 30 and c['x'] == 34 and c['y'] == 10 and c['d'] == 8)
    TP = F.bar_trades(pub)
    res['k6_published'] = {lab: RN.stats(TP, *per) for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD))}
    A = yearly_aggregates(); A.to_csv(OUT / 'yearly_aggregates.csv', index=False)
    wf, W = walk_forward(A); res['wf'] = wf
    W.to_parquet(OUT / 'wf_trades.parquet')
    print(json.dumps(wf['summary'], indent=1, default=str)[:3000], flush=True)
    N = noise_trades()
    res['noise'] = {lab: RN.stats(N, *per) for lab, per in (('is', RN.IS), ('oos', RN.OOS), ('hold', RN.HOLD))}
    cands = {}
    for c in FZ:
        cands[c['label']] = F.bar_trades(c)
    WA = W[W['scope'] == 'ALL']
    cands['Walk-forward pick (all families)'] = WA
    res['complement'] = {nm: dict(hold=complementarity(N, T, *RN.HOLD), dev=complementarity(N, T, '2017-01-01', '2022-12-31'))
                         for nm, T in cands.items()}
    streams = {'Noise 1 MNQ (baseline)': stream(N, 'noise')}
    streams['Noise 2 MNQ (equal-risk yardstick)'] = stream(N, 'noise', 2.0)
    for nm, T in cands.items():
        streams[nm + ' alone'] = stream(T, nm)
        streams['Noise + ' + nm] = pd.concat([stream(N, 'noise'), stream(T, nm)], ignore_index=True)
    first = FZ[0]['label']
    streams['Noise + zero-edge random (matched to ' + first + ')'] = pd.concat(
        [stream(N, 'noise'), stream(random_like(cands[first]), 'rand')], ignore_index=True)
    streams['Noise + zero-edge random (matched to Noise)'] = pd.concat(
        [stream(N, 'noise'), stream(random_like(N, seed=12), 'rand')], ignore_index=True)
    res['combine'] = combine(streams)
    res['combine_h10'] = combine({k: v for k, v in streams.items() if 'zero-edge' not in k}, HAIRCUT)
    print(json.dumps({k: {kk: (vv.get('pass_'), vv.get('fail'), vv.get('median_days')) if isinstance(vv, dict) and 'pass_' in vv else vv
                          for kk, vv in v.items()} for k, v in res['combine'].items()}, indent=0, default=str)[:6000], flush=True)
    res['published_form'] = published_form()
    (OUT / 'results.json').write_text(json.dumps(res, indent=1, default=str))
    return res


def family_holdout():
    """Every config on every period after the freeze (information: did any family as a whole work in 2023-26?)."""
    rows = []
    for c in F.configs():
        T = F.bar_trades(c)
        h = RN.stats(T, *RN.HOLD)
        rows.append(dict(id=c['id'], fam=c['fam'], label=F.label(c), hold_n=h['n'], hold_mean=h['mean'], hold_t=h['t'],
                         hold_pf=h['pf']))
    G = pd.read_csv(OUT / 'grid_is_oos.csv').merge(pd.DataFrame(rows)[['id', 'hold_n', 'hold_mean', 'hold_t', 'hold_pf']], on='id')
    G.to_csv(OUT / 'grid_with_holdout.csv', index=False)
    f = G.groupby('fam').agg(n=('id', 'size'), is_med=('is_mean', 'median'), oos_med=('oos_mean', 'median'),
                             hold_med=('hold_mean', 'median'), hold_pos=('hold_mean', lambda x: (x > 0).mean()),
                             hold_t2=('hold_t', lambda x: (x >= 2).mean()), is_rule=('is_rule', 'sum')).reset_index()
    f.to_csv(OUT / 'family_summary.csv', index=False)
    return f


def exploratory_k6():
    """Not pre-registered as a candidate (K6 failed the IS rule): the K6 family's yearly walk-forward stream looked
    positive, so its holdout, random-direction null, complementarity and Combine effect are reported, labelled
    exploratory. Its trades start in 2019, so its Combine DEV window is 2019-2022."""
    from qt.complement import phase3 as P3
    W = pd.read_parquet(OUT / 'wf_trades.parquet'); K = W[W['scope'] == 'K6'].copy()
    N = noise_trades()
    H = K[(K['date'] >= RN.HOLD[0]) & (K['date'] <= RN.HOLD[1])]
    rd = matched_random(H, same_dir=False, seed=4); rs = matched_random(H)
    s = RN.stats(H, *RN.HOLD)
    out = dict(hold=s, rand_dir_mean=float(rd.mean()), rand_p_dir=float((rd >= s['mean']).mean()),
               rand_same_mean=float(rs.mean()), rand_p_same=float((rs >= s['mean']).mean()),
               long_share=float((H['dir'] > 0).mean()), eod_share=float((H['why'] == 0).mean()),
               by_year=K.groupby(K['date'].dt.year)['usd'].agg(['count', 'sum', 'mean']).reset_index().to_dict('records'),
               complement=dict(hold=complementarity(N, K, *RN.HOLD), wf=complementarity(N, K, '2019-01-01', '2022-12-31')))
    st = {'Noise 1 MNQ (baseline)': stream(N, 'noise'), 'K6 walk-forward alone': stream(K, 'k6'),
          'Noise + K6 walk-forward': pd.concat([stream(N, 'noise'), stream(K, 'k6')], ignore_index=True),
          'Noise + zero-edge random (matched to K6 WF)': pd.concat([stream(N, 'noise'), stream(random_like(K, seed=21), 'r')],
                                                                  ignore_index=True)}
    old = P3.TS_DEV
    try:
        P3.TS_DEV = ('2019-01-01', '2022-12-31')
        out['combine'] = combine(st)
        out['combine_h10'] = combine({k: v for k, v in st.items() if 'zero' not in k}, HAIRCUT)
    finally:
        P3.TS_DEV = old
    (OUT / 'k6_wf_exploratory.json').write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'k6':
        exploratory_k6()
    elif len(sys.argv) > 1 and sys.argv[1] == 'families':
        print(family_holdout().round(2).to_string())
    else:
        main()
