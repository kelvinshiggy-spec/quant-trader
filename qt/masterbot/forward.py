"""Forward paper portfolios for the master bot (spec section 16). Genuinely unseen data starts 2026-12-07.

Runs after each US session (or on demand). Fetches QQQ 1-minute bars (Alpaca free feed, the same signal data as the
running IBKR/Alpaca bots), replays the frozen Noise champion and the ORB shadow configuration with the SAME engine used
in the backtests, and books separate virtual portfolios:

  noise            frozen champion, 1 MNQ (mirror of the running bot; the bot's own fills stay the record of truth)
  orb_shadow       ORB research config, 1 MNQ, never routed to any broker (failed validation)
  combined         Noise priority, ORB only while Noise is flat (same rule as Track C)
  topstep_50k/100k/150k   a running virtual Combine per size (EOD trailing MLL, target, consistency, fees),
                   restarted after a pass or a breach, using the sizes in config/risk.json
  personal_ibkr    $50,000 virtual personal account (Kelvin's planning capital), 2% risk per trade, IBKR margin check

Every signal, trade, rejection and daily total is stored in kv 'mb_forward' (dashboard tab 'Master bot',
/api/masterbot) and data/mb/forward/. Nothing here places orders.

  python -m qt.masterbot.forward            # update from Alpaca and print the summary
  python -m qt.masterbot.forward loop       # local paper process (LOCAL_BOTS=ibkr,master)
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R
from . import topstep_sim as TS

FWD_START = '2026-12-07'
OUT = Path('data/mb/forward')
SCHED = Path(__file__).resolve().parent / 'config' / 'schedule.json'
TOPSTEP_CONTRACTS = {'50K': 1, '100K': 2, '150K': 2}
PERSONAL = dict(capital=50000.0, risk_pct=0.02, margin=5923.0)


def orb_cfg() -> dict:
    s = json.loads(SCHED.read_text())
    return s['strategies']['orb'].get('shadow_config') or dict(sym='QQQ', m=15, entry='break', filter='gap',
                                                               stop='atr_0.25', rr=2.0, first_only=1, last_entry=360)


def bars(days_back: int = 40) -> pd.DataFrame:
    """QQQ 1-minute bars, long format (t UTC, o h l c v). Needs ~20 prior sessions for the band sigma."""
    from ..daytrade.fetch import get_bars
    end = dt.datetime.now(dt.timezone.utc)
    b = get_bars(['QQQ'], '1Min', (end - dt.timedelta(days=days_back)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                 end.strftime('%Y-%m-%dT%H:%M:%SZ'))
    b['t'] = pd.to_datetime(b['t'], utc=True)
    return b[['t', 'o', 'h', 'l', 'c', 'v']]


def trades(D: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from .orb_study import ENTRIES, one
    from .tracks import combine
    N = R.run_noise(D, 'QQQ')
    c = orb_cfg()
    feat = MD.orb_features(D, c['m'])
    e = [k for k, v in ENTRIES.items() if v == c['entry']][0]
    O = one('QQQ', 'futures', c['m'], e, c['filter'], c['stop'], c['rr'], feat, D,
            first_only=c.get('first_only', 0), last_entry=c.get('last_entry', 150))
    C = combine(N, O, D, 'QQQ') if len(N) and len(O) else pd.concat([N.assign(strategy='noise'), O.assign(strategy='orb')])
    cut = np.datetime64(FWD_START)
    f = lambda X: X[X['date'].values >= cut].reset_index(drop=True) if len(X) else X
    return f(N), f(O), f(C)


def book(X: pd.DataFrame, days, contracts: int = 1) -> dict:
    d = (X.groupby('date')['usd'].sum() * contracts) if len(X) else pd.Series(dtype=float)
    d = d.reindex(pd.to_datetime(pd.Series(days)).values, fill_value=0.0)
    eq = d.cumsum()
    return dict(trades=int(len(X)), wins=int((X['usd'] > 0).sum()) if len(X) else 0,
                win_rate=round(float((X['usd'] > 0).mean()), 3) if len(X) else None,
                net_usd=round(float(d.sum()), 2), max_dd_usd=round(R.max_dd(d.to_numpy()), 2) if len(d) else 0.0,
                mean_R=round(float(X['R_net'].mean()), 4) if len(X) else None,
                daily=[[str(pd.Timestamp(k).date()), round(float(v), 2)] for k, v in d.items()],
                equity=[round(float(v), 2) for v in eq.to_numpy()])


def topstep_virtual(X: pd.DataFrame, days, size: str) -> dict:
    """One running Combine from FWD_START; a new attempt starts the day after a pass or a breach (fees counted)."""
    p = TS.plan(size); e = p['eval']; n_c = TOPSTEP_CONTRACTS[size]
    daily = (X.groupby('date')['usd'].sum() * n_c) if len(X) else pd.Series(dtype=float)
    intraday_low = (X.groupby('date')['mae_usd'].min() * n_c) if len(X) else pd.Series(dtype=float)
    attempts, cur = [], None
    for d in pd.to_datetime(pd.Series(days)):
        if cur is None:
            cur = dict(start=str(d.date()), bal=0.0, peak=0.0, floor=-float(e['mdd']), days=0, best=0.0, status='active')
        pnl = float(daily.get(d, 0.0)); low = float(intraday_low.get(d, 0.0))
        cur['days'] += 1 if pnl != 0 else 0
        if cur['bal'] + min(low, pnl) <= cur['floor']:
            cur.update(status='breached', end=str(d.date()), bal=round(cur['floor'], 2)); attempts.append(cur); cur = None; continue
        cur['bal'] += pnl; cur['best'] = max(cur['best'], pnl)
        cur['peak'] = max(cur['peak'], cur['bal'])
        cur['floor'] = min(max(cur['floor'], cur['peak'] - float(e['mdd'])), float(e.get('lock') or 0.0))
        cons_ok = cur['bal'] > 0 and cur['best'] <= float(e['consistency'] or 1.0) * cur['bal']
        if cur['bal'] >= float(e['target']) and cur['days'] >= int(e['min_days']) and cons_ok:
            cur.update(status='passed', end=str(d.date())); attempts.append(cur); cur = None
    if cur is not None:
        attempts.append(cur)
    months = sum(max(1, math.ceil(max(a['days'], 1) / 21)) for a in attempts)
    return dict(size=size, contracts=n_c, target=e['target'], mll=e['mdd'], attempts=[
        {k: (round(v, 2) if isinstance(v, float) else v) for k, v in a.items()} for a in attempts],
        passes=sum(a['status'] == 'passed' for a in attempts), breaches=sum(a['status'] == 'breached' for a in attempts),
        fees_usd=round(months * (float(p['monthly_usd']) + float(p['platform_monthly_usd'])) +
                       sum(a['status'] == 'passed' for a in attempts) * float(p['activation_usd']), 2))


def personal_virtual(X: pd.DataFrame, days) -> dict:
    eq = PERSONAL['capital']; log = []
    for t in X.sort_values(['date', 'eb']).itertuples() if len(X) else []:
        n = min(int(PERSONAL['risk_pct'] * eq // max(t.risk_usd, 1.0)), int(eq // PERSONAL['margin']))
        if n <= 0:
            log.append(dict(date=str(pd.Timestamp(t.date).date()), action='rejected', reason='risk/margin too small for 1 MNQ'))
            continue
        eq += n * t.usd
        log.append(dict(date=str(pd.Timestamp(t.date).date()), contracts=n, pnl=round(n * t.usd, 2), equity=round(eq, 2)))
    return dict(start=PERSONAL['capital'], equity=round(eq, 2), net=round(eq - PERSONAL['capital'], 2), log=log[-100:])


def update(db=None, df: pd.DataFrame | None = None) -> dict:
    df = bars() if df is None else df
    D = MD.rth('QQQ', df)
    N, O, C = trades(D)
    days = [d for d in D['days'] if str(d) >= FWD_START and D['full'][list(D['days']).index(d)]]
    out = dict(updated=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), forward_start=FWD_START,
               sessions=len(days), data='Alpaca QQQ 1-minute (MNQ proxy), engine = qt.masterbot.engine',
               orb_config=orb_cfg(), note='Paper/virtual only. ORB is research-only (failed validation); no orders.',
               books=dict(noise=book(N, days), orb_shadow=book(O, days), combined=book(C, days)),
               topstep={s: topstep_virtual(N, days, s) for s in ('50K', '100K', '150K')},
               personal_ibkr=personal_virtual(N, days))
    cols = ['date', 'strategy', 'side', 'entry_min', 'hold_min', 'entry', 'exit', 'why', 'R_net', 'usd']
    out['trades'] = [{k: (str(pd.Timestamp(v).date()) if k == 'date' else (round(float(v), 4) if isinstance(v, (float, np.floating)) else v))
                      for k, v in r.items()} for r in (C[[c for c in cols if c in C]].to_dict('records') if len(C) else [])][-300:]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'summary.json').write_text(json.dumps(out, indent=1, default=str))
    if len(C):
        C.to_csv(OUT / 'trades.csv', index=False)
    if db is not None:
        db.kv_set('mb_forward', out)
    try:                                   # ORB shadow: every session's opportunity, traded or not (qt/dual/shadow.py)
        from ..dual import shadow as SH
        Nf, Of = SH.engines(D, orb_cfg())
        out['orb_opportunities'] = {k: v for k, v in SH.update(D, Nf, Of, orb_cfg(), FWD_START, db).items() if k != 'ledger'}
    except Exception as e:                 # the shadow ledger must never break the forward books
        out['orb_opportunities'] = dict(error=str(e))
    return out


def loop():
    """Long-running paper process (LOCAL_BOTS includes 'master'): one update per weekday at 16:20 ET, plus one at
    start. Read-only on market data; never places orders."""
    import time
    from zoneinfo import ZoneInfo
    done = None
    while True:
        now = dt.datetime.now(ZoneInfo('America/New_York'))
        if done is None or (now.weekday() < 5 and now.hour * 60 + now.minute >= 980 and done != now.date()):
            try:
                main()
            except Exception as e:                                 # a failed update is retried next cycle
                print('masterbot forward update failed:', e, flush=True)
            done = now.date()
        time.sleep(300)


def main():
    db = None
    try:
        from ..config import load_settings
        from ..db import DB
        db = DB(load_settings().db_path)
    except Exception as e:                                         # research use without a configured database
        print('no database:', e)
    o = update(db)
    print(json.dumps({k: o[k] for k in ('updated', 'sessions')}, default=str))
    for k, b in o['books'].items():
        print(k, {x: b[x] for x in ('trades', 'win_rate', 'net_usd', 'max_dd_usd')})
    for s, t in o['topstep'].items():
        print('topstep', s, t['passes'], 'passes', t['breaches'], 'breaches', 'fees', t['fees_usd'])
    print('personal', o['personal_ibkr']['net'])


if __name__ == '__main__':
    import sys
    loop() if sys.argv[1:] == ['loop'] else main()
