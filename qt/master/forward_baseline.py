"""Pre-registered forward-test expectations for the frozen champion (written 2026-12-02, BEFORE any forward trade).

Source: the frozen champion's 2016-2026 trade log (data/fl/champion_trades.parquet, 2,554 trades, 1 MNQ, costs
included). Each trade's dollar P&L is scaled to today's price level (x today's QQQ / the trade's entry price) so
2017 trades are not understated. For each milestone (25, 50, 100 trades) we draw 20,000 iid resamples of that many
trades and record the 1st/5th/50th/95th percentiles of net P&L, win rate and profit factor, plus the worst
peak-to-trough drawdown. A forward result below the 5th percentile is a WARNING (review), below the 1st percentile
a FAIL (stop the sleeve and report). These bands test whether live trading behaves like the backtest; passing them
does NOT prove the edge (at ~$54/day mean and ~$646/day sd, proving the edge at t=2 needs ~570 trading days)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')

OUT = 'qt/core/config/forward_baseline.json'

if __name__ == '__main__':
    T = pd.read_parquet('data/fl/champion_trades.parquet')
    px_now = float(T['entry'].iloc[-60:].mean())
    x = (T['usd'] * px_now / T['entry']).to_numpy()
    rng = np.random.default_rng(20261202)
    out = {'generated': '2026-12-02', 'source': 'champion_trades.parquet (2,554 trades 2016-2026), scaled to QQQ ~%.0f' % px_now,
           'per_trade': {'mean': round(float(x.mean()), 2), 'sd': round(float(x.std()), 2),
                         'win_rate': round(float((x > 0).mean()), 3),
                         'avg_win': round(float(x[x > 0].mean()), 2), 'avg_loss': round(float(x[x < 0].mean()), 2),
                         'profit_factor': round(float(x[x > 0].sum() / -x[x < 0].sum()), 3)},
           'trades_per_session': round(len(T) / 2700, 3),   # 2,700 full RTH sessions in the sample
           'milestones': {}}
    for n in (25, 50, 100):
        S = x[rng.integers(0, len(x), (20000, n))]
        net = S.sum(1); wr = (S > 0).mean(1)
        pf = np.where((S < 0).any(1), np.clip(S, 0, None).sum(1) / np.maximum(-np.clip(S, None, 0).sum(1), 1e-9), 99)
        eq = S.cumsum(1); dd = (eq - np.maximum.accumulate(np.maximum(eq, 0), axis=1)).min(1)
        q = lambda a: {k: round(float(np.quantile(a, p)), 3) for k, p in (('p01', .01), ('p05', .05), ('p50', .5), ('p95', .95))}
        out['milestones'][str(n)] = {'net_usd': q(net), 'win_rate': q(wr), 'profit_factor': q(pf), 'max_dd_usd': q(dd),
                                     'prob_net_negative': round(float((net < 0).mean()), 3)}
    json.dump(out, open(OUT, 'w'), indent=1)
    print(json.dumps(out, indent=1))
