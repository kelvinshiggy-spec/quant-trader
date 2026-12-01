import sys; sys.path.insert(0, '.')
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from qt.daytrade.ticks import minute_trades
T = pd.read_parquet(sys.argv[1])
T = T[T['entry_bar_stop']]
jobs = sorted(set(zip(T['symbol'], T['entry_t'])))
print(len(jobs), flush=True)
with ThreadPoolExecutor(4) as ex:
    for k, _ in enumerate(ex.map(lambda j: minute_trades(*j), jobs)):
        if k % 100 == 0: print(k, flush=True)
print('TICKS_DONE')
