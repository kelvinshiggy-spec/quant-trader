"""Fetch free Alpaca 1-minute bars for the ICT/ORB/order-flow study into data/ict/min1/<SYM>.parquet.

Stocks/ETFs: SIP, split-adjusted, 04:00-16:00 ET (pre-market kept for overnight/pre-market liquidity levels),
columns t (UTC), o h l c v n (trade count) vw (bar VWAP). Crypto: Alpaca US crypto venue, 24/7, 2021+.
Universe fixed 2026-12-06 before any result was seen (survivorship caveat: names chosen in 2026)."""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from qt.daytrade.fetch import LIM, _session, get_bars

OUT = Path('data/ict/min1')
FUT_PROXY = {'SPY': 'ES/MES', 'QQQ': 'NQ/MNQ', 'IWM': 'RTY/M2K', 'DIA': 'YM/MYM', 'GLD': 'GC/MGC',
             'SLV': 'SI/SIL', 'USO': 'CL/MCL', 'UNG': 'NG', 'TLT': 'ZB/ZN', 'FXE': '6E/M6E', 'FXY': '6J'}
SECTOR = ['XLK', 'XLF', 'XLE', 'SMH']
STOCKS = ['AAPL', 'MSFT', 'NVDA', 'AMZN', 'META', 'GOOGL', 'TSLA', 'AMD', 'AVGO', 'NFLX', 'JPM', 'BAC',
          'XOM', 'UNH', 'LLY', 'COST', 'WMT', 'ORCL', 'CRM', 'INTC', 'BA', 'MU']
EQUITY = list(FUT_PROXY) + SECTOR + STOCKS
CRYPTO = ['BTC/USD', 'ETH/USD', 'SOL/USD']
Y0, END = 2017, '2026-12-01'


def eq_job(sym):
    p = OUT / f'{sym}.parquet'
    if p.exists():
        return sym, -1
    parts = []
    for y in range(Y0, 2027):
        for a, b in (('01-01', '04-01'), ('04-01', '07-01'), ('07-01', '10-01'), ('10-01', '12-31')):
            end = f'{y}-{b}T00:00:00Z' if b != '12-31' else f'{y}-12-31T23:59:00Z'
            if f'{y}-{a}' >= END:
                continue
            for k in range(3):
                try:
                    parts.append(get_bars([sym], '1Min', f'{y}-{a}T08:00:00Z', min(end, END + 'T00:00:00Z')))
                    break
                except Exception as e:
                    print(sym, y, a, e, flush=True); time.sleep(10)
    parts = [x for x in parts if len(x)]
    if not parts:
        return sym, 0
    df = pd.concat(parts)
    et = df['t'].dt.tz_convert('America/New_York')
    m = et.dt.hour * 60 + et.dt.minute
    df = df[(m >= 240) & (m < 960)].drop_duplicates('t').sort_values('t').drop(columns='symbol')
    df.to_parquet(p)
    return sym, len(df)


def crypto_job(sym):
    p = OUT / f"{sym.replace('/', '')}.parquet"
    if p.exists():
        return sym, -1
    rows = []
    for y in range(2021, 2027):
        tok = None
        while True:
            prm = dict(symbols=sym, timeframe='1Min', start=f'{y}-01-01T00:00:00Z',
                       end=min(f'{y + 1}-01-01T00:00:00Z', END + 'T00:00:00Z'), limit=10000)
            if tok:
                prm['page_token'] = tok
            for att in range(8):
                LIM.wait()
                try:
                    r = _session().get('https://data.alpaca.markets/v1beta3/crypto/us/bars', params=prm, timeout=60)
                except Exception:
                    time.sleep(3 * (att + 1)); continue
                if r.status_code == 429 or r.status_code >= 500:
                    time.sleep(5 * (att + 1)); continue
                r.raise_for_status(); break
            js = r.json()
            for b in (js.get('bars') or {}).get(sym, []):
                rows.append((b['t'], b['o'], b['h'], b['l'], b['c'], b['v'], b.get('n', 0), b.get('vw', b['c'])))
            tok = js.get('next_page_token')
            if not tok:
                break
    df = pd.DataFrame(rows, columns=['t', 'o', 'h', 'l', 'c', 'v', 'n', 'vw'])
    df['t'] = pd.to_datetime(df['t'], utc=True)
    df = df.drop_duplicates('t').sort_values('t')
    df.to_parquet(p)
    return sym, len(df)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else 'all'
    with ThreadPoolExecutor(6) as ex:
        futs = []
        if which in ('all', 'crypto'):
            futs += [ex.submit(crypto_job, s) for s in CRYPTO]
        if which in ('all', 'equity'):
            futs += [ex.submit(eq_job, s) for s in EQUITY]
        for f in futs:
            print(*f.result(), flush=True)
