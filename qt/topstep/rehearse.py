"""Offline execution rehearsal: the REAL Topstep runner + compliance guard + state, driven minute by minute through
the week of Dec 7-11 2026 on real prices, against a simulated TopstepX that fills market orders at the bar and the
broker-side stop/target when the price crosses them (the way TopstepX does, without telling the bot).

Prices: QQQ 1-minute bars (Alpaca SIP) x MNQ_PER_QQQ as the MNQ proxy (Topstep's own bars are not available here).
Scenarios (each starts from its own empty data folder):
  A  clean week from flat                               -> trades, P&L, no suspension
  B  Dec 10 replay of the Practice incident             -> books say +1, broker flat, balance off by $56: re-sync, trades
  C  restart in the middle of a trade (new process)     -> the bracket is found again and the exit is booked
  D  six refused signals in one day (size limit 0)      -> nothing sent, never suspended
  E  kill switch file during a trade                    -> flattened, no new entries
  F  Topstep's daily loss limit liquidates a trade (Dec 14) -> booked at Topstep's balance, no suspension, no more
                                                           entries that day, trading resumes the next day
  G  the real Combine set-up from $48,990.68 (Dec 15 config: 1 MNQ, skip rule off, $950 cap) -> every entry 1 MNQ
     with a broker stop, bot books = broker balance, daily report + decision log written, no duplicates
  H  the connection drops for 12 minutes during a trade      -> errors caught like the Mac loop, broker stop keeps
                                                           protecting, exit booked after reconnect, no duplicate entry

python -m qt.topstep.rehearse  -> data/topstep/rehearsal/rehearsal_dec7_11.json"""
from __future__ import annotations

import datetime as dt
import json
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from .compliance import Account, ComplianceEngine, Market, load_json
from .runner import build
from .state import AccountState

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
MNQ_PER_QQQ = 41.9           # MNQ ~26,870 / QQQ ~641 in the week of Dec 7 2026
DAYS = [dt.date(2026, 12, d) for d in (7, 8, 9, 10, 11)]
OUT = Path("data/topstep/rehearsal")
TICK = 0.25


def load_bars():
    q = pd.read_parquet("data/ict/min1/QQQ.parquet", columns=["t", "o", "h", "l", "c", "v"])
    q = q[q["t"] >= pd.Timestamp("2026-09-01", tz="UTC")].copy()
    for c in "ohlc":
        q[c] = (q[c] * MNQ_PER_QQQ / TICK).round() * TICK
    return q.reset_index(drop=True)


class SimTopstepX:
    """TopstepX as the bot sees it: bars, quotes, positions, orders; brackets fill on their own."""
    multiplier, tick = 2.0, TICK
    account, account_id = "PRACTICE-REHEARSAL", 111
    fee = 0.62                                   # per side per MNQ (TopstepX: $1.24 round turn incl. exchange fees)

    kind = "practice"
    down = False                                 # scenario H: TopstepX unreachable

    def __init__(self, B, now):
        self.B, self.now = B, now
        self.pos, self.orders, self.sent, self.bal = 0, {}, [], 150000.0
        self.brk = None                          # (cid, side, qty, stop, tgt)
        self.fills = []
        self.can_trade = True

    # ---- data
    def clock(self):
        return self.now

    def bars(self, start, end, minutes=1, partial=False):
        B = self.B
        hi = min(pd.Timestamp(end), pd.Timestamp(self.now - dt.timedelta(minutes=1)))
        return B[(B["t"] >= pd.Timestamp(start)) & (B["t"] <= hi)]

    def _bar(self):
        b = self.bars(self.now - dt.timedelta(minutes=5), self.now)
        return b.iloc[-1] if len(b) else None

    def _px(self):
        b = self._bar()
        return float(b["c"]) if b is not None else None

    def front(self, today=None):
        return "CON.F.US.MNQ.H27"

    def label(self):
        return "MNQH7"

    def quote(self):
        return {"last": self._px()}

    def sleep(self, s):
        pass

    def connected(self):
        return not self.down

    def position(self, contract=None):
        return self.pos if contract in (None, self.front()) else 0

    def positions(self):
        return {self.front(): self.pos} if self.pos else {}

    def snapshot(self):
        if self.down:
            raise ConnectionError("TopstepX unreachable (rehearsal)")
        return (Account(id="111", kind=self.kind, name=self.account, balance=self.bal, balance_at=self.now, position=self.pos,
                        can_trade=self.can_trade),
                Market(last=self._px(), last_at=self.now, connected=True, last_api_ok_at=self.now))

    # ---- orders
    def _fill(self, side, qty, px, why):
        s = 1 if side.lower() == "buy" else -1
        if self.pos and (s > 0) != (self.pos > 0):          # closing: realise P&L on the closed part
            self.bal += -s * (px - self._entry) * self.multiplier * qty
        else:
            self._entry = px
        self.pos += s * qty
        self.bal -= self.fee * qty
        self.fills.append({"t": self.now.isoformat(timespec="minutes"), "side": side.lower(), "qty": qty, "px": px, "why": why})

    def market(self, cid, side, qty, contract=None):
        px = self._px() + (TICK / 2 if side.lower() == "buy" else -TICK / 2)
        self._fill(side, qty, px, "market")
        self.sent.append(("MKT", cid, side, qty))
        self.orders[cid] = {"cid": cid, "status": "filled", "qty": qty, "filled_qty": qty, "avg_price": px,
                            "side": side.lower(), "commission": self.fee * qty}
        return self.orders[cid]

    def protect(self, cid, pos_side, qty, stop, tgt, flat_at=None):
        self.sent.append(("PROTECT", cid, round(stop, 2), round(tgt, 2)))
        for leg in ("-s", "-t"):
            self.orders[cid + leg] = {"cid": cid + leg, "status": "accepted", "qty": qty, "filled_qty": 0, "avg_price": None}
        self.brk = (cid, pos_side, qty, stop, tgt)
        return {}

    def order(self, cid):
        return self.orders.get(cid)

    def cancel(self, cid):
        if cid in self.orders and self.orders[cid]["status"] == "accepted":
            self.orders[cid]["status"] = "canceled"
            if self.brk and cid.startswith(self.brk[0]):
                self.brk = None

    def flatten_all(self):
        self.sent.append(("FLATTEN",))
        if self.pos:
            self._fill("sell" if self.pos > 0 else "buy", abs(self.pos), self._px(), "flatten")
        for o in self.orders.values():
            if o["status"] == "accepted":
                o["status"] = "canceled"
        self.brk = None
        return {}

    def firm_liquidate(self):
        """Topstep's Daily Loss Limit: flattens at the market, cancels every working order, locks the account."""
        if self.pos:
            self._fill("sell" if self.pos > 0 else "buy", abs(self.pos), self._px(), "TOPSTEP DLL liquidation")
        for o in self.orders.values():
            if o["status"] == "accepted":
                o["status"] = "canceled"
        self.brk, self.can_trade = None, False

    # ---- the exchange: brackets work on their own, between the bot's checks
    def advance(self, to):
        while self.now < to:
            self.now += dt.timedelta(minutes=1)
            if not self.brk or not self.pos:
                continue
            b = self._bar()
            if b is None:
                continue
            cid, side, qty, stop, tgt = self.brk
            hit = None
            if side > 0:
                if b["l"] <= stop:
                    hit = ("-s", min(stop, b["o"]) - TICK)
                elif b["h"] >= tgt:
                    hit = ("-t", tgt)
            else:
                if b["h"] >= stop:
                    hit = ("-s", max(stop, b["o"]) + TICK)
                elif b["l"] <= tgt:
                    hit = ("-t", tgt)
            if hit:
                leg, px = hit
                self._fill("sell" if side > 0 else "buy", qty, px, "stop" if leg == "-s" else "target")
                self.orders[cid + leg].update(status="filled", filled_qty=qty, avg_price=px, commission=self.fee * qty)
                twin = "-t" if leg == "-s" else "-s"
                self.orders[cid + twin]["status"] = "canceled"
                self.brk = None


def _runner(fb, root, st, **bot):
    b = load_json("topstep_bot.json")
    b.update(allowed_kinds=["practice", "combine"], account_allowlist=["111"], required_platform=None,
             authorization_file=str(Path(root) / "AUTHORIZATION.json"), selftest_report=str(Path(root) / "selftest_report.json"),
             **bot)
    if st.kind == "combine":
        (Path(root) / "AUTHORIZATION.json").write_text(json.dumps({"account_id": "111", "kind": "combine", "by": "owner",
            "date": DAYS[0].isoformat(), "statement": "I authorize the bot to trade this account"}))
        (Path(root) / "selftest_report.json").write_text(json.dumps({"all_critical_passed": True, "date": DAYS[0].isoformat()}))
    e = ComplianceEngine(bot=b, env={})
    e.rules["verified_on"] = DAYS[0].isoformat()          # the rules were re-read that week
    r = build({"TOPSTEP_ORDERS": "true"}, fb, e, st, root, contracts=int(b["contracts"].get(st.kind, 1)))
    r.clock = fb.clock
    return r


def _run_day(fb, r, day, hook=None):
    open_ = dt.datetime.combine(day, dt.time(9, 30), ET).astimezone(UTC)
    t = open_ + dt.timedelta(seconds=5)
    fb.advance(t) if fb.now < t else None
    fb.now = max(fb.now, t)
    out = set()
    for m in range(0, 392):
        target = open_ + dt.timedelta(minutes=m, seconds=5)
        if fb.now < target:
            fb.advance(target - dt.timedelta(minutes=1))
            fb.now = target
        if hook:
            r = hook(fb, r, m) or r
        try:
            out.add(r.step())
        except Exception as ex:  # noqa: BLE001 - the Mac run loop catches, logs and retries the same way
            out.add(f"error: {type(ex).__name__}")
    return r, out


def _trades(root):
    p = Path(root) / "kv_topstep_noise_trades.json"
    st = json.loads(p.read_text()) if p.exists() else None
    if st is None:
        p = Path(root) / "kv_topstep_noise_state.json"
        st = (json.loads(p.read_text()) or {}).get("trades", []) if p.exists() else []
    return st


def scenario(name, days, st_mod=None, hook=None, kind="practice", **bot):
    B = load_bars()
    root = Path(tempfile.mkdtemp(prefix=f"reh{name}_"))
    st = AccountState(account_id="111", kind=kind, start_balance=150000.0, peak_eod=150000.0, expected_balance=150000.0)
    fb = SimTopstepX(B, dt.datetime.combine(days[0], dt.time(9, 0), ET).astimezone(UTC))
    fb.kind = kind
    if st_mod:
        st_mod(st, fb)
    r = _runner(fb, root, st, **bot)
    statuses = []
    for d in days:
        r, out = _run_day(fb, r, d, hook)
        statuses.append(sorted(x for x in out if x))
    log = [x for _, x in st.log]
    ctl = r.ctl() or {}
    tr = _trades(root)
    return {"scenario": name, "days": [str(d) for d in days], "broker_fills": fb.fills, "orders_sent": len(fb.sent),
            "bot_trades": tr, "broker_pnl_usd": round(fb.bal - 150000.0, 2), "bot_expected_balance": st.expected_balance,
            "broker_balance": round(fb.bal, 2), "final_broker_position": fb.pos, "bot_expected_position": st.expected_position,
            "suspended": bool(ctl.get("suspended")), "suspend_reason": ctl.get("reason"),
            "kill": st.kill_switch, "resync_notes": [x for x in log if "RE-SYNC" in x],
            "blocked": sum("BLOCK entry" in x for x in log), "allowed": sum("ALLOW entry" in x for x in log),
            "statuses": statuses, "start_balance": st.start_balance,
            "reports": sorted(p.name for p in (root / "reports").glob("*.md")) if (root / "reports").exists() else [],
            "decisions_rows": max(0, len((root / "decisions.csv").read_text().splitlines()) - 1)
            if (root / "decisions.csv").exists() else 0,
            "entries_sent": [x for x in fb.sent if x[0] == "MKT" and not x[1].endswith(("-x", "eod")) and "-x" not in x[1]],
            "protects": sum(1 for x in fb.sent if x[0] == "PROTECT"), "events_tail": (root / "events.log").read_text().splitlines()[-12:]
            if (root / "events.log").exists() else []}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"note": __doc__.split("\n\n")[0], "mnq_per_qqq": MNQ_PER_QQQ}
    res["A_clean_week"] = scenario("A", DAYS)

    def stale(st, fb):                                   # the state the Practice bot was in on the morning of Dec 10
        st.expected_position, st.expected_balance = 1, 150000.0
        fb.bal = 149944.06
    res["B_dec10_incident"] = scenario("B", DAYS[3:], st_mod=stale)

    def restart(fb, r, m):                               # a fresh process (same files) every 45 minutes
        if m and m % 45 == 0:
            st = AccountState.load("111", r.data_dir)
            return _runner(fb, Path(r.data_dir), st)
    res["C_restarts"] = scenario("C", DAYS, hook=restart)
    res["D_refused_signals"] = scenario("D", DAYS, max_contracts={"practice": 0, "combine": 3, "xfa": 1})

    def kill(fb, r, m):
        if fb.pos and not (Path(r.data_dir) / "KILL").exists():
            (Path(r.data_dir) / "KILL").write_text("rehearsal")
    res["E_kill_switch"] = scenario("E", DAYS[2:3], hook=kill)

    seen = {}

    def dll(fb, r, m):                                   # firm liquidation 7 minutes into the first trade of a day
        day = fb.now.astimezone(ET).date()
        if m == 0:
            fb.can_trade = True                          # Topstep unlocks the account at the next session
        if fb.pos and day not in seen:
            seen.setdefault(("t", day), m)
            if m - seen[("t", day)] >= 7:
                seen[day] = (m, len(fb.sent))
                fb.firm_liquidate()
    res["F_dll_liquidation"] = scenario("F", DAYS[1:4], hook=dll)
    f = res["F_dll_liquidation"]
    liq = [x for x in f["bot_trades"] if "daily loss limit" in x.get("why", "")]
    after = [x for x in f["bot_trades"] if x["day"] in [str(d) for d in seen if not isinstance(d, tuple)]
             and x is not None]
    f["liquidations"] = len([d for d in seen if not isinstance(d, tuple)])
    f["liquidations_booked"] = len(liq)
    f["entries_after_liquidation_same_day"] = sum(
        1 for x in f["broker_fills"] if x["why"] == "market" and any(
            x["t"][:10] == str(d) and x["t"] > (dt.datetime.combine(d, dt.time(9, 30), ET).astimezone(UTC)
                                                + dt.timedelta(minutes=seen[d][0])).isoformat(timespec="minutes")
            for d in seen if not isinstance(d, tuple)))
    del after

    def combine(st, fb):                                 # Kelvin's Combine after Dec 14
        st.start_balance, st.peak_eod, st.expected_balance = 50000.0, 50000.0, 48990.68
        st.eod = [("2026-12-04", 48990.68)]
        st.consec_loss_days, st.trading_days = 1, 1
        fb.bal = 48990.68
    res["G_combine_from_48990"] = scenario("G", DAYS, st_mod=combine, kind="combine")
    g = res["G_combine_from_48990"]
    g["broker_pnl_usd"] = round(g["broker_balance"] - 48990.68, 2)

    cut = {}

    def drop(fb, r, m):                                  # TopstepX down for 12 minutes, 5 minutes into a trade
        if fb.pos and "at" not in cut:
            cut["at"] = m
        if "at" in cut and cut["at"] + 5 <= m < cut["at"] + 17:
            fb.down = True
            cut["errors"] = cut.get("errors", 0) + 1
        else:
            fb.down = False
    res["H_disconnect"] = scenario("H", DAYS[1:3], hook=drop)
    h = res["H_disconnect"]
    h["minutes_down"] = cut.get("errors", 0)

    ok = {
        "A": not res["A_clean_week"]["suspended"] and res["A_clean_week"]["final_broker_position"] == 0
             and len(res["A_clean_week"]["bot_trades"]) > 0,
        "B": bool(res["B_dec10_incident"]["resync_notes"]) and not res["B_dec10_incident"]["suspended"]
             and len(res["B_dec10_incident"]["bot_trades"]) > 0,
        "C": not res["C_restarts"]["suspended"] and res["C_restarts"]["final_broker_position"] == 0,
        "D": res["D_refused_signals"]["orders_sent"] == 0 and not res["D_refused_signals"]["suspended"],
        "E": res["E_kill_switch"]["final_broker_position"] == 0 and res["E_kill_switch"]["kill"],
        "F": f["liquidations"] > 0 and f["liquidations_booked"] == f["liquidations"] and not f["suspended"]
             and abs((f["bot_expected_balance"] or 0) - f["broker_balance"]) <= 1.0
             and f["entries_after_liquidation_same_day"] == 0 and f["final_broker_position"] == 0,
        "G": len(g["bot_trades"]) > 0 and not g["suspended"] and g["final_broker_position"] == 0
             and all(x[3] == 1 for x in g["entries_sent"]) and g["protects"] >= len(g["entries_sent"])
             and abs((g["bot_expected_balance"] or 0) - g["broker_balance"]) <= 1.0
             and len(g["reports"]) == len(DAYS) and g["decisions_rows"] > 0
             and len({x[1] for x in g["entries_sent"]}) == len(g["entries_sent"]),
        "H": h["minutes_down"] >= 10 and not h["suspended"] and h["final_broker_position"] == 0
             and abs((h["bot_expected_balance"] or 0) - h["broker_balance"]) <= 1.0
             and len({x[1] for x in h["entries_sent"]}) == len(h["entries_sent"]),
    }
    res["passed"] = ok
    (OUT / "rehearsal_dec7_11.json").write_text(json.dumps(res, indent=1, default=str))
    for k, v in res.items():
        if isinstance(v, dict) and "scenario" in v:
            print(k, "| trades", len(v["bot_trades"]), "| broker P&L", v["broker_pnl_usd"], "| bot balance",
                  v["bot_expected_balance"], "| pos", v["final_broker_position"], "| suspended", v["suspended"],
                  "| allowed", v["allowed"], "blocked", v["blocked"], "| resync", len(v["resync_notes"]))
    print("passed:", ok)


if __name__ == "__main__":
    main()
