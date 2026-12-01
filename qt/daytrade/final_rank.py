"""Rank frozen CRT+FVG, ORB+retest and Gap Fade (all unchanged rules, cost filter cost/stop <= 0.15) on
  OLD    = 2017-2023 futures proxies (never used for any choice)   [enh_trades_old.parquet]
  RECENT = 2024-2026 futures proxies                                [enh_trades.parquet]
  STOCKS = 2024-2026, 40 liquid stocks/ETFs, stock costs (what an Alpaca paper bot would trade)
Futures cost 1.4 bps round trip (stress 2.8); prop = Topstep 50K, $300 risk (15% of max DD), drawdown guard on."""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.crt_orb import ROOT
from qt.daytrade.evaluate import boot_p
from qt.daytrade.frozen_crt import select, PROXY, FUT_RT
from qt.daytrade.prop_sim import MICRO, COMM
from qt.daytrade import prop_enh

STRATS = {'CRT+FVG (frozen)': 'CRT60', 'ORB+retest': 'ORB', 'Gap Fade': 'GAPFADE'}


def pick(T, name, fut):
    g = T[(T['config'] == STRATS[name]) & ~T['missed']].copy()
    g['date'] = pd.to_datetime(g['date'])
    if fut:
        g = g[g['symbol'].isin(PROXY)]
        g['net'] = g['gross'] - FUT_RT
        g['net2x'] = g['gross'] - 2 * FUT_RT
        g['cost_R'] = FUT_RT / g['risk']
    if name.startswith('CRT'):
        g = select(g) if fut else g      # the frozen score was fit on futures proxies only
        if not fut:
            g = g[g['cost_R'] <= 0.15]
    else:
        g = g[g['cost_R'] <= 0.15]
    return g


def metrics(g, ndays):
    x = g['net']
    if len(x) < 5:
        return dict(trades=int(len(x)))
    R = (x / g['risk']).to_numpy()
    eq = np.cumsum(R)
    ddR = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min())
    yrs = g.groupby(g['date'].dt.year)['net'].apply(lambda s: s[s > 0].sum() / max(-s[s < 0].sum(), 1e-12))
    daily = g.groupby('date')['net'].mean().to_numpy()
    return dict(trades=int(len(x)), per_month=round(len(x) / ndays * 21, 1), win=round(float((x > 0).mean()), 3),
                net_bps=round(float(x.mean() * 1e4), 2), net_bps_2x=round(float(g['net2x'].mean() * 1e4), 2),
                pf=round(float(x[x > 0].sum() / -x[x < 0].sum()), 3), avg_R=round(float(R.mean()), 3),
                maxdd_R=round(ddR, 1), years_pf_gt1=f"{int((yrs > 1).sum())}/{len(yrs)}",
                pf_by_year={int(k): round(float(v), 2) for k, v in yrs.items()}, p=round(boot_p(daily), 3))


def prop(g, all_days):
    k = g['symbol'].map(lambda s: MICRO[s][0]); tick = g['symbol'].map(lambda s: MICRO[s][1])
    g = g.assign(notional=g['price'] * k)
    g['risk_micro'] = g['risk'] * g['notional']
    g['pnl_micro'] = g['gross'] * g['notional'] - (COMM + 2 * tick)
    g = g.sort_values(['date', 'entry_m'])
    r = prop_enh.sim(g, all_days, 50, 300, 'boot', True)
    rng = np.random.default_rng(3)
    coin = g.assign(pnl_micro=g['gross'] * g['notional'] * rng.choice([-1, 1], len(g)) - (COMM + 2 * tick))
    rc = prop_enh.sim(coin, all_days, 50, 300, 'boot', True)
    return dict(pass_rate=r['pass_rate'], coin_pass_rate=rc['pass_rate'], days=r['days'], funded_60d=r['funded_60d'])


def main():
    out = {}
    for label, f, fut in (('OLD 2017-23 futures', 'enh_trades_old.parquet', True),
                          ('RECENT 2024-26 futures', 'enh_trades.parquet', True),
                          ('STOCKS 2024-26', 'enh_trades.parquet', False)):
        if not (ROOT / f).exists():
            continue
        T = pd.read_parquet(ROOT / f)
        all_days = sorted(pd.to_datetime(T['date'].unique()))
        out[label] = {}
        for name in STRATS:
            g = pick(T, name, fut)
            m = metrics(g, len(all_days))
            if fut and len(g) >= 20:
                m['prop_50k'] = prop(g, all_days)
            out[label][name] = m
    (ROOT / 'final_rank.json').write_text(json.dumps(out, indent=1, default=str))
    for label, d in out.items():
        print('=' * 10, label)
        for name, m in d.items():
            print(name, json.dumps(m, default=str))


if __name__ == '__main__':
    main()
