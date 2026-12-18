"""Read-only forward shadow for every qt/complement candidate (protocol section 5): no orders, no production change,
nothing on Kelvin's Mac. Pulls free Alpaca SIP 1-minute bars (ends >= 16 minutes ago), rebuilds the session matrices
with ~60 prior sessions of history (bands, ATR, NR flags), runs every family x variant on every market and records each
qualified opportunity in the window, including days when MNQ Noise does not trade.

python -m qt.complement.shadow 2026-12-14 [2026-12-18]
-> data/complement/shadow/ledger.csv (append/replace by date), summary.json; copy under /mnt/project-files if present."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow  # noqa: F401  (parquet engine in the main thread)

from qt.daytrade.fetch import get_bars
from qt.masterbot import data as MD
from . import data as CD
from . import strategies as ST

OUT = Path('data/complement/shadow')
SHARE = Path('/mnt/project-files/quant-trader/complement-2026-12-13/shadow')
MICROS = ['MNQ', 'MGC', 'MYM', 'MES', 'M2K', 'MCL', 'M6E', 'SIL', 'MBT']
UNIT = 438.3                     # $ risk of 1 unit (median MNQ Noise trade, data/complement/prop.json)


def fetch(proxy, start, end):
    if proxy == 'BTCUSD':
        import requests  # noqa: F401
        from qt.daytrade.fetch import LIM, _session
        rows, tok = [], None
        while True:
            prm = dict(symbols='BTC/USD', timeframe='1Min', start=f'{start}T00:00:00Z', end=f'{end}T23:59:00Z', limit=10000)
            if tok:
                prm['page_token'] = tok
            LIM.wait()
            r = _session().get('https://data.alpaca.markets/v1beta3/crypto/us/bars', params=prm, timeout=60)
            r.raise_for_status(); js = r.json()
            rows += [(b['t'], b['o'], b['h'], b['l'], b['c'], b['v']) for b in (js.get('bars') or {}).get('BTC/USD', [])]
            tok = js.get('next_page_token')
            if not tok:
                break
        df = pd.DataFrame(rows, columns=['t', 'o', 'h', 'l', 'c', 'v'])
        df['t'] = pd.to_datetime(df['t'], utc=True)
        return df
    df = get_bars([proxy], '1Min', f'{start}T08:00:00Z', f'{end}T23:59:00Z')
    et = df['t'].dt.tz_convert('America/New_York'); m = et.dt.hour * 60 + et.dt.minute
    return df[(m >= 240) & (m < 960)].drop(columns='symbol').drop_duplicates('t').sort_values('t')


def build(micro, start, end):
    sp = CD.SPEC[micro]
    hist0 = (pd.Timestamp(start) - pd.Timedelta(days=100)).strftime('%Y-%m-%d')
    df = fetch(sp['proxy'], hist0, end)
    if sp['proxy'] == 'BTCUSD':
        D = MD.session(df, 'America/New_York', '09:30', 390, bar=1, name='BTCUSD')
    else:
        D = MD.rth(sp['proxy'], df=df)
    return CD.normalize(D, micro)


def run(start, end):
    OUT.mkdir(parents=True, exist_ok=True)
    rows, days_seen = [], {}
    for m in MICROS:
        try:
            N = build(m, start, end)
        except Exception as e:      # a data gap must not stop the other markets
            print('skip', m, e, flush=True); continue
        CD._C[m] = N
        win = (pd.to_datetime(pd.Series(N['days'])) >= pd.Timestamp(start)) & \
              (pd.to_datetime(pd.Series(N['days'])) <= pd.Timestamp(end))
        days_seen[m] = [str(d) for d, ok, w in zip(N['days'], N['ok'], win) if w]
        for fam in ST.families_for(m):
            if fam == 'P':          # pre-open drift needs the full premarket history file; rejected in phase 2
                continue
            for name in ST.VARIANTS[fam]:
                X = ST.run(m, fam, name)
                if len(X) == 0:
                    continue
                X = X[(pd.to_datetime(X['date']) >= pd.Timestamp(start)) & (pd.to_datetime(X['date']) <= pd.Timestamp(end))]
                for r in X.itertuples():
                    rows.append(dict(date=str(pd.Timestamp(r.date).date()), micro=m, family=fam, variant=name,
                                     side='long' if r.side > 0 else 'short',
                                     entry_et=f'{9 + (30 + r.eb) // 60:02d}:{(30 + r.eb) % 60:02d}',
                                     exit_et=f'{9 + (30 + r.xb) // 60:02d}:{(30 + r.xb) % 60:02d}',
                                     exit_reason={0: 'signal', 1: 'stop', 2: 'target', 3: 'close', 4: 'time'}[int(r.why)],
                                     usd_per_micro=round(float(r.usd), 2), risk_per_micro=round(float(r.risk_usd), 2),
                                     usd_per_unit=round(float(r.usd * UNIT / r.risk_usd), 2) if r.risk_usd > 0 else None,
                                     entry_min=int(r.eb), exit_min=int(r.xb)))
        CD._C.pop(m, None)
        print('shadow', m, flush=True)
    L = pd.DataFrame(rows)
    if len(L):
        nq = L[(L.micro == 'MNQ') & (L.family == 'N')]
        nd = set(nq['date'])
        L['noise_traded_today'] = L['date'].isin(nd)
        def in_noise(r):
            g = nq[nq['date'] == r['date']]
            return bool(((g['entry_min'] <= r['entry_min']) & (r['entry_min'] < g['exit_min'])).any())
        L['mnq_noise_in_position_at_entry'] = [in_noise(r) for r in L.to_dict('records')]
    p = OUT / 'ledger.csv'
    if p.exists():
        old = pd.read_csv(p)
        old = old[(old['date'] < start) | (old['date'] > end)]
        L = pd.concat([old, L], ignore_index=True).sort_values(['date', 'micro', 'family', 'entry_min'])
    L.to_csv(p, index=False)
    summary(L, days_seen)
    if SHARE.parent.exists():
        SHARE.mkdir(parents=True, exist_ok=True)
        for f in OUT.glob('*'):
            shutil.copy(f, SHARE / f.name)
    return L


def summary(L, days_seen):
    out = dict(generated=pd.Timestamp.now(tz='UTC').isoformat(), days=sorted({d for v in days_seen.values() for d in v}),
               by_candidate={})
    if len(L):
        for (m, fam, name), g in L.groupby(['micro', 'family', 'variant']):
            out['by_candidate'][f'{m} {fam} {name}'] = dict(
                trades=int(len(g)), wins=int((g['usd_per_micro'] > 0).sum()), usd_per_micro=round(float(g['usd_per_micro'].sum()), 2),
                usd_per_unit=round(float(g['usd_per_unit'].sum()), 2),
                on_noise_flat_days=int((~g['noise_traded_today']).sum()))
    (OUT / 'summary.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    a = sys.argv[1]; b = sys.argv[2] if len(sys.argv) > 2 else a
    L = run(a, b)
    print(L.groupby(['micro', 'family', 'variant'])['usd_per_micro'].agg(['count', 'sum']).to_string() if len(L) else 'no trades')
