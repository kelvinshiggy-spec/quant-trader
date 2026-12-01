"""Replications of published intraday/overnight effects on 14 index/sector ETFs (1-min SIP, 2023-12..2026-11).
DEV <= 2026-06-24, TEST after. Costs: SPY/QQQ-class ETFs 0.5 bps half-spread + 1 bps slippage per side (these are
1-cent-spread ETFs; sector ETFs use 1.5 bps half-spread + 1 bps).
  vwap_trend : Zarattini & Aziz (2023) VWAP trend - long above session VWAP, short below, 1-min, flat at close.
  overnight  : night effect (Kelly & Clark 2011; Lou, Polk & Skouras 2019) - buy the 15:59 close, sell next open.
  hh_season  : Heston, Korajczyk & Sadka (2010) half-hour seasonality - trade each half-hour in the sign of the
               mean return of the same half-hour over the prior 20 days.
  first_last : Gao et al. (2018) already tested (last30) - not repeated."""
import sys
import numpy as np, pandas as pd
from .fetch import ROOT
DEV_END = pd.Timestamp('2026-06-24').date()
ETFS = ['SPY', 'QQQ', 'IWM', 'DIA', 'XLK', 'XLF', 'XLE', 'XLV', 'XLY', 'XLI', 'XLP', 'XLU', 'XLB', 'SMH']


def bars(sym):
    b = pd.read_parquet(ROOT / 'etf1' / f'{sym}.parquet')
    b['et'] = b['t'].dt.tz_convert('America/New_York')
    b['date'] = b['et'].dt.date
    b['m'] = b['et'].dt.hour * 60 + b['et'].dt.minute - 570
    b = b[(b['m'] >= 0) & (b['m'] < 390)]
    piv = {k: b.pivot_table(index='date', columns='m', values=k) for k in ('o', 'c', 'v', 'h', 'l')}
    for k in piv:
        piv[k] = piv[k].reindex(columns=range(390))
    piv['c'] = piv['c'].ffill(axis=1).bfill(axis=1)
    piv['o'] = piv['o'].fillna(piv['c'])
    piv['v'] = piv['v'].fillna(0)
    piv['h'] = piv['h'].fillna(piv['c']); piv['l'] = piv['l'].fillna(piv['c'])
    return piv


def cost(sym):
    return ((0.5 if sym in ('SPY', 'QQQ', 'IWM', 'DIA') else 1.5) + 1.0) / 1e4


def vwap_trend(p, cb):
    o, c, v, h, l = (p[k].to_numpy() for k in ('o', 'c', 'v', 'h', 'l'))
    tp = (h + l + c) / 3
    vw = np.cumsum(tp * v, 1) / np.maximum(np.cumsum(v, 1), 1)
    sig = np.sign(c - vw)            # decided on minute t close
    pos = np.zeros_like(sig); pos[:, 1:] = sig[:, :-1]   # held from t+1 open
    pos[:, :1] = 0
    # returns: from open of t to open of t+1 approximated by o[t+1]/o[t]-1; last minute to close
    nxt = np.concatenate([o[:, 1:], c[:, -1:]], 1)
    r = pos * (nxt / o - 1)
    flips = np.abs(np.diff(np.concatenate([np.zeros((len(pos), 1)), pos, np.zeros((len(pos), 1))], 1), axis=1)).sum(1)
    return r.sum(1) - flips * cb, flips


def overnight(p, cb):
    c = p['c'].to_numpy()[:, -1]; o = p['o'].to_numpy()[:, 0]
    r = o[1:] / c[:-1] - 1 - 2 * cb
    return np.concatenate([[np.nan], r])


def hh_season(p, cb, lookback=20):
    o = p['o'].to_numpy(); c = p['c'].to_numpy()
    hh = np.stack([c[:, min(k * 30 + 29, 389)] / o[:, k * 30] - 1 for k in range(13)], 1)
    out = np.full(len(hh), np.nan)
    for d in range(lookback, len(hh)):
        s = np.sign(hh[d - lookback:d].mean(0))
        out[d] = (s * hh[d]).sum() - np.abs(s).sum() * 2 * cb
    return out


if __name__ == '__main__':
    rows = []
    for sym in ETFS:
        p = bars(sym); cb = cost(sym)
        dates = np.array(p['c'].index)
        dev = dates <= DEV_END
        for name, fn in (('vwap_trend', lambda: vwap_trend(p, cb)[0]), ('overnight', lambda: overnight(p, cb)),
                         ('hh_season', lambda: hh_season(p, cb))):
            r = fn()
            for per, m in (('dev', dev), ('test', ~dev)):
                x = r[m]; x = x[~np.isnan(x)]
                rows.append(dict(strategy=name, sym=sym, period=per, days=len(x), bps_day=x.mean() * 1e4,
                                 t=x.mean() / x.std() * np.sqrt(len(x)), pos_days=(x > 0).mean(),
                                 gross_hint=None))
    R = pd.DataFrame(rows)
    R.to_parquet(ROOT / 'published.parquet')
    pd.set_option('display.width', 200)
    print(R.pivot_table(index=['strategy', 'sym'], columns='period', values=['bps_day', 't']).round(2).to_string())
