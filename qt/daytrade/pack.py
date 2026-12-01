"""Pack scanner picks + 1-minute bars into dense (N, 390) float32 arrays for fast numba sweeps."""
from __future__ import annotations
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from .fetch import ROOT

UNI = {'all': 'picks.parquet', '200m': 'picks_200m.parquet', '1b': 'picks_1b.parquet'}


def _day(args):
    day, rows = args
    m = pd.read_parquet(ROOT / 'min1' / f'{day}.parquet')
    m['et'] = m['t'].dt.tz_convert('America/New_York')
    m['mi'] = m['et'].dt.hour * 60 + m['et'].dt.minute - 570
    m = m[(m['mi'] >= 0) & (m['mi'] < 390)]
    out = []
    for r in rows:
        b = m[m['symbol'] == r['symbol']]
        if len(b) < 300:
            continue
        arr = np.full((5, 390), np.nan, dtype=np.float32)
        idx = b['mi'].to_numpy()
        for k, col in enumerate('ohlcv'):
            arr[k, idx] = b[col].to_numpy()
        c = pd.Series(arr[3]).ffill().bfill().to_numpy()
        for k in range(3):
            arr[k] = np.where(np.isnan(arr[k]), c, arr[k])
        arr[3] = c
        arr[4] = np.nan_to_num(arr[4])
        out.append((r, arr))
    return out


def pack(uni):
    P = pd.read_parquet(ROOT / UNI[uni])
    pf = pd.read_parquet(ROOT / 'prefilter.parquet')[['symbol', 'date', 'prev_h', 'prev_l']]
    P = P.drop(columns=[c for c in ('prev_h', 'prev_l') if c in P.columns]).merge(pf, on=['symbol', 'date'], how='left')
    P['adv_d'] = P['prev_avgv14'] * P['prev_c']
    jobs = [(str(d), g.to_dict('records')) for d, g in P.groupby('date')]
    with ProcessPoolExecutor(4) as ex:
        res = [x for part in ex.map(_day, jobs, chunksize=8) for x in part]
    meta = pd.DataFrame([r for r, _ in res])
    X = np.stack([a for _, a in res])
    np.save(ROOT / f'pack_{uni}.npy', X)
    meta.to_parquet(ROOT / f'pack_{uni}_meta.parquet')
    return X.shape


if __name__ == '__main__':
    for u in sys.argv[1:]:
        print(u, pack(u), flush=True)
