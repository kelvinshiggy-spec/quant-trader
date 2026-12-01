import sys, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, '.')
from qt.daytrade.fetch import assets, get_bars, ROOT
syms = sorted({a['symbol'] for a in assets() if '.' not in a['symbol'] and '/' not in a['symbol']})
out = ROOT / 'daily'; out.mkdir(parents=True, exist_ok=True)
chunks = [syms[i:i+200] for i in range(0, len(syms), 200)]
def job(i):
    p = out / f'{i:03d}.parquet'
    if p.exists(): return i
    df = get_bars(chunks[i], '1Day', sys.argv[1] if len(sys.argv)>1 else '2023-11-01T00:00:00Z', '2026-11-30T23:59:00Z')
    df.to_parquet(p); return i
with ThreadPoolExecutor(4) as ex:
    for i in ex.map(job, range(len(chunks))):
        print(i, flush=True)
