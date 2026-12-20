"""Phase 4 section 10: forward-test reconciliation (research side; reads files, never touches the bot).

python -m qt.phase4.forward_log LIVE.csv [SIM.csv]  -> prints and writes data/phase4/forward_recon_<last date>.csv

LIVE.csv: one row per Combine trade, columns date, side (1/-1), entry_m (minutes after 09:30 ET), exit_m, usd (net $).
  Sources: the bot's data-local/topstep/decisions.csv (Mac) or the weekly real-MNQ pulls (docs/complement/real_trades_*).
SIM.csv: same columns for the simulated signal on the same days (default: QQQ-proxy Noise trades rebuilt from
  data/complement/trades/MNQ_N_noise.parquet). Real-MNQ-bar simulation is preferred when the weekly pull exists.
Flags (pre-agreed Dec 14: compare Fridays, flag > 25% worse):
  MISSED   simulated signal, no live trade           EXTRA   live trade, no simulated signal
  SIDE     opposite direction                        LATE    live entry > 2 minutes after the simulated entry
  EXIT     exit time differs by > 5 minutes          PNL     |live - sim| > max($50, 25% of |sim|)
Every week's output is appended to docs/phase4/FORWARD_LOG.md by hand or by the weekly report, never overwritten."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

OUT = Path('data/phase4')


def sim_default(dates) -> pd.DataFrame:
    X = pd.read_parquet('data/complement/trades/MNQ_N_noise.parquet')
    X['date'] = pd.to_datetime(X['date']).dt.date
    X = X[X['date'].isin(set(dates))]
    return pd.DataFrame(dict(date=X['date'], side=X['side'], entry_m=X['eb'], exit_m=X['xb'], usd=X['usd']))


def reconcile(live: pd.DataFrame, sim: pd.DataFrame) -> pd.DataFrame:
    live = live.copy(); sim = sim.copy()
    for d in (live, sim):
        d['date'] = pd.to_datetime(d['date']).dt.date
        d['k'] = d.groupby('date').cumcount()
    M = live.merge(sim, on=['date', 'k'], how='outer', suffixes=('_live', '_sim'))
    flags = []
    for _, r in M.iterrows():
        f = []
        if pd.isna(r['side_live']):
            f.append('MISSED')
        elif pd.isna(r['side_sim']):
            f.append('EXTRA')
        else:
            if r['side_live'] != r['side_sim']:
                f.append('SIDE')
            if r['entry_m_live'] - r['entry_m_sim'] > 2:
                f.append('LATE')
            if abs(r['exit_m_live'] - r['exit_m_sim']) > 5:
                f.append('EXIT')
            if abs(r['usd_live'] - r['usd_sim']) > max(50.0, 0.25 * abs(r['usd_sim'])):
                f.append('PNL')
        flags.append(' '.join(f) or 'ok')
    M['flags'] = flags
    return M.drop(columns='k').sort_values('date')


def summary(M) -> dict:
    both = M.dropna(subset=['usd_live', 'usd_sim'])
    return dict(live_trades=int(M['usd_live'].notna().sum()), sim_trades=int(M['usd_sim'].notna().sum()),
                matched=len(both), live_usd=round(float(M['usd_live'].sum()), 2),
                sim_usd=round(float(M['usd_sim'].sum()), 2),
                gap_per_matched=round(float((both['usd_live'] - both['usd_sim']).mean()), 2) if len(both) else None,
                flagged=int((M['flags'] != 'ok').sum()),
                worse_than_25pct=bool(M['usd_live'].sum() < M['usd_sim'].sum() - 0.25 * abs(M['usd_sim'].sum())))


if __name__ == '__main__':
    live = pd.read_csv(sys.argv[1])
    sim = pd.read_csv(sys.argv[2]) if len(sys.argv) > 2 else sim_default(pd.to_datetime(live['date']).dt.date.unique())
    M = reconcile(live, sim)
    OUT.mkdir(parents=True, exist_ok=True)
    M.to_csv(OUT / f'forward_recon_{M["date"].max()}.csv', index=False)
    print(M.to_string(index=False)); print(summary(M))
