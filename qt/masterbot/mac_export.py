"""Converts the free 24-hour data on Kelvin's Mac into compact 5-minute parquet files for the global-session study
(cloud file staging from the Mac fails, so the files are sent from a Remote Control session).

  .venv/bin/python -m qt.masterbot.mac_export ~/Downloads/qt-data data-local/weekend/bars/yahoo out_dir

HistData 1-min (NSXUSD = Nasdaq-100 CFD, SPXUSD = S&P 500 CFD, XAUUSD, WTIUSD, EURUSD, GBPUSD, USDJPY):
timestamps are EST without DST (UTC-5) -> converted to UTC; resampled to 5-minute OHLC (float32).
Yahoo CME futures (actual exchange data, unofficial source): 1h (~2 years), 5m (~60 days), 1m (~30 days) copied as is."""
from __future__ import annotations
import gzip, shutil, sys
from pathlib import Path
import pandas as pd


def histdata(p: Path) -> pd.DataFrame:
    with gzip.open(p, 'rt') as f:
        first = f.readline()
    sep = ';' if ';' in first else ','
    df = pd.read_csv(p, sep=sep, header=None, skiprows=0 if first[:1].isdigit() else 1, names=['dt', 'o', 'h', 'l', 'c', 'v'])
    t = pd.to_datetime(df['dt'].astype(str).str.strip(), format='%Y%m%d %H%M%S', errors='coerce')
    df = df[t.notna()].copy(); df.index = (t[t.notna()] + pd.Timedelta(hours=5)).dt.tz_localize('UTC')
    r = df.resample('5min', label='left', closed='left').agg(dict(o='first', h='max', l='min', c='last'))
    r['n1m'] = df['c'].resample('5min', label='left', closed='left').count()
    r = r.dropna().astype(dict(o='float32', h='float32', l='float32', c='float32', n1m='int8'))
    return r.reset_index(names='t')


def main(src, ysrc, out):
    src, ysrc, out = Path(src).expanduser(), Path(ysrc).expanduser(), Path(out).expanduser()
    (out / 'hist5').mkdir(parents=True, exist_ok=True); (out / 'yahoo').mkdir(parents=True, exist_ok=True)
    for p in sorted(src.glob('histdata_*_1m.csv.gz')):
        sym = p.name.split('_')[1].upper()
        r = histdata(p)
        r.to_parquet(out / 'hist5' / f'{sym}.parquet', compression='zstd')
        print(sym, len(r), r['t'].min(), r['t'].max(), flush=True)
    for d in sorted(ysrc.iterdir()):
        for f in ('1h_all.parquet', '5m_all.parquet', '1m_all.parquet', '1d_all.parquet'):
            if (d / f).exists():
                (out / 'yahoo' / d.name).mkdir(exist_ok=True)
                shutil.copy(d / f, out / 'yahoo' / d.name / f)
    shutil.make_archive(str(out), 'zip', out)
    print('zip', str(out) + '.zip', Path(str(out) + '.zip').stat().st_size)


if __name__ == '__main__':
    main(*sys.argv[1:4])
