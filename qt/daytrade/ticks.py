"""Tick-level checks with Alpaca SIP trades/quotes (free plan, history only).

resolve_entry_bar: inside the 1-minute bar where a breakout entry triggers, decide from the actual trade tape whether
the stop was hit AFTER the entry level traded (True), not hit (False), or unknown (None -> caller falls back).
spread_at: NBBO quoted spread (bps) at a timestamp.
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import requests
sys.path.insert(0, '.')
from qt.daytrade.fetch import ROOT, LIM, _session

TICKS = ROOT / 'ticks'


def _get(kind, sym, start, end, max_pages=3):
    out, tok = [], None
    for _ in range(max_pages):
        prm = {'symbols': sym, 'start': start, 'end': end, 'feed': 'sip', 'limit': 10000}
        if tok:
            prm['page_token'] = tok
        for a in range(6):
            LIM.wait()
            try:
                r = _session().get(f'https://data.alpaca.markets/v2/stocks/{kind}', params=prm, timeout=60)
            except requests.RequestException:
                continue
            if r.status_code == 200:
                break
        else:
            return None, False
        js = r.json()
        out += (js.get(kind) or {}).get(sym, [])
        tok = js.get('next_page_token')
        if not tok:
            return out, True
    return out, False


def minute_trades(sym, t0):
    TICKS.mkdir(parents=True, exist_ok=True)
    p = TICKS / f"{sym}_{t0.strftime('%Y%m%dT%H%M')}.parquet"
    if p.exists():
        return pd.read_parquet(p)
    rows, complete = _get('trades', sym, t0.isoformat().replace('+00:00', 'Z'),
                          (t0 + pd.Timedelta(seconds=59.999)).isoformat().replace('+00:00', 'Z'))
    if rows is None:
        return None
    df = pd.DataFrame([{'t': x['t'], 'p': x['p'], 's': x['s']} for x in rows])
    df.attrs['complete'] = complete
    df['complete'] = complete
    df.to_parquet(p)
    return df


def resolve_entry_bar(sym, t0, d, level, stop):
    df = minute_trades(sym, t0)
    if df is None or df.empty:
        return None
    p = df['p'].to_numpy()
    idx = (p >= level).nonzero()[0] if d == 1 else (p <= level).nonzero()[0]
    if len(idx) == 0:
        return None if not bool(df['complete'].iloc[0]) else False
    after = p[idx[0]:]
    hit = (after <= stop).any() if d == 1 else (after >= stop).any()
    if not hit and not bool(df['complete'].iloc[0]):
        return None
    return bool(hit)


def spread_at(sym, t):
    rows, _ = _get('quotes', sym, t.isoformat().replace('+00:00', 'Z'),
                   (t + pd.Timedelta(seconds=2)).isoformat().replace('+00:00', 'Z'), max_pages=1)
    if not rows:
        return None
    q = [x for x in rows if x['ap'] > 0 and x['bp'] > 0 and x['ap'] >= x['bp']]
    if not q:
        return None
    x = q[0]
    return (x['ap'] - x['bp']) / ((x['ap'] + x['bp']) / 2) * 1e4
