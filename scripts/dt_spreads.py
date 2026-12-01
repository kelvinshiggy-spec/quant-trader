import sys; sys.path.insert(0, '.')
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from qt.daytrade.ticks import spread_at
from qt.daytrade.orb import side_cost_bps
T = pd.read_parquet('data/dt/setups_recent.parquet').sample(300, random_state=1)
def f(t):
    return spread_at(t.symbol, t.entry_t)
with ThreadPoolExecutor(4) as ex:
    T['spread_bps'] = list(ex.map(f, [r for _, r in T.iterrows()]))
T['model_half_plus_slip'] = T['adv_d'].map(side_cost_bps)
T.to_parquet('data/dt/spread_sample.parquet')
print('SPREADS_DONE')
