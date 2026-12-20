"""T2-T6 of the dual-strategy protocol with the frozen Noise champion and the frozen Dec 6 ORB (the shadow config;
no new ORB cell passed T1).  python -m qt.dual.study"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from qt.masterbot import data as MD
from qt.masterbot import research as R
from qt.masterbot.tracks import orb_trades
from . import combine as C
from . import sim as S

OUT = Path('data/dual')
DEV = ('2016-01-01', '2022-12-31')
CONF = ('2023-01-01', '2026-11-30')
TS_DEV = ('2017-01-01', '2022-12-31')
ORB_CFG = dict(sym='QQQ', m=60, entry='break', filter='gap+vwap', stop='atr_0.25', rr=3.0, first_only=0, last_entry=150)
MODES = ['noise_only', 'orb_only', 'noise_pri', 'first', 'orb_pri']


def per(X, a, b):
    d = pd.to_datetime(X['date'])
    return X[(d >= a) & (d <= b)]


def dsel(s, a, b):
    return s[(s.index >= pd.Timestamp(a)) & (s.index <= pd.Timestamp(b))]


def sharpe(d):
    return float(d.mean() / d.std(ddof=1) * math.sqrt(252)) if d.std(ddof=1) > 0 else float('nan')


def mdd(d):
    return R.max_dd(d.to_numpy())


def block_p(diff, n=4000, block=20, seed=7):
    """One-sided block-bootstrap p-value that the mean daily difference <= 0."""
    x = diff.to_numpy(float); rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(x) / block))
    st = rng.integers(0, len(x) - block, (n, nb))
    idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(x)]
    m = x[idx].mean(1) - x.mean()                      # centred under the null
    return float((m >= x.mean()).mean())


def stat_block(X, days, a, b):
    Xp = per(X, a, b); d = dsel(C.daily(X, days), a, b)
    r = Xp['R_net'].to_numpy(float); r = r[np.isfinite(r)]
    u = Xp['usd_now']
    return dict(trades=int(len(Xp)), net=round(float(u.sum()), 0), meanR=round(float(r.mean()), 4) if len(r) else None,
                t=round(R.tstat(r), 2) if len(r) > 2 else None,
                win=round(float((u > 0).mean()), 3) if len(u) else None,
                pf=round(float(u[u > 0].sum() / -u[u < 0].sum()), 3) if (u < 0).any() else None,
                sharpe=round(sharpe(d), 3), maxdd=round(mdd(d), 0), per_session=round(float(d.mean()), 2),
                sd_session=round(float(d.std(ddof=1)), 1),
                by_year={int(k): round(float(v), 0) for k, v in d.groupby(d.index.year).sum().items()})


def labels(D):
    n = len(D['days'])
    dates = pd.to_datetime(pd.Series(D['days']))
    dev = (dates < '2023-01-01').to_numpy()
    def terc(x):
        q = np.nanquantile(x[dev], [1 / 3, 2 / 3])
        return np.where(np.isnan(x), np.nan, np.digitize(x, q))
    gap = np.abs(D['o'][:, 0] - D['prev_ref']) / D['atr']
    orw = (D['h'][:, :60].max(1) - D['l'][:, :60].min(1)) / D['atr']
    ef = MD.econ_flags(D['days'])
    L = pd.DataFrame(dict(
        vol=terc(D['rvpct']), trend=np.sign(D['prev_ref'] - D['sma50']), gap=terc(gap),
        prev_range=np.where(np.isnan(D['prev_rng_ratio']), np.nan, np.digitize(D['prev_rng_ratio'], [0.8, 1.25])),
        or_width=terc(orw), event=(ef['fomc'] | ef['cpi'] | ef['nfp']).astype(float)), index=dates.values)
    return L


def regimes(dN, dO, dC, L):
    rows = []
    for var in L.columns:
        for b in sorted(pd.unique(L[var].dropna())):
            m = (L[var] == b)
            for tag, (a, z) in (('dev', DEV), ('conf', CONF)):
                mm = m & (L.index >= pd.Timestamp(a)) & (L.index <= pd.Timestamp(z))
                x = dN[mm.values]; y = dO[mm.values]; c = dC[mm.values]
                sw = y - x; ad = c - x
                rows.append(dict(var=var, bucket=b, period=tag, sessions=int(mm.sum()), noise=round(float(x.mean()), 2),
                                 orb=round(float(y.mean()), 2), combined=round(float(c.mean()), 2),
                                 switch_diff=round(float(sw.mean()), 2), switch_t=round(R.tstat(sw), 2),
                                 add_diff=round(float(ad.mean()), 2), add_t=round(R.tstat(ad), 2)))
    Rg = pd.DataFrame(rows)
    dv = Rg[Rg['period'] == 'dev'].copy()
    for k in ('switch', 'add'):
        p = [2 * stats.t.sf(abs(t), n - 1) if np.isfinite(t) else 1.0 for t, n in zip(dv[f'{k}_t'], dv['sessions'])]
        dv[f'{k}_holm'] = R.holm(np.array(p))
    Rg = Rg.merge(dv[['var', 'bucket', 'switch_holm', 'add_holm']], on=['var', 'bucket'], how='left')
    adopt = []
    for (v, b), g in Rg.groupby(['var', 'bucket']):
        d = g[g.period == 'dev'].iloc[0]; c = g[g.period == 'conf'].iloc[0]
        for k in ('switch', 'add'):
            if d[f'{k}_holm'] < 0.05 and np.sign(d[f'{k}_diff']) == np.sign(c[f'{k}_diff']):
                adopt.append(dict(var=v, bucket=b, kind=k, dev=d[f'{k}_diff'], conf=c[f'{k}_diff']))
    return Rg, adopt


def complement(N, O):
    rows = []
    nb = {d: g[['eb', 'xb']].to_numpy() for d, g in N.groupby('date')}
    for r in O.itertuples():
        nt = nb.get(r.date)
        if nt is None:
            k = 'noise_never_trades'
        elif any(a <= r.eb < b for a, b in nt):
            k = 'noise_in_position'
        elif any(a < r.eb for a, b in nt):
            k = 'noise_flat_traded_earlier'
        else:
            k = 'noise_flat_trades_later'
        rows.append(k)
    O = O.assign(ctx=rows)
    out = {}
    for tag, (a, z) in (('dev', DEV), ('conf', CONF)):
        P = per(O, a, z)
        out[tag] = {k: dict(n=int(len(g)), meanR=round(float(g['R_net'].mean()), 4), t=round(R.tstat(g['R_net']), 2),
                            net=round(float(g['usd_now'].sum()), 0)) for k, g in P.groupby('ctx')}
    # direction agreement when both trade the same day
    first_n = N.groupby('date').first(); first_o = O.groupby('date').first()
    j = first_n.join(first_o, lsuffix='_n', rsuffix='_o', how='inner')
    out['same_direction_share'] = round(float((j['side_n'] == j['side_o']).mean()), 3)
    out['days_both'] = int(len(j))
    return out, O


def ts_stream(X, sessions):
    T = pd.DataFrame(dict(date=X['date'], pnl=X['usd_now'], mae=X['mae_usd_now'], risk=X['risk_usd_now'],
                          entry_min=X['eb'], strategy=X['strategy']))
    return S.prepare(T, sessions)


def flip_stream(X, sessions, seed):
    """Zero-edge control: each trade's direction is a coin flip (gross P&L reversed, costs still paid, MAE = -MFE)."""
    rng = np.random.default_rng(seed)
    f = rng.random(len(X)) < 0.5
    comm = R.FUT['QQQ']['comm_ibkr']
    pnl = np.where(f, -(X['usd_now'] + comm) - comm, X['usd_now'])
    mae = np.where(f, np.minimum(0, -(X['mfe_usd_now'] + comm) - comm), X['mae_usd_now'])
    T = pd.DataFrame(dict(date=X['date'], pnl=pnl, mae=mae, risk=X['risk_usd_now'], entry_min=X['eb'], strategy=X['strategy']))
    return S.prepare(T, sessions)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D = MD.rth('QQQ')
    days = D['days']
    sessions = [pd.Timestamp(d).date() for d in days[D['ok']]]
    N = R.run_noise(D, 'QQQ')
    O, _ = orb_trades(ORB_CFG)
    res = dict(orb_config=ORB_CFG, data_end=str(pd.Timestamp(days[-1]).date()))
    # ---- T2 diagnosis of the frozen ORB
    diag = {}
    for tag, (a, z) in (('dev', DEV), ('conf', CONF)):
        P = per(O, a, z)
        gross_R = ((P['pnl'] + 2 * R.cost('QQQ')[0]) * 82 * P['scale_now'] / P['risk_usd_now'])
        diag[tag] = dict(long=round(float(P.loc[P.side == 1, 'R_net'].mean()), 4), short=round(float(P.loc[P.side == -1, 'R_net'].mean()), 4),
                         n_long=int((P.side == 1).sum()), n_short=int((P.side == -1).sum()),
                         gross_meanR_approx=round(float(gross_R.mean()), 4), net_meanR=round(float(P['R_net'].mean()), 4),
                         stop_rate=round(float((P['why'] == 1).mean()), 3), target_rate=round(float((P['why'] == 2).mean()), 3),
                         close_rate=round(float((P['why'] == 3).mean()), 3), win=round(float((P['usd_now'] > 0).mean()), 3))
    diag['by_year_meanR'] = {int(k): round(float(v), 4) for k, v in O.groupby(pd.to_datetime(O['date']).dt.year)['R_net'].mean().items()}
    w = float((per(O, *CONF)['usd_now'] > 0).mean())
    diag['p_two_wins_in_two'] = round(w * w, 3)
    diag['forward'] = O[O['date'] >= np.datetime64('2026-12-07')][['date', 'side', 'eb', 'xb', 'entry', 'exit', 'why', 'usd_now', 'R_net']].astype(str).to_dict('records')
    diag['forward_noise'] = N[N['date'] >= np.datetime64('2026-12-07')][['date', 'side', 'eb', 'xb', 'entry', 'exit', 'why', 'usd_now', 'R_net']].astype(str).to_dict('records')
    res['diagnosis'] = diag
    # ---- T4 complement
    res['complement'], Oc = complement(N, O)
    # ---- T5 combination rules
    X = {m: C.merge(N, O, D, m) for m in MODES}
    dN = C.daily(X['noise_only'], days[D['ok']])
    comb = {}
    for m in MODES:
        d = C.daily(X[m], days[D['ok']])
        row = {'dev': stat_block(X[m], days[D['ok']], *DEV), 'conf': stat_block(X[m], days[D['ok']], *CONF)}
        for tag, (a, z) in (('dev', DEV), ('conf', CONF)):
            diff = dsel(d, a, z) - dsel(dN, a, z)
            row[tag]['vs_noise_daily_diff'] = round(float(diff.mean()), 2)
            row[tag]['vs_noise_p_one_sided'] = round(block_p(diff), 4) if m != 'noise_only' else None
        P = X[m]
        row['orb_trades_kept'] = int((P['strategy'] == 'orb').sum()) if 'strategy' in P else None
        row['handovers'] = int(P.get('handover', pd.Series(False)).fillna(False).astype(bool).sum())
        row['preempted'] = int(P.get('preempted', pd.Series(False)).fillna(False).astype(bool).sum())
        comb[m] = row
    res['combinations'] = comb
    cands = [m for m in MODES if m not in ('noise_only', 'orb_only')]
    best = max(cands, key=lambda m: (comb[m]['dev']['sharpe'], comb[m]['dev']['maxdd']))
    res['combination_chosen_on_dev'] = best
    bn = comb[best]['conf']; nn = comb['noise_only']['conf']
    res['G4'] = dict(mode=best, sharpe_conf=bn['sharpe'], noise_sharpe_conf=nn['sharpe'], maxdd_conf=bn['maxdd'],
                     noise_maxdd_conf=nn['maxdd'], diff=bn['vs_noise_daily_diff'], p=bn['vs_noise_p_one_sided'],
                     passed=bool(bn['sharpe'] > nn['sharpe'] and bn['maxdd'] >= 1.2 * nn['maxdd'] and bn['vs_noise_daily_diff'] > 0
                                 and bn['vs_noise_p_one_sided'] < 0.10))
    # ---- T3 regimes
    L = labels(D).loc[pd.to_datetime(pd.Series(days[D['ok']])).values]
    dO = C.daily(X['orb_only'], days[D['ok']]); dC = C.daily(X[best], days[D['ok']])
    Rg, adopt = regimes(dN.to_numpy(), dO.to_numpy(), dC.to_numpy(), L)
    Rg.to_csv(OUT / 'regimes.csv', index=False)
    res['regime_adopted'] = adopt
    res['regime_best_dev_buckets'] = Rg[Rg.period == 'dev'].sort_values('switch_t', ascending=False).head(6)[['var', 'bucket', 'sessions', 'noise', 'orb', 'switch_diff', 'switch_t', 'switch_holm']].to_dict('records')
    res['regime_worst_dev_buckets'] = Rg[Rg.period == 'dev'].sort_values('switch_t').head(6)[['var', 'bucket', 'sessions', 'noise', 'orb', 'switch_diff', 'switch_t', 'switch_holm']].to_dict('records')
    # ---- T6 Topstep 50K
    H = {m: ts_stream(X[m], sessions) for m in MODES}
    ts = {}
    base = S.pol(3, 0)
    for per_tag, (a, z) in (('dev', TS_DEV), ('conf', CONF)):
        ts.setdefault('noise_primary', {})[per_tag] = S.eval_stats(S.run_all(H['noise_only'], base, a, z))
    grid = []
    for m in ['orb_only'] + cands:
        for nN in ([0] if m == 'orb_only' else [1, 2, 3, 4, 5]):
            for nO in [1, 2, 3, 4, 5]:
                p = S.pol(nN, nO)
                r = dict(mode=m, nN=nN, nO=nO)
                r.update({f'dev_{k}': v for k, v in S.eval_stats(S.run_all(H[m], p, *TS_DEV)).items()})
                grid.append(r)
    for nN in [1, 2, 4, 5]:
        r = dict(mode='noise_only', nN=nN, nO=0)
        r.update({f'dev_{k}': v for k, v in S.eval_stats(S.run_all(H['noise_only'], S.pol(nN, 0), *TS_DEV)).items()})
        grid.append(r)
    Gd = pd.DataFrame(grid)
    Gd['dev_obj'] = Gd['dev_pass_10'] - Gd['dev_fail_10']
    comb_rows = Gd[Gd['mode'] != 'noise_only']
    pick = comb_rows.sort_values(['dev_obj', 'dev_pass_final'], ascending=False).iloc[0]
    # every grid row also on CONF (reported; the pick was made on DEV)
    conf_rows = []
    for r in Gd.itertuples():
        hh = H[r.mode]
        conf_rows.append({f'conf_{k}': v for k, v in S.eval_stats(S.run_all(hh, S.pol(r.nN, r.nO), *CONF)).items()})
    Gd = pd.concat([Gd.reset_index(drop=True), pd.DataFrame(conf_rows)], axis=1)
    Gd.to_csv(OUT / 'topstep_grid.csv', index=False)
    pm, pN, pO = pick['mode'], int(pick['nN']), int(pick['nO'])
    pp = S.pol(pN, pO)
    ts['pick'] = dict(mode=pm, nN=pN, nO=pO, dev=S.eval_stats(S.run_all(H[pm], pp, *TS_DEV)), conf=S.eval_stats(S.run_all(H[pm], pp, *CONF)))
    Rc = S.run_all(H[pm], pp, *CONF); Rn = S.run_all(H['noise_only'], base, *CONF)
    ts['pick']['conf_ci'] = {k: S.boot_ci(Rc, k) for k in ('pass_10', 'fail_10', 'pass_final')}
    ts['noise_primary']['conf_ci'] = {k: S.boot_ci(Rn, k) for k in ('pass_10', 'fail_10', 'pass_final')}
    # matched variance: Noise alone scaled to the combined stream's daily P&L sd (DEV, base sizes)
    dPick = C.daily(X[pm].assign(usd_now=np.where(X[pm]['strategy'] == 'orb', pO, pN) * X[pm]['usd_now']), days[D['ok']])
    sd_c = float(dsel(dPick, *TS_DEV).std()); sd_n = float(dsel(dN * 3, *TS_DEV).std())
    k = sd_c / sd_n
    Xn = X['noise_only']
    Tn = pd.DataFrame(dict(date=Xn['date'], pnl=Xn['usd_now'], mae=Xn['mae_usd_now'], risk=Xn['risk_usd_now'], entry_min=Xn['eb'], strategy='noise'))
    Hmv = S.prepare(Tn, sessions, scale=k)
    ts['matched_variance'] = dict(scale=round(k, 3), equivalent_noise_mnq=round(3 * k, 2),
                                  dev=S.eval_stats(S.run_all(Hmv, base, *TS_DEV)), conf=S.eval_stats(S.run_all(Hmv, base, *CONF)))
    # zero-edge coin flip of the picked combined stream (20 seeds, averaged)
    zs = []
    for sd in range(20):
        Hz = flip_stream(X[pm], sessions, sd)
        zs.append(S.eval_stats(S.run_all(Hz, pp, *CONF)))
    ts['zero_edge_conf'] = {kk: round(float(np.mean([z[kk] for z in zs])), 4) for kk in zs[0] if kk not in ('n', 'median_sessions_to_pass')}
    # funded XFA: 1 MNQ Noise vs Noise + ORB 1 MNQ (pre-registered funded policy: no taper, firm DLL, $2,500 cushion)
    fpN = S.pol(1, 0, dps=0, consec_L=0, near_x=0); fpC = S.pol(1, 1, dps=0, consec_L=0, near_x=0)
    ts['funded'] = {'noise_1': S.funded_all(H['noise_only'], fpN, *CONF), f'{pm}_1_1': S.funded_all(H[pm], fpC, *CONF),
                    'noise_1_dev': S.funded_all(H['noise_only'], fpN, *TS_DEV), f'{pm}_1_1_dev': S.funded_all(H[pm], fpC, *TS_DEV)}
    a, b = ts['pick']['conf'], ts['noise_primary']['conf']
    mv = ts['matched_variance']['conf']
    gain = a['pass_10'] - b['pass_10']; fail_up = a['fail_10'] - b['fail_10']
    fN, fC = ts['funded']['noise_1'], ts['funded'][f'{pm}_1_1']
    res['G5'] = dict(pass10_gain=round(gain, 4), fail10_increase=round(fail_up, 4),
                     final_pass_change=round(a['pass_final'] - b['pass_final'], 4),
                     funded_alive120_change=round(fC['alive_120'] - fN['alive_120'], 4),
                     beats_matched_variance=bool(a['pass_10'] - a['fail_10'] > mv['pass_10'] - mv['fail_10'] and a['pass_final'] >= mv['pass_final']),
                     passed=bool(gain >= 0.03 and fail_up < 0.5 * gain and a['pass_final'] - b['pass_final'] >= -0.03
                                 and fC['alive_120'] - fN['alive_120'] >= -0.05
                                 and a['pass_10'] - a['fail_10'] > mv['pass_10'] - mv['fail_10'] and a['pass_final'] >= mv['pass_final']))
    res['topstep'] = ts
    for m in MODES:
        X[m].to_csv(OUT / f'trades_{m}.csv', index=False)
    Oc.to_csv(OUT / 'orb_opportunities_context.csv', index=False)
    json.dump(res, open(OUT / 'study.json', 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    main()
