"""Run the pre-registered fast-lane test (see PROTOCOL.md). Output: data/fl/trades.parquet, data/fl/results.json."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
from scipy import stats
sys.path.insert(0, '.')
from qt.audit.prop import replay

D = 'data/fl'
HS = {'SPY': max(0.0091, 0.0125), 'QQQ': max(0.018, 0.0030)}      # $/share per side
MULT = {'SPY': 50.0, 'QQQ': 82.0}                                    # micro $ per 1.00 ETF move
VAL = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2023-12-31').date())
REC = (pd.Timestamp('2024-01-01').date(), pd.Timestamp('2026-12-31').date())
ALL = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2026-12-31').date())


def mats(sym):
    b = pd.read_parquet(f'{D}/{sym}.parquet')
    et = b['t'].dt.tz_convert('America/New_York')
    b['date'] = et.dt.date
    b['m'] = et.dt.hour * 60 + et.dt.minute - 570
    b['tp'] = (b['h'] + b['l'] + b['c']) / 3
    P = {k: b.pivot_table(index='date', columns='m', values=k).reindex(columns=range(390)) for k in ('o', 'c', 'v', 'tp')}
    last = P['c'].notna().to_numpy()[:, ::-1].argmax(1)
    full = (389 - last) >= 385                                   # session runs to ~15:55+ (skip half days)
    P['c'] = P['c'].ffill(axis=1).bfill(axis=1)
    P['o'] = P['o'].fillna(P['c']); P['tp'] = P['tp'].fillna(P['c']); P['v'] = P['v'].fillna(0)
    return P['c'].index.to_numpy(), {k: v.to_numpy() for k, v in P.items()}, full


def mim(sym, sig_min):
    days, M, full = mats(sym)
    c, o = M['c'], M['o']
    rows = []
    for i in range(1, len(days)):
        if not full[i]:
            continue
        r = c[i, sig_min] / c[i - 1, 389] - 1
        if r == 0 or np.isnan(r):
            continue
        d = np.sign(r)
        e, x = o[i, 360], c[i, 389]
        rows.append(dict(date=days[i], sym=sym, dir=d, entry=e, gross=d * (x - e), entry_m=360))
    return pd.DataFrame(rows)


def noise(sym):
    days, M, full = mats(sym)
    c, o, v, tp = M['c'], M['o'], M['v'], M['tp']
    rows = []
    for i in range(15, len(days)):
        if not full[i]:
            continue
        sig = np.mean(np.abs(c[i - 14:i] / o[i - 14:i, :1] - 1), 0)
        op, pc = o[i, 0], c[i - 1, 389]
        ub, lb = max(op, pc) * (1 + sig), min(op, pc) * (1 - sig)
        vw = np.cumsum(tp[i] * v[i]) / np.maximum(np.cumsum(v[i]), 1)
        pos, ent, em, pnl, n = 0, 0.0, 0, 0.0, 0
        for t in range(29, 360, 30):               # checks on the 09:59.. bar closes = HH:00/HH:30 decisions
            px = c[i, t]
            if pos == 1 and px < max(ub[t], vw[t]) or pos == -1 and px > min(lb[t], vw[t]):
                pnl += pos * (o[i, t + 1] - ent); pos = 0
            if pos == 0:
                s = 1 if px > ub[t] else (-1 if px < lb[t] else 0)
                if s:
                    pos, ent, em, n = s, o[i, t + 1], t + 1, n + 1
        if pos:
            pnl += pos * (c[i, 389] - ent)
        if n:
            rows.append(dict(date=days[i], sym=sym, dir=0, entry=op, gross=pnl, n_trades=n, entry_m=em))
    return pd.DataFrame(rows)


def build():
    T = []
    for sym in ('SPY', 'QQQ'):
        for name, df in (('S1_MIM_Gao', mim(sym, 29)), ('S2_MIM_Baltussen', mim(sym, 359)), ('S3_Noise', noise(sym))):
            df['strat'] = name
            if 'n_trades' not in df:
                df['n_trades'] = 1
            T.append(df)
    T = pd.concat(T, ignore_index=True)
    T['cost'] = 2 * T['n_trades'] * T['sym'].map(HS)
    T.to_parquet(f'{D}/trades.parquet')
    return T


def stats_block(g, k=1.0):
    net = (g['gross'] - k * g['cost']) / g['entry'] * 1e4      # bps per day
    t, p = stats.ttest_1samp(net, 0) if len(net) > 2 else (np.nan, np.nan)
    p1 = p / 2 if t > 0 else 1 - p / 2
    pos, neg = net[net > 0].sum(), -net[net < 0].sum()
    yrs = net.groupby(pd.to_datetime(g['date']).dt.year).sum()
    return dict(days=int(len(net)), trades=int(g['n_trades'].sum()), gross_bps=round(float((g['gross'] / g['entry']).mean() * 1e4), 2),
                net_bps=round(float(net.mean()), 2), t=round(float(t), 2), p1=float(p1), pf=round(float(pos / max(neg, 1e-9)), 3),
                win=round(float((net > 0).mean()), 3), yrs_pos=f'{int((yrs > 0).sum())}/{len(yrs)}',
                by_year={int(y): round(float(x), 1) for y, x in yrs.items()})


def prop(g, days_all, window):
    g = g.sort_values('date').copy()
    g['pnl_usd'] = (g['gross'] - g['cost']) * g['sym'].map(MULT) - 1.24 * g['n_trades']
    # causal size: risk unit = trailing-20-obs std of gross $ per micro (previous days only)
    sd = (g['gross'] * g['sym'].map(MULT)).rolling(20, min_periods=10).std().shift(1)
    g['risk_usd'] = sd
    g = g.dropna(subset=['risk_usd'])
    g['date'] = pd.to_datetime(g['date'])
    days = [d for d in days_all if window[0] <= d.date() <= window[1]]
    a = replay(g, days, 'Topstep', 50, 0.10)
    b = replay(g, days, 'Topstep', 50, 0.10, coin=True)
    return dict(pass_rate=a['pass_rate'], fail_rate=a['fail_rate'], coin_pass=b['pass_rate'], coin_fail=b['fail_rate'], starts=a['n'])


if __name__ == '__main__':
    T = build()
    days_all = sorted(pd.to_datetime(T['date'].unique()))
    res = []
    for (s, sym), g in T.groupby(['strat', 'sym']):
        r = dict(strat=s, sym=sym)
        for lab, w in (('val', VAL), ('rec', REC), ('all', ALL)):
            gg = g[(g['date'] >= w[0]) & (g['date'] <= w[1])]
            r[lab] = stats_block(gg)
            r[lab + '_2x'] = stats_block(gg, 2.0)['net_bps']
            r[lab + '_prop'] = prop(g, days_all, w)
        res.append(r)
    ps = np.array([r['val']['p1'] for r in res]); order = np.argsort(ps); m = len(ps)
    adj = np.empty(m); run = 0
    for k, idx in enumerate(order):
        run = max(run, min(1, (m - k) * ps[idx])); adj[idx] = run
    for r, a in zip(res, adj):
        v, c = r['val'], r['rec']
        r['holm_p'] = round(float(a), 4)
        checks = {'1_sig': a <= 0.05 and v['net_bps'] > 0, '2_pf_years': v['pf'] >= 1.10 and int(v['yrs_pos'].split('/')[0]) >= 5,
                  '3_recent': c['net_bps'] > 0, '4_2x': r['val_2x'] > 0 and r['rec_2x'] > 0,
                  '5_prop': r['val_prop']['pass_rate'] - r['val_prop']['coin_pass'] >= 0.10 and r['rec_prop']['pass_rate'] > r['rec_prop']['coin_pass']}
        r['checks'] = checks
        r['verdict'] = 'PASS' if all(checks.values()) else ('INCONCLUSIVE' if sum(checks.values()) == 4 and checks['2_pf_years'] and checks['3_recent'] else 'FAIL')
    json.dump(res, open(f'{D}/results.json', 'w'), indent=1, default=str)
    for r in res:
        print(r['strat'], r['sym'], r['verdict'], 'VAL', {k: r['val'][k] for k in ('days', 'net_bps', 't', 'pf', 'yrs_pos')}, 'holm', r['holm_p'],
              '| REC', {k: r['rec'][k] for k in ('days', 'net_bps', 't', 'pf', 'yrs_pos')}, '| 2x', r['val_2x'], r['rec_2x'],
              '| prop val', r['val_prop'], 'rec', r['rec_prop'], r['checks'])
