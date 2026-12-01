"""Daily forward test of the frozen day-trading rules (runs after the close; SIP data is final 15 min after it).

Same code path as the backtests: scanner -> picks -> ORB variants, setups, SPY/QQQ noise-area -> per-variant trades.
Results are appended to <QT_DT_ROOT>/forward/trades.parquet and summarised in forward/summary.json (per variant and
per simulated account size). No orders are sent: this scores the rules on days nobody has seen.
Usage: python -m qt.daytrade.forward [YYYY-MM-DD]
"""
from __future__ import annotations
import datetime as dt
import json
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .fetch import ROOT, assets, get_bars
from .scan_fetch import load_daily, prefilter
from .picks import load_open5, picks as make_picks
from .orb import orb_trades
from .setups import run_setups
from . import noise
from .account import simulate, stats

log = logging.getLogger("daytrade-forward")
FWD = ROOT / 'forward'
FIRST_FORWARD_DAY = dt.date(2026, 12, 1)
ORB_VARIANTS = {'orb5|stop=0.1': 0.10, 'orb5|stop=0.25': 0.25, 'orb5|stop=0.5': 0.50}
SIZES = (1000, 2500, 5000, 10000, 20000, 25000, 40000, 50000, 100000)


def _z(ts):
    return ts.isoformat().replace('+00:00', 'Z')


def _et(day, hm):
    return pd.Timestamp(f'{day} {hm}', tz='America/New_York').tz_convert('UTC')


def ensure_open5(day, syms):
    p = ROOT / 'open5' / f'{day}.parquet'
    p.parent.mkdir(parents=True, exist_ok=True)
    have = pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=['symbol'])
    need = sorted(set(syms) - set(have['symbol']))
    if not need:
        return
    s = _et(day, '09:30')
    parts = [get_bars(need[k:k + 400], '5Min', _z(s), _z(s + pd.Timedelta(minutes=4))) for k in range(0, len(need), 400)]
    pd.concat([have] + parts).drop_duplicates('symbol').to_parquet(p)


def ensure_min1(day, syms):
    p = ROOT / 'min1' / f'{day}.parquet'
    p.parent.mkdir(parents=True, exist_ok=True)
    have = pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=['symbol'])
    need = sorted(set(syms) - set(have['symbol']))
    if not need:
        return
    new = get_bars(need, '1Min', _z(_et(day, '09:30')), _z(_et(day, '16:00')))
    pd.concat([have, new]).to_parquet(p)


def bg5_day(day, P1, gaps=(0.07, 0.10)):
    from .pack import _day
    from .sweep import SPREAD, k_orb
    P1 = P1.copy()
    P1['adv_d'] = P1['prev_avgv14'] * P1['prev_c']
    res = _day((str(day), P1.to_dict('records')))
    if not res:
        return pd.DataFrame()
    meta = pd.DataFrame([r for r, _ in res])
    X = np.stack([a for _, a in res]).astype(np.float64)
    liq = pd.cut(meta['adv_d'], [0, 5e7, 2e8, 1e9, 1e14], labels=['<50M', '50-200M', '200M-1B', '>1B']).astype(str)
    co = np.array([(SPREAD[(x, 0)] / 2 + 2.15) / 1e4 for x in liq])
    cd = np.array([(SPREAD[(x, 1)] / 2 + 2.15) / 1e4 for x in liq])
    out = []
    for g in gaps:
        keep = (meta['gap'].abs() >= g).to_numpy()
        if not keep.any():
            continue
        r = k_orb(X[keep], meta['prev_atr14'].to_numpy(np.float64)[keep], co[keep], cd[keep], 5, 0.5, 0.0, 120, 0, 389)
        m = meta[keep].reset_index(drop=True)
        for i in range(len(m)):
            if np.isnan(r[i, 0]):
                continue
            et = pd.Timestamp(f'{day} 09:30', tz='America/New_York').tz_convert('UTC') + pd.Timedelta(minutes=int(r[i, 2]))
            out.append(dict(setup=f'biggap|gap={g}', date=day, symbol=m.loc[i, 'symbol'],
                            side=1 if X[keep][i, 3, 4] > X[keep][i, 0, 0] else -1, ret=float(r[i, 0]), risk=float(r[i, 1]),
                            r=float(r[i, 0] / r[i, 1]), entry_t=et, exit_t=pd.Timestamp(f'{day} 15:59', tz='America/New_York').tz_convert('UTC'),
                            hour=int(9 + (r[i, 2] + 30) // 60), adv_d=float(m.loc[i, 'adv_d']), price=float(X[keep][i, 0, int(r[i, 2])]), src='1b'))
    return pd.DataFrame(out)


def run_day(day: dt.date) -> dict:
    syms = sorted({a['symbol'] for a in assets() if '.' not in a['symbol'] and '/' not in a['symbol']})
    dd = ROOT / 'daily'
    dd.mkdir(parents=True, exist_ok=True)
    start = _et(day - dt.timedelta(days=45), '00:00')
    parts = [get_bars(syms[k:k + 200], '1Day', _z(start), _z(_et(day, '23:59'))) for k in range(0, len(syms), 200)]
    for f in dd.glob('*.parquet'):
        f.unlink()
    pd.concat(parts).to_parquet(dd / 'fwd.parquet')
    d = load_daily()
    sessions = sorted(d['date'].unique())
    if sessions[-1] != day:
        return {'day': str(day), 'status': 'no session'}
    pf = prefilter(d)
    today = pf[pf['date'] == day]
    hist = sessions[-15:]
    for x in hist:
        ensure_open5(x, today['symbol'])
    o5 = load_open5(hist)
    P = make_picks(pf=pf[pf['date'].isin(hist)], o5=o5)
    P = P[P['date'] == day].sort_values('relvol', ascending=False)
    for x in sessions[-16:-1]:
        ensure_min1(x, ['SPY', 'QQQ'])
    ensure_min1(day, list(P['symbol']) + ['SPY', 'QQQ'])
    T = [run_setups(P)]
    # Big-gap breakout (BG5, frozen 2026-12-01 sprint): $1B+ ADV scanner, |gap| >= 7% / 10%
    P1 = make_picks(pf=pf[pf['date'].isin(hist)], o5=o5, min_adv=1e9)
    P1 = P1[P1['date'] == day]
    if len(P1):
        ensure_min1(day, list(P1['symbol']))
        T.append(bg5_day(day, P1))
    for name, st in ORB_VARIANTS.items():
        t = orb_trades(P, n_min=5, stop_atr=st)
        if len(t):
            T.append(t.assign(setup=name))
    T = pd.concat([t for t in T if len(t)], ignore_index=True) if any(len(t) for t in T) else pd.DataFrame()
    nz = []
    for s in ('SPY', 'QQQ'):
        n = noise.run(s, days=[str(x) for x in sessions[-16:]])
        if len(n):
            nz.append(n.iloc[[-1]].assign(setup=f'noise|{s}'))
    FWD.mkdir(parents=True, exist_ok=True)
    tp = FWD / 'trades.parquet'
    old = pd.read_parquet(tp) if tp.exists() else pd.DataFrame()
    if len(old):
        old = old[old['date'].astype(str) != str(day)]
    keep = ['setup', 'date', 'symbol', 'side', 'ret', 'risk', 'r', 'entry_t', 'exit_t', 'hour', 'adv_d', 'price', 'src']
    allT = pd.concat([old, T[[c for c in keep if c in T.columns]]], ignore_index=True) if len(T) else old
    allT['date'] = allT['date'].astype(str)
    allT.to_parquet(tp)
    np_ = FWD / 'noise.parquet'
    oldn = pd.read_parquet(np_) if np_.exists() else pd.DataFrame()
    if nz:
        nzd = pd.concat(nz)
        nzd['date'] = nzd['date'].astype(str)
        if len(oldn):
            oldn = oldn[oldn['date'] != str(day)]
        pd.concat([oldn, nzd]).to_parquet(np_)
    summary = summarise(allT)
    summary['last_day'] = str(day)
    summary['picks'] = P[['symbol', 'relvol', 'gap', 'src']].round(3).to_dict('records')
    (FWD / 'summary.json').write_text(json.dumps(summary, default=str))
    return {'day': str(day), 'status': 'ok', 'picks': len(P), 'trades': int(len(T))}


def summarise(allT: pd.DataFrame) -> dict:
    out = {'variants': {}, 'generated': dt.datetime.utcnow().isoformat(timespec='seconds') + 'Z'}
    if allT.empty:
        return out
    allT = allT.copy()
    allT['date'] = pd.to_datetime(allT['date']).dt.date
    allT['entry_t'] = pd.to_datetime(allT['entry_t'], utc=True)
    allT['exit_t'] = pd.to_datetime(allT['exit_t'], utc=True)
    days = sorted(allT['date'].unique())
    for v, g in allT.groupby('setup'):
        w, l = g['ret'][g['ret'] > 0], g['ret'][g['ret'] < 0]
        acc = {}
        for eq in SIZES:
            D, _ = simulate(g, eq)
            D = D.set_index('date').reindex(days, fill_value=0).reset_index().rename(columns={'index': 'date'})
            acc[str(eq)] = {k: (None if isinstance(x, float) and not np.isfinite(x) else x)
                            for k, x in stats(D).items() if k != 'label'}
        out['variants'][v] = {'trades': int(len(g)), 'days': len(days), 'win_rate': float((g['ret'] > 0).mean()),
                              'mean_bps': float(g['ret'].mean() * 1e4),
                              'pf': float(w.sum() / -l.sum()) if len(l) else None, 'accounts': acc}
    return out


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    day = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.datetime.now(tz=dt.timezone.utc).astimezone(
        __import__('zoneinfo').ZoneInfo('America/New_York')).date()
    print(run_day(day))
