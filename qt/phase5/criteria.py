"""Phase 5 section 10: objective thresholds for continue / investigate / pause / expand, from the simulated trade
distribution (1 MNQ at today's contract value). Recomputed from real futures when the QuantConnect export exists.

python -m qt.phase5.criteria TAG ROOT   -> data/phase5/criteria_TAG_ROOT.json"""
from __future__ import annotations

import json
import sys

import numpy as np

from qt.phase5 import sims as SM
from qt.phase5.analyze import OUT


def main(tag, root, scen='baseline', reps=20000, seed=5):
    X = SM.stream(tag, root, scen)
    import datetime as dt
    X = X[X['date'] >= dt.date(2019, 1, 1)]                     # recent regime (2019+) only
    u = X['pnl'].to_numpy()
    rng = np.random.default_rng(seed)
    out = dict(source=f'{tag}/{root}/{scen} trades 2019+', n_trades=int(len(u)), mean=round(float(u.mean()), 2))
    for n in (20, 40, 100):
        # block resampling of consecutive trades (keeps streaks), block 10
        sums, dds = [], []
        for _ in range(reps // 4):
            idx = np.concatenate([np.arange(s, s + 10) % len(u) for s in rng.integers(0, len(u), n // 10 + 1)])[:n]
            x = u[idx]; eq = np.cumsum(x)
            sums.append(x.sum()); dds.append((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
        sums = np.array(sums); dds = np.array(dds)
        out[f'{n}_trades'] = dict(sum_p5=round(float(np.percentile(sums, 5)), 0), sum_p10=round(float(np.percentile(sums, 10)), 0),
                                  sum_p50=round(float(np.percentile(sums, 50)), 0),
                                  maxdd_p95=round(float(np.percentile(dds, 95)), 0), maxdd_p99=round(float(np.percentile(dds, 99)), 0),
                                  p_sum_negative=round(float((sums < 0).mean()), 3))
    streak = []
    for _ in range(2000):
        x = u[rng.integers(0, len(u), 100)] < 0
        b = c = 0
        for y in x:
            c = c + 1 if y else 0; b = max(b, c)
        streak.append(b)
    out['consec_losses_100_trades_p99'] = int(np.percentile(streak, 99))
    (OUT / f'criteria_{tag}_{root}.json').write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
