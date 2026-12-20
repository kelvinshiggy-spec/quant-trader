"""Noise optimization study (protocol qt/noiseopt/PROTOCOL.md, written before results).  python -m qt.noiseopt.study"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from qt.dual import combine as C
from qt.dual import sim as S
from qt.masterbot import data as MD
from qt.masterbot import research as R

OUT = Path('data/noiseopt')
DEV = ('2016-01-01', '2022-12-31')
CONF = ('2023-01-01', '2026-11-30')
TS_DEV = ('2017-01-01', '2022-12-31')

F1 = {'stop1.5': dict(stop_k=1.5), 'stop2.5': dict(stop_k=2.5), 'tgt2': dict(tgt_k=2.0), 'tgt4': dict(tgt_k=4.0),
      'no_target': dict(tgt_k=0.0), 'breakeven1': dict(be_k=1.0), 'trail1.0': dict(trail_k=1.0), 'trail1.5': dict(trail_k=1.5),
      'partial1R': dict(partial=1.0), 'exit14:00': dict(tex=270), 'exit15:00': dict(tex=330), 'max1entry': dict(max_ent=1),
      'max2entries': dict(max_ent=2), 'last12:00': dict(last=149), 'last14:00': dict(last=269), 'skip10:00': dict(first=59),
      'price_action': dict(pa=1), 'structure': dict(struct=1), 'rel_volume': dict(rvol=1)}
F2 = {'check15': dict(check=15), 'check20': dict(check=20)}
F3 = ['skip_low_vol', 'skip_high_vol', 'skip_small_gap', 'skip_large_gap', 'trend_aligned', 'skip_events',
      'skip_after_expansion', 'skip_monday', 'skip_friday', 'long_only', 'short_only']
F4 = {'fixed1': dict(nN=1), 'fixed2': dict(nN=2),
      **{f'room{f}': dict(size='room', f=f) for f in (0.15, 0.25, 0.35, 0.5)},
      **{f'risk{r}': dict(size='risk', R=r) for r in (600, 900, 1200)},
      **{f'room{f}_risk{r}': dict(size='room_risk', f=f, R=r) for f in (0.25, 0.35) for r in (900, 1200)}}


def allow_for(D, name):
    n = len(D['days'])
    dates = pd.to_datetime(pd.Series(D['days']))
    dev = (dates < '2023-01-01').to_numpy()
    a = np.full(n, 2, np.int64)
    if name is None:
        return a
    def terc(x):
        q = np.nanquantile(x[dev & np.isfinite(x)], [1 / 3, 2 / 3])
        return np.where(np.isnan(x), 1, np.digitize(x, q))
    vol = terc(D['rvpct']); gap = terc(np.abs(D['o'][:, 0] - D['prev_ref']) / D['atr'])
    ef = MD.econ_flags(D['days']); ev = ef['fomc'] | ef['cpi'] | ef['nfp']
    wd = dates.dt.weekday.to_numpy()
    up = D['prev_ref'] > D['sma50']
    rules = {'skip_low_vol': vol == 0, 'skip_high_vol': vol == 2, 'skip_small_gap': gap == 0, 'skip_large_gap': gap == 2,
             'skip_events': ev, 'skip_after_expansion': np.nan_to_num(D['prev_rng_ratio']) > 1.25,
             'skip_monday': wd == 0, 'skip_friday': wd == 4}
    if name in rules:
        a[rules[name]] = 0
    elif name == 'trend_aligned':
        a[:] = np.where(np.isnan(D['sma50']), 2, np.where(up, 1, -1))
    elif name == 'long_only':
        a[:] = 1
    elif name == 'short_only':
        a[:] = -1
    return a


def run(D, kw=None, allow=None, rv=None):
    kw = dict(kw or {})
    if kw.get('rvol'):
        kw['rvol_mat'] = rv
    return R.run_noise(D, 'QQQ', allow=allow, **kw).assign(strategy='noise')


def per(X, a, b):
    d = pd.to_datetime(X['date'])
    return X[(d >= a) & (d <= b)]


def dsel(s, a, b):
    return s[(s.index >= pd.Timestamp(a)) & (s.index <= pd.Timestamp(b))]


def block_p(diff, n=3000, block=20, seed=7):
    x = diff.to_numpy(float); rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(x) / block))
    st = rng.integers(0, len(x) - block, (n, nb))
    idx = (st[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(x)]
    m = x[idx].mean(1) - x.mean()
    return float((m >= x.mean()).mean())


def strat(X, d, a, b):
    Xp = per(X, a, b); dd = dsel(d, a, b)
    r = Xp['R_net'].to_numpy(float); r = r[np.isfinite(r)]
    u = Xp['usd_now']
    return dict(trades=int(len(Xp)), net=round(float(u.sum()), 0), meanR=round(float(r.mean()), 4),
                win=round(float((u > 0).mean()), 3), pf=round(float(u[u > 0].sum() / -u[u < 0].sum()), 3),
                sharpe=round(float(dd.mean() / dd.std() * math.sqrt(252)), 3), maxdd=round(R.max_dd(dd.to_numpy()), 0),
                per_session=round(float(dd.mean()), 2))


def stream(X, sessions, flip_seed=None):
    pnl, mae = X['usd_now'].to_numpy(float), X['mae_usd_now'].to_numpy(float)
    if flip_seed is not None:
        rng = np.random.default_rng(flip_seed); f = rng.random(len(X)) < 0.5; c = R.FUT['QQQ']['comm_ibkr']
        pnl = np.where(f, -(pnl + c) - c, pnl); mae = np.where(f, np.minimum(0, -(X['mfe_usd_now'].to_numpy(float) + c) - c), mae)
    T = pd.DataFrame(dict(date=X['date'], pnl=pnl, mae=mae, risk=X['risk_usd_now'], entry_min=X['eb'], strategy='noise'))
    return S.prepare(T, sessions)


def ts(H, p):
    return {'dev': S.eval_stats(S.run_all(H, p, *TS_DEV)), 'conf': S.eval_stats(S.run_all(H, p, *CONF))}


def score(e):
    return e['pass_final'] + e['pass_20'] - e['fail_20']


def describe(D, X):
    X = X.copy()
    X['hour'] = (9.5 + X['eb'] / 60).astype(int).where(X['eb'] >= 30, 10)
    X['hour'] = ((570 + X['eb']) // 60).astype(int)
    X['dir'] = np.where(X['side'] > 0, 'long', 'short')
    L = pd.DataFrame(dict(vol=allow_for_labels(D)['vol'], gap=allow_for_labels(D)['gap'], trend=allow_for_labels(D)['trend'],
                          wd=pd.to_datetime(pd.Series(D['days'])).dt.day_name().to_numpy()), index=np.arange(len(D['days'])))
    X = X.join(L, on='sess')
    X['exit'] = X['why'].map({0: 'signal', 1: 'stop', 2: 'target', 3: 'close'})
    out = {}
    for tag, (a, b) in (('dev', DEV), ('conf', CONF)):
        P = per(X, a, b)
        out[tag] = {k: {str(g): dict(n=int(len(z)), net=round(float(z['usd_now'].sum()), 0), meanR=round(float(z['R_net'].mean()), 3),
                                     win=round(float((z['usd_now'] > 0).mean()), 3)) for g, z in P.groupby(k)}
                    for k in ('hour', 'dir', 'vol', 'gap', 'trend', 'wd', 'exit')}
        q_hi, q_lo = P['usd_now'].quantile(0.9), P['usd_now'].quantile(0.1)
        best, worst = P[P['usd_now'] >= q_hi], P[P['usd_now'] <= q_lo]
        out[tag]['best10'] = dict(n=len(best), net=round(float(best['usd_now'].sum()), 0), share_of_total=round(float(best['usd_now'].sum() / P['usd_now'].sum()), 2),
                                  long=round(float((best['side'] > 0).mean()), 2), exit_close=round(float((best['why'] == 3).mean()), 2),
                                  exit_target=round(float((best['why'] == 2).mean()), 2), avg_hold=round(float(best['hold_min'].mean()), 0),
                                  first_hour=round(float((best['eb'] <= 60).mean()), 2), high_vol=round(float((best['vol'] == 2).mean()), 2))
        out[tag]['worst10'] = dict(n=len(worst), net=round(float(worst['usd_now'].sum()), 0),
                                   long=round(float((worst['side'] > 0).mean()), 2), exit_stop=round(float((worst['why'] == 1).mean()), 2),
                                   exit_signal=round(float((worst['why'] == 0).mean()), 2), avg_hold=round(float(worst['hold_min'].mean()), 0),
                                   first_hour=round(float((worst['eb'] <= 60).mean()), 2), high_vol=round(float((worst['vol'] == 2).mean()), 2))
    return out


def allow_for_labels(D):
    dates = pd.to_datetime(pd.Series(D['days'])); dev = (dates < '2023-01-01').to_numpy()
    def terc(x):
        q = np.nanquantile(x[dev & np.isfinite(x)], [1 / 3, 2 / 3])
        return np.where(np.isnan(x), -1, np.digitize(x, q))
    return dict(vol=terc(D['rvpct']), gap=terc(np.abs(D['o'][:, 0] - D['prev_ref']) / D['atr']),
                trend=np.where(D['prev_ref'] > D['sma50'], 'up', 'down'))


def missed(D, X0, rv):
    """Signals the frozen rules skip and what they would have earned (no selection)."""
    out = {}
    for name, kw in (('vwap_filter_skipped', dict(vwap=0)), ('between_30min_checks', dict(check=15)),
                     ('second_and_later_entries_kept', dict(max_ent=1))):
        V = run(D, kw, rv=rv)
        k0 = set(zip(X0['date'].astype(str), X0['eb']))
        kv = set(zip(V['date'].astype(str), V['eb']))
        if name == 'second_and_later_entries_kept':
            extra = X0[[(d, e) not in kv for d, e in zip(X0['date'].astype(str), X0['eb'])]]
        else:
            extra = V[[(d, e) not in k0 for d, e in zip(V['date'].astype(str), V['eb'])]]
        out[name] = {tag: dict(n=int(len(per(extra, a, b))), net=round(float(per(extra, a, b)['usd_now'].sum()), 0),
                               meanR=round(float(per(extra, a, b)['R_net'].mean()), 3) if len(per(extra, a, b)) else None)
                     for tag, (a, b) in (('dev', DEV), ('conf', CONF))}
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D = MD.rth('QQQ'); rv = MD.rvol_matrix(D)
    days = D['days'][D['ok']]
    sessions = [pd.Timestamp(d).date() for d in days]
    X0 = run(D)
    d0 = C.daily(X0, days)
    base = S.pol(3, 0)
    H0 = stream(X0, sessions)
    res = dict(baseline=dict(strategy={'dev': strat(X0, d0, *DEV), 'conf': strat(X0, d0, *CONF)}, topstep=ts(H0, base)))
    res['describe'] = describe(D, X0)
    res['missed'] = missed(D, X0, rv)
    rows, streams = [], {}
    cands = [('F1', k, v, None) for k, v in F1.items()] + [('F2', k, v, None) for k, v in F2.items()] + \
            [('F3', k, {}, k) for k in F3]
    for fam, name, kw, flt in cands:
        X = run(D, kw, allow_for(D, flt), rv)
        d = C.daily(X, days)
        H = stream(X, sessions)
        t = ts(H, base)
        diff_dev = dsel(d - d0, *DEV); diff_conf = dsel(d - d0, *CONF)
        r = dict(family=fam, name=name, **{f'dev_{k}': v for k, v in strat(X, d, *DEV).items()},
                 **{f'conf_{k}': v for k, v in strat(X, d, *CONF).items()},
                 dev_diff=round(float(diff_dev.mean()), 2), dev_p=block_p(diff_dev), conf_diff=round(float(diff_conf.mean()), 2),
                 conf_p=block_p(diff_conf), **{f'ts_dev_{k}': v for k, v in t['dev'].items()},
                 **{f'ts_conf_{k}': v for k, v in t['conf'].items()})
        r['dev_score'] = score(t['dev']); r['conf_score'] = score(t['conf'])
        rows.append(r); streams[name] = (kw, flt, d)
        print(fam, name, r['dev_score'], r['conf_score'], r['dev_diff'], r['conf_diff'], flush=True)
    for name, kw in F4.items():
        p = S.pol(**{**dict(nN=3, nO=0), **kw})
        t = ts(H0, p)
        r = dict(family='F4', name=name, **{f'ts_dev_{k}': v for k, v in t['dev'].items()},
                 **{f'ts_conf_{k}': v for k, v in t['conf'].items()})
        r['dev_score'] = score(t['dev']); r['conf_score'] = score(t['conf'])
        rows.append(r)
        print('F4', name, r['dev_score'], r['conf_score'], flush=True)
    T = pd.DataFrame(rows)
    sf = T['family'].isin(['F1', 'F2', 'F3'])
    T.loc[sf, 'dev_holm'] = R.holm(T.loc[sf, 'dev_p'].to_numpy())
    T.to_csv(OUT / 'candidates.csv', index=False)
    b_dev, b_conf = score(res['baseline']['topstep']['dev']), score(res['baseline']['topstep']['conf'])
    bc = res['baseline']['topstep']['conf']
    # ---- walk-forward per strategy family (yearly; pick = best mean daily diff over earlier years, else baseline)
    wf = {}
    for fam in ('F1', 'F2', 'F3'):
        names = T.loc[T['family'] == fam, 'name'].tolist()
        oos = []
        for Y in range(2019, 2027):
            best, bv = None, 0.0
            for nm in names:
                dd = streams[nm][2] - d0
                v = float(dd[(dd.index >= pd.Timestamp('2016-01-01')) & (dd.index < pd.Timestamp(f'{Y}-01-01'))].mean())
                if v > bv:
                    best, bv = nm, v
            dd = (streams[best][2] - d0) if best else (d0 * 0)
            yy = dd[(dd.index >= pd.Timestamp(f'{Y}-01-01')) & (dd.index <= pd.Timestamp(min(f'{Y}-12-31', CONF[1])))]
            oos.append(yy); wf.setdefault(fam, {})[Y] = dict(pick=best or 'baseline', oos_diff=round(float(yy.mean()), 2))
        allo = pd.concat(oos)
        wf[fam]['pooled'] = dict(mean_daily_diff=round(float(allo.mean()), 2), t=round(R.tstat(allo.to_numpy()), 2))
    res['walk_forward'] = wf
    # ---- picks and validation
    picks = {}
    for fam in ('F1', 'F2', 'F3', 'F4'):
        F = T[(T['family'] == fam) & (T['dev_score'] > b_dev)].sort_values('dev_score', ascending=False)
        if not len(F):
            picks[fam] = None; continue
        r = F.iloc[0]
        ok = (r['conf_score'] >= b_conf + 0.03 and r['ts_conf_pass_final'] >= bc['pass_final']
              and r['ts_conf_fail_20'] <= bc['fail_20'] + 0.01)
        if fam != 'F4':
            ok = ok and r['conf_diff'] > 0 and r['conf_p'] < 0.10 and wf[fam]['pooled']['mean_daily_diff'] > 0
        picks[fam] = dict(name=r['name'], dev_score=round(float(r['dev_score']), 4), conf_score=round(float(r['conf_score']), 4),
                          validated=bool(ok))
    res['picks'] = picks
    # ---- stacked optimized configuration (all family picks, chosen on DEV)
    kw = {}; flt = None; sz = dict(nN=3, nO=0)
    for fam in ('F1', 'F2'):
        if picks[fam]:
            kw.update(F1.get(picks[fam]['name'], F2.get(picks[fam]['name'], {})))
    if picks['F3']:
        flt = picks['F3']['name']
    if picks['F4']:
        sz.update(F4[picks['F4']['name']])
    Xs = run(D, kw, allow_for(D, flt), rv); Hs = stream(Xs, sessions); ds = C.daily(Xs, days)
    ps = S.pol(**sz)
    configs = {
        '1 Original Noise': (H0, base, X0, d0),
        '2 Optimized Noise (all picks stacked)': (Hs, ps, Xs, ds),
    }
    if picks['F4']:
        configs['3 Noise + dynamic sizing'] = (H0, S.pol(**{**dict(nN=3, nO=0), **F4[picks['F4']['name']]}), X0, d0)
    if picks['F3']:
        n = picks['F3']['name']; X = run(D, {}, allow_for(D, n), rv); configs['4 Noise + regime filter'] = (stream(X, sessions), base, X, C.daily(X, days))
    ee = {}
    for fam in ('F1', 'F2'):
        if picks[fam]:
            ee.update(F1.get(picks[fam]['name'], F2.get(picks[fam]['name'], {})))
    if ee:
        X = run(D, ee, None, rv); configs['5 Noise + entry/exit changes'] = (stream(X, sessions), base, X, C.daily(X, days))
    comp = {}
    for nm, (H, p, X, d) in configs.items():
        t = ts(H, p)
        z = [S.eval_stats(S.run_all(stream(X, sessions, flip_seed=sd), p, *CONF)) for sd in range(10)]
        fp = S.pol(1, 0, dps=0, consec_L=0, near_x=0)
        comp[nm] = dict(topstep=t, strategy={'dev': strat(X, d, *DEV), 'conf': strat(X, d, *CONF)},
                        zero_edge_conf_pass=round(float(np.mean([q['pass_final'] for q in z])), 4),
                        funded_conf=S.funded_all(stream(X, sessions), fp, *CONF),
                        ci_conf={k: S.boot_ci(S.run_all(H, p, *CONF), k) for k in ('pass_final', 'pass_20', 'fail_20')})
    res['stack'] = dict(kw=kw, filter=flt, sizing=sz, validated=bool(
        comp['2 Optimized Noise (all picks stacked)']['topstep']['conf']['pass_final'] >= bc['pass_final'] and
        score(comp['2 Optimized Noise (all picks stacked)']['topstep']['conf']) >= b_conf + 0.03 and
        comp['2 Optimized Noise (all picks stacked)']['topstep']['conf']['fail_20'] <= bc['fail_20'] + 0.01))
    res['comparison'] = comp
    json.dump(res, open(OUT / 'study.json', 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('picks', 'stack', 'walk_forward')}, indent=1, default=str))


if __name__ == '__main__':
    main()
