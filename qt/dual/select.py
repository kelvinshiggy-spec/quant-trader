"""T1 selection (DEV only) + G2 confirmation + G3 walk-forward re-selection.  python -m qt.dual.select"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from qt.masterbot import data as MD
from qt.masterbot import research as R
from qt.masterbot.orb_study import ENTRIES, MS, TGTS
from . import bench as B
from . import grid as G

OUT = Path('data/dual')
DEV_Y = list(range(2016, 2023))
CONF_Y = [2023, 2024, 2025, 2026]
ENTRY_CODE = {v: k for k, v in ENTRIES.items()}


def neighbours(T: pd.DataFrame, P: pd.DataFrame) -> np.ndarray:
    key = ['sym', 'entry', 'filter', 'stop', 'exit']
    idx = {tuple(r): v for r, v in zip(T[key + ['m', 'rr']].itertuples(index=False, name=None), P['meanR'])}
    out = np.full(len(T), np.nan)
    for j, r in enumerate(T[key + ['m', 'rr']].itertuples(index=False, name=None)):
        *k, m, rr = r
        vals = []
        mi = MS.index(m); ti = TGTS.index(rr)
        for jj in (mi - 1, mi + 1):
            if 0 <= jj < len(MS):
                vals.append(idx.get(tuple(k) + (MS[jj], rr)))
        for jj in (ti - 1, ti + 1):
            if 0 <= jj < len(TGTS):
                vals.append(idx.get(tuple(k) + (m, TGTS[jj])))
        vals = [v for v in vals if v is not None and np.isfinite(v)]
        out[j] = np.median(vals) if vals else np.nan
    return out


def cell_trades(D, sym, r, cost_mult=1.0):
    feat = MD.orb_features(D, int(r['m']))
    sm, sk = G.STOPS[r['stop']]
    kw = dict(m=int(r['m']), entry=ENTRY_CODE[r['entry']], filter=G.FILTERS[r['filter']], stop_mode=sm, stop_k=sk,
              rr=float(r['rr']), last_entry=150)
    kw.update(G.EXITS[r['exit']])
    return R.run_orb(D, sym, cost_mult=cost_mult, feat=feat, **kw), kw


def stage(T, years, min_n, top=60, runs=500, Ds=None, test_years=None, loose=False):
    """Stage 1 on `years` + stage 2 (2x costs, matched random) on the top cells. Returns the table and the pick."""
    P = G.period(T, years)
    P2 = G.period(T, years, tag='2x_')
    p1 = np.where(P['meanR'] > 0, stats.t.sf(P['t'].fillna(0).to_numpy(), np.maximum(P['n'].to_numpy() - 1, 1)), 1.0)
    q = R.bh(p1)
    nb = neighbours(T, P)
    S = T[['sym', 'm', 'entry', 'filter', 'stop', 'rr', 'exit']].copy()
    S['n'] = P['n']; S['meanR'] = P['meanR']; S['t'] = P['t']; S['pf'] = P['pf']; S['usd'] = P['usd']
    S['meanR_2x'] = P2['meanR']; S['q'] = q; S['nb_med'] = nb
    S['stage1'] = (S['n'] >= min_n) & ((S['q'] < 0.05) | loose) & (S['meanR'] > 0) & (S['nb_med'] > 0)
    cand = S[S['stage1']].sort_values('t', ascending=False).head(top).copy()
    res = []
    for ix, r in cand.iterrows():
        D = Ds[r['sym']]
        X, kw = cell_trades(D, r['sym'], r)
        yrs = pd.to_datetime(X['date']).dt.year
        mask = yrs.isin(years).to_numpy()
        hs, tick, comm = R.cost(r['sym'], 'futures'); f = R.FUT[r['sym']]
        act, means, p = B.matched_random(D, X, float(r['rr']), kw, hs, tick, f['ratio'] * f['usd_pt'], comm, runs=runs, mask=mask)
        res.append(dict(idx=ix, resim_meanR=act, rand_mean=float(means.mean()), rand_p95=float(np.quantile(means, 0.95)), rand_p=p))
    if res:
        Rz = pd.DataFrame(res).set_index('idx')
        cand = cand.join(Rz)
        cand['stage2'] = (cand['meanR_2x'] > 0) & (cand['rand_p'] < 0.05)
    else:
        cand['stage2'] = False
    P2s = cand[cand['stage2']]
    pick = None
    if len(P2s):
        fam = (P2s['entry'] + '|' + P2s['exit']).value_counts()
        best = fam.index[0]
        F = P2s[(P2s['entry'] + '|' + P2s['exit']) == best].sort_values(['nb_med', 't'], ascending=False)
        pick = F.iloc[0]
    return S, cand, pick


def conf_check(D, sym, r, years):
    X, kw = cell_trades(D, sym, r)
    yrs = pd.to_datetime(X['date']).dt.year
    C = X[yrs.isin(years).to_numpy()]
    rr = C['R_net'].to_numpy(float); rr = rr[np.isfinite(rr)]
    u = C['usd_now']
    hs, tick, comm = R.cost(sym, 'futures'); f = R.FUT[sym]
    act, means, p = B.matched_random(D, X, float(r['rr']), kw, hs, tick, f['ratio'] * f['usd_pt'], comm, runs=500,
                                     mask=yrs.isin(years).to_numpy())
    by_year = C.groupby(pd.to_datetime(C['date']).dt.year)['usd_now'].sum().round(0).to_dict()
    return dict(n=int(len(rr)), meanR=float(rr.mean()), t=R.tstat(rr), pf=float(u[u > 0].sum() / -u[u < 0].sum()),
                usd=float(u.sum()), by_year={int(k): v for k, v in by_year.items()},
                years_positive=int(sum(v > 0 for v in by_year.values())), rand_p=p, resim_meanR=act,
                rand_mean=float(means.mean()))


def main():
    T = G.load()
    Ds = {s: MD.rth(s) for s in G.SYMS}
    out = {}
    S, cand, pick = stage(T, DEV_Y, 300, Ds=Ds)
    S.to_parquet(OUT / 'dev_table.parquet'); cand.to_csv(OUT / 'dev_stage2.csv', index=False)
    out['grid_cells'] = int(len(T))
    out['stage1_pass'] = int(S['stage1'].sum())
    out['stage1_by_sym'] = S.groupby('sym')['stage1'].sum().astype(int).to_dict()
    out['stage1_by_exit'] = S.groupby('exit')['stage1'].sum().astype(int).to_dict()
    out['stage2_pass'] = int(cand['stage2'].sum())
    out['median_dev_R_by'] = {k: S.groupby(k)['meanR'].median().round(4).to_dict() for k in ('exit', 'entry', 'm', 'filter', 'stop', 'rr', 'sym')}
    out['share_dev_positive'] = round(float((S['meanR'] > 0).mean()), 3)
    Pc = G.period(T, CONF_Y)
    out['share_conf_positive'] = round(float((Pc['meanR'] > 0).mean()), 3)
    # selection shrinkage: DEV vs CONF mean R across all cells with enough trades
    ok = (S['n'] >= 300) & (Pc['n'] >= 150)
    out['dev_conf_rank_corr'] = round(float(stats.spearmanr(S.loc[ok, 'meanR'], Pc.loc[ok, 'meanR'])[0]), 3)
    top = S[ok].sort_values('t', ascending=False).head(100).index
    out['top100_dev_meanR'] = round(float(S.loc[top, 'meanR'].mean()), 4)
    out['top100_conf_meanR'] = round(float(Pc.loc[top, 'meanR'].mean()), 4)
    out['top100_conf_t_ge2'] = int((Pc.loc[top, 't'] >= 2).sum())
    if pick is not None:
        cfg = {k: (pick[k].item() if hasattr(pick[k], 'item') else pick[k]) for k in ('sym', 'm', 'entry', 'filter', 'stop', 'rr', 'exit')}
        out['pick'] = cfg
        out['pick_dev'] = {k: float(pick[k]) for k in ('n', 'meanR', 't', 'pf', 'usd', 'meanR_2x', 'q', 'nb_med', 'rand_p', 'resim_meanR', 'rand_mean')}
        out['pick_conf'] = conf_check(Ds[cfg['sym']], cfg['sym'], pick, CONF_Y)
    # G3 walk-forward re-selection (the pre-registered rule) and, as a DIAGNOSTIC only, the same rule without the
    # multiple-testing (BH) requirement = "pick the best-looking ORB each year"
    for tag, loose in (('walk_forward', False), ('walk_forward_no_bh_diagnostic', True)):
        wf = wf_run(T, Ds, loose)
        allR = np.concatenate([np.array(w.get('R', []), float) for w in wf]) if wf else np.array([])
        allR = allR[np.isfinite(allR)]
        out[tag] = [{k: v for k, v in w.items() if k != 'R'} for w in wf]
        out[tag + '_pooled'] = dict(n=int(len(allR)), meanR=float(allR.mean()) if len(allR) else None,
                                    t=R.tstat(allR) if len(allR) > 2 else None,
                                    usd=float(sum(w.get('usd', 0) for w in wf)))
    json.dump(out, open(OUT / 'selection.json', 'w'), indent=1, default=str)
    print(json.dumps(out, indent=1, default=str))


def wf_run(T, Ds, loose):
    wf = []
    for Y in range(2019, 2027):
        yrs = list(range(2016, Y))
        _, _, pk = stage(T, yrs, int(round(300 * len(yrs) / 7)), Ds=Ds, runs=200, loose=loose)
        if pk is None:
            wf.append(dict(year=Y, pick=None)); continue
        X, _ = cell_trades(Ds[pk['sym']], pk['sym'], pk)
        Xy = X[pd.to_datetime(X['date']).dt.year == Y]
        if Y == 2026:
            Xy = Xy[Xy['date'] < np.datetime64('2026-12-01')]
        wf.append(dict(year=Y, pick='|'.join(str(pk[k]) for k in ('sym', 'm', 'entry', 'filter', 'stop', 'rr', 'exit')),
                       n=int(len(Xy)), sumR=float(Xy['R_net'].sum()), meanR=float(Xy['R_net'].mean()),
                       usd=float(Xy['usd_now'].sum()), R=Xy['R_net'].tolist()))
        print(loose, wf[-1]['year'], wf[-1]['pick'], wf[-1]['n'], round(wf[-1]['meanR'], 3), flush=True)
    return wf


if __name__ == '__main__':
    main()
