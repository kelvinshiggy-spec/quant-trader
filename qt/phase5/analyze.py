"""Phase 5 analysis of the QuantConnect export (real NQ / MNQ futures) and of the same rules on the QQQ proxy.

python -m qt.phase5.analyze RESULTS.json      -> data/phase5/real_*.json / csv
python -m qt.phase5.analyze --proxy            -> data/phase5/proxy_records.txt (QQQ through the same Book code)

Costs (TopstepX, help article 8284213, read 2026-12-20): round turn $1.22 MNQ, $3.78 NQ (commission + exchange/NFA).
Spread / slippage scenarios per contract, on top of commission:
  optimistic   engine model: half a tick per market fill, +1 tick on stops, limit targets free
  baseline     engine model + 1 extra tick per round trip + $6 per MNQ per trade (half the measured real-MNQ gap)
  conservative engine model + 2 extra ticks per round trip and 2 extra on stops + $15 per MNQ per trade (the measured
               real-MNQ-bar vs QQQ gap of about -$12/trade, Oct 27-Dec 18 2026, plus live slippage)
Point values: NQ $20, MNQ $2; tick 0.25."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qt.phase5 import qc_noise as Q

OUT = Path('data/phase5'); OUT.mkdir(parents=True, exist_ok=True)
PV = {'NQ': 20.0, 'MNQ': 2.0, 'QQQ': 2.0}
COMM = {'NQ': 3.78, 'MNQ': 1.22, 'QQQ': 1.22}
TICK = 0.25
SCEN = {'optimistic': (0.0, 0.0, 0.0), 'baseline': (1.0, 0.0, 6.0), 'conservative': (2.0, 2.0, 15.0)}  # extra ticks RT, extra on stops, $/trade (1-min latency)
GRID = Q.GRID


# ------------------------------------------------------------------------------------------------------ parsing
def parse_text(text: str):
    recs = re.findall(r'P5\|([A-Z]+,\d{8},[^"\\;\n]*)', text)
    rand = re.findall(r'P5R\|([A-Z]+)\|(\d{4})\|([-\d.,]+)\|([\d,]+)', text)
    return recs, rand


def parse_records(recs, ratio=None):
    S, T, V = [], [], []
    for r in recs:
        base, _, var = r.partition('|')
        f = base.split(',')
        root, date, con, full = f[0], f[1], f[2], f[3] == '1'
        o0, pc, cl, hi, lo, vol, n = float(f[4]), float(f[5]), float(f[6]), float(f[7]), float(f[8]), float(f[9]), int(f[10])
        k = ratio.get(date, 41.0) if (ratio is not None and root == 'QQQ') else 1.0
        S.append(dict(root=root, date=pd.Timestamp(date), contract=con, ok=full, open=o0 * k, pc=pc * k, close=cl * k,
                      high=hi * k, low=lo * k, volume=vol, ntr=n, scale=k))
        for j in range(n):
            t = f[11 + 9 * j: 20 + 9 * j]
            T.append(dict(root=root, date=pd.Timestamp(date), contract=con, side=int(t[0]), em=int(t[1]),
                          ep=float(t[2]) * k, xm=int(t[3]), xp=float(t[4]) * k, why=int(t[5]), sig=int(t[6]) / 1e6,
                          mae=float(t[7]) * k, mfe=float(t[8]) * k))
        if var:
            V.append([root, pd.Timestamp(date)] + [float(x) * k for x in var.split(',')])
    S = pd.DataFrame(S).drop_duplicates(['root', 'date']).sort_values(['root', 'date']).reset_index(drop=True)
    T = pd.DataFrame(T)
    cols = ['root', 'date'] + [f'g{i}' for i in range(len(GRID))] + ['d1', 'd2']
    V = pd.DataFrame(V, columns=cols) if V else pd.DataFrame(columns=cols)
    return S, T, V


def load(path):
    text = Path(path).read_text(errors='ignore')
    recs, rand = parse_text(text)
    S, T, V = parse_records(recs)
    R = pd.DataFrame([dict(root=a, year=int(b), pts=[float(x) for x in c.split(',')], n=[int(x) for x in d.split(',')])
                      for a, b, c, d in rand])
    return S, T, V, R


def proxy_records(lo='2015-11-01', hi='2026-12-31'):
    """QQQ minute bars through the same Book (QuantConnect code path) -> records with root 'QQQ' (QQQ prices)."""
    from qt.masterbot import data as MD
    D = MD.rth('QQQ')
    days = pd.to_datetime(pd.Series(D['days']))
    idx = np.flatnonzero(((days >= lo) & (days <= hi)).to_numpy())
    B = Q.Book('QQQ', tick=TICK / 41.0)
    recs = []
    orig = Q.build_session
    try:
        for i in idx:
            f = bool(D['full'][i])
            Q.build_session = lambda rows, f=f, g=orig: (lambda r: r[:6] + (f,) if r else r)(g(rows))
            for m in range(390):
                B.add_bar('QQQ', m, D['o'][i, m], D['h'][i, m], D['l'][i, m], D['c'][i, m], D['v'][i, m])
            B.prev_vol = B.prev_vol or {'QQQ': 1.0}
            r = B.finish_day(days[i].strftime('%Y%m%d'))
            if r:
                recs.append(r)
    finally:
        Q.build_session = orig
    rand = [f"P5R|QQQ|{y}|{','.join(f'{B.rand[(y, k)]:.4f}' for k in range(Q.N_RAND))}|"
            f"{','.join(str(B.rand_n[(y, k)]) for k in range(Q.N_RAND))}" for y in sorted({y for (y, _) in B.rand})]
    txt = '\n'.join('P5|' + r for r in recs) + '\n' + '\n'.join(rand)
    (OUT / 'proxy_records.txt').write_text(txt)
    return txt


# ------------------------------------------------------------------------------------------------------ costs and stats
def dollars(T, root, scen='baseline', today=True):
    """$ per contract. today=True re-values each trade at today's contract value (points x last price / entry
    price), the convention for forward projections; commission and the per-trade haircut are not scaled."""
    ex, exs, hc = SCEN[scen]
    pv = PV[root]
    cost_pts = 0.5 * TICK + np.where(T['why'] == 2, 0.0, 0.5 * TICK) + np.where(T['why'] == 1, TICK + exs * TICK, 0.0) \
        + ex * TICK
    k = (T.sort_values('date')['ep'].iloc[-1] / T['ep']) if today else 1.0
    pts = T['side'] * (T['xp'] - T['ep']) * k - cost_pts
    X = T.copy()
    X['usd'] = pts * pv - COMM[root] - hc * pv / 2.0
    X['risk_usd'] = 2.0 * X['sig'] * X['ep'] * k * pv + COMM[root]
    X['mae_usd'] = np.minimum(X['mae'], 0) * k * pv - COMM[root]
    return X


def daily(X, S, root, lo=None, hi=None):
    s = S[(S['root'] == root) & S['ok']]
    if lo:
        s = s[(s['date'] >= lo) & (s['date'] <= hi)]
    d = X.groupby('date')['usd'].sum().reindex(s['date'].values, fill_value=0.0)
    return d


def stats(X, S, root, lo=None, hi=None) -> dict:
    Y = X if lo is None else X[(X['date'] >= lo) & (X['date'] <= hi)]
    d = daily(Y, S, root, lo, hi)
    u = Y['usd'].to_numpy()
    if len(u) < 3:
        return dict(n=len(u))
    eq = d.cumsum().to_numpy()
    dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
    streak = best = 0
    for x in u:
        streak = streak + 1 if x < 0 else 0
        best = max(best, streak)
    w = u[u > 0].sum(); l = -u[u < 0].sum()
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return dict(n=int(len(u)), net=round(float(u.sum()), 0), mean=round(float(u.mean()), 2),
                win=round(float((u > 0).mean()), 3), pf=round(float(w / l), 3) if l > 0 else None,
                maxdd=round(dd, 0), max_consec_losses=int(best), sharpe=round(float(d.mean() / d.std() * np.sqrt(252)), 2),
                day_t=round(float(t), 2), sessions=int(len(d)), trades_per_week=round(len(u) / len(d) * 5, 2))


def boot_ci(d, block=10, reps=4000, seed=3):
    from qt.phase4.noise_audit import stationary_bootstrap
    if len(d) < 30:
        return None
    m = stationary_bootstrap(np.asarray(d, float), block, reps, seed)
    return [round(float(np.percentile(m, 5)), 2), round(float(np.percentile(m, 95)), 2), round(float((m <= 0).mean()), 4)]


def breakdowns(X, S, root):
    s = S[S['root'] == root].set_index('date')
    ret = (s['close'] / s['pc'] - 1)
    rv = ret.rolling(20).std().shift(1)
    first_half = rv.index <= rv.index[0] + (rv.index[-1] - rv.index[0]) / 2
    q = np.nanpercentile(rv[first_half].dropna(), [33.33, 66.67])
    tercile = pd.Series(np.digitize(rv.values, q), index=rv.index).where(rv.notna(), -1)
    gap = (s['open'] / s['pc'] - 1).abs()
    Y = X.assign(year=X['date'].dt.year, month=X['date'].dt.to_period('M').astype(str),
                 check=X['em'].map(lambda m: f'{(570 + m - 0) // 60:02d}:{(570 + m) % 60:02d}'),
                 direction=X['side'].map({1: 'long', -1: 'short'}),
                 exit=X['why'].map({0: 'signal', 1: 'stop', 2: 'target', 3: 'close'}),
                 vol=X['date'].map(tercile).map({0: 'low', 1: 'mid', 2: 'high', -1: 'n/a'}))
    g = lambda col: {str(k): dict(n=int(len(v)), mean=round(float(v.mean()), 2), net=round(float(v.sum()), 0))
                     for k, v in Y.groupby(col)['usd']}
    return dict(year=g('year'), month=g('month'), check=g('check'), direction=g('direction'), exit=g('exit'),
                vol=g('vol'), vol_cuts=[float(x) for x in q])


def walk_forward(V, S, root, first_year):
    """Re-pick the grid cell each year by day t on all prior sessions; P&L in points per contract (no commission)."""
    v = V[V['root'] == root].set_index('date').sort_index()
    cols = [f'g{i}' for i in range(len(GRID))]
    years = sorted(set(v.index.year))
    picks, oos, champ = {}, [], []
    for y in years:
        if y < first_year:
            continue
        past = v[v.index.year < y]
        if len(past) < 250:
            continue
        t = past[cols].mean() / (past[cols].std(ddof=1) / np.sqrt(len(past)))
        best = t.idxmax()
        cur = v[v.index.year == y]
        picks[y] = GRID[int(best[1:])]
        oos.append(cur[best]); champ.append(cur['g9'])
    W = pd.concat(oos) if oos else pd.Series(dtype=float); C = pd.concat(champ) if champ else pd.Series(dtype=float)
    pv = PV[root]
    return dict(picks={int(k): v for k, v in picks.items()},
                wf_usd_per_day=round(float(W.mean() * pv), 2) if len(W) else None,
                champion_usd_per_day=round(float(C.mean() * pv), 2) if len(C) else None,
                cells_positive=int((v[cols].mean() > 0).sum()), cells=len(cols),
                cell_usd_per_day={str(GRID[i]): round(float(v[f'g{i}'].mean() * pv), 2) for i in range(len(GRID))},
                delay1_usd_per_day=round(float(v['d1'].mean() * pv), 2), delay2_usd_per_day=round(float(v['d2'].mean() * pv), 2),
                champion_all_usd_per_day=round(float(v['g9'].mean() * pv), 2))


def random_null(R, T, root):
    """Champion points per year vs 10 random-direction runs (same signal times); spread model, no commission."""
    r = R[R['root'] == root]
    if r.empty:
        return None
    pts = np.array(list(r['pts'])).sum(0)      # total points per seed
    n = np.array(list(r['n'])).sum(0)
    Tt = T[T['root'] == root]
    real = float(Q.gross_points([tuple(x) for x in Tt[['side', 'em', 'ep', 'xm', 'xp', 'why', 'sig', 'mae', 'mfe']]
                                .itertuples(index=False)], TICK if root != 'QQQ' else TICK))
    per_real = real / max(len(Tt), 1); per_rand = pts / np.maximum(n, 1)
    return dict(real_pts_per_trade=round(per_real, 3), random_pts_per_trade=[round(float(x), 3) for x in per_rand],
                random_mean=round(float(per_rand.mean()), 3), beats=int((per_real > per_rand).sum()), runs=len(per_rand))


def analyze(S, T, V, R, roots, periods, tag):
    res = {}
    for root in roots:
        Tr = T[T['root'] == root]
        if Tr.empty:
            continue
        out = dict(sessions=int(S[(S['root'] == root) & S['ok']].shape[0]),
                   first=str(S[S['root'] == root]['date'].min().date()), last=str(S[S['root'] == root]['date'].max().date()))
        for sc in SCEN:
            X = dollars(Tr, root, sc)
            out[sc] = {p: stats(X, S, root, *rng) for p, rng in periods.items()}
        X = dollars(Tr, root, 'baseline')
        out['ci90_per_day'] = {p: boot_ci(daily(X, S, root, *rng)) for p, rng in periods.items()}
        out['breakdowns'] = breakdowns(X, S, root)
        if len(V):
            out['walk_forward'] = walk_forward(V, S, root, int(out['first'][:4]) + 2)
        out['random'] = random_null(R, Tr, root) if len(R) else None
        res[root] = out
        X.to_csv(OUT / f'{tag}_{root}_trades.csv', index=False)
        okd = S[(S['root'] == root) & S['ok']]['date'].dt.strftime('%Y-%m-%d').tolist()
        (OUT / f'{tag}_sessions_{root}.json').write_text(json.dumps(okd))
    (OUT / f'{tag}_results.json').write_text(json.dumps(res, indent=1, default=str))
    return res


PERIODS = {'all': (None, None), '2009-2015': ('2009-01-01', '2015-12-31'), '2016-2018': ('2016-01-01', '2018-12-31'),
           '2019-2022': ('2019-01-01', '2022-12-31'), '2023-2026': ('2023-01-01', '2026-12-31')}


if __name__ == '__main__':
    if sys.argv[1] == '--proxy':
        txt = proxy_records()
        recs, rand = parse_text(txt)
        S, T, V = parse_records(recs, ratio={})
        R = pd.DataFrame([dict(root=a, year=int(b), pts=[float(x) * 41 for x in c.split(',')], n=[int(x) for x in d.split(',')])
                          for a, b, c, d in rand])
        r = analyze(S, T, V, R, ['QQQ'], PERIODS, 'proxy')
        print(json.dumps({k: {s: r['QQQ'][s] for s in ('baseline',)} for k in r}, indent=1)[:3000])
    else:
        S, T, V, R = load(sys.argv[1])
        r = analyze(S, T, V, R, ['NQ', 'MNQ'], PERIODS, 'real')
        print(json.dumps({k: v['baseline'] for k, v in r.items()}, indent=1))
