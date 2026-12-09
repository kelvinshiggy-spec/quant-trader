"""TEST sleeve: clearly labelled EXPERIMENTAL opening-range-breakout paper trades (owner said "yes" 2026-12-09 to "a
separate test sleeve that's clearly labeled and kept out of the results").

NOT VALIDATED. These are the two simplest rule-based intraday signals from earlier research, traded on Alpaca PAPER
only so there is visible activity. They are kept OUT of every Noise Area forward statistic: own sleeve names
(test_orb_*), own permanent history (kv 'test_trades'), never in kv 'noise_trades', never a NOISE incident, and they
trade different tickers (QQQM / VOO) so they never touch the NOISE (QQQ) or IBS (SPY) positions.

  test_orb_qqq  The master bot's FROZEN ORB shadow config (qt/masterbot/config/schedule.json, 2026-12-06): QQQ 60-minute
                opening range, break entry, gap-direction + VWAP-side filter, stop 0.25 x daily ATR14, target 3R,
                last entry 150 minutes after the open, one trade a day. DEV 2016-22 +0.171R t3.51; 2023-26 +0.082R
                t1.31 (failed its confirmation gate -> research only). Signal from QQQ 1-minute IEX bars, executed in
                QQQM (same Nasdaq-100 index) with the stop/target distances scaled by the QQQM/QQQ price ratio.
  test_orb_spy  Dec 6 ORB primary hypothesis: SPY 30-minute range, break entry in the gap direction only, first break
                only (a first break against the gap = no trade today), stop at the range midpoint, no target (flat by
                the close), entries until 15:30. DEV +0.070R t1.00; 2023-26 +0.118R t1.23 (not significant).
                Signal from SPY 1-minute IEX bars, executed in VOO.

Live differences from the backtest (by design, stated): entries are market orders when a 15-second poll sees the
break (backtest: stop order at the range edge); IEX volume for VWAP; entries only if the break is <= 3 minutes old
(a restart never chases an old break). Risk per trade DAYTRADE_TEST_RISK (default $100) and notional cap
DAYTRADE_TEST_NOTIONAL (default $25,000); the executor's daily loss cap and the engine's pause/emergency flags apply.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
import pandas as pd

from ..broker.base import BrokerError, OrderSpec

LABEL = "TEST (experimental, not validated, excluded from Noise Area results)"
TICK = 0.01
CONFIGS = {
    "test_orb_qqq": dict(signal="QQQ", trade="QQQM", m=60, gap=True, vwap=True, stop="atr", stop_k=0.25, rr=3.0,
                         last_entry=150, first_only=False,
                         source="master bot frozen ORB shadow config (2026-12-06): DEV +0.171R t3.51, 2023-26 +0.082R t1.31"),
    "test_orb_spy": dict(signal="SPY", trade="VOO", m=30, gap=True, vwap=False, stop="mid", stop_k=1.0, rr=0.0,
                         last_entry=360, first_only=True,
                         source="Dec 6 ORB primary hypothesis SPY 30-min gap-direction: DEV +0.070R t1.00, 2023-26 +0.118R t1.23"),
}
FRESH_MIN = 3


def _utc(ts):
    return ts.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_test(p) -> bool:
    return str(p.get("sleeve", "")).startswith("test_")


def daily_refs(D: pd.DataFrame, today) -> dict | None:
    """prev close and ATR14 (mean true range of the 14 sessions before today), as in qt/masterbot/data._daily_feats."""
    D = D.sort_values("t").copy()
    D["date"] = D["t"].dt.tz_convert("America/New_York").dt.date
    D = D[D["date"] < today]
    if len(D) < 15:
        return None
    pc = D["c"].shift(1)
    tr = np.maximum(D["h"] - D["l"], np.maximum((D["h"] - pc).abs(), (D["l"] - pc).abs()))
    return {"prev_close": float(D["c"].iloc[-1]), "atr": float(tr.iloc[-14:].mean()), "last_day": str(D["date"].iloc[-1])}


def scan(cfg: dict, bars: pd.DataFrame, open_: dt.datetime, prev_close: float, now: dt.datetime,
         live_px: float | None = None) -> dict:
    """Replays today's completed 1-minute bars through the ORB rules (qt/masterbot/engine.orb_kernel, entry 0).
    Returns {'state': 'wait'|'none'|'signal', ...}. A 'signal' carries side, the break bar time and the range."""
    m = cfg["m"]
    B = bars.sort_values("t")
    B = B[(B["t"] >= open_) & (B["t"] + pd.Timedelta(minutes=1) <= now)]
    idx = ((B["t"] - pd.Timestamp(open_)).dt.total_seconds() // 60).astype(int).to_numpy()
    if now < open_ + dt.timedelta(minutes=m):
        return {"state": "wait"}
    rng = B[idx < m]
    if len(rng) < max(5, m // 3):
        return {"state": "none", "why": f"only {len(rng)} IEX bars in the opening range"}
    o0 = float(B["o"].iloc[0])
    orh, orl = float(rng["h"].max()), float(rng["l"].min())
    gap = o0 / prev_close - 1 if prev_close else 0.0
    long_ok = gap > 0 if cfg["gap"] else True
    short_ok = gap < 0 if cfg["gap"] else True
    info = {"orh": orh, "orl": orl, "gap": gap, "open": o0}
    if not long_ok and not short_ok:
        return {"state": "none", "why": "no gap: no allowed direction", **info}
    tp = (B["h"] + B["l"] + B["c"]) / 3
    cv = B["v"].cumsum().to_numpy(); ctv = (tp * B["v"]).cumsum().to_numpy()
    c = B["c"].to_numpy(); h = B["h"].to_numpy(); lo = B["l"].to_numpy(); T = B["t"].to_list()

    def vwap_ok(s, j):      # backtest: close of bar t-1 vs VWAP through t-1
        if not cfg["vwap"]:
            return True
        vw = ctv[j] / cv[j] if cv[j] > 0 else c[j]
        return (s > 0 and c[j] >= vw) or (s < 0 and c[j] <= vw)

    first = True
    for j in range(len(B)):
        t = idx[j]
        if t < m:
            continue
        if t > cfg["last_entry"]:
            return {"state": "none", "why": "no break by the entry cutoff", **info}
        up, dn = h[j] > orh + TICK, lo[j] < orl - TICK
        if cfg["first_only"] and first and (up or dn):
            first = False
            if (up and dn) or (up and not long_ok) or (dn and not short_ok):
                return {"state": "none", "why": "first break went against the gap (rule: no trade today)", **info}
        s = 1 if (up and not dn and long_ok) else -1 if (dn and not up and short_ok) else 0
        if s and j > 0 and vwap_ok(s, j - 1):
            return {"state": "signal", "side": s, "at": T[j], **info}
    # the minute that is still forming: the live price may already be through the range edge
    mins = int((now - open_).total_seconds() // 60)
    if live_px and len(B) and m <= mins <= cfg["last_entry"]:
        s = 1 if (live_px > orh + TICK and long_ok) else -1 if (live_px < orl - TICK and short_ok) else 0
        if cfg["first_only"] and first and ((live_px > orh + TICK and not long_ok) or (live_px < orl - TICK and not short_ok)):
            return {"state": "none", "why": "first break went against the gap (rule: no trade today)", **info}
        if s and vwap_ok(s, len(B) - 1):
            return {"state": "signal", "side": s, "at": pd.Timestamp(now), **info}
    if mins > cfg["last_entry"]:
        return {"state": "none", "why": "no break by the entry cutoff", **info}
    return {"state": "wait", **info}


def _mid(q):
    b, a = q.get("bid"), q.get("ask")
    if b and a and a >= b and (a - b) / ((a + b) / 2) < 0.01:      # ignore quotes wider than 100 bps (bad IEX quote)
        return (a + b) / 2
    return None


class TestSleeve:
    """Hooks for qt/daytrade/live.DayTrader (dt_ = the DayTrader)."""

    def __init__(self, dt_):
        self.d = dt_

    def prep(self, st, today):
        d = self.d
        T = st.setdefault("test", {})
        if T.get("date") != str(today):
            T.clear(); T.update(date=str(today), books={})
        start = dt.datetime.combine(today - dt.timedelta(days=40), dt.time(0), dt.timezone.utc)
        end = dt.datetime.combine(today - dt.timedelta(days=1), dt.time(23, 59), dt.timezone.utc)
        for name, c in CONFIGS.items():
            D = d.bars([c["signal"]], "1Day", _utc(start), _utc(end))
            ref = daily_refs(D[D["symbol"] == c["signal"]], today) if len(D) else None
            if not ref or dt.date.fromisoformat(ref["last_day"]) < today - dt.timedelta(days=5):
                T["books"][name] = {"status": "skip", "why": "no recent daily history"}
                continue
            T["books"][name] = {"status": "watching", **ref}
        d.db.event("info", "daytrade", f"{LABEL}: ORB test sleeve ready: " + ", ".join(
            f"{n} {v.get('status')}" for n, v in T["books"].items()))

    def check(self, st, today, open_, now, new_ok):
        d = self.d
        T = st.get("test") or {}
        if T.get("date") != str(today):
            return
        for name, c in CONFIGS.items():
            b = T["books"].get(name) or {}
            if b.get("status") != "watching":
                continue
            if now < open_ + dt.timedelta(minutes=c["m"]):
                continue
            bars = d.bars([c["signal"]], "1Min", _utc(open_), _utc(now), feed="iex")
            bars = bars[bars["symbol"] == c["signal"]] if len(bars) else bars
            if len(bars):
                d.last_data = str(bars["t"].max())
            q = (d.broker.latest_quotes([c["signal"], c["trade"]]) or {})
            sig_px, trd_px = _mid(q.get(c["signal"], {})), _mid(q.get(c["trade"], {}))
            r = scan(c, bars, open_, b["prev_close"], now, live_px=sig_px) if len(bars) else {"state": "wait"}
            for k in ("orh", "orl", "gap"):
                if k in r:
                    b[k] = r[k]
            if r["state"] == "wait":
                continue
            if r["state"] == "none":
                b.update(status="no trade", why=r["why"])
                d.db.event("info", "daytrade", f"{LABEL} {name}: no trade today ({r['why']})")
                continue
            # signal
            age = (pd.Timestamp(now) - pd.Timestamp(r["at"])).total_seconds() / 60
            if age > FRESH_MIN + 1:
                b.update(status="no trade", why=f"break at {pd.Timestamp(r['at']).tz_convert('America/New_York'):%H:%M} ET "
                                                 f"happened before the sleeve was watching (never chase)")
                d.db.event("info", "daytrade", f"{LABEL} {name}: {b['why']}")
                continue
            self._enter(st, today, name, c, b, r, sig_px, trd_px, new_ok)

    def _enter(self, st, today, name, c, b, r, sig_px, trd_px, new_ok):
        d = self.d
        s = r["side"]
        if not sig_px or not trd_px:     # wide/missing IEX quote: try again next cycle while the break is fresh
            b["why"] = "waiting for a usable quote"; return
        b["status"] = "no trade"
        if not new_ok:
            b["why"] = "entries paused (engine flags or day loss cap)"; return
        sym = c["trade"]
        if sym in st["pos"] or sym in d._engine_symbols():
            b["why"] = f"{sym} already held"; return
        if s < 0:
            a = d.broker.get_asset(sym)
            if not (a.get("shortable") and a.get("easy_to_borrow", True)):
                b["why"] = f"{sym} not shortable"; return
        ref = max(sig_px, r["orh"] + TICK) if s > 0 else min(sig_px, r["orl"] - TICK)
        dist_sig = c["stop_k"] * b["atr"] if c["stop"] == "atr" else s * (ref - (r["orh"] + r["orl"]) / 2)
        if dist_sig <= TICK:
            b["why"] = "stop distance too small"; return
        ratio = trd_px / sig_px
        dist = dist_sig * ratio
        qty = min(math.floor(d.cfg.test_risk / dist), math.floor(d.cfg.test_notional / trd_px))
        if qty < 1:
            b["why"] = "size below 1 share"; return
        cid = f"{name}-{today}"
        try:
            d._submit(st, OrderSpec(cid, sym, "buy" if s > 0 else "sell", "market", qty=qty, time_in_force="day"),
                      f"{LABEL} {name} entry ({'long' if s > 0 else 'short'} break, {c['signal']} range "
                      f"{r['orl']:.2f}-{r['orh']:.2f}, gap {r['gap']:+.2%})")
        except BrokerError as e:
            b["why"] = f"entry refused: {e}"; return
        b.update(status="entered", side=s, qty=qty, dist=round(dist, 4), ratio=ratio, sig_ref=ref)
        st["pos"][sym] = {"sleeve": name, "side": s, "qty": qty, "entry": trd_px, "status": "pending", "entry_cid": cid,
                          "day": str(today), "dist": dist, "rr": c["rr"], "signal": c["signal"]}
        if not d.cfg.orders:     # dry run: treat as filled at the quote
            st["pos"][sym].update(status="open", entry_px=trd_px)
        d.notify("trade_open", f"{LABEL}: {name} {'long' if s > 0 else 'short'} {qty} {sym} (paper)")

    def watch(self, st, today):
        """Protective stop after the fill (re-placed once if dropped), target watch, leftovers from earlier days."""
        d = self.d
        for sym, p in list(st["pos"].items()):
            if not is_test(p) or p.get("exit_cid"):
                continue
            if p["day"] != str(today):
                d._alert(st, "critical", f"{LABEL} {p['sleeve']} {sym} left from {p['day']}; closing at market", noise=False)
                d._exit(st, sym, "leftover position", moc=False, tag="-old")
                continue
            if p["status"] != "open" or not p.get("entry_px"):
                continue
            if not p.get("stop_cid"):
                p["stop_px"] = round(p["entry_px"] - p["side"] * p["dist"], 2)
                if p["rr"] > 0:
                    p["tgt_px"] = round(p["entry_px"] + p["side"] * p["rr"] * p["dist"], 2)
                self._stop(st, sym, p, f"{p['sleeve']}s-{p['day']}")
                continue
            if d.cfg.orders:
                o = d._order(p["stop_cid"])
                if o and o.get("status") in ("canceled", "expired", "rejected", "suspended"):
                    if p.get("stop_retries", 0) >= 1:
                        p.pop("stop_cid", None)
                        d._alert(st, "critical", f"{LABEL} {sym}: stop dropped twice; closing", noise=False)
                        d._exit(st, sym, "stop lost", moc=False, tag="-sl")
                        continue
                    p["stop_retries"] = p.get("stop_retries", 0) + 1
                    p.pop("stop_cid", None)
                    self._stop(st, sym, p, f"{p['sleeve']}s-{p['day']}-r{p['stop_retries']}")
                    continue
            if p.get("tgt_px"):
                q = (d.broker.latest_quotes([sym]) or {}).get(sym, {})
                bid, ask = q.get("bid"), q.get("ask")
                if (p["side"] > 0 and bid and bid >= p["tgt_px"]) or (p["side"] < 0 and ask and ask <= p["tgt_px"]):
                    d._exit(st, sym, "target", moc=False, tag="-tgt")

    def _stop(self, st, sym, p, cid):
        d = self.d
        try:
            d._submit(st, OrderSpec(cid, sym, "sell" if p["side"] > 0 else "buy", "stop", qty=p["qty"],
                                    stop_price=p["stop_px"], time_in_force="day"), f"{LABEL} protective stop")
            p["stop_cid"] = cid
        except BrokerError as e:
            d._alert(st, "critical", f"{LABEL} {sym}: stop refused ({e}); closing", noise=False)
            d._exit(st, sym, "stop not accepted", moc=False, tag="-ns")

    def close_all(self, st):
        for sym, p in list(st["pos"].items()):
            if is_test(p):
                self.d._exit(st, sym, "close", moc=False, tag="-c")

    def eod(self, st, today):
        T = st.get("test") or {}
        trades = [t for t in (self.d.db.kv_get("test_trades") or []) if t.get("exit_day") == str(today)]
        books = "; ".join(f"{n}: {v.get('status')}{' (' + v['why'] + ')' if v.get('why') else ''}"
                          for n, v in (T.get("books") or {}).items())
        pnl = sum(t["pnl"] for t in trades)
        self.d.db.event("info", "daytrade", f"{LABEL} day {today}: {len(trades)} trade(s), paper P&L {pnl:+.2f}. {books}")


def record(db, rec):
    """Permanent TEST history (kv 'test_trades'); never written to the NOISE forward-test records."""
    allt = db.kv_get("test_trades") or []
    allt.append({**rec, "label": LABEL})
    db.kv_set("test_trades", allt)
