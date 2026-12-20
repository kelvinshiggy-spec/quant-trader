"""GuardedBroker: the ONLY object the Topstep runner can send orders through. Every market/stop/limit order is checked by
the compliance engine first (fresh broker snapshot each time); a refused order never reaches TopstepX and is logged
with its reasons. Risk state is persisted after every change."""
from __future__ import annotations

import datetime as dt
import logging

from .compliance import ComplianceEngine, Order
from .state import AccountState

log = logging.getLogger("topstep.guard")


class Blocked(RuntimeError):
    pass


class GuardedBroker:
    def __init__(self, broker, engine: ComplianceEngine, state: AccountState, others=lambda: (), notify=None,
                 root=None):
        self.b, self.e, self.st, self.others = broker, engine, state, others
        self.notify = notify or (lambda kind, text: None)
        self.root = root
        self.intent: dict[str, dict] = {}        # cid -> {"stop_px", "ref_px"} registered by the runner before an entry
        self.decisions: list = []                # (cid, purpose, allow, reasons) of this process
        self.multiplier = getattr(broker, "multiplier", 2.0)

    # pass-through, read-only
    def __getattr__(self, k):
        if k in ("front", "label", "quote", "sleep", "position", "positions", "order", "connected", "account_summary", "bars",
                 "last_price", "snapshot", "clock", "account_id", "account", "tick", "contract"):
            return getattr(self.b, k)
        raise AttributeError(k)

    def _now(self):
        return self.b.clock()

    def preview(self, side: int, qty: int, stop_px: float, ref_px: float | None):
        """Dry engine check of an entry (no logging, no state change): used to size down to what the rules allow."""
        acct, mkt = self.b.snapshot()
        o = Order(account_id=acct.id, cid=f"preview-{qty}", side=side, qty=int(qty), kind="MKT", purpose="entry",
                  stop_px=stop_px, ref_px=ref_px)
        return self.e.check(o, acct, mkt, self.st, self._now(), list(self.others()))

    def _check(self, cid, side, qty, kind, purpose, **kw):
        acct, mkt = self.b.snapshot()
        o = Order(account_id=acct.id, cid=cid, side=side, qty=int(qty), kind=kind, purpose=purpose, **kw)
        d = self.e.check(o, acct, mkt, self.st, self._now(), list(self.others()))
        self.decisions.append((cid, purpose, d.allow, d.reasons))
        self.st.note(self._now(), f"{'ALLOW' if d.allow else 'BLOCK'} {purpose} {cid} {side:+d}x{qty}"
                                  + ("" if d.allow else f": {'; '.join(d.reasons)}"))
        self.st.save(self.root)
        if not d.allow:
            log.warning("BLOCKED %s %s: %s", purpose, cid, "; ".join(d.reasons))
        return d, acct

    # ------------------------------------------------------------------ orders
    def market(self, cid: str, side: str, qty: int, contract: str | None = None) -> dict:
        """contract: an exit in a specific month (e.g. a position left in the old month after a roll). An order that
        can only reduce that month's position is an exit; anything else is an entry and needs a registered stop."""
        sgn = 1 if side.lower() == "buy" else -1
        pos = self.b.position(contract) if contract else self.b.position()
        purpose = "entry" if pos == 0 or (pos > 0) == (sgn > 0) else "exit"
        if purpose == "exit" and contract:
            # reduce-only in that month (checked here per month; the engine only sees the net of all months, which a
            # calendar spread nets to 0): always allowed, logged like every other decision
            n = min(int(qty), abs(int(pos)))
            self.decisions.append((cid, "exit", True, []))
            self.st.note(self._now(), f"ALLOW exit {cid} {sgn:+d}x{n} in {contract} (reduce-only in that month)")
            self.st.save(self.root)
            return self.b.market(cid, side, n, contract=contract)
        kw = {}
        if purpose == "entry":
            it = self.intent.get(cid)
            if not it:
                d = None
                self.decisions.append((cid, "entry", False, ["no registered intent (stop price) for this entry"]))
                self.st.note(self._now(), f"BLOCK entry {cid}: no registered protective stop")
                self.st.save(self.root)
                return {"cid": cid, "status": "rejected", "blocked": ["no protective stop registered"]}
            kw = {"stop_px": it.get("stop_px"), "ref_px": it.get("ref_px")}
        d, acct = self._check(cid, sgn, qty, "MKT", purpose, **kw)
        if not d.allow:
            if purpose == "entry":
                self.notify("entry_blocked", f"Topstep entry blocked: {'; '.join(d.reasons)[:300]}")
            return {"cid": cid, "status": "rejected", "blocked": d.reasons}
        if purpose == "entry":
            self.st.on_entry_sent(cid, self._now(), d.worst_loss)
            self.st.save(self.root)
        return self.b.market(cid, side, qty)

    def protect(self, cid, pos_side, qty, stop_px, tgt_px, flat_at=None):
        sgn = -1 if pos_side > 0 else 1
        for leg, kind in (("-s", "STP"), ("-t", "LMT")):
            d, _ = self._check(cid + leg, sgn, qty, kind, "stop" if leg == "-s" else "target")
            if not d.allow:
                return {"error": "; ".join(d.reasons)}
        return self.b.protect(cid, pos_side, qty, stop_px, tgt_px, flat_at=flat_at)

    def cancel(self, cid):
        return self.b.cancel(cid)                # cancelling never adds risk

    def flatten(self):
        return self.b.flatten_all()              # emergency path: always allowed

    def on_order(self, cid: str, o: dict | None):
        """Runner hook after polling an entry: keeps the expected position in step with fills."""
        if not o or cid != self.st.pending_entry:
            return
        if o.get("status") == "filled":
            side = 1 if (o.get("side") or "").lower() == "buy" else -1
            self.st.on_entry_filled(side * int(o.get("filled_qty") or o.get("qty") or 0))
            self.st.save(self.root)
        elif o.get("status") in ("canceled", "rejected", "expired"):
            self.st.on_entry_dead()
            self.st.save(self.root)
