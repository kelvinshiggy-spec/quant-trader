"""Run every variant on every scanner universe over the full history, then apply the PROTOCOL.md pass rules.
python -m qt.daytrade.evaluate run      -> data/dt/eval/trades_<universe>.parquet (parallel by month)
python -m qt.daytrade.evaluate score    -> data/dt/eval/scores.json
"""
from __future__ import annotations
import datetime as dt
import json
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from .fetch import ROOT
from .orb import orb_trades
from .setups import run_setups
from . import etf_mom

DEV_END = dt.date(2026, 6, 24)
TEST_START = dt.date(2026, 6, 25)
OUT = ROOT / 'eval'
UNIVERSES = {'all': 'picks.parquet', '200m': 'picks_200m.parquet', '1b': 'picks_1b.parquet'}
ORB_STOPS = (0.10, 0.25, 0.50)


def _month(args):
    uni, ym = args
    P = pd.read_parquet(ROOT / UNIVERSES[uni])
    pf = pd.read_parquet(ROOT / 'prefilter.parquet')[['symbol', 'date', 'prev_h', 'prev_l']]
    P = P.drop(columns=[c for c in ('prev_h', 'prev_l') if c in P.columns]).merge(pf, on=['symbol', 'date'], how='left')
    P = P[pd.to_datetime(P['date']).dt.strftime('%Y-%m') == ym].sort_values(['date', 'relvol'], ascending=[True, False])
    if P.empty:
        return pd.DataFrame()
    out = [run_setups(P)]
    for st in ORB_STOPS:
        t = orb_trades(P, n_min=5, stop_atr=st)
        if len(t):
            out.append(t.assign(setup=f'orb5|stop={st}'))
    T = pd.concat([t for t in out if len(t)], ignore_index=True)
    T['universe'] = uni
    return T


def run(workers=4):
    OUT.mkdir(parents=True, exist_ok=True)
    for uni, f in UNIVERSES.items():
        P = pd.read_parquet(ROOT / f)
        months = sorted(pd.to_datetime(P['date']).dt.strftime('%Y-%m').unique())
        with ProcessPoolExecutor(workers) as ex:
            parts = list(ex.map(_month, [(uni, m) for m in months]))
        T = pd.concat([p for p in parts if len(p)], ignore_index=True)
        T.to_parquet(OUT / f'trades_{uni}.parquet')
        print(uni, len(T), flush=True)
    etf_mom.fetch()
    E = pd.concat([etf_mom.run(s) for s in etf_mom.ETFS], ignore_index=True)
    E['universe'] = 'etf'
    E.to_parquet(OUT / 'trades_etf.parquet')
    print('etf', len(E))


def boot_p(daily: np.ndarray, n=4000, seed=7) -> float:
    """one-sided p for mean daily return > 0 (bootstrap of the demeaned series)."""
    if len(daily) < 10:
        return 1.0
    rng = np.random.default_rng(seed)
    m = daily.mean()
    z = daily - m
    bs = rng.choice(z, size=(n, len(z)), replace=True).mean(1)
    return float((bs >= m).mean())


def holm(ps: dict) -> dict:
    items = sorted(ps.items(), key=lambda kv: kv[1])
    k, out, run_max = len(items), {}, 0.0
    for i, (name, p) in enumerate(items):
        run_max = max(run_max, min(1.0, (k - i) * p))
        out[name] = run_max
    return out


def describe(g):
    w, l = g['ret'][g['ret'] > 0], g['ret'][g['ret'] < 0]
    return dict(trades=int(len(g)), mean_bps=float(g['ret'].mean() * 1e4), win=float((g['ret'] > 0).mean()),
                pf=float(w.sum() / -l.sum()) if len(l) else None,
                mean_bps_2x=float(g['ret_2x'].mean() * 1e4) if 'ret_2x' in g else None,
                mean_bps_real=float(g['ret_real'].mean() * 1e4) if 'ret_real' in g else None)


LIQ_EDGES = [0, 5e7, 2e8, 1e9, 1e14]
LIQ_LABELS = ['<50M', '50-200M', '200M-1B', '>1B']


def spread_table():
    """Median measured NBBO spread (bps) by liquidity bucket and hour bucket, from the quote samples."""
    fs = sorted(ROOT.glob('spread_sample*.parquet'))
    S = pd.concat([pd.read_parquet(f) for f in fs]).dropna(subset=['spread_bps'])
    S = S[(S['spread_bps'] > 0) & (S['spread_bps'] < 500)]
    S['liq'] = pd.cut(S['adv_d'], LIQ_EDGES, labels=LIQ_LABELS)
    S['hb'] = S['entry_t'].dt.tz_convert('America/New_York').dt.hour.map(lambda h: 'open' if h < 10 else 'day')
    t = S.groupby(['liq', 'hb'], observed=True)['spread_bps'].median()
    return t, len(S)


def add_costs(T, table):
    from .orb import side_cost_bps
    T = T.copy()
    model_side = T['adv_d'].map(side_cost_bps)
    T['ret_2x'] = T['ret'] - 2 * model_side / 1e4
    liq = pd.cut(T['adv_d'], LIQ_EDGES, labels=LIQ_LABELS).astype(str)
    hb = np.where(pd.to_datetime(T['entry_t'], utc=True).dt.tz_convert('America/New_York').dt.hour < 10, 'open', 'day')
    real_spread = [table.get((l, h), np.nan) for l, h in zip(liq, hb)]
    real_half = pd.Series(real_spread, index=T.index) / 2
    model_half = model_side - 2.0
    extra = (real_half - model_half).clip(lower=0).fillna(0)
    T['ret_real'] = T['ret'] - 2 * extra / 1e4
    return T


def score():
    from .account import simulate, stats
    table, n_quotes = spread_table()
    T = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob('trades_*.parquet'))], ignore_index=True)
    T['date'] = pd.to_datetime(T['date']).dt.date
    T = add_costs(T, table)
    T['key'] = T['universe'] + ':' + T['setup']
    dev = T[T['date'] <= DEV_END]
    test = T[T['date'] >= TEST_START]
    res, ps = {}, {}
    for k, g in dev.groupby('key'):
        daily = g.groupby('date')['ret_real'].mean().to_numpy()
        q = g.assign(q=pd.to_datetime(g['date']).dt.to_period('Q')).groupby('q')['ret_real'].mean()
        d = describe(g)
        w, l = g['ret_real'][g['ret_real'] > 0], g['ret_real'][g['ret_real'] < 0]
        d['pf_real'] = float(w.sum() / -l.sum()) if len(l) else None
        d['quarters_pos'] = float((q > 0).mean())
        d['p'] = boot_p(daily)
        ps[k] = d['p']
        res[k] = {'dev': d}
    adj = holm(ps)
    for k in res:
        d = res[k]['dev']
        d['holm_p'] = adj[k]
        checks = {'trades>=200': d['trades'] >= 200, 'mean_real>0': d['mean_bps_real'] > 0,
                  'mean_2x>0': (d['mean_bps_2x'] or -1) > 0, 'pf_real>=1.1': (d['pf_real'] or 0) >= 1.1,
                  'quarters>=60%': d['quarters_pos'] >= 0.6, 'holm_p<=0.05': d['holm_p'] <= 0.05}
        res[k]['dev_checks'] = checks
        res[k]['dev_pass'] = all(checks.values())
        g = test[test['key'] == k]
        if len(g):
            t = describe(g)
            w, l = g['ret_real'][g['ret_real'] > 0], g['ret_real'][g['ret_real'] < 0]
            t['pf_real'] = float(w.sum() / -l.sum()) if len(l) else None
            days = sorted(test['date'].unique())
            gg = g.assign(ret=g['ret_real'])
            D, _ = simulate(gg, 25000)
            D = D.set_index('date').reindex(days, fill_value=0).reset_index().rename(columns={'index': 'date'})
            t['acct25k'] = {kk: float(v) for kk, v in stats(D).items() if kk != 'label'}
            t['last'] = {n: float(D.tail(n)['pnl'].mean()) for n in (7, 30, 60, 90)}
            res[k]['test'] = t
            res[k]['test_pass'] = bool(res[k]['dev_pass'] and t['mean_bps_real'] > 0 and (t['pf_real'] or 0) >= 1.1
                                       and not (t['last'][30] < 0 and t['last'][90] < 0))
    out = {'spread_table': {f'{a}|{b}': float(v) for (a, b), v in table.items()}, 'n_quotes': n_quotes,
           'holm_family': len(ps), 'results': res}
    (OUT / 'scores.json').write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == '__main__':
    if sys.argv[1] == 'run':
        run()
    else:
        o = score()
        rows = [(k, v['dev']['trades'], round(v['dev']['mean_bps_real'], 1), v['dev']['pf_real'], v['dev']['holm_p'],
                 v['dev_pass'], round(v.get('test', {}).get('mean_bps_real', np.nan), 1), v.get('test_pass'))
                for k, v in o['results'].items()]
        df = pd.DataFrame(rows, columns=['variant', 'dev_n', 'dev_bps_real', 'dev_pf_real', 'holm_p', 'dev_pass',
                                         'test_bps_real', 'test_pass']).sort_values('dev_bps_real', ascending=False)
        pd.set_option('display.width', 200)
        print(df.round(3).to_string(index=False))
