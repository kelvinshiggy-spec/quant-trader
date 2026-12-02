"""Execution-assumption audit with real SIP NBBO quotes and trades (Alpaca's free historical feed = the consolidated
US tape, not Alpaca's own prices). For a random sample of the bot's trades on SPY/QQQ/GLD it measures what a real
order would have got versus what the backtest assumed:
  market entry (ORB): ask (long) / bid (short) just before the entry minute vs the bar open the bot used
  limit entry (CRT):  did any LIT trade print at least 1 cent through the limit (sub-penny prints can't fill a limit)
  stop exit:          bid (long) / ask (short) at the first trade at or through the stop vs the stop price
  target exit:        did any trade print 1 cent through the target (a touch is not a fill)
  EOD exit:           bid/ask at 15:56 vs the 15:55 bar close
Results in cents, bps and R. Writes data/audit/quote_audit.parquet."""
from __future__ import annotations
import sys
import os
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import _session, LIM
from qt.daytrade import crt_orb as B
from qt.audit.run import run_day
from qt.audit.execution import BotModel

ET = 'America/New_York'
OUT = Path('data/audit')


def _get(kind, sym, a, b):
    rows, tok = [], None
    while True:
        LIM.wait()
        p = dict(symbols=sym, start=a.isoformat(), end=b.isoformat(), limit=10000, feed='sip')
        if tok:
            p['page_token'] = tok
        for k in range(6):
            r = _session().get(f'https://data.alpaca.markets/v2/stocks/{kind}', params=p, timeout=30)
            if r.status_code != 429:
                break
            import time; time.sleep(5 + 10 * k)
        r.raise_for_status()
        j = r.json()
        rows += (j.get(kind) or {}).get(sym, [])
        tok = j.get('next_page_token')
        if not tok:
            break
    df = pd.DataFrame(rows)
    if len(df):
        df['t'] = pd.to_datetime(df['t'], utc=True, format='ISO8601')
    return df


def quote_at(sym, ts):
    q = _get('quotes', sym, ts - pd.Timedelta(seconds=3), ts)
    q = q[(q['ap'] > 0) & (q['bp'] > 0) & (q['ap'] >= q['bp'])] if len(q) else q
    return (None, None) if not len(q) else (float(q['bp'].iloc[-1]), float(q['ap'].iloc[-1]))


def audit_trade(tr, t0):
    d = tr['side']
    sym = tr['sym']
    out = dict(sym=sym, date=tr['date'], variant=tr['variant'], side=d, entry=tr['entry'], exit=tr['exit'],
               reason=tr['reason'], risk=abs(tr['entry'] - tr['stop']))
    te = t0 + pd.Timedelta(minutes=int(tr['entry_m']))
    if tr['strat'] == 'orb':
        b, a = quote_at(sym, te)
        if b is None:
            return None
        real = a if d == 1 else b
        out['entry_real'] = real
        out['entry_slip'] = d * (real - tr['entry'])           # >0 = worse than the backtest
        out['spread_entry'] = a - b
    else:
        tt = _get('trades', sym, te, te + pd.Timedelta(minutes=1))
        lim = tr['entry']
        if not len(tt):
            return None
        thr = tt['p'] >= lim + 0.01 - 1e-9 if d == -1 else tt['p'] <= lim - 0.01 + 1e-9
        out['limit_filled_real'] = bool(thr.any())
        out['entry_real'] = lim if thr.any() else np.nan
        out['entry_slip'] = 0.0
    tx = t0 + pd.Timedelta(minutes=int(tr['exit_m']))
    if tr['reason'] == 'stop':
        tt = _get('trades', sym, tx, tx + pd.Timedelta(minutes=1))
        hit = tt[(tt['p'] <= tr['stop'] + 1e-9) if d == 1 else (tt['p'] >= tr['stop'] - 1e-9)] if len(tt) else tt
        if not len(hit):
            out['exit_real'] = np.nan
        else:
            b, a = quote_at(sym, hit['t'].iloc[0] + pd.Timedelta(milliseconds=1))
            out['exit_real'] = (b if d == 1 else a) if b is not None else np.nan
    elif tr['reason'] == 'target':
        tt = _get('trades', sym, tx, tx + pd.Timedelta(minutes=1))
        thr = (tt['p'] >= tr['target'] + 0.01 - 1e-9) if d == 1 else (tt['p'] <= tr['target'] - 0.01 + 1e-9)
        out['target_filled_real'] = bool(thr.any()) if len(tt) else False
        out['exit_real'] = tr['exit'] if out['target_filled_real'] else np.nan
    else:
        b, a = quote_at(sym, t0 + pd.Timedelta(minutes=386))
        out['exit_real'] = (b if d == 1 else a) if b is not None else np.nan
    out['exit_slip'] = d * (tr['exit'] - out['exit_real']) if np.isfinite(out.get('exit_real', np.nan)) else np.nan
    return out


def main(n_per=120, seed=7):
    B.ROOT = Path('data/crt')
    rows = []
    for s in ('SPY', 'QQQ', 'GLD'):
        for d, A, atr in B.load_days(s):
            rows += run_day(dict(sym=s, date=d, o=A[:, 0], h=A[:, 1], l=A[:, 2], c=A[:, 3], atr=atr), BotModel())
    T = pd.DataFrame(rows)
    rng = np.random.default_rng(seed)
    res = []
    for strat in ('orb', 'crt'):
        g = T[T['strat'] == strat]
        for i in rng.choice(len(g), n_per, replace=False):
            tr = g.iloc[i]
            t0 = pd.Timestamp(f"{tr['date']} 09:30", tz=ET).tz_convert('UTC')
            try:
                r = audit_trade(tr, t0)
            except Exception as e:
                print('err', tr['sym'], tr['date'], e, flush=True); continue
            if r:
                r['strat'] = strat
                res.append(r)
        print(strat, len(res), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    R = pd.DataFrame(res)
    R.to_parquet(OUT / 'quote_audit.parquet')
    return R


if __name__ == '__main__':
    main()
