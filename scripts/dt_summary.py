"""Build qt/daytrade/research_summary.json (shown on the dashboard's Day trading tab) from research outputs."""
import sys, json
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from qt.daytrade.account import simulate, stats

A = pd.read_parquet(sys.argv[1] if len(sys.argv) > 1 else 'data/dt/recent_all.parquet')
meta = json.loads(open(sys.argv[2]).read()) if len(sys.argv) > 2 else {}
days = sorted(A['date'].unique())
rows = []
for v, g in A.groupby('setup'):
    D, _ = simulate(g, 50000)
    D = D.set_index('date').reindex(days, fill_value=0).reset_index().rename(columns={'index': 'date'})
    s = stats(D)
    w, l = g.ret[g.ret > 0], g.ret[g.ret < 0]
    rows.append(dict(name=v, trades=int(len(g)), win_rate=float((g.ret > 0).mean()), pf=float(w.sum() / -l.sum()),
                     avg_day=float(s['avg_day']), avg_week=float(s['avg_week']), pct_profit_days=float(s['pct_profit_days']),
                     max_dd=float(s['max_dd']), status='FAIL' if s['avg_day'] <= 0 or w.sum() / -l.sum() < 1.1 else 'candidate'))
rows.sort(key=lambda r: -r['pf'])
hours = [dict(bucket=f"{h}:00-{h}:59 ET", n=int(len(g)), bps=float(g.ret.mean() * 1e4)) for h, g in A.groupby('hour')]
A['liq'] = pd.cut(A.adv_d, [0, 5e7, 2e8, 1e9, 1e14], labels=['ADV < $50M', 'ADV $50-200M', 'ADV $200M-1B', 'ADV > $1B'])
liq = [dict(bucket=str(k), n=int(len(g)), bps=float(g.ret.mean() * 1e4)) for k, g in A.groupby('liq', observed=True)]
out = dict(reference_account=50000, account_label='$50k margin account, 0.5% risk/trade, max 10 positions',
           window=f"{days[0]} to {days[-1]} ({len(days)} trading days)", variants=rows, hours=hours, liquidity=liq,
           forward_start='2026-12-01', **meta)
open('qt/daytrade/research_summary.json', 'w').write(json.dumps(out, indent=1, default=str))
print(json.dumps({k: out[k] for k in ('window',)}), len(rows))
