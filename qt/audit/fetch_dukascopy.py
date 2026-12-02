"""Free 1-minute BID and ASK candles from Dukascopy's public datafeed (no account), RTH 09:30-16:00 ET only.
Instruments (CFDs, NOT CME futures): USA500IDXUSD (S&P 500 index), USATECHIDXUSD (Nasdaq 100), XAUUSD (spot gold).
File format: LZMA, big-endian records of 6 x int32/float: sec offset, open, close, low, high (price*1000), volume.
Output: data/duka/<INST>/<YYYY-MM>.parquet with columns t (UTC), bo bh bl bc ao ah al ac."""
from __future__ import annotations
import lzma
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
import requests

INSTR = ['USA500IDXUSD', 'USATECHIDXUSD', 'XAUUSD']
OUT = Path('data/duka')
URL = 'https://datafeed.dukascopy.com/datafeed/{i}/{y}/{m:02d}/{d:02d}/{s}_candles_min_1.bi5'
_tl = threading.local()
_gate = threading.Lock()
_next = [0.0]
GAP = float(__import__('os').environ.get('DUKA_GAP', '1.0'))   # seconds between requests (Dukascopy throttles hard)


def _get(url):
    if not hasattr(_tl, 's'):
        _tl.s = requests.Session()
    for k in range(40):
        with _gate:
            w = _next[0] - time.monotonic()
            if w > 0:
                time.sleep(w)
            _next[0] = time.monotonic() + GAP
        try:
            r = _tl.s.get(url, timeout=30)
        except Exception:
            time.sleep(min(600, 30 * (k + 1))); continue
        if r.status_code == 200:
            return r.content
        if r.status_code == 404:
            return b''
        time.sleep(min(600, 60 * (k + 1)))   # 429 / ban: back off, up to 10 min, keep trying for hours
    raise RuntimeError(url)


def _dec(b):
    if not b:
        return None
    raw = lzma.decompress(b)
    a = np.frombuffer(raw, dtype='>i4').reshape(-1, 6)
    return a[:, 0].astype(int), a[:, 1:5].astype(float) / 1000.0   # o, c, l, h


def day(inst, D):
    out = {}
    for side in ('BID', 'ASK'):
        r = _dec(_get(URL.format(i=inst, y=D.year, m=D.month - 1, d=D.day, s=side)))
        if r is None:
            return None
        out[side] = r
    sec, b = out['BID']
    _, a = out['ASK']
    t = pd.Timestamp(D, tz='UTC') + pd.to_timedelta(sec, unit='s')
    df = pd.DataFrame({'t': t, 'bo': b[:, 0], 'bh': b[:, 3], 'bl': b[:, 2], 'bc': b[:, 1],
                       'ao': a[:, 0], 'ah': a[:, 3], 'al': a[:, 2], 'ac': a[:, 1]})
    et = df['t'].dt.tz_convert('America/New_York')
    m = et.dt.hour * 60 + et.dt.minute
    return df[(m >= 570) & (m < 960)]


def year(inst, y, mo):
    p = OUT / inst / f'{y}-{mo:02d}.parquet'
    if p.exists():
        return inst, y, mo, -1
    end = (pd.Timestamp(f'{y}-{mo:02d}-01') + pd.offsets.MonthEnd(0))
    days = pd.bdate_range(f'{y}-{mo:02d}-01', min(end, pd.Timestamp('2026-11-30')))
    parts = [x for x in (day(inst, D.date()) for D in days) if x is not None and len(x)]
    if not parts:
        return inst, y, mo, 0
    df = pd.concat(parts, ignore_index=True)
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p)
    return inst, y, mo, len(df)


if __name__ == '__main__':
    years = [int(x) for x in sys.argv[1:]] or list(range(2017, 2027))
    jobs = [(i, y, mo) for y in years for mo in range(1, 13) for i in INSTR]
    with ThreadPoolExecutor(1) as ex:
        for r in ex.map(lambda a: year(*a), jobs):
            print(*r, flush=True)
