"""ORB shadow opportunity ledger (Dec 13 2026 verdict: ORB NO-GO for active trading, shadow only).

For EVERY session it records what the frozen ORB shadow config saw and would have done, whether or not it traded:
  status  TRADE | NO_BREAK (range never broken by 12:00 ET) | AGAINST_GAP (only broke against the gap direction) |
          VWAP_BLOCKED (broke in the gap direction but price was on the wrong side of VWAP) | NO_GAP | DATA
plus the opening range, gap direction, first break minute/side, and for a TRADE: entry minute (ET), side, entry,
stop, target, exit minute, exit reason, $ per MNQ (today's value), R, Noise's state at that minute (flat / same / opposite
direction) and what each combination rule would have done with it (taken / skipped / hand-over / pre-empted).
Nothing here places orders.  python -m qt.dual.shadow [from YYYY-MM-DD]"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qt.masterbot import data as MD
from qt.masterbot import research as R
from . import combine as C

OUT = Path('data/dual/shadow')
WHY = {0: 'signal', 1: 'stop', 2: 'target', 3: 'session close', 4: 'time exit', 5: 'break-even/trail', 6: 'pre-empted',
       7: 'hand-over'}


def _et(m):
    t = 9 * 60 + 30 + int(m)
    return f'{t // 60:02d}:{t % 60:02d}'


def status_rows(D, cfg) -> list[dict]:
    m = int(cfg['m']); last = int(cfg.get('last_entry', 150)); tick = R.FUT['QQQ']['tick'] / R.FUT['QQQ']['ratio']
    rows = []
    for i, d in enumerate(D['days']):
        r = dict(date=str(d), status='DATA')
        if not D['ok'][i]:
            rows.append(r); continue
        o, h, l, c, v, tp = (D[k][i] for k in ('o', 'h', 'l', 'c', 'v', 'tp'))
        orh, orl = h[:m].max(), l[:m].min()
        gap = np.sign(o[0] - D['prev_ref'][i])
        r.update(or_high=round(float(orh), 3), or_low=round(float(orl), 3), gap_dir=int(gap))
        cv = np.cumsum(v); vw = np.cumsum(tp * v) / np.maximum(cv, 1e-9)
        first = None; vwap_block = False
        for t in range(m, min(last, len(o) - 1) + 1):
            up = h[t] > orh + tick; dn = l[t] < orl - tick
            if not (up or dn) or (up and dn):
                continue
            s = 1 if up else -1
            if first is None:
                first = (t, s)
            if s == gap:
                vprev = vw[t - 1]
                if (s == 1 and c[t - 1] < vprev) or (s == -1 and c[t - 1] > vprev):
                    vwap_block = True; continue
                break
        if first is not None:
            r.update(first_break=_et(first[0]), first_break_side=int(first[1]))
        if gap == 0:
            r['status'] = 'NO_GAP'
        elif first is None:
            r['status'] = 'NO_BREAK'
        else:
            r['status'] = 'VWAP_BLOCKED' if vwap_block else 'AGAINST_GAP'     # overwritten below when a trade exists
        rows.append(r)
    return rows


def ledger(D, N, O, cfg, start=None) -> pd.DataFrame:
    rows = {r['date']: r for r in status_rows(D, cfg)}
    hs = R.cost('QQQ')[0]
    nb = {str(pd.Timestamp(d).date()): g for d, g in N.groupby('date')}
    merged = {m: C.merge(N, O, D, m) for m in ('noise_pri', 'first', 'orb_pri')}
    for t in O.itertuples():
        k = str(pd.Timestamp(t.date).date())
        r = rows.setdefault(k, dict(date=k))
        g = nb.get(k)
        ctx = 'flat'
        if g is not None:
            on = g[(g['eb'] <= t.eb) & (g['xb'] > t.eb)]
            if len(on):
                ctx = 'same direction' if int(on.iloc[0]['side']) == t.side else 'opposite direction'
        r.update(status='TRADE', entry_et=_et(t.eb), side='long' if t.side == 1 else 'short', entry=round(t.entry, 3),
                 stop=round(t.entry - t.side * t.risk, 3), target=round(t.entry + t.side * 3.0 * t.risk, 3),
                 exit_et=_et(t.xb), exit=round(t.exit, 3), exit_reason=WHY.get(int(t.why), str(t.why)),
                 usd_per_mnq=round(float(t.usd_now), 2), R=round(float(t.R_net), 3), noise_at_entry=ctx,
                 noise_trades_today=0 if g is None else int(len(g)),
                 noise_usd_today=0.0 if g is None else round(float(g['usd_now'].sum()), 2))
        for m, X in merged.items():
            x = X[(X['strategy'] == 'orb') & (X['date'] == t.date) & (X['eb'] == t.eb)]
            if not len(x):
                r[f'{m}_action'] = 'skipped (Noise in position)' if m != 'orb_pri' else 'skipped'
                r[f'{m}_usd'] = 0.0
            else:
                x = x.iloc[0]
                a = 'hand-over to Noise' if int(x['why']) == 7 else ('closed by Noise (opposite)' if int(x['why']) == 6 else 'taken')
                r[f'{m}_action'] = a; r[f'{m}_usd'] = round(float(x['usd_now']), 2)
    L = pd.DataFrame(list(rows.values())).sort_values('date')
    if start:
        L = L[L['date'] >= start]
    return L.reset_index(drop=True)


def summary(L: pd.DataFrame) -> dict:
    T = L[L['status'] == 'TRADE']
    return dict(sessions=int(len(L)), status_counts=L['status'].value_counts().to_dict(), trades=int(len(T)),
                wins=int((T['usd_per_mnq'] > 0).sum()) if len(T) else 0,
                net_usd_per_mnq=round(float(T['usd_per_mnq'].sum()), 2) if len(T) else 0.0,
                with_noise_same_direction=int((T['noise_at_entry'] == 'same direction').sum()) if len(T) else 0,
                with_noise_flat=int((T['noise_at_entry'] == 'flat').sum()) if len(T) else 0,
                combined_noise_priority_usd=round(float(T.get('noise_pri_usd', pd.Series(dtype=float)).sum()), 2) if len(T) else 0.0)


def update(D, N, O, cfg, start, db=None) -> dict:
    L = ledger(D, N, O, cfg, start)
    OUT.mkdir(parents=True, exist_ok=True)
    L.to_csv(OUT / 'orb_opportunities.csv', index=False)
    s = dict(updated=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), since=start, config=cfg,
             verdict='NO-GO for active trading (2026-12-13, qt/dual); shadow only, no orders', **summary(L),
             ledger=L.fillna('').to_dict('records')[-60:])
    (OUT / 'summary.json').write_text(json.dumps(s, indent=1, default=str))
    if db is not None:
        db.kv_set('dual_orb_shadow', s)
    return s


def engines(D, cfg):
    from qt.masterbot.orb_study import ENTRIES, one
    N = R.run_noise(D, 'QQQ')
    feat = MD.orb_features(D, cfg['m'])
    e = [k for k, v in ENTRIES.items() if v == cfg['entry']][0]
    O = one('QQQ', 'futures', cfg['m'], e, cfg['filter'], cfg['stop'], cfg['rr'], feat, D,
            first_only=cfg.get('first_only', 0), last_entry=cfg.get('last_entry', 150))
    return N, O


def main():
    from qt.masterbot import forward as F
    start = sys.argv[1] if len(sys.argv) > 1 else F.FWD_START
    cfg = F.orb_cfg()
    D = MD.rth('QQQ', F.bars(days_back=max(40, (dt.date.today() - dt.date.fromisoformat(start)).days + 40)))
    N, O = engines(D, cfg)
    s = update(D, N, O, cfg, start)
    print(json.dumps({k: v for k, v in s.items() if k != 'ledger'}, indent=1, default=str))
    print(pd.DataFrame(s['ledger']).to_string())


if __name__ == '__main__':
    main()
