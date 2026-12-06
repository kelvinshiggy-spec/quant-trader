"""Real-MNQ validation of the QQQ-proxy champion trade log (Phase 6, "price-scaling discrepancy").

Prices every champion trade (date, side, entry minute, hold) with REAL MNQ 1-minute bars at the same minutes and
compares with the proxy's today's-value $ (usd_now) and the dollars-of-the-day $ (usd). Sources:
  topstep  TopstepX History/retrieveBars (needs the API set up: python -m qt.topstep setup)
  ibkr     IB Gateway paper (port 4002) reqHistoricalData on the front MNQ contract (CME data permissions permitting)

python -m qt.topstep mnq-check [topstep|ibkr] [START=2025-01-01]   -> data-local/topstep/mnq_check_<source>.json/.csv"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ET = "America/New_York"
FEES = 1.24 + 0.5          # round-trip commission+fees per MNQ + 1 tick slippage ($0.50)
TRADES = Path(__file__).resolve().parents[2] / "data" / "mb" / "trades_A_noise.csv"


def bars_topstep(start):
    from .__main__ import broker
    b = broker()
    b.connect()
    now = dt.datetime.now(dt.timezone.utc)
    out, lo = [], pd.Timestamp(start, tz="UTC").to_pydatetime()
    t = lo
    while t < now:                                      # 10-day windows keep each request under 20,000 bars
        hi = min(t + dt.timedelta(days=10), now)
        B = b.bars(t, hi)
        if len(B):
            out.append(B)
        t = hi
    return pd.concat(out).drop_duplicates("t") if out else pd.DataFrame()


def bars_ibkr(start):
    from ib_async import IB, ContFuture, util
    ib = IB()
    ib.connect("127.0.0.1", 4002, clientId=52, readonly=True)
    c = ib.qualifyContracts(ContFuture("MNQ", "CME"))[0]
    out, end = [], ""
    lo = pd.Timestamp(start, tz="UTC")
    for _ in range(400):
        b = ib.reqHistoricalData(c, endDateTime=end, durationStr="5 D", barSizeSetting="1 min", whatToShow="TRADES",
                                 useRTH=True, formatDate=2)
        if not b:
            break
        df = util.df(b)
        out.append(df)
        first = pd.Timestamp(df["date"].min())
        if first <= lo:
            break
        end = first.strftime("%Y%m%d-%H:%M:%S")
    ib.disconnect()
    if not out:
        return pd.DataFrame()
    D = pd.concat(out)
    return pd.DataFrame(dict(t=pd.to_datetime(D["date"], utc=True), o=D["open"], h=D["high"], l=D["low"], c=D["close"],
                             v=D["volume"])).drop_duplicates("t")


def compare(B: pd.DataFrame, T: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    B = B.copy()
    et = B["t"].dt.tz_convert(ET)
    B["date"] = et.dt.date
    B["m"] = et.dt.hour * 60 + et.dt.minute - 570
    O = B.set_index(["date", "m"])["o"]
    C = B.set_index(["date", "m"])["c"]
    rows = []
    for r in T.itertuples():
        d = pd.Timestamp(r.date).date()
        em, xm = int(r.entry_min), int(r.entry_min + r.hold_min)
        e = O.get((d, em))
        x = O.get((d, xm)) if xm < 390 else C.get((d, 389))
        if e is None or x is None or pd.isna(e) or pd.isna(x):
            continue
        rows.append(dict(date=d, side=r.side, entry_min=em, mnq_entry=e, mnq_exit=x,
                         real_usd=r.side * (x - e) * 2.0 - FEES, proxy_usd_now=r.usd_now, proxy_usd_of_day=r.usd))
    X = pd.DataFrame(rows)
    if X.empty:
        return {"trades": 0}, X
    agree = float((np.sign(X.real_usd) == np.sign(X.proxy_usd_now)).mean())
    slope = float(np.polyfit(X.proxy_usd_now, X.real_usd, 1)[0]) if len(X) > 3 else None
    out = dict(trades=len(X), first=str(X.date.min()), last=str(X.date.max()), sign_agreement=round(agree, 3),
               corr=round(float(X.real_usd.corr(X.proxy_usd_now)), 3), slope_real_vs_proxy=round(slope, 3) if slope else None,
               sum_real=round(float(X.real_usd.sum()), 0), sum_proxy_now=round(float(X.proxy_usd_now.sum()), 0),
               sum_proxy_of_day=round(float(X.proxy_usd_of_day.sum()), 0),
               ratio_real_to_proxy_now=round(float(X.real_usd.sum() / X.proxy_usd_now.sum()), 3) if X.proxy_usd_now.sum() else None,
               mean_abs_real=round(float(X.real_usd.abs().mean()), 1), mean_abs_proxy_now=round(float(X.proxy_usd_now.abs().mean()), 1))
    return out, X


def main(argv=None):
    a = (argv or sys.argv[2:]) if argv is not None or len(sys.argv) > 2 else []
    src = a[0] if a else "topstep"
    start = a[1] if len(a) > 1 else "2025-01-01"
    T = pd.read_csv(TRADES)
    T = T[pd.to_datetime(T["date"]) >= pd.Timestamp(start)]
    B = bars_topstep(start) if src == "topstep" else bars_ibkr(start)
    res, X = compare(B, T)
    res.update(source=src, bars=len(B), at=dt.datetime.now(dt.timezone.utc).isoformat())
    root = Path("data-local/topstep"); root.mkdir(parents=True, exist_ok=True)
    (root / f"mnq_check_{src}.json").write_text(json.dumps(res, indent=1, default=str))
    X.to_csv(root / f"mnq_check_{src}.csv", index=False)
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
