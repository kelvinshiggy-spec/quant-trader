"""Dashboard research summary from the full DEV/TEST evaluation (measured-spread costs, $50k account)."""
import sys, json
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from qt.daytrade.evaluate import spread_table, add_costs, DEV_END, TEST_START, OUT
from qt.daytrade.account import simulate, stats
meta = json.loads(open(sys.argv[1]).read())
sc = json.loads((OUT / 'scores.json').read_text())['results']
tab, nq = spread_table()
T = pd.concat([pd.read_parquet(f) for f in sorted(OUT.glob('trades_*.parquet'))], ignore_index=True)
T['date'] = pd.to_datetime(T['date']).dt.date
T = add_costs(T, tab)
T['key'] = T['universe'] + ':' + T['setup']
test = T[T['date'] >= TEST_START]
days = sorted(test['date'].unique())
ranked = sorted(sc.items(), key=lambda kv: -kv[1]['dev']['mean_bps_real'])
rows = []
for k, v in ranked[:8]:
    g = test[test['key'] == k].assign(ret=lambda x: x['ret_real'])
    D, _ = simulate(g, 50000)
    D = D.set_index('date').reindex(days, fill_value=0).reset_index().rename(columns={'index': 'date'})
    s = stats(D)
    w, l = g['ret'][g['ret'] > 0], g['ret'][g['ret'] < 0]
    rows.append(dict(name=k, trades=int(len(g)), win_rate=float((g['ret'] > 0).mean()), pf=float(w.sum() / -l.sum()),
                     avg_day=float(s['avg_day']), avg_week=float(s['avg_week']), pct_profit_days=float(s['pct_profit_days']),
                     max_dd=float(s['max_dd']), status=f"FAIL (2024-26: {v['dev']['mean_bps_real']:.1f} bps/trade)"))
A = test
hours = [dict(bucket=f"{h}:00-{h}:59 ET", n=int(len(g)), bps=float(g['ret_real'].mean() * 1e4)) for h, g in A.groupby('hour')]
A = A.assign(liq=pd.cut(A['adv_d'], [0, 5e7, 2e8, 1e9, 1e14], labels=['ADV < $50M', 'ADV $50-200M', 'ADV $200M-1B', 'ADV > $1B']))
liq = [dict(bucket=str(k), n=int(len(g)), bps=float(g['ret_real'].mean() * 1e4)) for k, g in A.groupby('liq', observed=True)]
out = dict(reference_account=50000, account_label='$50k margin account, 0.5% risk/trade, max 10 positions, measured spreads',
           window=f"recent {len(days)} trading days ({days[0]} to {days[-1]}); ranked by 2024-Jun 2026 results",
           variants=rows, hours=hours, liquidity=liq, forward_start='2026-12-01', n_quotes=nq, **meta)
open('qt/daytrade/research_summary.json', 'w').write(json.dumps(out, indent=1, default=str))
print(len(rows), out['window'])
