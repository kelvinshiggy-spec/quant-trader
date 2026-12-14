"""Broker-independent runner for the FROZEN Improved Noise Area strategy on a futures adapter (IBKR paper first).

Layers (owner's standing rule, 2026-12-02): strategy = qt/core/noise_area.py (pure, frozen, unchanged here);
risk = qt/core/risk.py + qt/core/config/accounts.json; execution = any adapter with the interface of
qt/core/execution.SimFuturesAdapter (qt/ibkr/adapter.IBKRAdapter is the first real one).

Signal source (IBKR_SIGNAL):
  qqq  (default, $0) QQQ 1-minute bars from Alpaca's free feed, exactly as validated (QQQ was the MNQ proxy in every
       test). Bands are relative (sigma = fraction of price), so the stop and target are applied to the MNQ fill.
  mnq  MNQ 1-minute bars from IBKR itself. Needs a CME real-time subscription (USD 1.55/month non-pro, funded account
       with USD 500+): NOT the default; the owner must approve the fee first.

Session rules as frozen (FINAL_BOT_CONFIG.json): checks at HH:00/HH:30 10:00-15:30 ET on the bar that just closed,
market orders, VWAP-side entries, broker-side stop at 2 band widths + target at 3 band widths (one OCA group), flat at
the close (MNQ keeps trading after 16:00 ET, so the runner closes at 15:59 ET), shortened sessions skipped.
Size = max(1, round(0.15 x 4,500 / trailing-20-day daily P&L sigma per MNQ)), hard cap IBKR_MAX_CONTRACTS.

Safety: orders only when IBKR_ORDERS=true (otherwise logs what it would do); paper accounts only (adapter); entry cap
per day; daily loss stop; owner kill switch kv 'ibkr_ctl' {"suspended": true}; never holds a position without a
confirmed broker stop (closes and suspends instead); every entry also gets a broker-side market order that only
activates at 15:59 ET (same OCA group), so the position is closed at IBKR even if the bot is down; flattens any MNQ
position on the account at the close (use a paper account dedicated to the bot)."""
from __future__ import annotations

import datetime as dt
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import noise_area as na
from .risk import load_accounts, load_instruments

log = logging.getLogger("noise-runner")
ET = ZoneInfo("America/New_York")
CHECK_WINDOW = dt.timedelta(minutes=5)     # a check that could not run within 5 minutes is skipped, never late
LEGS = (("-s", "stop"), ("-t", "target"), ("-c", "end of session (broker timed exit)"))


def _f(x, default=0.0):
    """Any broker number (float, int, decimal.Decimal, numeric string, None) as a plain float."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    return v if v == v and abs(v) < 1e30 else default


def _b(env, k, d):
    return str(env.get(k, d)).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class RunnerCfg:
    orders: bool = False
    signal: str = "qqq"                  # qqq | mnq
    account: str = "ibkr_paper_150k_mirror"
    max_contracts: int = 2
    max_entries: int = 12
    day_loss_cap: float = 1000.0
    prefix: str = "ibkr"                 # kv keys, client order ids, data folder

    @classmethod
    def from_env(cls, env):
        return cls(orders=_b(env, "IBKR_ORDERS", "false"), signal=env.get("IBKR_SIGNAL", "qqq").strip().lower(),
                   account=env.get("IBKR_ACCOUNT_PROFILE", "ibkr_paper_150k_mirror"),
                   max_contracts=int(env.get("IBKR_MAX_CONTRACTS", 2)), max_entries=int(env.get("IBKR_MAX_ENTRIES", 12)),
                   day_loss_cap=float(env.get("IBKR_DAY_LOSS_CAP", 1000)))


def session_times(day: dt.date):
    """(open, close) in UTC for a NYSE session, None on holidays. Uses exchange_calendars (already a dependency)."""
    import exchange_calendars as xc
    cal = xc.get_calendar("XNYS")
    ts = pd.Timestamp(day)
    if not cal.is_session(ts):
        return None
    return cal.session_open(ts).to_pydatetime(), cal.session_close(ts).to_pydatetime()


@dataclass
class NoiseRunner:
    cfg: RunnerCfg
    ad: object                     # futures adapter
    db: object
    bars: object                   # callable(start_utc, end_utc) -> long frame (t, o, h, l, c, v) of the signal symbol
    clock: object = field(default=lambda: dt.datetime.now(dt.timezone.utc))
    notify: object = field(default=lambda kind, text: None)
    sessions: object = session_times
    data_dir: str | None = None
    last_data: str | None = None
    _flat_at: dt.datetime | None = None

    # ------------------------------------------------------------ state
    @property
    def k(self):
        return self.cfg.prefix + "_noise"

    def load(self):
        st = self.db.kv_get(self.k + "_state") or {}
        st.setdefault("pos", None); st.setdefault("trades", [])
        return st

    def save(self, st):
        st["trades"] = st["trades"][-200:]
        self.db.kv_set(self.k + "_state", st)

    def ctl(self):
        return self.db.kv_get(self.cfg.prefix + "_ctl") or {"suspended": False}

    def event(self, level, msg):
        log.log(logging.WARNING if level in ("warning", "critical", "error") else logging.INFO, msg)
        self.db.event(level, self.cfg.prefix, msg)
        if level in ("critical", "error"):
            self.notify("risk_alert", f"IBKR MNQ: {msg}")

    def suspend(self, st, reason):
        self.db.kv_set(self.cfg.prefix + "_ctl", {"suspended": True, "reason": reason, "at": self.clock().isoformat(), "by": "bot"})
        self.event("critical", f"SUSPENDED: {reason}. New entries stop until the owner resumes.")

    # ------------------------------------------------------------ data
    def _history(self, today):
        start = dt.datetime.combine(today - dt.timedelta(days=75), dt.time(13), dt.timezone.utc)
        end = dt.datetime.combine(today - dt.timedelta(days=1), dt.time(23, 59), dt.timezone.utc)
        H = self.bars(start, end)
        return H[H["t"].dt.tz_convert("America/New_York").dt.date < today]

    def prep(self, st, today, open_, close_):
        inst = load_instruments()
        rules = load_accounts()[self.cfg.account]
        D = {"date": str(today), "checks": [], "entries": 0, "contract": None}
        st["day"] = D
        if close_ - open_ < dt.timedelta(hours=6, minutes=30):
            D["skip"] = "shortened session"; return
        H = self._history(today)
        if self.cfg.signal == "qqq":
            h = na.history_unit_sigma(H, inst["QQQ"]["half_spread_qqq"])
            unit_usd = h["unit"] * inst["MNQ"]["usd_per_point_qqq"]          # 1 MNQ ~ 82 QQQ shares
        else:
            h = na.history_unit_sigma(H, 0.125)                              # half a 0.25-point tick
            unit_usd = h["unit"] * self.ad.multiplier                         # $2 per MNQ point
        if not math.isfinite(unit_usd) or dt.date.fromisoformat(h["last_day"]) < today - dt.timedelta(days=5):
            D["skip"] = f"history unusable (last {h['last_day']}, unit {unit_usd})"
            self.event("warning", f"day skipped: {D['skip']}"); return
        n = max(1, int(rules.risk_frac * rules.max_drawdown / unit_usd + 0.5)) if unit_usd > 0 else 1   # frozen formula
        n = min(n, rules.max_contracts, self.cfg.max_contracts)
        D.update(sigma=h["sigma"], prev_close=h["prev_close"], qty=int(n), sigma_usd=round(unit_usd, 2),
                 contract=self.ad.label() if self.ad.front(today) else None, account=rules.name)
        self.event("info", f"ready {today}: {n} x {D['contract']} (1 daily sigma = ${unit_usd:.0f} per contract, "
                           f"signal {self.cfg.signal.upper()}, orders {'ON' if self.cfg.orders else 'OFF (dry run)'})")

    def _today_bars(self, open_, t):
        b = self.bars(open_, open_ + dt.timedelta(minutes=t + 1))
        if b is None or b.empty:
            return None
        b = b.sort_values("t")
        m = ((b["t"] - pd.Timestamp(open_).tz_convert("UTC")).dt.total_seconds() // 60).astype(int)
        b = b[(m >= 0) & (m <= t)]
        if b.empty or int(m[b.index[-1]]) < t - 2:       # never decide on stale prices
            return None
        return b

    # ------------------------------------------------------------ orders
    def _send(self, cid, side, qty, why, contract=None):
        name = contract or self.ad.label()
        if not self.cfg.orders:
            self.event("info", f"[orders off] would {why}: {side} {qty} {name}")
            return {"cid": cid, "status": "filled", "filled_qty": qty, "avg_price": self._mark(), "dry": True}
        o = self.ad.market(cid, side, qty, contract=contract) if contract else self.ad.market(cid, side, qty)
        self.event("info", f"{why}: {side} {qty} {name} -> {o.get('status')}")
        return o

    def _mark(self):
        q = self.ad.quote() or {}
        if q.get("bid") and q.get("ask"):
            return (q["bid"] + q["ask"]) / 2
        return q.get("last")

    def _wait(self, cid, sec=15.0):
        if not self.cfg.orders:
            return {"status": "filled"}
        o = None
        for _ in range(int(sec / 0.5)):
            o = self.ad.order(cid)
            if o and o["status"] in ("filled", "canceled", "rejected"):
                return o
            self.ad.sleep(0.5)
        return o

    def _protect(self, st, p):
        stop, tgt = na.brackets(p["side"], p["entry_px"], p["sigma_t"], na.CHAMPION["stop_k"], na.CHAMPION["tgt_k"])
        p["stop_px"], p["tgt_px"] = round(stop, 2), round(tgt, 2)
        if not self.cfg.orders:
            p["protected"] = True; return True
        try:
            r = self.ad.protect(p["cid"], p["side"], p["qty"], stop, tgt, flat_at=self._flat_at)
        except Exception as e:  # noqa: BLE001
            r = {"error": str(e)}
        ok = False
        for _ in range(10):
            o = self.ad.order(p["cid"] + "-s")
            if o and o["status"] in ("accepted", "filled"):
                ok = True; break
            self.ad.sleep(0.5)
        if ok:
            p["protected"] = True
            c = self.ad.order(p["cid"] + "-c") if self._flat_at else None
            p["timed_exit"] = bool(c and c["status"] in ("accepted", "filled"))
            self.event("info", f"stop {p['stop_px']} / target {p['tgt_px']} placed at IBKR (one cancels the other); "
                               f"broker-side 3:59 PM exit {'placed' if p['timed_exit'] else 'NOT accepted (bot closes instead)'}")
            return True
        self.event("critical", f"protective stop not confirmed ({r.get('error', 'no acknowledgement')}); closing the position")
        self._close(st, "stop not confirmed", "ns")
        self.suspend(st, "protective stop could not be placed")
        return False

    def _close(self, st, why, tag):
        """Cancels the OCA pair, then closes whatever the broker says is open. Returns True when flat."""
        p = st["pos"]
        if not p:
            return True
        for leg in ("-s", "-t", "-c"):
            self.ad.cancel(p["cid"] + leg)
        if self.cfg.orders:
            self.ad.sleep(1.0)
        month = p.get("contract")
        held = self.ad.position(month) if self.cfg.orders else p["side"] * p["qty"]
        px = None
        if held:
            cid = f"{p['cid']}-x{tag}"
            o = self._send(cid, "SELL" if held > 0 else "BUY", abs(held), f"exit ({why})", contract=month)
            o = self._wait(cid) if self.cfg.orders else o
            if not o or o.get("status") != "filled":
                p["exit_cid"] = cid
                self.event("warning", f"exit order {cid} not filled yet ({(o or {}).get('status')}); will keep checking")
                return False
            px = _f((o or {}).get("avg_price"), None) or self._mark()
            p["fees"] = _f(p.get("fees")) + _f((o or {}).get("commission"))
        else:      # already flat: the stop or the target filled at IBKR
            for leg, name in LEGS:
                o = self.ad.order(p["cid"] + leg)
                if o and o["status"] == "filled":
                    px, why = _f(o.get("avg_price"), None), name
                    p["fees"] = _f(p.get("fees")) + _f(o.get("commission"))
        self._book(st, px, why)
        return True

    def _book(self, st, px, why):
        p, st["pos"] = st["pos"], None
        mult = _f(getattr(self.ad, "multiplier", 2.0), 2.0)
        entry = _f(p.get("entry_px"), None) or None
        px = _f(px, None) or None
        known = bool(entry and px)
        pts = p["side"] * (px - entry) if known else 0.0
        fees = _f(p.get("fees")) or 1.24 * p["qty"]
        rec = {"day": p["day"], "contract": p.get("contract"), "side": "long" if p["side"] > 0 else "short", "qty": p["qty"],
               "entry_time": p.get("entry_time"), "entry_px": entry, "exit_time": self.clock().astimezone(ET).isoformat(timespec="seconds"),
               "exit_px": px, "why": why, "points": round(pts, 2), "fees": round(fees, 2),
               "pnl_usd": round(pts * mult * p["qty"] - fees, 2), "dry_run": not self.cfg.orders,
               "price_unknown": not known}
        if not known:
            self.event("critical", f"booked {rec['side']} {rec['contract']} without a complete price (entry {entry}, exit "
                                   f"{px}); P&L recorded as fees only. Check the IBKR statement for the real result")
        st["trades"].append(rec)
        allt = self.db.kv_get(self.k + "_trades") or []
        allt.append(rec)
        self.db.kv_set(self.k + "_trades", allt)
        if self.data_dir:
            try:
                d = Path(self.data_dir) / self.cfg.prefix; d.mkdir(parents=True, exist_ok=True)
                f = d / "trades.csv"
                pd.DataFrame([rec]).to_csv(f, mode="a", header=not f.exists(), index=False)
            except OSError as e:
                log.warning("trade CSV append failed: %s", e)
        self.event("info", f"closed {rec['side']} {rec['qty']} {rec['contract']} ({why}): {rec['points']:+.2f} pts, "
                           f"${rec['pnl_usd']:+.2f} after fees")
        self.notify("trade_close", f"IBKR MNQ {rec['side']} closed ({why}): ${rec['pnl_usd']:+.2f}")

    def day_pnl(self, st, today):
        return sum(_f(t.get("pnl_usd")) for t in st["trades"] if t["day"] == str(today))

    # ------------------------------------------------------------ one decision
    def check(self, st, today, open_, t):
        D = st["day"]
        b = self._today_bars(open_, t)
        if b is None:
            D["checks"].append({"t": t, "skip": "no fresh signal bars"})
            self.event("warning", f"check {t}: no fresh signal data; skipped"); return
        self.last_data = str(b["t"].iloc[-1])
        price = float(b["c"].iloc[-1])
        tp = (b["h"] + b["l"] + b["c"]) / 3
        vwap = float((tp * b["v"]).sum() / max(b["v"].sum(), 1))
        ub, lb = na.bands(float(b["o"].iloc[0]), D["prev_close"], np.asarray(D["sigma"]))
        p = st["pos"]
        cur = p["side"] if p else 0
        ex, new = na.decide(cur, price, float(ub[t]), float(lb[t]), vwap, vwap_confirm=na.CHAMPION["vwap_confirm"])
        D["checks"].append({"t": t, "price": round(price, 3), "ub": round(float(ub[t]), 3), "lb": round(float(lb[t]), 3),
                            "vwap": round(vwap, 3), "pos": cur, "new": new})
        if ex and not self._close(st, f"signal exit {t}", f"{t}"):
            return                                   # not flat yet: never stack a new entry on top
        if new == 0 or not (ex or cur == 0):
            return
        ctl = self.ctl()
        if ctl.get("suspended"):
            D["checks"][-1]["skip"] = f"suspended: {ctl.get('reason', '')}"; return
        if self.day_pnl(st, today) <= -self.cfg.day_loss_cap:
            D["checks"][-1]["skip"] = "daily loss stop"; return
        if D["entries"] >= self.cfg.max_entries:
            self.suspend(st, f"{D['entries']} entries today (cap {self.cfg.max_entries}): possible duplicate-order loop"); return
        held = self.ad.positions() if self.cfg.orders else {}
        if held:
            self.suspend(st, f"unexpected MNQ position at IBKR before an entry: {held}"); return
        cid = f"{self.cfg.prefix}-{today:%Y%m%d}-{t}"
        side = "BUY" if new > 0 else "SELL"
        D["entries"] += 1
        o = self._send(cid, side, D["qty"], f"entry {'long' if new > 0 else 'short'} (QQQ {price:.2f} vs UB "
                                                f"{ub[t]:.2f} / LB {lb[t]:.2f}, VWAP {vwap:.2f})")
        st["pos"] = {"cid": cid, "side": int(new), "qty": D["qty"], "day": str(today), "t": t, "sigma_t": float(D["sigma"][t]),
                     "contract": D.get("contract"), "status": "pending", "fees": 0.0,
                     "entry_time": self.clock().astimezone(ET).isoformat(timespec="seconds")}
        o = self._wait(cid) if self.cfg.orders else o
        self._on_entry(st, o)

    def _on_entry(self, st, o):
        p = st["pos"]
        if not o or o.get("status") in ("canceled", "rejected"):
            self.event("warning", f"entry {p['cid']} {(o or {}).get('status', 'unknown')}; no position")
            st["pos"] = None; return
        if o.get("status") != "filled":
            return                                    # still working: sync() protects it when it fills
        px = _f(o.get("avg_price"), None) or self._mark()
        if not px:
            if self.cfg.orders:                       # filled but no price reported: close rather than trade blind
                p.update(status="open", entry_px=0.0)
                self.event("critical", f"entry {p['cid']} filled without a price; closing")
                self._close(st, "no fill price", "np"); self.suspend(st, "entry fill price missing"); return
            self.event("warning", "dry run: no MNQ quote to simulate the entry; skipped")
            st["pos"] = None; return
        p.update(status="open", entry_px=float(px), fees=_f(p.get("fees")) + _f(o.get("commission")))
        self._protect(st, p)

    # ------------------------------------------------------------ every cycle
    def sync(self, st, today):
        p = st["pos"]
        if not p:
            return
        if p["day"] != str(today):
            self.event("critical", f"position from {p['day']} still open; closing now")
            self._close(st, "leftover from an earlier session", "old"); return
        if p.get("exit_cid"):                             # an exit that was still working
            o = self.ad.order(p["exit_cid"])
            if o and o["status"] == "filled":
                p["fees"] = _f(p.get("fees")) + _f(o.get("commission"))
                self._book(st, o.get("avg_price"), "exit (late fill)")
            return
        if p["status"] == "pending":
            self._on_entry(st, self.ad.order(p["cid"]) if self.cfg.orders else {"status": "filled"}); return
        if p["status"] == "open" and not p.get("protected"):
            self.event("critical", f"position {p['cid']} open without a confirmed stop; placing it now")
            if not p.get("entry_px"):
                self._close(st, "no entry price", "np"); self.suspend(st, "open position without an entry price"); return
            self._protect(st, p); return
        if not self.cfg.orders:
            q = self._mark()                              # dry run: simulate the stop/target on the quote
            if q and ((p["side"] > 0 and q <= p["stop_px"]) or (p["side"] < 0 and q >= p["stop_px"])):
                self._book(st, q, "stop")
            elif q and ((p["side"] > 0 and q >= p["tgt_px"]) or (p["side"] < 0 and q <= p["tgt_px"])):
                self._book(st, q, "target")
            return
        for leg, name in LEGS:
            o = self.ad.order(p["cid"] + leg)
            if o and o["status"] == "filled":
                p["fees"] = _f(p.get("fees")) + _f(o.get("commission"))
                self._book(st, o.get("avg_price"), name); return
        o = self.ad.order(p["cid"] + "-s")
        if not o or o["status"] in ("canceled", "rejected"):
            self.event("critical", f"protective stop is {(o or {}).get('status', 'missing')}; closing the position")
            self._close(st, "stop lost", "sl")
            self.suspend(st, "protective stop was lost")

    def _guard(self, st, what, fn, *a):
        """Runs one phase; an error is logged, counted and alerted but never stops the end-of-day close
        (2026-12-09: one error after an entry stopped every later step, including the flatten at the close)."""
        try:
            return fn(*a)
        except Exception as e:  # noqa: BLE001
            log.exception("%s failed", what)
            D = st.get("day") or {}
            D["errors"] = D.get("errors", 0) + 1
            if D["errors"] <= 3:
                self.event("critical", f"{what} failed: {type(e).__name__}: {str(e)[:200]}")
            if self.cfg.orders and not self.ad.connected():
                raise                                   # lost the gateway: let the service loop reconnect
            return None

    def reconcile(self, st, today):
        """Broker positions the bot does not track (any contract month) are reported and block new entries."""
        if not self.cfg.orders:
            return {}
        held = self.ad.positions()
        mine = st["pos"]
        extra = {k: v for k, v in held.items() if not (mine and k == mine.get("contract"))}
        D = st["day"]
        if extra and D.get("unexpected") != extra:
            D["unexpected"] = extra
            self.suspend(st, f"MNQ positions at IBKR not opened by the bot: {extra}")
        return extra

    def flatten_unknown(self, st, today):
        """At the close, closes every MNQ month held that the bot is not tracking, in that same month."""
        mine = st["pos"]
        for month, n in self.ad.positions().items():
            if mine and month == mine.get("contract"):
                continue
            self.event("critical", f"{n:+d} {month} at IBKR not opened by the bot; closing it at the close")
            cid = f"{self.cfg.prefix}-{today:%Y%m%d}-eodflat-{month}"
            self._send(cid, "SELL" if n > 0 else "BUY", abs(n), "close unknown position", contract=month)
            st["day"].setdefault("outside_closes", []).append({"cid": cid, "month": month, "qty": n})

    def _outside_report(self, st):
        """Closes of positions the bot did not open: not in the bot's own P&L, so reported separately with
        IBKR's fill price and realized P&L (2026-12-14: the summary said $0 on a -$1,798 close)."""
        out, total, known = [], 0.0, True
        for c in st["day"].get("outside_closes", []):
            o = self.ad.order(c["cid"]) or {}
            side = "SELL" if c["qty"] > 0 else "BUY"
            px = _f(o.get("avg_price"))
            r = o.get("realized")
            if r is None:
                known = False
            else:
                total += _f(r)
            out.append(f"{side} {abs(c['qty'])} {c['month']} @ {px:.2f}" if px else f"{side} {abs(c['qty'])} {c['month']} "
                       f"({o.get('status', 'unknown')})")
        if not out:
            return None
        tail = f"IBKR realized ${total:+,.2f}" if known else "realized P&L: check the IBKR statement"
        return f"closed positions the bot did not open: {', '.join(out)}; {tail} (not in the bot's trade record)"

    def summary(self, st, today):
        tr = [t for t in st["trades"] if t["day"] == str(today)]
        D = st["day"]
        held = self.ad.positions() if self.cfg.orders else {}
        bits = [f"IBKR MNQ {today}: {len(tr)} trades, ${self.day_pnl(st, today):+.2f} after fees "
                f"({'paper' if self.cfg.orders else 'dry run'})"]
        if any(t.get("price_unknown") for t in tr):
            bits.append("some P&L unknown (check the IBKR statement)")
        if D.get("errors"):
            bits.append(f"{D['errors']} errors today")
        if self.ctl().get("suspended"):
            bits.append(f"PAUSED: {self.ctl().get('reason', '')}")
        outside = self._outside_report(st) if self.cfg.orders else None
        if outside:
            bits.append(outside)
        if held:
            bits.append(f"STILL OPEN AT IBKR AFTER THE CLOSE: {held}")
            self.event("critical", f"positions still open at IBKR after the close: {held}")
        msg = "; ".join(bits)
        self.event("info", msg)
        self.notify("daily_summary", msg)

    def step(self):
        now = self.clock()
        today = now.astimezone(ET).date()
        st = self.load()
        s = self.sessions(today)
        try:
            if s is None:
                return "closed"
            open_, close_ = s
            self._flat_at = close_ - dt.timedelta(minutes=1)
            if now < open_ + dt.timedelta(minutes=1):
                return "pre-open"
            if (st.get("day") or {}).get("date") != str(today):
                self.prep(st, today, open_, close_)
                self._guard(st, "reconcile", self.reconcile, st, today)
            self._guard(st, "sync", self.sync, st, today)
            D = st["day"]
            flat_at = close_ - dt.timedelta(minutes=1)
            if now >= flat_at:
                if st["pos"]:
                    self._guard(st, "end-of-day close", self._close, st, "end of session", "eod")
                if self.cfg.orders and not D.get("eod_flat_checked"):
                    self._guard(st, "end-of-day flatten", self.flatten_unknown, st, today)
                D["eod_flat_checked"] = True
                if now >= close_ and not D.get("reported"):
                    D["reported"] = True
                    self._guard(st, "daily summary", self.summary, st, today)
                return "after-close"
            if D.get("skip"):
                return "skip: " + D["skip"]
            done = {c["t"] for c in D["checks"]}
            for t in na.CHECKS:
                due = open_ + dt.timedelta(minutes=t + 1)
                if t in done or now < due:
                    continue
                if now - due > CHECK_WINDOW:
                    D["checks"].append({"t": t, "skip": "missed (runner was not running)"})
                    continue
                self._guard(st, f"check {t}", self.check, st, today, open_, t)
            return "session"
        finally:
            self.save(st)
