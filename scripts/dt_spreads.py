import sys; sys.path.insert(0, '.')
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from qt.daytrade.ticks import spread_at
from qt.daytrade.orb import side_cost_bps
T = pd.read_parquet(sys.argv[1]).sample(int(sys.argv[2]), random_state=int(sys.argv[3]))
def f(t):
    return spread_at(t.symbol, t.entry_t)
with ThreadPoolExecutor(4) as ex:
    T['spread_bps'] = list(ex.map(f, [r for _, r in T.iterrows()]))
T['model_half_plus_slip'] = T['adv_d'].map(side_cost_bps)
T.to_parquet(sys.argv[4])
print('SPREADS_DONE')
