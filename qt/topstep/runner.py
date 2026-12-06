"""Topstep runner: the FROZEN Noise champion (qt/core/noise_area.py, unchanged) on MNQ through TopstepX, with every
order gated by the compliance engine (qt/topstep/guard.GuardedBroker).

Differences from the IBKR runner (qt/core/runner.NoiseRunner), all in the risk/execution layers:
  * signal and prices come from Topstep's own MNQ 1-minute bars (History/retrieveBars): Topstep-authorized data, so
    no external feed drives orders (Topstep lists "using an external or slow data feed" as prohibited conduct);
  * size = the evaluation / funded profile in topstep_bot.json (not the 150K frozen sizing formula);
  * entries register their protective stop with the guard first; no stop, no order;
  * risk state (MLL peak, day P&L, best day, streaks, client ids) persists in data-local/topstep/state_<id>.json;
  * kill switch: data-local/topstep/KILL (file) or state.kill_switch -> cancel everything, flatten, stop.

python -m qt.topstep run        (on Kelvin's Mac; see docs/TOPSTEP_SETUP.md)"""
from __future__ import annotations

import datetime as dt
import json
import logging
from pathlib import Path
from zoneinfo import ZoneInfo

from ..core import noise_area as na
from ..core.runner import NoiseRunner, RunnerCfg

log = logging.getLogger("topstep.runner")
ET = ZoneInfo("America/New_York")


class FileDB:
    """Minimal kv + event store (JSON files) so the Topstep bot needs nothing else on the Mac."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def kv_get(self, k):
        p = self.root / f"kv_{k}.json"
        return json.loads(p.read_text()) if p.exists() else None

    def kv_set(self, k, v):
        p = self.root / f"kv_{k}.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(v, default=str))
        tmp.replace(p)

    def event(self, level, comp, msg):
        with open(self.root / "events.log", "a") as f:
            f.write(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} {level.upper()} {comp} {msg}\n")


class TopstepRunner(NoiseRunner):
    contracts: int = 1
    _st: dict | None = None
    _sig_px: float | None = None

    def prep(self, st, today, open_, close_):
        D = {"date": str(today), "checks": [], "entries": 0, "contract": None}
        st["day"] = D
        if close_ - open_ < dt.timedelta(hours=6, minutes=30):
            D["skip"] = "shortened session"; return
        H = self._history(today)
        h = na.history_unit_sigma(H, 0.125)                     # half a 0.25-point MNQ tick
        last = dt.date.fromisoformat(h["last_day"]) if h.get("last_day") else None
        if not (h.get("sigma") is not None and last and last >= today - dt.timedelta(days=5)):
            D["skip"] = f"history unusable (last {h.get('last_day')})"
            self.event("warning", f"day skipped: {D['skip']}"); return
        qty = int(self.contracts)
        cut = self.ad.e.bot.get("loss_days_size_cut") or {}
        if cut.get("after_losing_days") and self.ad.st.consec_loss_days >= int(cut["after_losing_days"]):
            qty = max(1, int(qty * float(cut.get("multiplier", 0.5))))
        D.update(sigma=h["sigma"], prev_close=h["prev_close"], qty=qty,
                 contract=self.ad.label() if self.ad.front(today) else None, account=str(self.ad.account))
        self.event("info", f"ready {today}: {qty} x {D['contract']} on {self.ad.account} "
                           f"(signal: TopstepX MNQ bars; orders {'ON' if self.cfg.orders else 'OFF (dry run)'})")

    def _send(self, cid, side, qty, why):
        if why.startswith("entry"):
            t = int(cid.rsplit("-", 1)[1])
            sig = float(self._st["day"]["sigma"][t])
            px = self._mark()
            if px:
                s = 1 if side.upper() == "BUY" else -1
                stop, _ = na.brackets(s, px, sig, na.CHAMPION["stop_k"], na.CHAMPION["tgt_k"])
                self.ad.intent[cid] = {"stop_px": float(stop), "ref_px": float(self._sig_px or px)}
        o = super()._send(cid, side, qty, why)
        if why.startswith("entry") and o.get("status") == "rejected":
            self.event("warning", f"entry refused by compliance: {'; '.join(o.get('blocked', []))[:400]}")
        return o

    def _wait(self, cid, sec=15.0):
        o = super()._wait(cid, sec)
        if self.cfg.orders:
            self.ad.on_order(cid, o)
        return o

    def check(self, st, today, open_, t):
        self._st = st
        b = self._today_bars(open_, t)
        self._sig_px = float(b["c"].iloc[-1]) if b is not None else None
        return super().check(st, today, open_, t)

    def _book(self, st, px, why):
        super()._book(st, px, why)
        rec = st["trades"][-1]
        s = self.ad.st
        bal = None
        try:
            bal = self.ad.snapshot()[0].balance if self.cfg.orders else None
        except Exception:  # noqa: BLE001
            pass
        s.on_close(float(rec["pnl_usd"]), bal)
        s.save(self.ad.root)

    def step(self):
        s = self.ad.st
        if s.kill_switch or Path(self.data_dir or "data-local/topstep", "KILL").exists():
            if not s.kill_switch:
                s.kill_switch = True
                s.note(self.clock(), "KILL switch file found")
            if not getattr(self, "_killed", False):
                r = self.ad.flatten() if self.cfg.orders else {"dry": True}
                self.event("critical", f"KILL SWITCH: canceled orders and flattened: {r}")
                self._killed = True
            s.save(self.ad.root)
            return "killed"
        now = self.clock()
        s.roll(now.astimezone(ET).date())
        r = super().step()
        if r == "after-close" and self.cfg.orders:
            day = s.day
            if day and not any(d == day for d, _ in s.eod):
                acct, _ = self.ad.snapshot()
                if acct.position == 0 and acct.balance is not None:
                    s.record_eod(dt.date.fromisoformat(day), acct.balance)
                    s.note(now, f"EOD balance {acct.balance:.2f}; MLL now {self.ad.e.mll_level(acct.kind, s)}")
        s.save(self.ad.root)
        return r


def build(env, broker, engine, state, root, contracts: int, notify=None):
    from .guard import GuardedBroker
    g = GuardedBroker(broker, engine, state, notify=notify, root=root)
    cfg = RunnerCfg(orders=str(env.get("TOPSTEP_ORDERS", "false")).lower() == "true", signal="mnq",
                    account="topstep", max_contracts=contracts, max_entries=int(engine.bot.get("max_entries_per_day", 6)),
                    day_loss_cap=float((engine.bot.get("daily_loss_cap_usd") or {}).get(state.kind) or 1000), prefix="topstep")
    r = TopstepRunner(cfg=cfg, ad=g, db=FileDB(root), bars=broker.bars, data_dir=str(root), notify=notify or (lambda k, t: None))
    r.contracts = contracts
    return r
