"""Score data/crt/trades.parquet with the pre-registered rules in crt_orb.py. Writes data/crt/scores.json."""
from __future__ import annotations
import datetime as dt
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.evaluate import boot_p, holm
from qt.daytrade.crt_orb import ROOT

DEV_END, TEST_START = dt.date(2025, 12, 31), dt.date(2026, 1, 1)
RISK, CAP, MAXPOS = 0.005, 1.0, 10   # 0.5% risk/trade, notional <= 1x equity per trade, max 10 trades/day


def pf(x):
    l = -x[x < 0].sum()
    return float(x[x > 0].sum() / l) if l > 0 else None


def account(g, days, col='net'):
    """Daily compounding account: each trade risks RISK of equity (notional capped at CAP x equity); trades taken in
    entry-time order, max MAXPOS per day. Returns daily return series indexed by all days in the window."""
    g = g.sort_values(['date', 'entry_m'])
    g = g.groupby('date').head(MAXPOS)
    w = np.minimum(RISK / g['risk'].clip(lower=1e-6), CAP)
    r = (w * g[col]).groupby(g['date']).sum()
    return r.reindex(days, fill_value=0.0)


def stats(g, days, col='net'):
    x = g[col]
    r = account(g, days, col)
    eq = (1 + r).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    yrs = len(days) / 252
    return dict(trades=int(len(g)), win=round(float((x > 0).mean()), 3), mean_bps=round(float(x.mean() * 1e4), 2),
                gross_bps=round(float(g['gross'].mean() * 1e4), 2), mean_bps_2x=round(float(g['net2x'].mean() * 1e4), 2),
                pf=pf(x), pf_gross=pf(g['gross']), avg_R=round(float((x / g['risk']).mean()), 3),
                trades_per_day=round(len(g) / len(days), 2),
                acct_total_ret=round(float(eq.iloc[-1] - 1), 4), acct_cagr=round(float(eq.iloc[-1] ** (1 / yrs) - 1), 4),
                acct_maxdd=round(dd, 4), acct_sharpe=round(float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else 0, 2))


def main():
    T = pd.read_parquet(ROOT / 'trades.parquet')
    T['date'] = pd.to_datetime(T['date']).dt.date
    alld = sorted(T['date'].unique())
    devd = [d for d in alld if d <= DEV_END]
    testd = [d for d in alld if d >= TEST_START]
    dev, test = T[T['date'] <= DEV_END], T[T['date'] >= TEST_START]
    res, ps = {}, {}
    for v, g in dev.groupby('variant'):
        s = stats(g, devd)
        r = account(g, devd)
        s['p'] = boot_p(r.to_numpy())
        q = g.assign(q=pd.to_datetime(g['date']).dt.to_period('Q')).groupby('q')['net'].mean()
        s['quarters_pos'] = round(float((q > 0).mean()), 3)
        ps[v] = s['p']
        res[v] = {'dev': s}
    adj = holm(ps)
    for v in res:
        s = res[v]['dev']
        s['holm_p'] = adj[v]
        chk = {'trades>=200': s['trades'] >= 200, 'net>0': s['mean_bps'] > 0, 'net2x>0': s['mean_bps_2x'] > 0,
               'pf>=1.1': (s['pf'] or 0) >= 1.1, 'quarters>=60%': s['quarters_pos'] >= 0.6, 'holm<=0.05': s['holm_p'] <= 0.05}
        res[v]['dev_checks'] = chk
        res[v]['dev_pass'] = all(chk.values())
        g = test[test['variant'] == v]
        t = stats(g, testd)
        res[v]['test'] = t
        res[v]['test_pass'] = bool(res[v]['dev_pass'] and t['mean_bps'] > 0 and (t['pf'] or 0) >= 1.1)
        # breakdowns (full period, net bps and n)
        G = T[T['variant'] == v]
        res[v]['by_symbol_dev'] = dev[dev['variant'] == v].groupby('symbol')['net'].agg(['size', 'mean']).assign(
            mean=lambda d: (d['mean'] * 1e4).round(1)).to_dict('index')
        res[v]['by_symbol_test'] = g.groupby('symbol')['net'].agg(['size', 'mean']).assign(
            mean=lambda d: (d['mean'] * 1e4).round(1)).to_dict('index')
        res[v]['by_side'] = {str(k): round(float(x.mean() * 1e4), 2) for k, x in G.groupby('side')['net']}
        res[v]['by_year'] = {str(k): round(float(x.mean() * 1e4), 2) for k, x in G.groupby(pd.to_datetime(G['date']).dt.year)['net']}
    out = {'dev': [str(devd[0]), str(devd[-1])], 'test': [str(testd[0]), str(testd[-1])], 'holm_family': len(ps),
           'symbols': sorted(T['symbol'].unique()), 'results': res}
    (ROOT / 'scores.json').write_text(json.dumps(out, indent=1, default=str))
    rows = [dict(variant=v, **{f'dev_{k}': r['dev'][k] for k in ('trades', 'win', 'mean_bps', 'mean_bps_2x', 'pf', 'acct_cagr', 'acct_maxdd', 'holm_p')},
                 dev_pass=r['dev_pass'], **{f'test_{k}': r['test'][k] for k in ('trades', 'win', 'mean_bps', 'pf', 'acct_cagr', 'acct_maxdd')})
            for v, r in res.items()]
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
    print(pd.DataFrame(rows).sort_values('dev_mean_bps', ascending=False).round(3).to_string(index=False))


if __name__ == '__main__':
    main()
