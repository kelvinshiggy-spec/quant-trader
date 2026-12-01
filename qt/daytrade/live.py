"""Paper-order executor for the day-trading sleeves the owner approved for paper orders (2026-12-01).

  BG5  Big-gap first-candle breakout (approved 21:06 UTC, $250 risk per trade). Same rules as forward.bg5_day:
       scanner = $1B+ ADV names (price > $5, avg vol >= 1M, ATR14 >= $0.50, no leveraged funds) ranked by first-5-min
       relative volume (top 20, >= 1) plus top 10 by |gap|/ATR; trade only |gap| >= 7%; direction of the first
       5-minute candle; stop entry at that candle's high/low until 11:30 ET; protective stop 0.5 x ATR14 from the fill;
       exit at the close (market-on-close). Live 5-minute data is IEX (free plan), so relvol is IEX vs IEX history.
  IBS  Index-ETF IBS reversion (owner 21:10 UTC "deploy qualifying strategies to paper"): at 15:46 ET compute
       IBS = (last - day low) / (day high - day low); IBS < 0.2 -> market-on-close buy; exit at the next close by
       market-on-close unless IBS < 0.2 again (then keep holding). Validated in qt/daytrade/ibs_moc_check.py.

Safety: PAPER ONLY (AlpacaBroker refuses live keys in this build) and OFF unless DAYTRADE_ORDERS=true. Obeys the
engine's kv 'flags' (paused: no new entries; emergency: flatten this sleeve). Own daily loss cap
(DAYTRADE_DAY_LOSS_CAP, default $1,000): when hit, this sleeve flattens and stops for the day. Never trades a symbol
the main engine holds; publishes its symbols in kv 'daytrade_symbols' so the engine skips them and does not flag
them as unexpected broker positions. State: kv 'daytrade_state'. Every order has a deterministic client_order_id,
so a restart never doubles an order.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import os
import re
import time
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ..broker.base import BrokerError, OrderSpec

log = logging.getLogger("daytrade-live")
ET = ZoneInfo("America/New_York")
IBS_SYMS = ("SPY", "QQQ", "IWM", "DIA")
LEV = re.compile(r"(?i)\b(2x|3x|-1x|-2x|-3x|ultra|ultrapro|leveraged|inverse|bull|bear|daily target)\b")


def _b(env, k, d):
    return str(env.get(k, d)).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Cfg:
    orders: bool = False
    bg5: bool = True
    ibs: bool = True
    bg5_risk: float = 250.0
    bg5_gap: float = 0.07
    bg5_stop_atr: float = 0.5
    bg5_pos_cap: float = 50_000.0
    bg5_total_cap: float = 100_000.0
    ibs_notional: float = 12_500.0
    day_loss_cap: float = 1_000.0

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(orders=_b(env, "DAYTRADE_ORDERS", "false"), bg5=_b(env, "DAYTRADE_BG5", "true"),
                   ibs=_b(env, "DAYTRADE_IBS", "true"), bg5_risk=float(env.get("DAYTRADE_BG5_RISK", 250)),
                   bg5_gap=float(env.get("DAYTRADE_BG5_GAP", 0.07)),
                   bg5_pos_cap=float(env.get("DAYTRADE_BG5_POS_CAP", 50_000)),
                   bg5_total_cap=float(env.get("DAYTRADE_BG5_TOTAL_CAP", 100_000)),
                   ibs_notional=float(env.get("DAYTRADE_IBS_NOTIONAL", 12_500)),
                   day_loss_cap=float(env.get("DAYTRADE_DAY_LOSS_CAP", 1_000)))


def _utc(ts):
    return ts.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ scanner (pure, testable)
def daily_prefilter(D: pd.DataFrame, names: dict) -> pd.DataFrame:
    """D: daily bars (symbol, date, o, h, l, c, v) up to and including the LAST COMPLETED session.
    Returns one row per symbol with the values known before today's open."""
    D = D.sort_values(["symbol", "date"])
    g = D.groupby("symbol")
    pc = g["c"].shift(1)
    tr = np.maximum(D["h"] - D["l"], np.maximum((D["h"] - pc).abs(), (D["l"] - pc).abs()))
    D = D.assign(atr14=tr.groupby(D["symbol"]).transform(lambda s: s.rolling(14, min_periods=14).mean()),
                 avgv14=g["v"].transform(lambda s: s.rolling(14, min_periods=14).mean()))
    last = D.groupby("symbol").tail(1)
    out = pd.DataFrame({"symbol": last["symbol"], "prev_c": last["c"], "prev_atr14": last["atr14"],
                        "prev_avgv14": last["avgv14"]})
    out["lev"] = out["symbol"].map(lambda s: bool(LEV.search(names.get(s, ""))))
    ok = (out["prev_c"] > 5) & (out["prev_avgv14"] >= 1e6) & (out["prev_atr14"] >= 0.5) & ~out["lev"]
    out = out[ok]
    out["adv_d"] = out["prev_avgv14"] * out["prev_c"]
    return out[out["adv_d"] >= 1e9].drop(columns="lev").reset_index(drop=True)


def bg5_signals(W: pd.DataFrame, gap_min: float = 0.07) -> pd.DataFrame:
    """W: watchlist rows with prev_c, prev_atr14, avg5 (mean first-5-min volume, prior 14 sessions, same feed)
    plus today's first 5-minute candle o5, h5, l5, c5, v5. Applies the scanner then the BG5 filter."""
    W = W.dropna(subset=["o5", "c5", "v5"]).copy()
    W["gap"] = W["o5"] / W["prev_c"] - 1
    W["gap_atr"] = (W["o5"] - W["prev_c"]).abs() / W["prev_atr14"]
    W["relvol"] = W["v5"] / W["avg5"]
    rv = W[W["relvol"] >= 1].nlargest(20, "relvol")
    gp = W[W["gap"].abs() >= 0.02].nlargest(10, "gap_atr")
    P = pd.concat([rv, gp]).drop_duplicates("symbol")
    P = P[P["gap"].abs() >= gap_min].copy()
    P["side"] = np.sign(P["c5"] - P["o5"]).astype(int)
    P = P[P["side"] != 0]
    P["entry"] = np.where(P["side"] > 0, P["h5"], P["l5"])
    return P.reset_index(drop=True)


def ibs_value(snap: dict) -> float | None:
    h, l, p = snap.get("day_high"), snap.get("day_low"), snap.get("price")
    if not h or not l or not p or h <= l:
        return None
    return (p - l) / (h - l)


# ------------------------------------------------------------------ executor
@dataclass
class DayTrader:
    cfg: Cfg
    broker: object
    db: object
    bars: object = None          # callable(symbols, timeframe, start, end, feed=...) -> long frame
    assets: object = None        # callable() -> list of asset dicts
    clock: object = field(default=lambda: dt.datetime.now(dt.timezone.utc))

    # ---- state
    def load(self):
        st = self.db.kv_get("daytrade_state") or {}
        st.setdefault("pos", {}); st.setdefault("done", []); st.setdefault("trades", [])
        return st

    def save(self, st):
        st["trades"] = st["trades"][-500:]
        self.db.kv_set("daytrade_state", st)
        self.db.kv_set("daytrade_symbols", sorted(st["pos"]))

    def _session(self, st, today):
        if st.get("session", {}).get("date") != str(today):
            cal = self.broker.get_calendar(today, today)
            if not cal or str(cal[0]["date"]) != str(today):
                st["session"] = {"date": str(today), "open": None}
            else:
                c = cal[0]
                o = c["open"] if isinstance(c["open"], dt.datetime) else dt.datetime.combine(today, c["open"])
                cl = c["close"] if isinstance(c["close"], dt.datetime) else dt.datetime.combine(today, c["close"])
                st["session"] = {"date": str(today), "open": o.replace(tzinfo=ET).isoformat() if o.tzinfo is None else o.isoformat(),
                                 "close": cl.replace(tzinfo=ET).isoformat() if cl.tzinfo is None else cl.isoformat()}
        s = st["session"]
        if not s.get("open"):
            return None, None
        return dt.datetime.fromisoformat(s["open"]), dt.datetime.fromisoformat(s["close"])

    # ---- broker helpers
    def _submit(self, st, spec: OrderSpec, why: str):
        if not self.cfg.orders:
            self.db.event("info", "daytrade", f"[orders off] would {why}: {spec.side} {spec.qty} {spec.symbol} {spec.type}")
            return {"id": None, "status": "dry_run", "client_order_id": spec.client_order_id}
        try:
            o = self.broker.submit_order(spec)
            self.db.event("info", "daytrade", f"{why}: {spec.side} {spec.qty} {spec.symbol} {spec.type} "
                                              f"{spec.stop_price or ''} {spec.time_in_force} -> {o.get('status')}")
            return o
        except BrokerError as e:
            existing = self.broker.get_order_by_client_id(spec.client_order_id) if e.uncertain else None
            if existing:
                return existing
            self.db.event("warning", "daytrade", f"order refused ({why}) {spec.symbol}: {e}")
            raise

    def _order(self, cid):
        if not cid or not self.cfg.orders:
            return None
        try:
            return self.broker.get_order_by_client_id(cid)
        except BrokerError:
            return None

    def _cancel(self, cid):
        o = self._order(cid)
        if o and o.get("status") not in ("filled", "canceled", "expired", "rejected"):
            try:
                self.broker.cancel_order(o["id"])
            except BrokerError as e:
                self.db.event("warning", "daytrade", f"cancel {cid}: {e}")
        return o

    def _close_trade(self, st, sym, px, why, now):
        p = st["pos"].pop(sym)
        pnl = p["side"] * (px - p["entry_px"]) * p["qty"] if p.get("entry_px") else 0.0
        st["trades"].append({"sleeve": p["sleeve"], "symbol": sym, "side": p["side"], "qty": p["qty"],
                             "entry_px": p.get("entry_px"), "exit_px": px, "entry_day": p["day"],
                             "exit_day": str(now.astimezone(ET).date()), "pnl": round(pnl, 2), "why": why})
        self.db.event("info", "daytrade", f"closed {p['sleeve']} {sym} pnl {pnl:+.2f} ({why})")

    # ---- reconcile own orders
    def sync(self, st, now):
        for sym, p in list(st["pos"].items()):
            if p["status"] == "pending":
                o = self._order(p["entry_cid"])
                if not self.cfg.orders:
                    continue
                if o and o.get("filled_qty"):
                    p.update(status="open", qty=float(o["filled_qty"]), entry_px=float(o["filled_avg_price"]))
                    if p["sleeve"] == "bg5" and o.get("status") == "filled":
                        self._protect(st, sym, p)
                elif o and o.get("status") in ("canceled", "expired", "rejected"):
                    st["pos"].pop(sym)
            elif p["status"] == "open" and p["sleeve"] == "bg5" and not p.get("stop_cid"):
                self._protect(st, sym, p)
            if p.get("exit_cid") and sym in st["pos"]:
                o = self._order(p["exit_cid"])
                if o and o.get("status") == "filled":
                    self._close_trade(st, sym, float(o["filled_avg_price"]), p.get("exit_why", "exit"), now)
                    continue
            if p.get("stop_cid") and sym in st["pos"]:
                o = self._order(p["stop_cid"])
                if o and o.get("status") == "filled":
                    self._close_trade(st, sym, float(o["filled_avg_price"]), "stop", now)

    def _protect(self, st, sym, p):
        stop = p["entry_px"] - p["side"] * self.cfg.bg5_stop_atr * p["atr"]
        cid = f"bg5s-{p['day']}-{sym}"
        o = self._submit(st, OrderSpec(cid, sym, "sell" if p["side"] > 0 else "buy", "stop", qty=p["qty"],
                                       stop_price=stop, time_in_force="day"), "protective stop")
        p["stop_cid"] = cid; p["stop_px"] = stop
        return o

    def _exit(self, st, sym, why, moc=True):
        p = st["pos"][sym]
        if p.get("exit_cid"):
            return
        if p["status"] == "pending":
            self._cancel(p["entry_cid"])
            st["pos"].pop(sym)
            return
        if p.get("stop_cid"):
            self._cancel(p["stop_cid"])
            for _ in range(6):   # the exit needs the shares the stop was holding
                o = self._order(p["stop_cid"])
                if not o or o.get("status") in ("canceled", "expired", "rejected", "filled"):
                    break
                time.sleep(0.5)
            if o and o.get("status") == "filled":
                return
        cid = f"{p['sleeve']}x-{self.clock().astimezone(ET).date()}-{sym}"
        self._submit(st, OrderSpec(cid, sym, "sell" if p["side"] > 0 else "buy", "market", qty=p["qty"],
                                   time_in_force="cls" if moc else "day"), f"exit {why}")
        p["exit_cid"] = cid; p["exit_why"] = why
        if not self.cfg.orders:
            st["pos"].pop(sym)

    # ---- BG5
    def bg5_prep(self, st, today):
        A = self.assets()
        names = {a["symbol"]: a.get("name", "") for a in A}
        syms = sorted(s for s in names if "." not in s and "/" not in s)
        start = dt.datetime.combine(today - dt.timedelta(days=32), dt.time(0), dt.timezone.utc)
        end = dt.datetime.combine(today - dt.timedelta(days=1), dt.time(23, 59), dt.timezone.utc)
        D = pd.concat([self.bars(syms[k:k + 200], "1Day", _utc(start), _utc(end)) for k in range(0, len(syms), 200)])
        D["date"] = D["t"].dt.tz_convert("America/New_York").dt.date
        D = D[D["date"] < today]
        W = daily_prefilter(D, names)
        sessions = sorted(D["date"].unique())[-14:]
        vols = []
        for d in sessions:
            s = dt.datetime.combine(d, dt.time(9, 30), ET)
            b = self.bars(list(W["symbol"]), "5Min", _utc(s), _utc(s + dt.timedelta(minutes=4)), feed="iex")
            vols.append(b[["symbol", "v"]])
        V = pd.concat(vols).groupby("symbol")["v"].mean().rename("avg5") if vols else pd.Series(dtype=float, name="avg5")
        W = W.merge(V, left_on="symbol", right_index=True, how="left")
        st["watch"] = {"date": str(today), "rows": W.to_dict("records")}
        self.db.event("info", "daytrade", f"BG5 watchlist ready: {len(W)} $1B+ names")

    def bg5_entries(self, st, today, open_):
        W = pd.DataFrame(st.get("watch", {}).get("rows", []))
        if W.empty or st["watch"]["date"] != str(today):
            self.db.event("warning", "daytrade", "BG5: no watchlist for today; skipping entries")
            return
        b = self.bars(list(W["symbol"]), "1Min", _utc(open_), _utc(open_ + dt.timedelta(minutes=4)), feed="iex")
        if b.empty:
            return
        b = b.sort_values("t")
        g = b.groupby("symbol").agg(o5=("o", "first"), h5=("h", "max"), l5=("l", "min"), c5=("c", "last"), v5=("v", "sum"))
        P = bg5_signals(W.merge(g, left_on="symbol", right_index=True, how="left"), self.cfg.bg5_gap)
        engine_held = self._engine_symbols()
        used = sum(p["qty"] * (p.get("entry_px") or p["entry"]) for p in st["pos"].values() if p["sleeve"] == "bg5")
        for r in P.itertuples():
            sym = r.symbol
            if sym in st["pos"] or sym in engine_held:
                continue
            if r.side < 0:
                a = self.broker.get_asset(sym)
                if not (a.get("shortable") and a.get("easy_to_borrow", True)):
                    continue
            risk_ps = self.cfg.bg5_stop_atr * r.prev_atr14
            qty = math.floor(self.cfg.bg5_risk / risk_ps)
            qty = min(qty, math.floor(self.cfg.bg5_pos_cap / r.entry))
            if qty < 1 or used + qty * r.entry > self.cfg.bg5_total_cap:
                continue
            q = (self.broker.latest_quotes([sym]) or {}).get(sym, {})
            last = q.get("ask") if r.side > 0 else q.get("bid")
            through = last and ((r.side > 0 and last >= r.entry) or (r.side < 0 and last <= r.entry))
            cid = f"bg5-{today}-{sym}"
            spec = OrderSpec(cid, sym, "buy" if r.side > 0 else "sell", "market" if through else "stop", qty=qty,
                             stop_price=None if through else float(r.entry), time_in_force="day")
            try:
                self._submit(st, spec, f"BG5 entry (gap {r.gap:+.1%})")
            except BrokerError:
                continue
            used += qty * r.entry
            st["pos"][sym] = {"sleeve": "bg5", "side": int(r.side), "qty": qty, "entry": float(r.entry),
                              "atr": float(r.prev_atr14), "status": "pending", "entry_cid": cid, "day": str(today)}

    # ---- IBS
    def ibs_close(self, st, today):
        snaps = self.broker.snapshots(list(IBS_SYMS))
        engine_held = self._engine_symbols()
        for sym in IBS_SYMS:
            v = ibs_value(snaps.get(sym, {}))
            p = st["pos"].get(sym)
            if p and p["sleeve"] == "ibs" and p["status"] == "open" and p["day"] != str(today):
                if v is not None and v < 0.2:
                    p["day"] = str(today)          # signal again: keep holding one more night
                    self.db.event("info", "daytrade", f"IBS {sym} {v:.2f} < 0.2 again: holding")
                else:
                    self._exit(st, sym, "IBS next close")
                continue
            if p or sym in engine_held or v is None or v >= 0.2:
                continue
            px = snaps[sym]["price"]
            qty = math.floor(self.cfg.ibs_notional / px)
            if qty < 1:
                continue
            cid = f"ibs-{today}-{sym}"
            try:
                self._submit(st, OrderSpec(cid, sym, "buy", "market", qty=qty, time_in_force="cls"), f"IBS entry ({v:.2f})")
            except BrokerError:
                continue
            st["pos"][sym] = {"sleeve": "ibs", "side": 1, "qty": qty, "entry": px, "status": "pending",
                              "entry_cid": cid, "day": str(today)}

    # ---- guards
    def _engine_symbols(self):
        led = self.db.kv_get("ledger") or {}
        return {s.replace("/", "") for s in (led.get("positions") or {})}

    def day_pnl(self, st, today):
        real = sum(t["pnl"] for t in st["trades"] if t["exit_day"] == str(today))
        if not self.cfg.orders:
            return real
        try:
            bpos = {p["symbol"]: p for p in self.broker.list_positions()}
        except BrokerError:
            return real
        unreal = 0.0
        for sym, p in st["pos"].items():
            b = bpos.get(sym)
            if p["status"] == "open" and b and p.get("entry_px"):
                unreal += p["side"] * (b["current_price"] - p["entry_px"]) * p["qty"]
        return real + unreal

    def flatten(self, st, why):
        for sym in list(st["pos"]):
            self._exit(st, sym, why, moc=False)

    # ---- main step
    def step(self):
        now = self.clock()
        today = now.astimezone(ET).date()
        st = self.load()
        if st.get("day") != str(today):
            st.update(day=str(today), done=[], halted=False)
        open_, close_ = self._session(st, today)
        flags = self.db.kv_get("flags") or {}
        self.sync(st, now)
        if open_ is None:
            self.save(st); return "closed"
        if flags.get("emergency") and st["pos"]:
            self.flatten(st, "emergency stop"); st["halted"] = True
        if not st["halted"] and open_ <= now <= close_ and self.day_pnl(st, today) <= -self.cfg.day_loss_cap:
            self.db.event("critical", "daytrade", f"day-trading daily loss cap ${self.cfg.day_loss_cap:,.0f} hit: flattening")
            self.flatten(st, "daily loss cap"); st["halted"] = True
        new_ok = not st["halted"] and not flags.get("paused") and not flags.get("emergency") \
            and not flags.get("drawdown_halt")
        done = st["done"]
        if self.cfg.bg5:
            if "bg5_prep" not in done and open_ - dt.timedelta(minutes=40) <= now < open_ + dt.timedelta(minutes=5):
                try:
                    self.bg5_prep(st, today)
                finally:
                    done.append("bg5_prep")
            if "bg5_entry" not in done and open_ + dt.timedelta(minutes=5, seconds=20) <= now < open_ + dt.timedelta(minutes=30):
                done.append("bg5_entry")
                if new_ok:
                    self.bg5_entries(st, today, open_)
            if "bg5_cutoff" not in done and now >= open_ + dt.timedelta(minutes=120):
                done.append("bg5_cutoff")
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "bg5" and p["status"] == "pending":
                        self._exit(st, sym, "entry window over")
            if "bg5_close" not in done and now >= close_ - dt.timedelta(minutes=11):
                done.append("bg5_close")
                late = now >= close_ - dt.timedelta(minutes=10)
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "bg5":
                        self._exit(st, sym, "close", moc=not late)
        if self.cfg.ibs and "ibs" not in done and close_ - dt.timedelta(minutes=14) <= now < close_ - dt.timedelta(minutes=11):
            done.append("ibs")
            if new_ok:
                self.ibs_close(st, today)
            else:   # still exit yesterday's IBS positions on schedule
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "ibs" and p["status"] == "open" and p["day"] != str(today):
                        self._exit(st, sym, "IBS next close")
        self.save(st)
        return "ok"


def main():  # pragma: no cover - service entry point
    from ..config import load_settings
    from ..broker.alpaca_broker import AlpacaBroker
    from ..db import DB
    from .fetch import get_bars, assets
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = load_settings()
    if not s.is_paper:
        raise SystemExit("daytrade executor is paper only")
    cfg = Cfg.from_env()
    broker = AlpacaBroker(s.api_key, s.api_secret, paper=True, data_feed=s.data_feed)
    db = DB(s.db_path)
    dtr = DayTrader(cfg, broker, db, bars=get_bars, assets=assets)
    log.info("daytrade executor started: orders=%s bg5=%s ibs=%s", cfg.orders, cfg.bg5, cfg.ibs)
    while True:
        try:
            r = dtr.step()
            db.heartbeat("daytrade", "ok", {"orders": cfg.orders, "state": r})
        except Exception as e:  # noqa: BLE001
            log.exception("daytrade step failed")
            db.heartbeat("daytrade", "error", str(e)[:300])
        time.sleep(15)


if __name__ == "__main__":
    main()
