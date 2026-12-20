"""T5 combination rules for two independent signal engines on the same instrument group (one position at a time,
no opposite positions, no stacking). Each engine's trades come from its own standalone run; the merge decides which
trades the shared account actually takes.

Modes
  noise_pri  ORB only while Noise is flat; a Noise entry pre-empts an open ORB trade
  first      whichever is in position keeps it; the other engine's signals are skipped until flat
  orb_pri    Noise only while ORB is flat; an ORB entry pre-empts an open Noise trade
  noise_only / orb_only
Pre-emption: opposite direction -> the open trade is closed at the pre-empting fill (exit half spread paid) and the new
trade opens; same direction -> hand-over (the position is kept and re-bracketed: the open trade's P&L is booked at the
hand-over price with no exit cost, and the new trade's entry cost and one commission are refunded).
Approximation (conservative for the pre-empted engine): a pre-empted engine does not re-enter until its own next
standalone trade."""
from __future__ import annotations

import numpy as np
import pandas as pd

from qt.masterbot import research as R


def _mae(D, i, side, e, a, b):
    if b <= a:
        return 0.0, 0.0
    lo = D['l'][i, a:b].min(); hi = D['h'][i, a:b].max()
    return (float(min(0.0, side * ((lo if side == 1 else hi) - e))), float(max(0.0, side * ((hi if side == 1 else lo) - e))))


def merge(N: pd.DataFrame, O: pd.DataFrame, D: dict, mode: str, sym: str = 'QQQ') -> pd.DataFrame:
    f = R.FUT[sym]; usd = f['ratio'] * f['usd_pt']; hs, tick, comm = R.cost(sym, 'futures')
    last = float(D['c'][-1, -1])
    cols = ['sess', 'date', 'side', 'eb', 'xb', 'entry', 'exit', 'risk', 'pnl', 'mae', 'mfe', 'why']
    if mode in ('noise_only', 'orb_only'):
        X = (N if mode == 'noise_only' else O).assign(strategy=mode.split('_')[0])
        return X.assign(handover=False, preempted=False)
    A = pd.concat([N[cols].assign(strategy='noise'), O[cols].assign(strategy='orb')], ignore_index=True)
    pri = {'noise_pri': 'noise', 'orb_pri': 'orb', 'first': None}[mode]
    A['k'] = (A['strategy'] != pri).astype(int) if pri else 0
    A = A.sort_values(['sess', 'eb', 'k']).reset_index(drop=True)
    rows = []
    for sess, g in A.groupby('sess', sort=True):
        cur = None
        for r in g.to_dict('records'):
            if cur is not None and cur['xb'] <= r['eb']:
                rows.append(cur); cur = None
            if cur is None:
                cur = dict(r, refund=0.0, handover=False, preempted=False); continue
            if pri is None or r['strategy'] != pri or cur['strategy'] == pri:
                continue                                    # blocked: skipped (logged as an opportunity elsewhere)
            t = int(r['eb'])
            # pre-emption price: the new trade's entry price before its own entry cost
            px = r['entry'] - r['side'] * hs if r['strategy'] == 'orb' else float(D['o'][sess, t])
            s = cur['side']
            ent_cost_in_fill = cur['strategy'] == 'orb'     # ORB fills include the entry half spread
            base = s * (px - cur['entry']) - (0.0 if ent_cost_in_fill else hs)
            if s == r['side']:
                cur.update(pnl=base, exit=px, xb=t, why=7, handover=True)
                r = dict(r, refund=(hs + 0.0), handover=True, preempted=False)
                r['pnl'] = r['pnl'] + hs                     # no new entry cost on a hand-over
                r['comm_refund'] = True
            else:
                cur.update(pnl=base - hs, exit=px, xb=t, why=6, preempted=True)
                r = dict(r, refund=0.0, handover=False, preempted=False)
            cur['mae'], cur['mfe'] = _mae(D, sess, s, cur['entry'], int(cur['eb']), t)
            rows.append(cur)
            cur = r
        if cur is not None:
            rows.append(cur)
    C = pd.DataFrame(rows)
    sc = last / C['entry']
    c_rt = np.where(C.get('comm_refund', pd.Series(False, index=C.index)).fillna(False).astype(bool), 0.0, comm)
    C['usd_now'] = C['pnl'] * usd * sc - c_rt
    C['risk_usd_now'] = C['risk'] * usd * sc + comm
    C['mae_usd_now'] = np.minimum(C['mae'], 0) * usd * sc - c_rt
    C['mfe_usd_now'] = np.maximum(C['mfe'], 0) * usd * sc - c_rt
    C['R_net'] = C['usd_now'] / C['risk_usd_now']
    C['hold_min'] = C['xb'] - C['eb']
    C['entry_min'] = C['eb']
    return C.drop(columns=['k', 'refund', 'comm_refund'], errors='ignore').sort_values(['sess', 'eb']).reset_index(drop=True)


def daily(X: pd.DataFrame, days, col='usd_now') -> pd.Series:
    d = X.groupby('date')[col].sum() if len(X) else pd.Series(dtype=float)
    return d.reindex(pd.to_datetime(pd.Series(days)).values, fill_value=0.0)
