"""Shadow ledger for the ICT sweep study: replays a date range bar by bar with the frozen engine and records every
signal, every rejected signal (with the reason), and every simulated entry / exit / cost / outcome. Read-only: no
broker connection, never imported by the Combine bot.

    python -m qt.ictsweep.shadow 2026-12-01 2026-12-18 [--fetch]

--fetch refreshes QQQ 1-minute bars from Alpaca first (free SIP feed, 15-minute delay), so running it after the close
gives that day's forward record. Output: data/ictsweep/shadow/ledger_<a>_<b>.csv and summary json.
Only strategies that pass the holdout qualify for forward shadow (PROTOCOL.md); none did on 2026-12-19, so the
default list is the five frozen configurations, labelled NOT QUALIFIED, kept for evidence only."""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from . import engine as E
from . import run as RN
from . import sim as S

# found after the holdout was opened (report section "one weak pattern"): logged for evidence only, not qualified
EXPLORATORY = dict(tf=5, model='M7 full confluence', sess='NY all', xi=S.EXITS.index((0, 2.0, 0)))
WHY = {1: 'stop', 2: 'target', 3: 'time/session exit', 4: 'end of data'}


def ledger(a, b, cfgs=None):
    cfgs = cfgs or (json.loads((RN.OUT / 'selection.json').read_text())['frozen'] + [EXPLORATORY])
    rows = []
    B = RN.load_B()
    for ci, c in enumerate(cfgs):
        X, R = RN.load(c['tf'])
        bt, need = RN.MODELS[c['model']]
        sa, sb = RN.SESS[c['sess']]
        xi = c['xi']
        d = X['date']
        m = (d >= a) & (d <= b) & (X['base'] == bt)
        Y = X[m]
        ins = (Y['emin'] >= sa) & (Y['emin'] < sb)
        htf_ok = (Y['htf'] > 0) | (not need)
        tgt_ok = np.isfinite(R['usd'][Y.index, xi])
        sel = np.zeros(len(X), bool); sel[Y.index[ins & htf_ok & tgt_ok]] = True
        keep = S.one_position(X['eidx'].to_numpy(), R['xidx'][:, xi], sel)
        for i, r in Y.iterrows():
            if not ins[i]:
                why = 'rejected: outside session'
            elif not htf_ok[i]:
                why = 'rejected: no HTF FVG context'
            elif not np.isfinite(R['usd'][i, xi]):
                why = 'rejected: no opposing liquidity >= 1R'
            elif not keep[i]:
                why = 'rejected: position already open'
            else:
                why = 'TRADE'
            e = int(r['eidx'])
            row = dict(cfg=f'F{ci + 1}', config=f"{c['model']} | {c['tf']}m | {c['sess']} | {S.exit_name(xi)}",
                       date=r['date'].date(), signal_time=_t(B, int(r['sig1'])), side='long' if r['dir'] == 1 else 'short',
                       swept_level=round(abs(r['lvl']), 2),
                       level_type='+'.join(n for bit, n in E.LEVEL_NAMES.items() if r['ltyp'] & bit),
                       htf_fvg=int(r['htf']), decision=why)
            if why == 'TRADE':
                x = int(R['xidx'][i, xi])
                row.update(entry_time=_t(B, e), entry_px_qqq=round(float(B['o'][e]), 3), exit_time=_t(B, x),
                           exit_reason=WHY.get(int(R['why'][i, xi]), '?'), risk_usd=round(float(R['risk'][i, xi]), 2),
                           costs_usd=S.COMM, pnl_usd=round(float(R['usd'][i, xi]), 2), R=round(float(R['R'][i, xi]), 2))
            rows.append(row)
    L = pd.DataFrame(rows)
    out = RN.OUT / 'shadow'; out.mkdir(parents=True, exist_ok=True)
    L.to_csv(out / f'ledger_{a}_{b}.csv', index=False)
    T = L[L['decision'] == 'TRADE']
    summ = dict(period=[a, b], signals=int(len(L)), trades=int(len(T)),
                rejected=L['decision'].value_counts().to_dict(),
                by_cfg=T.groupby('cfg')['pnl_usd'].agg(['count', 'sum']).round(2).to_dict('index') if len(T) else {})
    (out / f'summary_{a}_{b}.json').write_text(json.dumps(summ, indent=1, default=str))
    return L, summ


def _t(B, i):
    return str(pd.Timestamp(B['t'][i]).tz_localize('UTC').tz_convert(E.TZ).strftime('%Y-%m-%d %H:%M')) \
        if pd.Timestamp(B['t'][i]).tzinfo is None else str(pd.Timestamp(B['t'][i]).tz_convert(E.TZ).strftime('%Y-%m-%d %H:%M'))


if __name__ == '__main__':
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--fetch' in sys.argv:
        from . import fetch
        fetch.main(pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d'))
        RN.build()
    L, s = ledger(args[0], args[1])
    print(json.dumps(s, indent=1, default=str))
