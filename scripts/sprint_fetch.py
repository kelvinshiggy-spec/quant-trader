"""Download and cache sprint history (threads; Alpaca free plan, no cost)."""
import datetime as dt, os, sys, threading, time, logging
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from qt.data.historical import HistoricalData
from qt.research.sprint_universe import ALL_CRYPTO, ALL_DAILY, ALL_INTRADAY, CRYPTO_15, ONE_MIN

logging.basicConfig(level=logging.INFO)
lock = threading.Lock()
_orig = HistoricalData._index_set
def _locked(self, name, start):
    with lock:
        _orig(self, name, start)
HistoricalData._index_set = _locked
END = dt.date(2026, 11, 30)
hd = HistoricalData(os.environ["ALPACA_PAPER_API_KEY"], os.environ["ALPACA_PAPER_API_SECRET"], "data/cache", "sip")

def job(args):
    syms, tf, start, ac = args
    t = time.time()
    try:
        r = hd.bars(syms, tf, start, END, asset_class=ac)
        print(f"OK {tf} {syms} {[len(r.get(s, [])) for s in syms]} {time.time()-t:.0f}s", flush=True)
    except Exception as e:
        print(f"FAIL {tf} {syms}: {e}", flush=True)

jobs = [(ALL_DAILY[i:i+20], "1Day", dt.date(2022, 6, 1), "us_equity") for i in range(0, len(ALL_DAILY), 20)]
jobs += [(ALL_INTRADAY[i:i+2], "5Min", dt.date(2024, 10, 1), "us_equity") for i in range(0, len(ALL_INTRADAY), 2)]
jobs += [([s], "1Hour", dt.date(2024, 1, 1), "crypto") for s in ALL_CRYPTO]
jobs += [([s], "15Min", dt.date(2024, 9, 1), "crypto") for s in CRYPTO_15]
jobs += [([s], "1Min", dt.date(2024, 11, 15), "us_equity") for s in ONE_MIN]
with ThreadPoolExecutor(4) as ex:
    list(ex.map(job, jobs))
print("DONE", flush=True)
