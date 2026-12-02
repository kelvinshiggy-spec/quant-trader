"""Before-vs-after table in today's terms (1 MNQ at today's daily sigma, 2017-2026 history, overlapping starts)."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate, USD, COMM
from qt.master.engine import run
from qt.master.risk import arrays
from qt.master.validate import normalized, today_arrays, summarize, run_challenges, block_boot, HZ, TOPSTEP
from qt.master.champion import trade_log, CHAMPION


def as_engine(S):
    S = S.copy(); S['date'] = pd.to_datetime(S['date'])
    S['usd'] = S['pnl'] * USD - COMM * S['legs']
    S['usd_worst'] = np.minimum(S['worst'], S['pnl']) * USD - COMM * S['legs']
    S['usd_best'] = np.maximum(S['best'], S['pnl']) * USD - COMM * S['legs']
    return S


if __name__ == '__main__':
    D = load('QQQ')
    orig = as_engine(simulate(D, dict(stop_k=0.0, tgt_k=0.0, max_ent=0, volf=False, confirm=0)))
    champ = run('QQQ')
    _, _, _, U = arrays(champ); sigma = float(U[-1])
    T0 = trade_log(D, dict(stop_k=0.0, tgt_k=0.0, max_ent=0, volf=False, confirm=0)); T1 = pd.read_parquet('data/fl/champion_trades.parquet')
    rows = []
    for lab, S, T, size, cush in (('Before: original Noise Area, Topstep 50K, withdraw all', orig, T0, 50, 0.0),
                                  ('Champion exits, Topstep 50K, withdraw all', champ, T1, 50, 0.0),
                                  ('After: champion, Topstep 150K, keep $4,500 cushion', champ, T1, 150, 1.0)):
        z, w, b, d = normalized(S)
        P, W, B, n = today_arrays(z, w, b, sigma, size, 0.15 if size == 150 else 0.2)
        x = pd.Series(P)
        eq = x.cumsum(); dd = float((eq - eq.cummax()).min())
        h = summarize(P, W, B, size, cush, np.arange(0, len(P) - 20), len(P))
        rng = np.random.default_rng(11); prs = []
        for k in range(200):
            zb, wb, bb = block_boot(z, w, b, 1500, rng)
            Pb, Wb, Bb, _ = today_arrays(zb, wb, bb, sigma, size, 0.15 if size == 150 else 0.2)
            st = np.array([r[0] for r in run_challenges(Pb, Wb, Bb, size, rng.integers(0, 1500 - HZ, 50), 1500)])
            prs.append((st == 1).mean())
        rows.append({'configuration': lab, 'trade_win_rate': round(float((T['usd'] > 0).mean()), 3),
                     'net_per_year_1MNQ_today': round(float(x.mean() * 252)), 'avg_day': round(float(x.mean()), 1),
                     'avg_week': round(float(x.mean() * 5), 1), 'profit_factor': round(float(x[x > 0].sum() / -x[x < 0].sum()), 2),
                     'sharpe': round(float(x.mean() / x.std() * np.sqrt(252)), 2), 'max_dd_1MNQ_today': round(dd),
                     'pass_rate_history': round(h['pass_rate'], 3), 'pass_boot_mean': round(float(np.mean(prs)), 3),
                     'pass_boot_90ci': [round(float(np.quantile(prs, .05)), 3), round(float(np.quantile(prs, .95)), 3)],
                     'breach_rate': round(h['fail'], 3), 'timeout_rate': round(h['timeout'], 3), 'median_days_to_pass': h['med_days_pass'],
                     'funded_surv_30_60_90_120_180': [round(h.get(f'surv{m}') or 0, 3) for m in (30, 60, 90, 120, 180)],
                     'payouts_per_pass_180d': round(h.get('payout_per_pass', 0)), 'fees_per_attempt': round(h['fees']),
                     'net_ev_per_attempt': round(h.get('ev_per_attempt', 0))})
        print(rows[-1], flush=True)
    json.dump(rows, open('data/fl/before_after.json', 'w'), indent=1)
    T1.to_csv('/mnt/project-files/quant-trader/master-2026-12-02/champion_trade_log_2016_2026.csv', index=False)
