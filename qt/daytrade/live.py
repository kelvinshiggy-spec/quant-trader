"""Paper-order executor for the day-trading sleeves the owner approved for paper orders (2026-12-01).

  BG5  Big-gap first-candle breakout (approved 21:06 UTC, $250 risk per trade). Same rules as forward.bg5_day:
       scanner = $1B+ ADV names (price > $5, avg vol >= 1M, ATR14 >= $0.50, no leveraged funds) ranked by first-5-min
       relative volume (top 20, >= 1) plus top 10 by |gap|/ATR; trade only |gap| >= 7%; direction of the first
       5-minute candle; stop entry at that candle's high/low until 11:30 ET; protective stop 0.5 x ATR14 from the fill;
       exit at the close (market order 3 min before; paper MOC orders expired). Live 5-minute data is IEX (free plan), so relvol is IEX vs IEX history.
  NOISE QQQ noise-area intraday momentum (Zarattini, Aziz & Barbon 2024; qt/fastlane 2026-12-02: 2017-23 +6.8 bps/day
       Holm p 0.009, 2024-26 +7.1 bps/day; EXPERIMENTAL). Champion rules (qt/master): checks at HH:00/HH:30 10:00-15:30 on IEX 1-min bars, VWAP-side
       entries, broker stop at 2 band widths, 3-band-width target, flat by a market order at 15:57 ET. Sized like Topstep 150K at
       1 MNQ (qt/core/config/accounts.json alpaca_paper_mirror).
       Skips the day's check while another sleeve holds the symbol.
  IBS  Index-ETF IBS reversion (owner 21:10 UTC "deploy qualifying strategies to paper"): at 15:56 ET compute
       IBS = (last - day low) / (day high - day low); IBS < 0.2 -> market buy; exit at the next close by a
       market order unless IBS < 0.2 again (then keep holding). Validated in qt/daytrade/ibs_moc_check.py.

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
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ..broker.base import BrokerError, OrderSpec

log = logging.getLogger("daytrade-live")
ET = ZoneInfo("America/New_York")
IBS_SYMS = ("SPY", "QQQ", "IWM", "DIA")
# 2026-12-02: QQQ is reserved for the frozen NOISE forward test (an IBS QQQ position blocked a whole day of NOISE checks)
IBS_SYMS_DEFAULT = "SPY,IWM,DIA"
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
    ibs_syms: tuple = ("SPY", "IWM", "DIA")
    day_loss_cap: float = 1_000.0
    noise: bool = True
    noise_symbol: str = "QQQ"
    noise_account: str = "alpaca_paper_mirror"
    noise_max_notional: float = 100_000.0
    noise_max_entries: int = 12          # duplicate-order circuit breaker: at most one entry per half-hour check
    noise_suspend_dd: float = 6_000.0    # forward MNQ-equivalent drawdown that suspends the sleeve until the owner resumes it
    mnq_collect: bool = True             # daily free MNQ 1-min archive (Yahoo MNQ=F) + proxy agreement check
    close_exit_min: int = 3              # end-of-day exits/entries: plain market orders this many minutes before the close
    noise_resume: str = ""               # one-time owner/operator resume: clears the bot suspension whose 'at' equals this
    test: bool = False                   # TEST sleeve (qt/daytrade/test_orb.py): labelled experimental ORB paper trades
    test_risk: float = 100.0
    test_notional: float = 25_000.0

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        return cls(orders=_b(env, "DAYTRADE_ORDERS", "false"), bg5=_b(env, "DAYTRADE_BG5", "true"),
                   ibs=_b(env, "DAYTRADE_IBS", "true"), bg5_risk=float(env.get("DAYTRADE_BG5_RISK", 250)),
                   bg5_gap=float(env.get("DAYTRADE_BG5_GAP", 0.07)),
                   bg5_pos_cap=float(env.get("DAYTRADE_BG5_POS_CAP", 50_000)),
                   bg5_total_cap=float(env.get("DAYTRADE_BG5_TOTAL_CAP", 100_000)),
                   ibs_notional=float(env.get("DAYTRADE_IBS_NOTIONAL", 12_500)),
                   ibs_syms=tuple(x.strip().upper() for x in env.get("DAYTRADE_IBS_SYMS", IBS_SYMS_DEFAULT).split(",") if x.strip()),
                   day_loss_cap=float(env.get("DAYTRADE_DAY_LOSS_CAP", 1_000)),
                   noise=_b(env, "DAYTRADE_NOISE", "true"), noise_symbol=env.get("DAYTRADE_NOISE_SYMBOL", "QQQ"),
                   noise_account=env.get("DAYTRADE_NOISE_ACCOUNT", "alpaca_paper_mirror"),
                   noise_max_notional=float(env.get("DAYTRADE_NOISE_MAX_NOTIONAL", 100_000)),
                   noise_max_entries=int(env.get("DAYTRADE_NOISE_MAX_ENTRIES", 12)),
                   noise_suspend_dd=float(env.get("DAYTRADE_NOISE_SUSPEND_DD", 6_000)),
                   mnq_collect=_b(env, "DAYTRADE_MNQ_COLLECT", "true"),
                   close_exit_min=int(env.get("DAYTRADE_CLOSE_EXIT_MIN", 3)),
                   noise_resume=str(env.get("DAYTRADE_NOISE_RESUME", "")).strip(),
                   test=_b(env, "DAYTRADE_TEST", "false"), test_risk=float(env.get("DAYTRADE_TEST_RISK", 100)),
                   test_notional=float(env.get("DAYTRADE_TEST_NOTIONAL", 25_000)))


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
    notify: object = field(default=lambda kind, text: None)   # qt.notify.Notifier in production
    data_dir: str | None = None    # permanent CSV trade history goes to <data_dir>/noise/trades.csv
    last_data: str | None = None   # timestamp of the newest market data seen (bar or quote), for the heartbeat
    _mismatch: int = 0

    # ---- state
    def load(self):
        st = self.db.kv_get("daytrade_state") or {}
        st.setdefault("pos", {}); st.setdefault("done", []); st.setdefault("trades", [])
        return st

    def save(self, st):
        st["trades"] = st["trades"][-500:]
        self.db.kv_set("daytrade_state", st)
        # Untracked NOISE-symbol shares are still this executor's to close, so the main engine must not flag them as
        # unexpected (on 2026-12-04 an orphan QQQ short blocked the engine's new entries until the fix at the next open).
        extra = {self.cfg.noise_symbol} if st.get("noise_orphan") else set()
        self.db.kv_set("daytrade_symbols", sorted(set(st["pos"]) | extra))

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
        rec = {"sleeve": p["sleeve"], "symbol": sym, "side": p["side"], "qty": p["qty"],
               "entry_px": p.get("entry_px"), "exit_px": px, "entry_day": p["day"],
               "exit_day": str(now.astimezone(ET).date()), "pnl": round(pnl, 2), "why": why}
        if p["sleeve"] == "noise":
            from ..core.forward import enrich
            ref = p.get("exit_ref")
            if ref is None and why in ("close", "stop"):
                ref = p.get("stop_px") if why == "stop" else px   # no quote at the order: slippage unknown, counted 0
            rec.update(entry_time=p.get("entry_time"), exit_time=now.astimezone(ET).isoformat(timespec="seconds"),
                       entry_ref=p.get("entry"), exit_ref=ref, t=p.get("t"), stop_px=p.get("stop_px"),
                       tgt_px=p.get("tgt_px"), instrument="QQQ (proxy for MNQ)")
            rec = enrich(rec, int(p.get("mnq_contracts") or 1))
            self._record_noise_trade(rec)
        elif str(p["sleeve"]).startswith("test_"):
            from .test_orb import record
            rec.update(entry_time=p.get("entry_time"), exit_time=now.astimezone(ET).isoformat(timespec="seconds"),
                       stop_px=p.get("stop_px"), tgt_px=p.get("tgt_px"), signal=p.get("signal"))
            record(self.db, rec)
            self.notify("trade_close", f"TEST (experimental) {p['sleeve']} {sym} closed ({why}): paper {pnl:+.2f}")
        st["trades"].append(rec)
        self.db.event("info", "daytrade", f"closed {p['sleeve']} {sym} pnl {pnl:+.2f} ({why})")
        if p["sleeve"] == "noise":
            self.notify("trade_close", f"NOISE {sym} {'long' if p['side'] > 0 else 'short'} closed ({why}): "
                                       f"paper {pnl:+.2f}, MNQ-eq {rec.get('mnq_pnl', 0):+.2f}")

    def _record_noise_trade(self, rec):
        """Permanent trade history: kv 'noise_trades' (never trimmed) plus an append-only CSV in the data folder."""
        allt = self.db.kv_get("noise_trades") or []
        allt.append(rec)
        self.db.kv_set("noise_trades", allt)
        try:
            import csv
            if self.data_dir is None:
                from ..config import load_settings
                self.data_dir = load_settings().data_dir
            d = Path(self.data_dir) / "noise"
            d.mkdir(parents=True, exist_ok=True)
            f = d / "trades.csv"
            cols = ["exit_day", "entry_time", "exit_time", "symbol", "instrument", "side", "qty", "entry_ref", "entry_px",
                    "exit_ref", "exit_px", "stop_px", "tgt_px", "why", "pnl", "mnq_contracts", "mnq_pnl", "fees_est",
                    "mnq_fees", "slip_usd", "slip_model_usd", "t"]
            new = not f.exists()
            with f.open("a", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
                if new:
                    w.writeheader()
                w.writerow(rec)
        except Exception as e:  # noqa: BLE001 - the kv copy is the primary record
            log.warning("noise trade CSV append failed: %s", e)

    def _alert(self, st, level, msg, noise=True):
        """Logs, notifies (critical/error alerts go out immediately) and records an incident for the NOISE daily
        report (noise=False for other sleeves, so their problems don't count against the NOISE forward test)."""
        self.db.event(level, "daytrade", msg)
        if noise:
            st.setdefault("noise_incidents", []).append({"at": self.clock().astimezone(ET).isoformat(timespec="seconds"),
                                                         "level": level, "msg": msg})
        self.notify("critical" if level == "critical" else "error", msg)

    def _noise_ctl(self):
        return self.db.kv_get("noise_ctl") or {"suspended": False}

    def _suspend(self, st, reason):
        """Stops new NOISE entries until the owner resumes from the dashboard (kv noise_ctl)."""
        self.db.kv_set("noise_ctl", {"suspended": True, "reason": reason, "at": self.clock().isoformat(), "by": "bot"})
        self._alert(st, "critical", f"NOISE sleeve SUSPENDED: {reason}. Resume only from the dashboard after review.")

    DONE = ("canceled", "expired", "rejected", "done_for_day")

    # ---- reconcile own orders
    def sync(self, st, now):
        for sym, p in list(st["pos"].items()):
            if p["status"] == "pending":
                o = self._order(p["entry_cid"])
                if not self.cfg.orders:
                    continue
                # 2026-12-04: an 86-share QQQ market order was read while 'partially_filled' (48) and the position
                # was booked at 48 shares, leaving 38 untracked. Only a FINISHED order sets the position size.
                status = (o or {}).get("status")
                filled = float((o or {}).get("filled_qty") or 0)
                if o and (status == "filled" or (status in self.DONE and filled > 0)):
                    p.update(status="open", qty=filled, entry_px=float(o["filled_avg_price"]),
                             entry_time=now.astimezone(ET).isoformat(timespec="seconds"))
                    if status != "filled":
                        self.db.event("warning", "daytrade", f"{p['sleeve']} {sym}: entry {status} with {filled:g} "
                                                             f"shares filled; holding {filled:g}")
                    if p["sleeve"] == "bg5":
                        self._protect(st, sym, p)
                elif o and status in self.DONE:
                    st["pos"].pop(sym)
                elif o and filled > 0:
                    p["part_qty"] = filled
            elif p["status"] == "open" and p["sleeve"] == "bg5" and not p.get("stop_cid"):
                self._protect(st, sym, p)
            if p.get("exit_cid") and sym in st["pos"]:
                o = self._order(p["exit_cid"])
                if o and o.get("status") == "filled":
                    self._close_trade(st, sym, float(o["filled_avg_price"]), p.get("exit_why", "exit"), now)
                    continue
                if o and o.get("status") in ("expired", "canceled", "rejected"):
                    # 2026-12-03: Alpaca paper let market-on-close exits expire part-filled, leaving BG5 shares
                    # overnight that nothing would ever close. Book the filled part, then the rest is retried.
                    filled = float(o.get("filled_qty") or 0)
                    why = p.get("exit_why", "exit")
                    if filled and o.get("filled_avg_price"):
                        rest = p["qty"] - filled
                        st["pos"][sym] = dict(p, qty=filled)
                        self._close_trade(st, sym, float(o["filled_avg_price"]), f"{why} (part)", now)
                        p["qty"] = rest
                        st["pos"][sym] = p
                    p.pop("exit_cid", None)
                    p["exit_retries"] = p.get("exit_retries", 0) + 1
                    self._alert(st, "critical", f"{p['sleeve']} {sym}: exit order {o.get('status')} with {filled:g} of "
                                                f"{filled + p['qty']:g} filled; {p['qty']:g} left, closing at market next",
                                noise=p["sleeve"] == "noise")
                    if p["qty"] <= 0:
                        st["pos"].pop(sym)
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

    def _exit(self, st, sym, why, moc=False, tag="", ref=None):
        p = st["pos"][sym]
        if p.get("exit_cid"):
            return
        if ref is not None:
            p["exit_ref"] = ref
        if p["status"] == "pending":
            self._cancel(p["entry_cid"])
            o = None
            for _ in range(6 if self.cfg.orders else 0):
                o = self._order(p["entry_cid"])
                if not o or o.get("status") in self.DONE + ("filled",):
                    break
                time.sleep(0.5)
            filled = float((o or {}).get("filled_qty") or 0)
            if not (o and filled > 0 and o.get("filled_avg_price")):
                st["pos"].pop(sym)
                return
            p.update(status="open", qty=filled, entry_px=float(o["filled_avg_price"]),     # part-filled: close that part
                     entry_time=self.clock().astimezone(ET).isoformat(timespec="seconds"))
            self.db.event("warning", "daytrade", f"{p['sleeve']} {sym}: entry cancelled with {filled:g} filled; closing them")
        if p.get("stop_cid"):
            self._cancel(p["stop_cid"])
            for _ in range(6):   # the exit needs the shares the stop was holding
                o = self._order(p["stop_cid"])
                if not o or o.get("status") in ("canceled", "expired", "rejected", "filled"):
                    break
                time.sleep(0.5)
            if o and o.get("status") == "filled":
                return
        cid = f"{p['sleeve']}x-{self.clock().astimezone(ET).date()}-{sym}{tag}"
        self._submit(st, OrderSpec(cid, sym, "sell" if p["side"] > 0 else "buy", "market", qty=p["qty"],
                                   time_in_force="cls" if moc else "day"), f"exit {why}")
        p["exit_cid"] = cid; p["exit_why"] = why
        if not self.cfg.orders:
            if p["sleeve"] == "noise" and p.get("entry_px"):
                self._close_trade(st, sym, ref if ref is not None else p["entry_px"], why, self.clock())
            else:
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
        held = [s_ for s_, p in st["pos"].items() if p["sleeve"] == "ibs"]   # still exit any IBS position held before
        syms = list(dict.fromkeys(list(self.cfg.ibs_syms) + held))
        snaps = self.broker.snapshots(syms)
        engine_held = self._engine_symbols()
        for sym in syms:
            v = ibs_value(snaps.get(sym, {}))
            p = st["pos"].get(sym)
            if p and p["sleeve"] == "ibs" and p["status"] == "open" and p["day"] != str(today):
                if v is not None and v < 0.2:
                    p["day"] = str(today)          # signal again: keep holding one more night
                    self.db.event("info", "daytrade", f"IBS {sym} {v:.2f} < 0.2 again: holding")
                else:
                    self._exit(st, sym, "IBS next close", moc=False)
                continue
            if p or sym in engine_held or v is None or v >= 0.2:
                continue
            px = snaps[sym]["price"]
            qty = math.floor(self.cfg.ibs_notional / px)
            if qty < 1:
                continue
            cid = f"ibs-{today}-{sym}"
            try:
                self._submit(st, OrderSpec(cid, sym, "buy", "market", qty=qty, time_in_force="day"), f"IBS entry ({v:.2f})")
            except BrokerError:
                continue
            st["pos"][sym] = {"sleeve": "ibs", "side": 1, "qty": qty, "entry": px, "status": "pending",
                              "entry_cid": cid, "day": str(today)}

    # ---- NOISE AREA (strategy: qt/core/noise_area.py; sizing + account rules: qt/core/risk.py, qt/core/config/*.json)
    def noise_prep(self, st, today, open_, close_):
        from ..core import noise_area as na
        from ..core.risk import load_accounts, load_instruments, size
        sym = self.cfg.noise_symbol
        rules = load_accounts()[self.cfg.noise_account]
        inst = load_instruments()[sym]
        if close_ - open_ < dt.timedelta(hours=6, minutes=30):
            st["noise"] = {"date": str(today), "skip": "shortened session"}
            return
        start = dt.datetime.combine(today - dt.timedelta(days=75), dt.time(13), dt.timezone.utc)
        end = dt.datetime.combine(today - dt.timedelta(days=1), dt.time(23, 59), dt.timezone.utc)
        H = self.bars([sym], "1Min", _utc(start), _utc(end))
        H = H[H["t"].dt.tz_convert("America/New_York").dt.date < today]
        h = na.history_unit_sigma(H, inst["half_spread_qqq"])
        if dt.date.fromisoformat(h["last_day"]) < today - dt.timedelta(days=5):
            st["noise"] = {"date": str(today), "skip": f"stale history (last {h['last_day']})"}
            return
        unit_usd = h["unit"] * inst["usd_per_point_qqq"]
        # Size depends ONLY on trailing volatility and the account's fixed drawdown (never on recent P&L), so the bot
        # cannot size up to recover losses. Hard caps: the account's max units and the notional cap.
        qty = size(unit_usd, rules)
        qty = min(qty, math.floor(self.cfg.noise_max_notional / h["prev_close"]))
        mnq_unit = unit_usd / inst["usd_per_point_qqq"] * load_instruments()["MNQ"]["usd_per_point_qqq"]
        mnq = max(1, int(rules.risk_frac * rules.max_drawdown / mnq_unit + 0.5)) if mnq_unit > 0 else 1
        st["noise"] = {"date": str(today), "sigma": h["sigma"], "prev_close": h["prev_close"], "qty": int(qty),
                       "unit_usd": round(unit_usd, 2), "hist_days": h["n"], "last_day": h["last_day"],
                       "account": rules.name, "checks": [], "entries": 0, "mnq_contracts": mnq,
                       "mnq_sigma_usd": round(mnq_unit, 2)}
        self.db.event("info", "daytrade", f"NOISE {sym} ready: {qty} shares (1 sigma = ${unit_usd:.2f}/share, "
                                          f"{rules.risk_frac:.0%} of ${rules.max_drawdown:,.0f} DD, account {rules.name})")

    def _await(self, st, sym, done):
        for _ in range(16):
            self.sync(st, self.clock())
            if done():
                return True
            time.sleep(0.5)
        return False

    def noise_check(self, st, today, open_, t, new_ok):
        from ..core import noise_area as na
        N = st.get("noise") or {}
        if N.get("date") != str(today) or N.get("skip") or not N.get("qty"):
            return
        sym = self.cfg.noise_symbol
        p = st["pos"].get(sym)
        if p and p["sleeve"] != "noise":
            N["checks"].append({"t": t, "skip": f"{sym} held by {p['sleeve']}"}); return
        if p and p["status"] != "open":
            N["checks"].append({"t": t, "skip": f"position {p['status']}"}); return
        b = self.bars([sym], "1Min", _utc(open_), _utc(open_ + dt.timedelta(minutes=t + 1)), feed="iex")
        if b is None or b.empty:
            N["checks"].append({"t": t, "skip": "no bars"})
            self._alert(st, "warning", f"NOISE check {t}: no market data returned; check skipped"); return
        b = b.sort_values("t")
        m = ((b["t"] - pd.Timestamp(open_).tz_convert("UTC")).dt.total_seconds() // 60).astype(int)
        b = b[(m >= 0) & (m <= t)]
        if b.empty:
            N["checks"].append({"t": t, "skip": "no bars"})
            self._alert(st, "warning", f"NOISE check {t}: no bars this session; check skipped"); return
        open_px = float(b["o"].iloc[0])
        price = float(b["c"].iloc[-1])
        self.last_data = str(b["t"].iloc[-1])
        q = (self.broker.latest_quotes([sym]) or {}).get(sym, {})
        if int(m[b.index[-1]]) < t - 2:
            if q.get("bid") and q.get("ask"):
                price = (q["bid"] + q["ask"]) / 2
            else:   # neither a recent bar nor a quote: never trade on stale prices
                N["checks"].append({"t": t, "skip": "stale data"})
                self._alert(st, "warning", f"NOISE check {t}: latest bar is stale and no quote; check skipped")
                return
        tp = (b["h"] + b["l"] + b["c"]) / 3
        vwap = float((tp * b["v"]).sum() / max(b["v"].sum(), 1))
        ub, lb = na.bands(open_px, N["prev_close"], np.asarray(N["sigma"]))
        cur = p["side"] if p else 0
        ex, new = na.decide(cur, price, float(ub[t]), float(lb[t]), vwap, vwap_confirm=na.CHAMPION['vwap_confirm'])
        N["checks"].append({"t": t, "price": round(price, 3), "ub": round(float(ub[t]), 3), "lb": round(float(lb[t]), 3),
                            "vwap": round(vwap, 3), "pos": cur, "new": new})
        if ex:
            self._exit(st, sym, f"noise exit {t}", moc=False, tag=f"-{t}", ref=price)
            if self.cfg.orders and not self._await(st, sym, lambda: sym not in st["pos"]):
                self.db.event("warning", "daytrade", f"NOISE {sym} exit not filled yet; no re-entry this check")
                return
        if new == 0 or not (ex or cur == 0) or not new_ok:
            return
        if sym in self._engine_symbols():
            N["checks"][-1]["skip"] = "symbol held by the main engine"; return
        if N.get("entries", 0) >= self.cfg.noise_max_entries:
            self._alert(st, "critical", f"NOISE entry refused: {N['entries']} entries today already (cap "
                                        f"{self.cfg.noise_max_entries}); possible duplicate-order loop")
            st["noise_halt"] = "entry cap reached"; return
        if new < 0:
            a = self.broker.get_asset(sym)
            if not (a.get("shortable") and a.get("easy_to_borrow", True)):
                N["checks"][-1]["skip"] = "not shortable"; return
        cid = f"noise-{today}-{sym}-{t}"
        try:
            self._submit(st, OrderSpec(cid, sym, "buy" if new > 0 else "sell", "market", qty=N["qty"], time_in_force="day"),
                         f"NOISE entry ({'long' if new > 0 else 'short'}, price {price:.2f} vs UB {ub[t]:.2f} / LB {lb[t]:.2f})")
        except BrokerError as e:
            self._alert(st, "warning", f"NOISE entry refused by broker at check {t}: {e}")
            return
        N["entries"] = N.get("entries", 0) + 1
        st["pos"][sym] = {"sleeve": "noise", "side": int(new), "qty": N["qty"], "entry": price, "status": "pending",
                          "entry_cid": cid, "day": str(today), "sigma_t": float(N["sigma"][t]), "t": t,
                          "mnq_contracts": N.get("mnq_contracts", 1)}
        if not self.cfg.orders:
            st["pos"][sym].update(status="open", entry_px=price,
                                  entry_time=self.clock().astimezone(ET).isoformat(timespec="seconds"))
        else:
            self._await(st, sym, lambda: st["pos"].get(sym, {}).get("status") != "pending")
        p = st["pos"].get(sym)
        if p and p["status"] == "open" and p.get("entry_px"):
            self._noise_brackets(st, sym, p)

    def _noise_brackets(self, st, sym, p):
        """Champion exits: broker-side protective stop at 2 band widths; 3-band-width target watched every cycle."""
        from ..core import noise_area as na
        stop, tgt = na.brackets(p["side"], p["entry_px"], p["sigma_t"], na.CHAMPION["stop_k"], na.CHAMPION["tgt_k"])
        p["stop_px"] = round(stop, 2); p["tgt_px"] = round(tgt, 2)
        self._place_stop(st, sym, p, f"noises-{p['day']}-{sym}-{p['t']}")

    LIVE_STOP = ("new", "accepted", "pending_new", "held", "accepted_for_bidding", "partially_filled", "pending_replace",
                 "replaced", "calculated", "done_for_day")

    def _place_stop(self, st, sym, p, cid):
        """Places the broker-side stop and CONFIRMS the broker accepted it. If it can't be confirmed the position is
        closed at market and the sleeve is suspended: the bot never holds an unprotected position."""
        try:
            self._submit(st, OrderSpec(cid, sym, "sell" if p["side"] > 0 else "buy", "stop", qty=p["qty"],
                                       stop_price=p["stop_px"], time_in_force="day"), "NOISE protective stop")
            p["stop_cid"] = cid
        except BrokerError as e:
            self._alert(st, "critical", f"NOISE {sym}: protective stop refused ({e}); closing the position")
            self._exit(st, sym, "stop not accepted", moc=False, tag="-ns")
            self._suspend(st, "protective stop could not be placed")
            return False
        if not self.cfg.orders:
            p["stop_ok"] = True; return True
        for _ in range(10):
            o = self._order(cid)
            if o and o.get("status") in self.LIVE_STOP + ("filled",):
                p["stop_ok"] = True
                self.db.event("info", "daytrade", f"NOISE {sym}: stop {p['stop_px']} confirmed ({o.get('status')}), "
                                                  f"target {p['tgt_px']} watched")
                return True
            time.sleep(0.5)
        self._alert(st, "critical", f"NOISE {sym}: broker did not confirm the protective stop; closing the position")
        self._exit(st, sym, "stop not confirmed", moc=False, tag="-nc")
        self._suspend(st, "protective stop not confirmed by the broker")
        return False

    def noise_target(self, st):
        for sym, p in list(st["pos"].items()):
            if p["sleeve"] != "noise" or p["status"] != "open" or not p.get("tgt_px") or p.get("exit_cid"):
                continue
            q = (self.broker.latest_quotes([sym]) or {}).get(sym, {})
            bid, ask = q.get("bid"), q.get("ask")
            if q.get("ts") is not None:
                self.last_data = str(q["ts"])
            if (p["side"] > 0 and bid and bid >= p["tgt_px"]) or (p["side"] < 0 and ask and ask <= p["tgt_px"]):
                self._exit(st, sym, "noise target", moc=False, tag="-tgt", ref=bid if p["side"] > 0 else ask)

    def noise_watch(self, st, today, now):
        """Every cycle during the session: leftover positions, stop still live, simulated max-loss breach, target."""
        for sym, p in list(st["pos"].items()):
            if p["sleeve"] != "noise" or p.get("exit_cid"):
                continue
            if p["day"] != str(today):      # should never happen (flat by the close); close it at once
                self._alert(st, "critical", f"NOISE {sym} position from {p['day']} still open at the session start; "
                                            f"closing at market")
                self._exit(st, sym, "leftover position", moc=False, tag="-old")
                continue
            if p["status"] == "open" and p.get("stop_cid") and self.cfg.orders:
                o = self._order(p["stop_cid"])
                if o and o.get("status") in ("canceled", "expired", "rejected", "suspended"):
                    k = p.get("stop_retries", 0)
                    if k >= 1:
                        self._alert(st, "critical", f"NOISE {sym}: protective stop {o.get('status')} again; closing")
                        p.pop("stop_cid", None)
                        self._exit(st, sym, "stop lost", moc=False, tag="-sl")
                        self._suspend(st, "protective stop was cancelled twice")
                        continue
                    p["stop_retries"] = k + 1
                    self._alert(st, "warning", f"NOISE {sym}: protective stop was {o.get('status')}; placing it again")
                    p.pop("stop_cid", None)
                    self._place_stop(st, sym, p, f"noises-{p['day']}-{sym}-{p['t']}-r{k + 1}")
            elif p["status"] == "open" and not p.get("stop_cid") and p.get("entry_px") and p.get("stop_px") is None:
                self._noise_brackets(st, sym, p)   # filled after the check's wait: protect it now
        self.noise_target(st)
        self.noise_breach(st, today)

    def noise_intraday_mnq(self, st, today):
        """Today's MNQ-equivalent P&L of the NOISE sleeve: closed trades + open position at the quote mid."""
        from ..core.forward import MNQ_USD_PER_QQQ, MNQ_ROUND_TRIP, enrich
        real = sum(enrich(t).get("mnq_pnl", 0) for t in st["trades"] if t["sleeve"] == "noise" and t["exit_day"] == str(today))
        unreal = 0.0
        for sym, p in st["pos"].items():
            if p["sleeve"] == "noise" and p["status"] == "open" and p.get("entry_px"):
                q = (self.broker.latest_quotes([sym]) or {}).get(sym, {})
                if q.get("bid") and q.get("ask"):
                    n = int(p.get("mnq_contracts") or 1)
                    unreal += p["side"] * ((q["bid"] + q["ask"]) / 2 - p["entry_px"]) * MNQ_USD_PER_QQQ * n - MNQ_ROUND_TRIP * n
        return real + unreal

    def noise_breach(self, st, today):
        """Topstep-style max loss is breached in REAL TIME: if the simulated balance touches the floor, flatten."""
        if st.get("noise_halt") or not any(p["sleeve"] == "noise" for p in st["pos"].values()):
            return
        G = self.db.kv_get("noise_guard") or {}
        bal, floor = G.get("bal", 0.0), G.get("floor", -4500.0)
        cur = bal + self.noise_intraday_mnq(st, today)
        if cur <= floor:
            self._alert(st, "critical", f"NOISE simulated challenge max loss hit intraday (balance {cur:,.0f} <= floor "
                                        f"{floor:,.0f}); flattening, no more entries today")
            for sym, p in list(st["pos"].items()):
                if p["sleeve"] == "noise":
                    self._exit(st, sym, "simulated max loss", moc=False, tag="-mll")
            st["noise_halt"] = "simulated max loss"

    def noise_orphan_scan(self, st):
        """Outside the session: remembers NOISE-symbol shares at the broker the bot doesn't track (closed by
        noise_reconcile at the next open), so they are published as this executor's and don't block the engine."""
        sym = self.cfg.noise_symbol
        mine = [p for s_, p in st["pos"].items() if s_ == sym]
        if not self.cfg.orders or sym in self._engine_symbols() or any(p["status"] == "pending" or p.get("exit_cid") for p in mine):
            return
        try:
            b = {p["symbol"]: p for p in self.broker.list_positions()}.get(sym)
        except BrokerError:
            return
        have = float(b["qty"]) if b else 0.0
        if b and str(b.get("side", "long")).lower() == "short" and have > 0:
            have = -have
        want = sum(p["side"] * p["qty"] for p in mine if p["status"] == "open")
        if abs(have - want) > 1e-6:
            if st.get("noise_orphan") != have - want:
                self.db.event("warning", "daytrade", f"NOISE: {have - want:+g} untracked {sym} shares at the broker; "
                                                     f"they will be closed at the next open")
            st["noise_orphan"] = have - want
        else:
            st.pop("noise_orphan", None)

    def noise_reconcile(self, st, now, today=None):
        """Broker position in the NOISE symbol must equal what this executor thinks it holds. After 3 cycles in a row
        of disagreement: shares the bot doesn't know about (the broker holds MORE on the same side, or holds shares
        while the bot is flat) are closed at market; the first time in a day that is the whole response, a repeat
        the same day also suspends the sleeve. Anything else (the bot thinks it holds more than the broker) suspends."""
        sym = self.cfg.noise_symbol
        today = str(today or now.astimezone(ET).date())
        mine = [p for s_, p in st["pos"].items() if s_ == sym]
        if not self.cfg.orders or sym in self._engine_symbols() or any(p["status"] == "pending" or p.get("exit_cid") for p in mine):
            self._mismatch = 0; return
        fix = st.get("noise_fix") or {}
        if fix.get("date") != today:
            fix = {"date": today, "n": 0}
        if fix.get("cid"):
            o = self._order(fix["cid"])
            if o and o.get("status") not in ("filled",) + self.DONE:
                return                                     # our correcting order is still working
            if o and float(o.get("filled_qty") or 0) > 0 and o.get("filled_avg_price"):
                q = float(o["filled_qty"]) * (1 if fix["side"] == "sell" else -1)   # shares the fix closed (+ = long)
                pnl = q * (float(o["filled_avg_price"]) - fix["avg"]) if fix.get("avg") else 0.0
                st["trades"].append({"sleeve": "noise-fix", "symbol": sym, "side": 1 if q > 0 else -1, "qty": abs(q),
                                     "entry_px": fix.get("avg"), "exit_px": float(o["filled_avg_price"]),
                                     "entry_day": fix.get("since", today), "exit_day": today, "pnl": round(pnl, 2),
                                     "why": "untracked broker shares closed (execution error, not a strategy trade)"})
                self.db.event("warning", "daytrade", f"NOISE fix: {abs(q):g} untracked {sym} shares closed at "
                                                     f"{float(o['filled_avg_price']):.3f}, paper {pnl:+.2f}")
            fix.pop("cid", None)
            st["noise_fix"] = fix
        try:
            bpos = {p["symbol"]: p for p in self.broker.list_positions()}
        except BrokerError:
            return
        b = bpos.get(sym)
        have = float(b["qty"]) if b else 0.0
        if b and str(b.get("side", "long")).lower() == "short" and have > 0:
            have = -have
        want = sum(p["side"] * p["qty"] for p in mine if p["status"] == "open")
        if abs(have - want) < 1e-6:
            self._mismatch = 0; st.pop("noise_orphan", None); return
        self._mismatch += 1
        if self._mismatch < 3:
            return
        self._mismatch = 0
        extra = have - want
        orphan = have != 0 and (want == 0 or (have * want > 0 and abs(have) > abs(want)))
        if not orphan:
            self._alert(st, "critical", f"NOISE position mismatch on {sym}: broker {have:g}, bot {want:g} for 3 checks")
            self._suspend(st, f"broker position {have:g} vs expected {want:g} in {sym}")
            st["noise_fix"] = fix
            return
        fix["n"] += 1
        side = "sell" if extra > 0 else "buy"
        cid = f"noisefix-{today}-{sym}-{fix['n']}"
        self._alert(st, "critical", f"NOISE position mismatch on {sym}: broker {have:g}, bot {want:g}; closing the "
                                    f"{abs(extra):g} untracked shares at market")
        try:
            self._submit(st, OrderSpec(cid, sym, side, "market", qty=abs(extra), time_in_force="day"),
                         "NOISE close untracked shares")
            fix.update(cid=cid, side=side, avg=float(b.get("avg_entry_price") or 0) or None,
                       since=fix.get("since", today))
        except BrokerError as e:
            self._alert(st, "critical", f"NOISE: order to close untracked {sym} shares refused ({e})")
            self._suspend(st, f"could not close untracked {sym} shares: broker {have:g} vs expected {want:g}")
        if fix["n"] >= 2:
            self._suspend(st, f"untracked {sym} shares found twice today (broker {have:g} vs expected {want:g})")
        st["noise_fix"] = fix

    def noise_eod(self, st, today):
        """After the close: day record, simulated challenge update (MNQ-equivalent), reports, milestone checks."""
        from ..core import forward as fw
        from ..core.risk import Guard, load_accounts
        rules = load_accounts()[self.cfg.noise_account]
        N = st.get("noise") or {}
        todays = [fw.enrich(t) for t in st["trades"] if t["sleeve"] == "noise" and t["exit_day"] == str(today)]
        pnl = sum(t.get("mnq_pnl", 0) for t in todays)
        G = self.db.kv_get("noise_guard") or {"bal": 0.0, "peak": 0.0, "best_day": 0.0, "status": "active",
                                               "start": str(today), "days": 0, "history": []}
        g = Guard(rules, G["bal"], G["peak"], G["best_day"], G["status"])
        g.end_day(pnl)
        G.update(bal=round(g.bal, 2), peak=round(g.peak, 2), best_day=round(g.best_day, 2), status=g.status,
                 days=G["days"] + 1, floor=round(g.floor, 2), target=rules.profit_target,
                 target_now=round(max(rules.profit_target or 0, g.best_day / rules.consistency) if rules.consistency else (rules.profit_target or 0), 2),
                 pnl_basis="MNQ-equivalent from QQQ paper fills")
        if g.status != "active":
            G["history"].append({"start": G["start"], "end": str(today), "result": g.status, "bal": G["bal"], "days": G["days"]})
            self._alert(st, "warning" if g.status == "failed" else "info",
                        f"NOISE simulated {rules.name} challenge {g.status.upper()} after {G['days']} days "
                        f"(balance {G['bal']:+,.0f}); a new simulated attempt starts next session")
            G.update(bal=0.0, peak=0.0, best_day=0.0, status="active", start=str(today + dt.timedelta(days=1)), days=0,
                     floor=round(-rules.max_drawdown, 2))
        self.db.kv_set("noise_guard", G)
        # day record (zero-trade days included)
        checks = N.get("checks", [])
        expected = 0 if N.get("skip") else fw.CHECKS_PER_FULL_SESSION
        ran = [c for c in checks if "skip" not in c]
        seen = {c["t"] for c in checks}
        from ..core.noise_area import CHECKS
        why = [f"{c['t']}: {c['skip']}" for c in checks if "skip" in c] + \
              [f"{t}: not run (bot not running or late)" for t in CHECKS if t not in seen and expected]
        inc = st.pop("noise_incidents", [])
        try:
            errs = self.db.one("SELECT COUNT(*) AS n FROM events WHERE kind='daytrade' AND level IN ('warning','critical','error') "
                               "AND ts >= ?", (dt.datetime.combine(today, dt.time(4), dt.timezone.utc).isoformat(),))["n"]
        except Exception:  # noqa: BLE001
            errs = len(inc)
        rec = {"date": str(today), "trades": len(todays), "pnl": round(sum(t["pnl"] for t in todays), 2),
               "mnq_pnl": round(pnl, 2), "checks_expected": expected, "checks_run": len(ran),
               "checks_missed": max(0, expected - len(ran)), "missed_why": why, "incidents": inc, "errors": int(errs),
               "skip": N.get("skip"), "qty": N.get("qty"), "mnq_contracts": N.get("mnq_contracts")}
        days = [d for d in (self.db.kv_get("noise_days") or []) if d["date"] != str(today)] + [rec]
        self.db.kv_set("noise_days", days)
        S = fw.full(self.db.kv_get("noise_trades") or [], days)
        body = fw.daily_report(str(today), S, rec, G, rules.name)
        self._report("noise_daily", str(today), body, S)
        self.notify("daily_report", body)
        # milestone escalation (pre-registered bands): fail -> suspend, warning -> alert
        seen_ms = self.db.kv_get("noise_milestones") or {}
        for m in S["milestones"]:
            if m["status"] in ("pending",) or seen_ms.get(m["name"]) == m["status"]:
                continue
            seen_ms[m["name"]] = m["status"]
            if m["status"] == "fail":
                self._suspend(st, f"forward milestone '{m['name']}' FAILED its pre-registered band")
            elif m["status"] == "warning":
                self._alert(st, "warning", f"forward milestone '{m['name']}': WARNING, review needed")
        self.db.kv_set("noise_milestones", seen_ms)
        if S["mnq"]["max_dd_days"] <= -self.cfg.noise_suspend_dd and not self._noise_ctl().get("suspended"):
            self._suspend(st, f"forward drawdown {S['mnq']['max_dd_days']:,.0f} beyond the ${self.cfg.noise_suspend_dd:,.0f} limit")
        st.pop("noise_incidents", None)
        # weekly report on the week's last session
        try:
            cal = self.broker.get_calendar(today + dt.timedelta(days=1), today + dt.timedelta(days=10))
            nxt = dt.date.fromisoformat(str(cal[0]["date"])[:10]) if cal else None
        except Exception:  # noqa: BLE001
            nxt = None
        if nxt is None or nxt.isocalendar()[1] != today.isocalendar()[1]:
            wk = str(today - dt.timedelta(days=today.weekday()))
            body = fw.weekly_report(wk, S, G, rules.name)
            self._report("noise_weekly", wk, body, S)
            self.notify("daily_report", body)

    def mnq_collect(self, today):
        """Free actual-MNQ archive (Yahoo MNQ=F, last ~30 days of 1-min bars) + QQQ-vs-MNQ signal agreement."""
        from ..core import mnq_data as md
        try:
            m = md.fetch_yahoo("MNQ=F", days=29)
            path, n = md.append_archive(m, self.data_dir or ".")
            M = pd.read_parquet(path)
            start = M["t"].min().to_pydatetime() - dt.timedelta(days=30)
            end = dt.datetime.combine(today, dt.time(23, 59), dt.timezone.utc)
            Q = self.bars([self.cfg.noise_symbol], "1Min", _utc(start), _utc(end))
            r = md.compare(Q[["t", "o", "h", "l", "c", "v"]], M)
            r.update(last_error=None, last_error_day=None, archive_rows=n, archive_first=str(M["t"].min()), archive_last=str(M["t"].max()),
                     updated=self.clock().isoformat(timespec="seconds"), source="Yahoo Finance MNQ=F (free, unofficial)")
            self.db.kv_set("mnq_check", r)
            self.db.event("info", "daytrade", f"MNQ archive {n} rows; QQQ-vs-MNQ check agreement "
                                              f"{r.get('check_agreement')} over {r.get('sessions')} sessions")
        except Exception as e:  # noqa: BLE001 - free source, may be unavailable; never affects trading
            self.db.event("warning", "daytrade", f"MNQ data collection failed: {str(e)[:200]}")
            self.db.kv_set("mnq_check", {**(self.db.kv_get("mnq_check") or {}), "last_error": str(e)[:200],
                                         "last_error_day": str(today), "updated": self.clock().isoformat(timespec="seconds")})

    def _report(self, kind, period, text, S):
        import json as _json
        try:
            self.db.insert("reports", {"kind": kind, "period": period, "created_at": self.clock().isoformat(),
                                       "body": _json.dumps({"text": text, "summary": {k: v for k, v in S.items() if not k.startswith("_")}}),
                                       "csv": None})
        except Exception as e:  # noqa: BLE001
            log.warning("report insert failed: %s", e)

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
            st.pop("noise_halt", None)
        open_, close_ = self._session(st, today)
        flags = self.db.kv_get("flags") or {}
        self.sync(st, now)
        if self.cfg.noise and "noise_orphan_scan" not in st["done"]:
            st["done"].append("noise_orphan_scan")     # once a day (and after each restart's first step on a new day)
            self.noise_orphan_scan(st)
        if open_ is None:
            self.save(st); return "closed"
        if flags.get("emergency") and st["pos"]:
            self.flatten(st, "emergency stop"); st["halted"] = True
        if not st["halted"] and open_ <= now <= close_ and self.day_pnl(st, today) <= -self.cfg.day_loss_cap:
            self.db.event("critical", "daytrade", f"day-trading daily loss cap ${self.cfg.day_loss_cap:,.0f} hit: flattening")
            self.flatten(st, "daily loss cap"); st["halted"] = True
        # 2026-12-03/04: Alpaca paper let market-on-close orders expire (part-filled, then unfilled), so every sleeve
        # now exits with a plain market order a few minutes before the close, retried if the broker drops it.
        exit_at = close_ - dt.timedelta(minutes=self.cfg.close_exit_min)
        if open_ <= now < exit_at:
            for sym, p in list(st["pos"].items()):
                if p["sleeve"] == "bg5" and p["day"] != str(today) and not p.get("exit_cid") and p["status"] == "open":
                    self._alert(st, "critical", f"bg5 {sym}: {p['qty']:g} shares left from {p['day']}; closing at market",
                                noise=False)
                    self._exit(st, sym, "leftover position", moc=False, tag="-old")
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
            if "bg5_close" not in done and now >= exit_at:
                done.append("bg5_close")
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "bg5":
                        self._exit(st, sym, "close", moc=False, tag="-c")
        if self.cfg.noise:
            from ..core.noise_area import CHECKS
            ctl = self._noise_ctl()
            if (self.cfg.noise_resume and ctl.get("suspended") and ctl.get("by") == "bot"
                    and str(ctl.get("at")) == self.cfg.noise_resume):
                # One-time resume of ONE specific bot suspension (matched by its timestamp) after its cause was fixed
                # and redeployed. Any other or later suspension still needs the owner's Resume on the dashboard.
                ctl = {"suspended": False, "reason": f"resumed after fix: {ctl.get('reason')}",
                       "at": now.isoformat(), "by": "operator (redeploy)", "previous": ctl}
                self.db.kv_set("noise_ctl", ctl)
                self.db.event("warning", "daytrade", f"NOISE sleeve resumed after redeploy ({ctl['reason']})")
            noise_ok = new_ok and not ctl.get("suspended") and not st.get("noise_halt")
            if ctl.get("flatten"):   # owner's kill switch from the bot tab: close NOISE positions now, stay suspended
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "noise":
                        self._exit(st, sym, "owner flatten", moc=False, tag="-k")
                self.db.kv_set("noise_ctl", {**ctl, "flatten": False})
                self._alert(st, "warning", "NOISE positions flattened by the owner's kill switch; sleeve suspended")
            if "noise_prep" not in done and open_ - dt.timedelta(minutes=40) <= now < open_ + dt.timedelta(minutes=29):
                try:
                    self.noise_prep(st, today, open_, close_)
                except Exception as e:  # noqa: BLE001
                    self.db.event("warning", "daytrade", f"NOISE prep failed: {e}")
                finally:
                    done.append("noise_prep")
            for t in CHECKS:
                at = open_ + dt.timedelta(minutes=t + 1, seconds=5)
                if f"noise_{t}" not in done and at <= now < at + dt.timedelta(minutes=4):
                    done.append(f"noise_{t}")
                    self.noise_check(st, today, open_, t, noise_ok)
            if open_ <= now < exit_at:
                self.noise_watch(st, today, now)
                self.noise_reconcile(st, now, today)
            if "noise_close" not in done and now >= exit_at:
                done.append("noise_close")
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "noise":
                        q = (self.broker.latest_quotes([sym]) or {}).get(sym, {}) if p["status"] == "open" else {}
                        ref = (q["bid"] if p["side"] > 0 else q["ask"]) if q.get("bid") and q.get("ask") else None
                        self._exit(st, sym, "close", moc=False, tag="-c", ref=ref)
            if "noise_flat_check" not in done and now >= close_ + dt.timedelta(minutes=3):
                done.append("noise_flat_check")
                left = [s_ for s_, p in st["pos"].items() if p["sleeve"] == "noise"]
                if left:
                    self._alert(st, "critical", f"NOISE position(s) {left} still open after the close; they will be closed "
                                                f"at the next open")
            if "noise_eod" not in done and now >= close_ + dt.timedelta(minutes=5) and (st.get("noise") or {}).get("date") == str(today):
                done.append("noise_eod")
                self.noise_eod(st, today)
            for k, mins in enumerate((25, 85, 145)):     # up to 3 tries an hour apart (free source, rate-limited)
                key = "mnq_collect" if k == 0 else f"mnq_collect{k}"
                if key not in done and now >= close_ + dt.timedelta(minutes=mins) and self.cfg.mnq_collect:
                    done.append(key)
                    mc = self.db.kv_get("mnq_check") or {}
                    ok_today = str(mc.get("updated", "")).startswith(str(today)) and not mc.get("last_error_day")
                    if k == 0 or not ok_today:     # retry unless today's download already succeeded
                        self.mnq_collect(today)
        if self.cfg.test:
            from .test_orb import TestSleeve
            ts = TestSleeve(self)
            if "test_prep" not in done and open_ - dt.timedelta(minutes=40) <= now < exit_at:
                done.append("test_prep")
                try:
                    ts.prep(st, today)
                except Exception as e:  # noqa: BLE001
                    self.db.event("warning", "daytrade", f"TEST sleeve prep failed: {e}")
            if open_ <= now < exit_at:
                try:
                    ts.check(st, today, open_, now, new_ok)
                except Exception as e:  # noqa: BLE001 - the test sleeve must never break the other sleeves
                    self.db.event("warning", "daytrade", f"TEST sleeve check failed: {e}")
                try:
                    ts.watch(st, today)
                except Exception as e:  # noqa: BLE001
                    self.db.event("warning", "daytrade", f"TEST sleeve watch failed: {e}")
            if "test_close" not in done and now >= exit_at:
                done.append("test_close")
                ts.close_all(st)
            if "test_eod" not in done and now >= close_ + dt.timedelta(minutes=5):
                done.append("test_eod")
                ts.eod(st, today)
        # A closing exit the broker dropped (sync books any filled part and clears the order): send it again at market,
        # at most twice, while the market is still open.
        for sym, p in list(st["pos"].items()):
            if ((f"{p['sleeve']}_close" in done or (p["sleeve"].startswith("test_") and "test_close" in done)) and exit_at <= now < close_ and p["status"] == "open"
                    and not p.get("exit_cid") and p.get("exit_retries", 0) <= 2 and (p["sleeve"] in ("noise", "bg5") or p["sleeve"].startswith("test_"))):
                self._exit(st, sym, "close", moc=False, tag=f"-c{p.get('exit_retries', 0) + 1}")
        ibs_at = exit_at - dt.timedelta(minutes=1)
        if self.cfg.ibs and "ibs" not in done and ibs_at <= now < close_ - dt.timedelta(minutes=1):
            done.append("ibs")
            if new_ok:
                self.ibs_close(st, today)
            else:   # still exit yesterday's IBS positions on schedule
                for sym, p in list(st["pos"].items()):
                    if p["sleeve"] == "ibs" and p["status"] == "open" and p["day"] != str(today):
                        self._exit(st, sym, "IBS next close", moc=False)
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
    from ..notify import Notifier
    dtr = DayTrader(cfg, broker, db, bars=get_bars, assets=assets, notify=Notifier(s, db), data_dir=s.data_dir)
    log.info("daytrade executor started: orders=%s bg5=%s ibs=%s noise=%s", cfg.orders, cfg.bg5, cfg.ibs, cfg.noise)
    fails, down_since = 0, None
    while True:
        try:
            r = dtr.step()
            if fails >= 4:
                dtr.notify("connection_lost", f"daytrade executor recovered after {fails} failed cycles "
                                              f"(down since {down_since}); state re-synced from the broker")
            fails, down_since = 0, None
            ctl = db.kv_get("noise_ctl") or {}
            db.heartbeat("daytrade", "ok", {"orders": cfg.orders, "state": r, "last_data": dtr.last_data,
                                            "noise_suspended": bool(ctl.get("suspended")), "live_enabled": False})
        except Exception as e:  # noqa: BLE001 - network/broker errors: keep retrying with backoff, never exit
            fails += 1
            down_since = down_since or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
            log.exception("daytrade step failed (%d in a row)", fails)
            db.heartbeat("daytrade", "error", str(e)[:300])
            if fails == 4:   # ~1-2 minutes of failures: tell the owner (broker stops stay in place at Alpaca)
                dtr.notify("connection_lost", f"daytrade executor failing for {fails} cycles: {str(e)[:200]}. "
                                              f"Broker-side stops remain active; retrying automatically.")
            time.sleep(min(15 * fails, 120) - 15 if fails > 1 else 0)
        time.sleep(15)


if __name__ == "__main__":
    main()
