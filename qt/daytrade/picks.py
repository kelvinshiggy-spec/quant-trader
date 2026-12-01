"""Compute daily scanner picks from open5 + prefilter, then fetch their 1-minute RTH bars."""
from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import get_bars, ROOT


def load_open5(days=None):
    fs = sorted((ROOT / 'open5').glob('*.parquet'))
    if days is not None:
        want = {str(d) for d in days}
        fs = [p for p in fs if p.stem in want]
    return pd.concat([pd.read_parquet(p).assign(date=pd.Timestamp(p.stem).date()) for p in fs])


def picks(top_rv=20, top_gap=10, pf=None, o5=None, min_adv=0.0):
    pf = pd.read_parquet(ROOT / 'prefilter.parquet') if pf is None else pf
    o5 = load_open5() if o5 is None else o5
    o5 = o5.sort_values(['symbol', 'date'])
    o5['avg5'] = o5.groupby('symbol')['v'].transform(lambda s: s.shift(1).rolling(14, min_periods=10).mean())
    o5['relvol'] = o5['v'] / o5['avg5']
    m = pf.merge(o5[['symbol', 'date', 'o', 'h', 'l', 'c', 'v', 'relvol']].rename(
        columns={'o': 'o5', 'h': 'h5', 'l': 'l5', 'c': 'c5', 'v': 'v5'}), on=['symbol', 'date'])
    m = m.dropna(subset=['relvol'])
    m['gap'] = m['o'] / m['prev_c'] - 1
    m['gap_atr'] = (m['o'] - m['prev_c']).abs() / m['prev_atr14']
    out = []
    m['adv_d'] = m['prev_avgv14'] * m['prev_c']
    for d, g in m.groupby('date'):
        g = g[(g['relvol'] >= 1) & (g['adv_d'] >= min_adv)]
        a = g.nlargest(top_rv, 'relvol')
        b = g[g['gap'].abs() >= 0.02].nlargest(top_gap, 'gap_atr')
        out.append(pd.concat([a.assign(src='relvol'), b.assign(src='gap')]).drop_duplicates('symbol'))
    return pd.concat(out)


if __name__ == '__main__':
    P = picks()
    P.to_parquet(ROOT / 'picks.parquet')
    # H1 (PROTOCOL.md addendum): liquidity-filtered scanners
    PL = {k: picks(min_adv=v) for k, v in (('200m', 2e8), ('1b', 1e9))}
    for k, v in PL.items():
        v.to_parquet(ROOT / f'picks_{k}.parquet')
    P = pd.concat([P] + list(PL.values()))
    out = ROOT / 'min1'; out.mkdir(exist_ok=True)
    days = sorted(P['date'].unique())
    def job(day):
        p = out / f'{day}.parquet'
        want = set(P[P['date'] == day]['symbol']) | {'SPY', 'QQQ'}
        have = pd.read_parquet(p) if p.exists() else None
        need = sorted(want - (set(have['symbol']) if have is not None else set()))
        if not need:
            return day
        s = pd.Timestamp(f'{day} 09:30', tz='America/New_York').tz_convert('UTC')
        e = pd.Timestamp(f'{day} 16:00', tz='America/New_York').tz_convert('UTC')
        new = get_bars(need, '1Min', s.isoformat().replace('+00:00', 'Z'), e.isoformat().replace('+00:00', 'Z'))
        (pd.concat([have, new]) if have is not None else new).to_parquet(p)
        return day
    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(job, days):
            print(x, flush=True)
