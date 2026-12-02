"""Frozen-parameter validation (protocol qt/audit/PROTOCOL.md).
  python -m qt.audit.validate etf <min1 dir> <start> <end> SYM...     Alpaca SIP 1-min, ETF cost models
  python -m qt.audit.validate duka <start> <end>                     Dukascopy bid/ask, futures micro costs
Writes data/audit/trades_<tag>.parquet and prints the score tables."""
from __future__ import annotations
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade import crt_orb as B
from qt.audit.run import run_day
from qt.audit.execution import BotModel, FutModel, QuoteModel
from qt.audit.score import score, table

OUT = Path('data/audit')
IDX = B.IDX
MEGA = B.MEGA
COST_JSON = OUT / 'etf_costs.json'      # written from the quote audit BEFORE validation


def etf_days(root, sym):
    """Reuse the bot's own day builder (forward fill of missing minutes, prior-day RTH ATR14)."""
    B.ROOT = Path(root).parent if Path(root).name == 'min1' else _shim(root)
    return B.load_days(sym)


def _shim(root):
    p = Path('data/audit/shim') / Path(root).name
    p.mkdir(parents=True, exist_ok=True)
    if not (p / 'min1').exists():
        (p / 'min1').symlink_to(Path(root).resolve())
    return p


def run_etf(root, start, end, syms):
    costs = json.loads(COST_JSON.read_text())
    rows = []
    for s in syms:
        if not (Path(root) / f'{s}.parquet').exists():
            continue
        c = costs.get(s, costs['default'])
        real = FutModel(0.01, slip_ticks=c['stop_slip_ticks'], through_ticks=1, name='real')
        for d, A, atr in etf_days(root, s):
            if not (pd.Timestamp(start).date() <= d <= pd.Timestamp(end).date()):
                continue
            o, h, l, cl = A[:, 0], A[:, 1], A[:, 2], A[:, 3]
            half = c['half_spread']
            qb, qa = np.r_[o[0], cl] - half, np.r_[o[0], cl] + half     # quote at start of minute j = prev close +- half spread
            qb, qa = qb[:len(o) + 1], qa[:len(o) + 1]
            day = dict(sym=s, date=d, o=o, h=h, l=l, c=cl, atr=atr)
            for r in run_day(day, BotModel()):
                hs = B.half_spread_bps(s)
                r['model'] = 'bot'; r['cost_pts'] = (2 * (hs + 2.0) + 0.3) * 1e-4 * r['entry']
                rows.append(r)
            day.update(qb=qb, qa=qa)
            for r in run_day(day, real):
                r['model'] = 'real'; r['cost_pts'] = 0.3e-4 * r['entry'] + c.get('extra_pts', 0.0)   # SEC/TAF; spread+slip are in the prices
                rows.append(r)
    return pd.DataFrame(rows)


DUKA = {  # instrument: (micro equivalent, tick, $ per point per micro, commission $/side)
    'USA500IDXUSD': ('MES', 0.25, 5.0, 0.62),
    'USATECHIDXUSD': ('MNQ', 0.25, 2.0, 0.62),
    'XAUUSD': ('MGC', 0.10, 10.0, 0.62),
}


def duka_days(inst, start, end):
    fs = sorted((Path('data/duka') / inst).glob('*.parquet'))
    df = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True).drop_duplicates('t').sort_values('t')
    et = df['t'].dt.tz_convert('America/New_York')
    df['date'] = et.dt.date
    df['m'] = (et.dt.hour * 60 + et.dt.minute - 570).astype(int)
    out = []
    cols = ['bo', 'bh', 'bl', 'bc', 'ao', 'ah', 'al', 'ac']
    for d, g in df.groupby('date'):
        if len(g) < 300 or g['m'].max() < 389:
            continue
        M = np.full((390, 8), np.nan)
        M[g['m'].to_numpy()] = g[cols].to_numpy(float)
        M = pd.DataFrame(M).ffill().bfill().to_numpy()
        q = {k: M[:, i].copy() for i, k in enumerate(cols)}
        mid = {k: (q['b' + k] + q['a' + k]) / 2 for k in 'ohlc'}
        out.append((d, mid, q))
    D = pd.DataFrame([(d, m['h'].max(), m['l'].min(), m['c'][-1]) for d, m, _ in out], columns=['d', 'h', 'l', 'c'])
    pc = D['c'].shift(1)
    tr = np.maximum(D['h'] - D['l'], np.maximum((D['h'] - pc).abs(), (D['l'] - pc).abs()))
    atr = tr.rolling(14, min_periods=14).mean().shift(1).to_numpy()
    s, e = pd.Timestamp(start).date(), pd.Timestamp(end).date()
    return [(d, m, q, a) for (d, m, q), a in zip(out, atr) if np.isfinite(a) and s <= d <= e]


def run_duka(start, end):
    rows = []
    for inst, (micro, tick, pv, comm) in DUKA.items():
        if not (Path('data/duka') / inst).exists():
            continue
        model = QuoteModel(tick, slip_ticks=1, through_ticks=1)
        for d, m, q, atr in duka_days(inst, start, end):
            day = dict(sym=micro, date=d, o=m['o'], h=m['h'], l=m['l'], c=m['c'], atr=atr, q=q)
            for r in run_day(day, model):
                r['model'] = 'duka'; r['cost_pts'] = 2 * comm / pv
                r['pv'] = pv
                rows.append(r)
    return pd.DataFrame(rows)


def report(T, tag):
    OUT.mkdir(parents=True, exist_ok=True)
    T.drop(columns=['info'], errors='ignore').to_parquet(OUT / f'trades_{tag}.parquet')
    res = {}
    for mdl, g in T.groupby('model'):
        days = sorted(g['date'].unique()) if mdl == 'duka' else None
        alld = sorted(T['date'].unique())
        r = score(g, alld)
        res[mdl] = r
        pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
        print(f'\n== {tag} / {mdl} ==')
        print(table(r).to_string())
    (OUT / f'scores_{tag}.json').write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == '__main__':
    kind = sys.argv[1]
    if kind == 'etf':
        root, start, end, syms = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
        T = run_etf(root, start, end, syms)
        report(T, f"etf_{'-'.join(syms) if len(syms) <= 3 else 'univ'}_{start[:4]}_{end[:4]}")
    else:
        start, end = sys.argv[2], sys.argv[3]
        report(run_duka(start, end), f'duka_{start[:4]}_{end[:4]}')
