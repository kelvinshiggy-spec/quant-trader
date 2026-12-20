"""Phase 5 section 5-6: what real MNQ evidence exists without QuantConnect.

python -m qt.phase5.real_check   -> data/phase5/real_check.json
* Real TopstepX MNQ 1-minute bars, Oct 27 - Dec 18 2026 (39 Noise trades replayed by the bot's own code on real
  bars; docs/complement/real_trades_*.csv), vs the QQQ proxy on the same sessions.
* Live Combine fills Dec 14-18 2026 (from the bot's daily reports / Combine thread; Dec 14 at 3 MNQ, then 1 MNQ)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from qt.phase4.noise_audit import stationary_bootstrap
from qt.phase5.analyze import OUT

LIVE = [  # date, contracts, live $ (net, as booked by Topstep), real-bar replay $ per MNQ, note
    ('2026-12-14', 3, -618.72, -202.74, 'trade 1 (3 MNQ)'),
    ('2026-12-14', 3, -390.60, -78.74, 'trade 2 (3 MNQ), closed by Topstep $1,000 daily-loss liquidation'),
    ('2026-12-16', 1, -105.74, -239.24, 'entry 15:30 ET'),
    ('2026-12-17', 1, 829.76, 815.76, 'entry 10:00 ET'),
    ('2026-12-18', 1, 303.26, 339.76, 'entry 11:30 ET'),
]


def main():
    R = pd.concat([pd.read_csv(f) for f in ('docs/complement/real_trades_oct27_nov06.csv',
                                            'docs/complement/real_trades_nov09_dec18.csv')]).drop_duplicates()
    u = R['usd'].to_numpy()
    m = stationary_bootstrap(u, 5, 4000, 7)
    g = json.load(open('data/phase4/gap_decomposition.json'))
    live = pd.DataFrame(LIVE, columns=['date', 'n', 'live', 'replay_per_mnq', 'note'])
    live['live_per_mnq'] = live['live'] / live['n']
    out = dict(real_bars=dict(trades=int(len(u)), net=round(float(u.sum()), 2), mean=round(float(u.mean()), 2),
                              win=round(float((u > 0).mean()), 3),
                              pf=round(float(u[u > 0].sum() / -u[u < 0].sum()), 3),
                              mean_ci90=[round(float(np.percentile(m, 5)), 2), round(float(np.percentile(m, 95)), 2)],
                              p_mean_le_0=round(float((m <= 0).mean()), 3),
                              first=str(R['date'].min()), last=str(R['date'].max())),
               gap=g,
               live=live.to_dict('records'),
               live_total=round(float(live['live'].sum()), 2),
               live_per_mnq_total=round(float(live['live_per_mnq'].sum()), 2),
               replay_per_mnq_total=round(float(live['replay_per_mnq'].sum()), 2),
               live_trades=int(len(live)))
    (OUT / 'real_check.json').write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v for k, v in out.items() if k != 'gap'}, indent=1, default=str))


if __name__ == '__main__':
    main()
