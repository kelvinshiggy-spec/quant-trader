"""Phase 4 section 3: independent audit of the frozen Noise rule (no parameter changes are proposed here).

python -m qt.phase4.noise_audit            -> data/phase4/noise_audit.json (+ docs/phase4 copy)

Everything is $ per 1 MNQ at today's contract value (QQQ proxy, see qt/complement/data.py), net of the modelled
costs (half a tick per side, one extra tick on stops, $1.22 round turn)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from qt.complement import data as CD
from qt.complement import kernels as K
from qt.complement import strategies as S
from qt.masterbot import data as MD
from qt.masterbot import engine as E

OUT = Path('data/phase4'); OUT.mkdir(parents=True, exist_ok=True)
DEV = ('2016-01-01', '2021-12-31'); VAL = ('2022-01-01', '2023-12-31'); TEST = ('2024-01-01', '2026-12-31')
CHECK_ET = {t: f'{(570 + t) // 60:02d}:{(570 + t) % 60:02d}' for t in range(30, 391, 30)}


# ----------------------------------------------------------------------------------------------- trade generation
def trades(N=None, stop_k=2.0, tgt_k=3.0, vwap=1, delay=0, cost_mult=1.0, rand=0, seed=0) -> pd.DataFrame:
    N = N if N is not None else CD.load('MNQ')
    hs = 0.5 * N['tick_ret'] * cost_mult; tk = N['tick_ret'] * cost_mult
    P = E.noise_params(stop_k=stop_k, tgt_k=tgt_k, vwap=vwap, delay=delay, rand=rand)
    T0 = E.noise_kernel(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['sig'], N['prev_ref'], N['ok'],
                        np.full(len(N['days']), 2, np.int64), np.nan_to_num(N['atr']), np.zeros((1, 1), np.bool_),
                        P, hs, tk, seed)
    T = np.full((len(T0), K.NF), np.nan); T[:, :11] = T0[:, :11]; T[:, K.F_STR] = 0.0
    return S.frame(N, T, dict(tgt_mult=tgt_k / stop_k, tex=10 ** 6, fam='N'), cost_mult)


def daily(X, N=None, lo=None, hi=None) -> pd.Series:
    """$ per session over every tradable session (0 on days without a trade)."""
    N = N if N is not None else CD.load('MNQ')
    days = pd.to_datetime(pd.Series(N['days']))[N['ok']]
    s = X.groupby(pd.to_datetime(X['date']))['usd'].sum().reindex(days.values, fill_value=0.0)
    if lo:
        s = s[(s.index >= lo) & (s.index <= hi)]
    return s


def stat(x) -> dict:
    x = np.asarray(x, float)
    if len(x) == 0:
        return dict(n=0)
    w = x[x > 0].sum(); l = -x[x < 0].sum()
    t = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else np.nan
    return dict(n=int(len(x)), mean=round(float(x.mean()), 2), total=round(float(x.sum()), 0),
                win=round(float((x > 0).mean()), 3), pf=round(float(w / l), 3) if l > 0 else None, t=round(float(t), 2))


def day_t(X, N=None, lo=None, hi=None):
    d = daily(X, N, lo, hi)
    return round(float(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))), 2)


def per(X, lo, hi):
    d = pd.to_datetime(X['date'])
    return X[(d >= lo) & (d <= hi)]


# ----------------------------------------------------------------------------------------------- bias checks
def lookahead_checks(seed=5) -> dict:
    """(1) Future sessions replaced by noise: trades of earlier sessions must not change (sigma, prev close, ATR).
    (2) Bars after a check replaced by noise inside every session: every entry decided at or before that check must
    not change. Both rebuild the matrices with the production functions (MD.rth -> CD.normalize)."""
    rng = np.random.default_rng(seed)
    raw = MD.rth('QQQ')
    base = trades(CD.normalize(raw, 'MNQ'))
    out = {}
    # (1) cross-session
    cut = int(np.searchsorted(pd.to_datetime(pd.Series(raw['days'])).values, np.datetime64('2021-01-01')))
    D = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in raw.items()}
    n = len(D['days'])
    f = rng.uniform(0.7, 1.3, (n - cut, 1)); f[-1] = 1.0   # last close kept: it sets today's notional and tick size
    for k in ('o', 'h', 'l', 'c', 'tp'):
        D[k][cut:] = D[k][cut:] * f
    D['sig'] = MD._sigma(D['c'], D['o'][:, 0]); D['prev_ref'] = np.r_[np.nan, D['c'][:-1, -1]]
    D.update(MD._daily_feats({k: D[k] for k in ('o', 'h', 'l', 'c')}, D['days']))
    pert = trades(CD.normalize(D, 'MNQ'))
    a = base[base['sess'] < cut][['sess', 'side', 'eb', 'xb', 'why']].reset_index(drop=True)
    b = pert[pert['sess'] < cut][['sess', 'side', 'eb', 'xb', 'why']].reset_index(drop=True)
    out['future_sessions_perturbed'] = dict(trades_before_cut=len(a), identical=bool(a.equals(b)),
                                            note='prices from 2021-01-01 on scaled by random factors; sigma/ATR rebuilt')
    # (2) intra-session: everything after bar 120 (11:30 ET) replaced by a random walk
    D = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in raw.items()}
    t0 = 121
    for i in range(n):
        p0 = D['c'][i, t0 - 1]
        walk = p0 * np.exp(np.cumsum(rng.normal(0, 0.0008, 390 - t0)))
        D['o'][i, t0:] = np.r_[p0, walk[:-1]]; D['c'][i, t0:] = walk
        D['h'][i, t0:] = np.maximum(D['o'][i, t0:], walk) * 1.0002; D['l'][i, t0:] = np.minimum(D['o'][i, t0:], walk) * 0.9998
        D['tp'][i, t0:] = (D['h'][i, t0:] + D['l'][i, t0:] + walk) / 3
    D['c'][-1, -1] = raw['c'][-1, -1]
    pert = trades(CD.normalize(D, 'MNQ'))
    # sigma of LATER sessions changes legitimately (it uses this session's path), so compare the first entry of each
    # session decided at checks <= bar 120 (fill at bar <= 120) only where sigma is untouched: the sessions' own
    # decisions use sig[i] built from sessions i-14..i-1, which were perturbed too -> rebuild with base sigma.
    D['sig'] = raw['sig']
    pert = trades(CD.normalize(D, 'MNQ'))
    key = ['sess', 'side', 'eb']
    a = base[base['eb'] <= 120].groupby('sess').head(1)[key].reset_index(drop=True)
    b = pert[pert['eb'] <= 120].groupby('sess').head(1)[key].reset_index(drop=True)
    out['bars_after_1130_perturbed'] = dict(entries_by_1130=len(a), identical=bool(a.equals(b)),
                                            note='bars from 11:31 ET replaced by a random walk; sigma held at original')
    return out


def stress(N) -> dict:
    out = {}
    base = trades(N)
    for name, X in dict(base=base, delay_1min=trades(N, delay=1), delay_2min=trades(N, delay=2),
                        cost_x2=trades(N, cost_mult=2), cost_x3=trades(N, cost_mult=3)).items():
        out[name] = {p: stat(per(X, *rng)['usd']) for p, rng in
                     dict(all=('2016-01-01', '2026-12-31'), dev=DEV, val=VAL, test=TEST).items()}
    for h in (5, 10, 15, 20, 30):
        out[f'haircut_{h}'] = {p: stat(per(base, *rng)['usd'] - h) for p, rng in
                               dict(all=('2016-01-01', '2026-12-31'), dev=DEV, val=VAL, test=TEST).items()}
    return out


def random_direction(N, runs=300) -> dict:
    """Same signal times, same stops/targets/exits, coin-flip direction (the unbiased null for a breakout rule)."""
    base = trades(N)
    res = {p: [] for p in ('all', 'test')}
    for r in range(runs):
        X = trades(N, rand=1, seed=1000 + r)
        res['all'].append(X['usd'].mean()); res['test'].append(per(X, *TEST)['usd'].mean())
    out = {}
    for p, real in dict(all=base['usd'].mean(), test=per(base, *TEST)['usd'].mean()).items():
        r = np.array(res[p])
        out[p] = dict(real=round(float(real), 2), random_mean=round(float(r.mean()), 2),
                      random_p95=round(float(np.percentile(r, 95)), 2), p_value=round(float((r >= real).mean()), 4),
                      runs=runs)
    return out


# ----------------------------------------------------------------------------------------------- walk-forward
GRID = [(s, t, v) for s in (1.5, 2.0, 2.5) for t in (2.0, 3.0, 4.0) for v in (0, 1)]


def walk_forward(N) -> dict:
    """Each year Y >= 2018: pick the grid cell with the best day-clustered t on all sessions before Y, trade it in Y."""
    X = {g: trades(N, *g) for g in GRID}
    years = range(2018, 2027)
    picks, oos = {}, []
    for y in years:
        best, bt = None, -1e9
        for g, T in X.items():
            d = daily(T[pd.to_datetime(T['date']).dt.year < y], N, '2016-01-01', f'{y - 1}-12-31')
            t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
            if t > bt:
                best, bt = g, t
        picks[y] = dict(stop_k=best[0], tgt_k=best[1], vwap=best[2], is_t=round(float(bt), 2),
                        champion=best == (2.0, 3.0, 1))
        oos.append(X[best][pd.to_datetime(X[best]['date']).dt.year == y])
    W = pd.concat(oos)
    champ = X[(2.0, 3.0, 1)]
    champ_wf = champ[pd.to_datetime(champ['date']).dt.year >= 2018]
    grid = {f's{g[0]}_t{g[1]}_v{g[2]}': dict(all=stat(T['usd']), test=stat(per(T, *TEST)['usd']),
                                              day_t=day_t(T, N)) for g, T in X.items()}
    by_year = {int(y): dict(wf=round(float(W[pd.to_datetime(W['date']).dt.year == y]['usd'].mean()), 2),
                            champion=round(float(champ[pd.to_datetime(champ['date']).dt.year == y]['usd'].mean()), 2))
               for y in years}
    return dict(picks=picks, wf_2018_2026=stat(W['usd']), champion_2018_2026=stat(champ_wf['usd']),
                wf_day_t=day_t(W, N, '2018-01-01', '2026-12-31'), by_year=by_year, grid=grid,
                grid_positive_all=sum(v['all']['mean'] > 0 for v in grid.values()),
                grid_positive_test=sum(v['test']['mean'] > 0 for v in grid.values()), cells=len(grid))


# ----------------------------------------------------------------------------------------------- bootstrap
def stationary_bootstrap(x, block, reps=5000, seed=3):
    """Politis-Romano stationary bootstrap (geometric block lengths, mean = block), vectorized."""
    rng = np.random.default_rng(seed)
    n = len(x); ar = np.arange(n)
    means = np.empty(reps)
    for r0 in range(0, reps, 250):
        m = min(250, reps - r0)
        F = rng.random((m, n)) < 1.0 / block; F[:, 0] = True
        R = rng.integers(0, n, (m, n))
        j = np.maximum.accumulate(np.where(F, ar, 0), axis=1)
        idx = (np.take_along_axis(R, j, 1) + ar - j) % n
        means[r0:r0 + m] = x[idx].mean(1)
    return means


def bootstrap(N) -> dict:
    X = trades(N)
    out = {}
    for name, rng in dict(all=('2016-01-01', '2026-12-31'), test=TEST, dev=DEV).items():
        d = daily(X, N, *rng).to_numpy()
        out[name] = {}
        for b in (5, 10, 20):
            m = stationary_bootstrap(d, b, reps=2000)
            out[name][f'block{b}'] = dict(mean_per_day=round(float(d.mean()), 2),
                                          ci90=[round(float(np.percentile(m, 5)), 2), round(float(np.percentile(m, 95)), 2)],
                                          p_le_0=round(float((m <= 0).mean()), 4), days=len(d))
    return out


# ----------------------------------------------------------------------------------------------- breakdowns
def breakdowns(N) -> dict:
    X = trades(N)
    raw = MD.rth('QQQ')
    days = pd.to_datetime(pd.Series(N['days']))
    s = X['sess'].to_numpy()
    cl = raw['c'][:, -1]; op = raw['o'][:, 0]; hi = raw['h'].max(1); lo = raw['l'].min(1)
    ret = pd.Series(cl).pct_change()
    rv20 = ret.rolling(20).std().shift(1).to_numpy()
    eff_prev = np.r_[np.nan, (np.abs(cl - op) / np.maximum(hi - lo, 1e-12))[:-1]]
    eff_same = np.abs(cl - op) / np.maximum(hi - lo, 1e-12)
    gap = np.abs(op / raw['prev_ref'] - 1) / np.maximum(raw['sig'][:, 0], 1e-12)
    dev = (days >= DEV[0]) & (days <= DEV[1])

    def terc(v):
        q = np.nanpercentile(v[dev.values & np.isfinite(v)], [33.33, 66.67])
        return np.where(np.isnan(v), -1, np.digitize(v, q)), [round(float(x), 5) for x in q]

    labels = {}
    out = {}
    vt, labels['vol_tercile_cuts(prior20d std of daily ret, DEV)'] = terc(rv20)
    et, labels['prior_day_efficiency_cuts(|C-O|/(H-L), DEV)'] = terc(eff_prev)
    st, labels['same_day_efficiency_cuts (ex post, descriptive)'] = terc(eff_same)
    gt, labels['gap_cuts(|gap|/sigma_open, DEV)'] = terc(gap)
    ef = MD.econ_flags(N['days'])
    name3 = {0: 'low', 1: 'mid', 2: 'high', -1: 'n/a'}
    cols = dict(year=X['year'], month=pd.to_datetime(X['date']).dt.month,
                check=X['eb'].map(lambda t: CHECK_ET.get(int(t), str(t))),
                direction=X['side'].map({1: 'long', -1: 'short'}),
                exit=X['why'].map({0: 'signal', 1: 'stop', 2: 'target', 3: 'close', 5: 'stop'}),
                vol=pd.Series(vt[s]).map(name3).values, prior_day_trendiness=pd.Series(et[s]).map(name3).values,
                same_day_trendiness_ex_post=pd.Series(st[s]).map(name3).values, gap=pd.Series(gt[s]).map(name3).values,
                news=np.where(ef['fomc'][s], 'FOMC', np.where(ef['cpi'][s], 'CPI', np.where(ef['nfp'][s], 'NFP', 'none'))))
    for k, v in cols.items():
        g = X.assign(_k=np.asarray(v)).groupby('_k')['usd']
        out[k] = {str(i): stat(x.to_numpy()) for i, x in g}
    # direction x period (TEST check)
    out['direction_test'] = {d: stat(per(X, *TEST)[per(X, *TEST)['side'] == sd]['usd']) for d, sd in
                             (('long', 1), ('short', -1))}
    out['vol_test'] = {name3[k]: stat(per(X.assign(_v=vt[s]), *TEST).query('_v == @k')['usd']) for k in (0, 1, 2)}
    out['_cuts'] = labels
    out['_news_calendar_span'] = 'FOMC/CPI/NFP flags exist 2017-01..2026-12 only'
    return out


# ----------------------------------------------------------------------------------------------- deflated Sharpe
TRIAL_LEDGER = {
    'note': 'Configurations evaluated anywhere in the project since Nov 27 2026 (from study protocols / memory). '
            'Counts are approximate where a study did not log every cell; the DSR is shown for several N.',
    'studies': {
        'Dec 1 40-strategy sprint (stocks/ETFs day/scalp)': 40, 'Dec 1 multimarket gold/FX/crypto': 120,
        'Dec 1 CRT+FVG / ORB+retest': 60, 'Dec 2 noise-area variants (QQQ)': 200, 'Dec 5 chartintel': 50,
        'Dec 5 astrology/astronomy universe': 5000, 'Dec 6 ictlab 50 instruments': 30000, 'Dec 6 masterbot ORB grid': 500,
        'Dec 13 Noise optimization 5-way': 400, 'Dec 13-14 complement + phase 2/3': 250, 'Dec 19 ICT sweep (cloud+Mac)': 4410,
        'Dec 19 external algos': 1255, 'Phase 4 walk-forward grid': 18},
}


def deflated_sharpe(N) -> dict:
    X = trades(N)
    out = {}
    grid_sr = []
    for g in GRID:
        d = daily(trades(N, *g), N)
        grid_sr.append(d.mean() / d.std())
    v_grid = float(np.var(grid_sr, ddof=1))
    v_cons = (0.5 / np.sqrt(252)) ** 2        # trials' annual Sharpe spread of 0.5 (conservative)
    total = sum(TRIAL_LEDGER['studies'].values())
    for pname, rng in dict(all=('2016-01-01', '2026-12-31'), test=TEST).items():
        d = daily(X, N, *rng).to_numpy()
        sr = d.mean() / d.std(ddof=1); T = len(d)
        g3 = stats.skew(d); g4 = stats.kurtosis(d, fisher=False)
        res = dict(daily_sr=round(float(sr), 4), annual_sr=round(float(sr * np.sqrt(252)), 2), days=T,
                   skew=round(float(g3), 2), kurt=round(float(g4), 2))
        for Nt in (6, 50, 1000, 60000, total):
            for vname, V in (('grid_var', v_grid), ('conservative_var', v_cons)):
                gm = 0.5772156649
                sr0 = np.sqrt(V) * ((1 - gm) * stats.norm.ppf(1 - 1 / Nt) + gm * stats.norm.ppf(1 - 1 / (Nt * np.e)))
                z = (sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
                res[f'N{Nt}_{vname}'] = dict(sr0_annual=round(float(sr0 * np.sqrt(252)), 2),
                                             dsr=round(float(stats.norm.cdf(z)), 4))
        out[pname] = res
    out['ledger_total'] = total
    out['ledger'] = TRIAL_LEDGER
    out['note'] = ('DSR = probability the true Sharpe exceeds the best Sharpe expected from N zero-edge trials. '
                   'Most ledger trials were other strategies/instruments, not Noise variants, so N ~ 50-1,000 is the '
                   'relevant range for Noise itself; the full ledger is the harshest view.')
    return out


def main():
    N = CD.load('MNQ')
    X = trades(N)
    ref = pd.read_parquet('data/complement/trades/MNQ_N_noise.parquet')
    res = dict(reproduces_frozen_trade_file=bool(len(ref) == len(X) and np.allclose(ref['usd'].values, X['usd'].values)),
               periods={p: stat(per(X, *r)['usd']) | dict(day_t=day_t(X, N, *r)) for p, r in
                        dict(all=('2016-01-01', '2026-12-31'), dev=DEV, val=VAL, test=TEST).items()})
    print('baseline', res['periods'])
    res['lookahead'] = lookahead_checks(); print(res['lookahead'])
    res['stress'] = stress(N); print('stress done')
    res['random_direction'] = random_direction(N); print(res['random_direction'])
    res['walk_forward'] = walk_forward(N); print({k: res['walk_forward'][k] for k in ('wf_2018_2026', 'champion_2018_2026', 'wf_day_t')})
    res['bootstrap'] = bootstrap(N); print(res['bootstrap'])
    res['breakdowns'] = breakdowns(N)
    res['deflated_sharpe'] = deflated_sharpe(N); print({k: v for k, v in res['deflated_sharpe'].items() if k != 'ledger'})
    (OUT / 'noise_audit.json').write_text(json.dumps(res, indent=1, default=str))
    Path('docs/phase4').mkdir(parents=True, exist_ok=True)
    (Path('docs/phase4') / 'noise_audit.json').write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == '__main__':
    main()
