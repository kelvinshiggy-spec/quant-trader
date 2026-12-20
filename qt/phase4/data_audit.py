"""Section 2 of PROTOCOL.md: where the real-MNQ vs QQQ-proxy gap comes from (Oct 27 - Dec 18 2026, TopstepX bars).

Inputs: docs/complement/real_trades_*.csv (Noise replayed on real TopstepX MNQ 1-minute bars, Dec 19) and the QQQ
proxy trades (data/complement/trades/MNQ_N_noise.parquet). Proxy $ = return x TODAY's MNQ notional (project
convention); real $ = MNQ points x $2 at the price of the day."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path('data/phase4')


def load():
    R = pd.concat([pd.read_csv(p) for p in sorted(Path('docs/complement').glob('real_trades_*.csv'))])
    R['date'] = pd.to_datetime(R['date'])
    N = pd.read_parquet('data/complement/trades/MNQ_N_noise.parquet')
    N['date'] = pd.to_datetime(N['date'])
    Q = N[(N['date'] >= R['date'].min()) & (N['date'] <= R['date'].max())].copy()
    q = pd.read_parquet('data/ict/min1/QQQ.parquet', columns=['t', 'c'])
    et = q['t'].dt.tz_convert('America/New_York')
    q = q[(et.dt.hour * 60 + et.dt.minute) < 960]
    close = q.groupby(et.dt.normalize().dt.tz_localize(None))['c'].last()
    Q['scale'] = Q['date'].map(close) / float(close.iloc[-1])      # notional of the day / today's notional
    return R, Q


def decompose():
    R, Q = load()
    m = R.merge(Q[['date', 'side', 'eb', 'xb', 'usd', 'why', 'scale']], left_on=['date', 'side', 'entry_m'],
                right_on=['date', 'side', 'eb'], how='outer', suffixes=('_real', '_proxy'), indicator=True)
    m['usd_proxy_dayscale'] = m['usd_proxy'] * m['scale']
    roll = pd.Timestamp('2026-12-11')
    both = m[m['_merge'] == 'both'].copy()
    both['same_exit'] = both['exit_m'] == both['xb']
    res = dict(n_real=int(len(R)), n_proxy=int(len(Q)), matched=int(len(both)),
               real_total=float(R['usd'].sum()), proxy_total=float(Q['usd'].sum()),
               proxy_total_dayscale=float((Q['usd'] * Q['scale']).sum()),
               scale_mean=float(Q['scale'].mean()))
    res['gap_total'] = res['real_total'] - res['proxy_total']
    res['component_notional_convention'] = res['proxy_total_dayscale'] - res['proxy_total']
    se = both[both['same_exit']]
    de = both[~both['same_exit']]
    res['component_same_trade_price_path'] = float((se['usd_real'] - se['usd_proxy_dayscale']).sum())
    res['n_same_exit'] = int(len(se))
    res['same_exit_median_diff'] = float((se['usd_real'] - se['usd_proxy_dayscale']).median())
    res['component_exit_timing'] = float((de['usd_real'] - de['usd_proxy_dayscale']).sum())
    res['n_diff_exit'] = int(len(de))
    res['diff_exit_rows'] = de[['date', 'side', 'entry_m', 'exit_m', 'xb', 'usd_real', 'usd_proxy_dayscale', 'why_real']].assign(
        date=lambda x: x['date'].dt.date.astype(str)).round(1).to_dict('records')
    lo = m[m['_merge'] == 'left_only']; ro = m[m['_merge'] == 'right_only']
    res['component_unmatched'] = float(lo['usd_real'].sum() - ro['usd_proxy_dayscale'].sum())
    res['unmatched_rows'] = m[m['_merge'] != 'both'][['date', 'side', 'entry_m', 'eb', 'usd_real', 'usd_proxy_dayscale', '_merge']].assign(
        date=lambda x: x['date'].dt.date.astype(str)).round(1).astype(object).where(lambda x: x.notna(), None).to_dict('records')
    res['roll_day_effect'] = float(m[m['date'] == roll]['usd_real'].fillna(0).sum() - m[m['date'] == roll]['usd_proxy_dayscale'].fillna(0).sum())
    chk = res['component_notional_convention'] + res['component_same_trade_price_path'] + res['component_exit_timing'] + res['component_unmatched']
    res['check_sum_equals_gap'] = float(chk)
    # per-trade view excluding the roll day, bootstrap interval of the mean gap per trade (paired by day)
    d = m[m['date'] != roll].groupby('date').agg(r=('usd_real', lambda x: x.fillna(0).sum()),
                                                p=('usd_proxy_dayscale', lambda x: x.fillna(0).sum()),
                                                p0=('usd_proxy', lambda x: x.fillna(0).sum()))
    n_tr = int(R[R['date'] != roll].shape[0])
    rng = np.random.default_rng(1)
    g = (d['r'] - d['p']).to_numpy(); g0 = (d['r'] - d['p0']).to_numpy()
    bs = [rng.choice(g, len(g)).sum() / n_tr for _ in range(5000)]
    res['gap_per_trade_ex_roll_todaynotional'] = float(g0.sum() / n_tr)
    res['gap_per_trade_ex_roll_dayscaled'] = float(g.sum() / n_tr)
    res['gap_per_trade_ex_roll_dayscaled_90ci'] = [float(np.percentile(bs, 5)), float(np.percentile(bs, 95))]
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    r = decompose()
    (OUT / 'gap_decomposition.json').write_text(json.dumps(r, indent=1, default=str))
    return r


if __name__ == '__main__':
    r = main()
    print(json.dumps({k: v for k, v in r.items() if not k.endswith('rows')}, indent=1))
    for k in ('diff_exit_rows', 'unmatched_rows'):
        print(k); [print(x) for x in r[k]]
