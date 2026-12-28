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
from ..core.runner import LEGS, NoiseRunner, RunnerCfg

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
        D.update(sigma=h["sigma"], prev_close=h["prev_close"], qty=qty, qty_plan=qty,
                 contract=self.ad.front(today), account=str(self.ad.account))   # the contract id positions are keyed by
        self.event("info", f"ready {today}: {qty} x {D['contract']} on {self.ad.account} "
                           f"(signal: TopstepX MNQ bars; orders {'ON' if self.cfg.orders else 'OFF (dry run)'})")

    def _send(self, cid, side, qty, why, contract=None):
        if why.startswith("entry"):
            t = int(cid.rsplit("-", 1)[1])
            sig = float(self._st["day"]["sigma"][t])
            px = self._mark()
            if px:
                s = 1 if side.upper() == "BUY" else -1
                stop, _ = na.brackets(s, px, sig, na.CHAMPION["stop_k"], na.CHAMPION["tgt_k"])
                self.ad.intent[cid] = {"stop_px": float(stop), "ref_px": float(self._sig_px or px)}
                # size DOWN (never up) to the largest size the compliance rules allow right now (MLL room, DLL, risk
                # per trade, aggregate risk); the position record and its stop/target use the same size
                D = self._st["day"]
                plan = int(D.get("qty_plan", qty))
                plan = min(plan, self._taper_cap(plan))
                fit = 0
                for q in range(plan, 0, -1):
                    try:
                        if self.ad.preview(s, q, float(stop), float(self._sig_px or px)).allow:
                            fit = q
                            break
                    except Exception:  # noqa: BLE001 - no preview -> the guarded order below decides
                        fit = q
                        break
                if fit and fit != qty:
                    self.event("info", f"size {qty} -> {fit} MNQ to stay inside the compliance limits")
                    qty = fit
                D["qty"] = qty
        o = super()._send(cid, side, qty, why, contract=contract)
        if why.startswith("entry"):
            row = ((self._st or {}).get("day") or {}).get("checks") or [{}]
            if o.get("status") == "rejected":
                self.event("warning", f"entry refused by compliance: {'; '.join(o.get('blocked', []))[:400]}")
                row[-1]["blocked"] = "; ".join(o.get("blocked", []))[:300] or "rejected"
            else:
                row[-1]["entered"] = int(qty)
        return o

    # ------------------------------------------------------------ owner's record + daily report (Dec 15)
    @staticmethod
    def _action(c):
        if c.get("entered"):
            return "ENTERED", f"{'long' if (c.get('new') or 0) > 0 else 'short'} {c['entered']} MNQ"
        if c.get("blocked"):
            return "REJECTED (risk check)", c["blocked"]
        if c.get("skip"):
            return ("MISSED" if c.get("new") else "SKIPPED"), c["skip"]
        if c.get("new"):
            return "SIGNAL NOT TAKEN", "position or exit still working"
        return "NO SIGNAL", ""

    def summary(self, st, today):
        super().summary(st, today)
        if not self.data_dir:
            return
        import csv
        root = Path(self.data_dir)
        D, s = st.get("day") or {}, self.ad.st
        rows = []
        for c in D.get("checks", []):
            a, why = self._action(c)
            rows.append({"date": str(today), "check_min": c.get("t"), "signal": c.get("new"), "price": c.get("price"),
                         "upper": c.get("ub"), "lower": c.get("lb"), "vwap": c.get("vwap"), "position": c.get("pos"),
                         "action": a, "detail": why})
        f = root / "decisions.csv"
        new = not f.exists()
        with open(f, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["date"])
            if new:
                w.writeheader()
            w.writerows(rows)
        tr = [t for t in st["trades"] if t["day"] == str(today)]
        bal = None
        try:
            bal = self.ad.snapshot()[0].balance if self.cfg.orders else None
        except Exception:  # noqa: BLE001
            pass
        e = self.ad.e
        mll = e.mll_level(s.kind, s)
        c = e.plan.get("combine", {})
        target = max(c.get("profit_target", 3000), s.best_day / c.get("consistency_max_best_day_share", 0.55))
        prof = (bal - s.start_balance) if (bal is not None and s.start_balance is not None) else None
        ev = []
        try:
            ev = [x for x in (root / "events.log").read_text().splitlines() if x.startswith(str(today))]
        except OSError:
            pass
        n = {k: sum(1 for r in rows if r["action"].startswith(k)) for k in ("ENTERED", "REJECTED", "MISSED", "SKIPPED",
                                                                            "SIGNAL NOT", "NO SIGNAL")}
        wins = [t for t in tr if float(t.get("pnl_usd") or 0) > 0]
        L = [f"# Topstep {s.kind} daily report {today}", "",
             f"* Balance: {bal if bal is None else f'{bal:,.2f}'}  |  day P&L (Topstep-checked): {s.day_pnl:+,.2f}",
             f"* Profit so far: {prof if prof is None else f'{prof:+,.2f}'} of the {target:,.0f} target"
             f"  |  still needed: {('%.2f' % (target - prof)) if prof is not None else '?'}",
             f"* Loss limit (MLL): {mll if mll is None else f'{mll:,.2f}'}  |  cushion: "
             f"{('%.2f' % (bal - mll)) if (bal is not None and mll is not None) else '?'}",
             f"* Trading days: {s.trading_days + (1 if s.traded_today else 0)} (min 2)  |  best day {s.best_day:+,.2f}"
             f"  |  drawdown from best close: {('%.2f' % (bal - s.peak_eod)) if (bal is not None and s.peak_eod) else '?'}",
             f"* Trades: {len(tr)} ({len(wins)} wins)  |  signals checked {len(rows)}: entered {n['ENTERED']}, "
             f"rejected {n['REJECTED']}, missed {n['MISSED']}, skipped {n['SKIPPED']}, not taken {n['SIGNAL NOT']}, "
             f"no signal {n['NO SIGNAL']}",
             f"* Execution: {sum('P&L reconciled' in x for x in ev)} P&L corrections, "
             f"{sum('re-synced' in x for x in ev)} re-syncs, {D.get('errors', 0)} errors, "
             f"{sum(' CRITICAL ' in x for x in ev)} critical events"
             f"{'  |  day stopped: ' + D['skip'] if D.get('skip') else ''}"
             f"{'  |  PAUSED: ' + self.ctl().get('reason', '') if self.ctl().get('suspended') else ''}", "",
             "## Trades", ""]
        for t in tr:
            L.append(f"* {t['side']} {t['qty']} {t.get('contract') or ''} in {t.get('entry_time', '')[11:16]} @ "
                     f"{t.get('entry_px')} -> out {t.get('exit_time', '')[11:16]} @ {t.get('exit_px')} ({t.get('why')}): "
                     f"{float(t.get('pnl_usd') or 0):+.2f}")
        L += ["", "## Every check", ""] + [f"* {r['check_min']:>3} min: {r['action']} {r['detail']}" for r in rows]
        L += ["", "## Risk and execution events", ""] + [f"* {x[11:19]} {x[26:]}" for x in ev
                                                          if any(k in x for k in (" WARNING ", " CRITICAL ", " ERROR "))]
        d = root / "reports"
        d.mkdir(exist_ok=True)
        (d / f"daily_{today}.md").write_text("\n".join(L) + "\n")
        self.notify("daily_summary", f"{today}: day {s.day_pnl:+.2f}, balance {bal}, {len(tr)} trades; report in "
                                     f"data-local/topstep/reports/daily_{today}.md")

    def _taper_cap(self, plan: int) -> int:
        """Combine: 1 MNQ once the profit still needed is <= near_target_taper.within_usd (Dec 6 follow-up pick)."""
        st, e = self.ad.st, self.ad.e
        t = (e.bot.get("near_target_taper") or {}).get(st.kind)
        if not t or st.start_balance is None:
            return plan
        try:
            bal = self.ad.snapshot()[0].balance
        except Exception:  # noqa: BLE001
            return plan
        if bal is None:
            return plan
        c = e.plan["combine"]
        target = max(c["profit_target"], max(st.best_day, st.day_pnl) / c["consistency_max_best_day_share"])
        need = target - (bal - st.start_balance)
        return min(plan, int(t["contracts"])) if need <= float(t["within_usd"]) else plan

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

    _last_resync: dt.datetime | None = None

    def _resync(self, now):
        """Brings the risk state back in line with TopstepX when the account is FLAT and nothing is working
        (2026-12-10: an exit the bot never recorded left expected_position = 1, so the compliance engine blocked every
        later entry as 'position_reconciled' and the bot suspended itself). Runs at most once a minute. A broker
        position the bot does not track is never re-synced away: reconcile() reports it and blocks entries."""
        if self._last_resync and (now - self._last_resync).total_seconds() < 60:
            return
        self._last_resync = now
        s = self.ad.st
        if s.pending_entry or (self.load().get("pos")):
            return
        acct, _ = self.ad.snapshot()
        if acct.position != 0 or acct.balance is None:
            return
        notes = []
        if s.expected_position != 0:
            notes.append(f"broker is flat but the bot expected {s.expected_position:+d}: exit was not recorded")
            s.expected_position, s.open_risk_usd = 0, 0.0
        tol = float(self.ad.e.bot.get("balance_tolerance_usd", 25))
        if s.expected_balance is not None and abs(acct.balance - s.expected_balance) > tol:
            diff = acct.balance - s.expected_balance
            if abs(diff) > float(self.ad.e.bot.get("resync_max_unexplained_usd", 1000)):
                self.event("critical", f"balance {acct.balance:.2f} differs from the bot's books by {diff:+.2f}; "
                                       "too large to re-sync automatically - check TopstepX")
                return
            notes.append(f"balance {acct.balance:.2f} vs books {s.expected_balance:.2f} ({diff:+.2f}, unrecorded fills/fees)")
            s.expected_balance = acct.balance
        # day P&L from Topstep = balance now - last close, only when that close is the previous weekday (a missing
        # close would otherwise pull an older day's result into today)
        sod = None
        if s.day and s.eod:
            d, b = s.eod[-1]
            today = dt.date.fromisoformat(s.day)
            prev = today - dt.timedelta(days=3 if today.weekday() == 0 else 1)
            if d == prev.isoformat():
                sod = b
        if sod is not None and acct.balance is not None:
            broker_day = round(acct.balance - float(sod), 2)
            if abs(broker_day - s.day_pnl) > tol:
                notes.append(f"day P&L {s.day_pnl:+.2f} vs Topstep {broker_day:+.2f} (balance {acct.balance:.2f} - "
                             f"last close {float(sod):.2f}); using Topstep's")
                s.day_pnl = broker_day
        if notes:
            for n in notes:
                s.note(now, "RE-SYNC: " + n)
                self.event("warning", "re-synced with TopstepX: " + n)
            s.save(self.ad.root)

    # ------------------------------------------------------------ CME price limit (Topstep's 2% rule), off by default
    _ref_try: dt.datetime | None = None

    def _limit_reference(self, today):
        """MNQ's last price before the previous NYSE session closed (4:00 PM ET, earlier on a short day): within a few
        points of CME's 3:00 PM CT reference price, and from the same contract the bot trades today."""
        for back in range(1, 11):
            s = self.sessions(today - dt.timedelta(days=back))
            if s:
                b = self.bars(s[1] - dt.timedelta(minutes=10), s[1])
                b = b[b["t"] < s[1]] if b is not None and len(b) else b
                return float(b.sort_values("t")["c"].iloc[-1]) if b is not None and len(b) else None
        return None

    def _limit_watch(self, st, today):
        """Gives the compliance engine today's reference price (it refuses entries near a limit, or when the reference
        is unknown) and closes an open position before it is inside the 2% zone. A close the broker refuses is retried."""
        e, D = self.ad.e, st["day"]
        pl = e.limit_cfg()
        if not pl:
            return
        now = self.clock()
        if not D.get("limit_ref") and not (self._ref_try and (now - self._ref_try).total_seconds() < 60):
            self._ref_try = now
            D["limit_ref"] = self._limit_reference(today)
            if D["limit_ref"]:
                self.event("info", f"price limit check ON: yesterday's close {D['limit_ref']:.2f}")
            elif not D.get("limit_ref_warned"):
                D["limit_ref_warned"] = True
                self.event("warning", "price limit check: yesterday's close not available; no new trades until it is")
        e.limit_ref = (str(today), D["limit_ref"]) if D.get("limit_ref") else None
        p = st.get("pos")
        if not p or p.get("status") != "open" or p.get("day") != str(today):
            return
        n = int(p.get("limit_tries", 0))
        if p.get("exit_cid"):
            if not (n and (self.ad.order(p["exit_cid"]) or {}).get("status") in ("canceled", "rejected")):
                return
            p.pop("exit_cid")                                   # our stop is already canceled: never leave it open
        else:
            mv = e.limit_move(now, self._mark())
            if mv is None or mv > float(pl["close_at"]):
                return
            self.event("critical", f"MNQ is {mv:+.2%} from yesterday's close, near the CME price limit: closing the trade "
                                   "(Topstep does not allow holding within 2% of a limit)")
        p["limit_tries"] = n + 1
        self._close(st, "price limit", f"pl{n + 1}")

    def sync(self, st, today):
        try:
            self._limit_watch(st, today)
        except Exception as ex:  # noqa: BLE001 - never stop the normal stop/target handling below
            log.warning("price limit check failed: %s", ex)
        return self._sync_firm(st, today)

    def _sync_firm(self, st, today):
        """Recognises a position Topstep closed itself (2026-12-14: the firm Daily Loss Limit liquidated the short and
        canceled our stop; the bot saw 'stop lost', booked no price, under-counted the day by ~$390 and suspended).
        When our stop is canceled, none of our legs filled, no exit of ours is working and the account is FLAT, the
        position was closed outside the bot: book it at the price implied by Topstep's balance change, and if Topstep
        has locked the account (can_trade false) stop for the day (DLL) or suspend (balance at the MLL = account lost).
        With a position still open, the base rule applies (close it and suspend)."""
        p = st.get("pos")
        if (self.cfg.orders and p and p.get("status") == "open" and p.get("protected") and not p.get("exit_cid")
                and p.get("day") == str(today)):
            o = self.ad.order(p["cid"] + "-s")
            if o and o.get("status") in ("canceled", "rejected") and not any(
                    (self.ad.order(p["cid"] + leg) or {}).get("status") == "filled" for leg, _ in LEGS):
                acct, _ = self.ad.snapshot()
                if acct.position == 0 and acct.balance is not None:
                    locked = acct.can_trade is False
                    mll = self.ad.e.mll_level(self.ad.st.kind, self.ad.st)
                    lost = mll is not None and acct.balance <= mll + 1.0
                    why = ("Topstep maximum loss limit (account liquidated)" if lost else
                           "Topstep daily loss limit (firm liquidation)" if locked else
                           "closed outside the bot (manual or firm)")
                    self._book_from_balance(st, acct.balance, why)
                    if lost:
                        self.suspend(st, "Topstep maximum loss limit reached")
                    elif locked:
                        st["day"]["skip"] = "Topstep daily loss limit reached: no new entries until the next session"
                        self.event("critical", f"{why}: Topstep closed the position and locked the account for today. "
                                               f"Balance {acct.balance:.2f}. No new entries until the next session.")
                    else:
                        self.event("critical", f"position {p['cid']} was closed outside the bot; booked from the balance "
                                               f"({acct.balance:.2f}). Check TopstepX if this was not you.")
                    return None
        return super().sync(st, today)

    def _book_from_balance(self, st, balance, why):
        """Books the open position at the exit price implied by the broker balance change since the last booked
        balance (fees included); without a reference balance it falls back to an unknown price (fees only)."""
        p, s = st["pos"], self.ad.st
        mult = float(getattr(self.ad, "multiplier", 2.0) or 2.0)
        fees = float(p.get("fees") or 0.0) or 1.24 * p["qty"]
        px = None
        if s.expected_balance is not None and p.get("entry_px"):
            delta = float(balance) - float(s.expected_balance)
            px = round(float(p["entry_px"]) + p["side"] * (delta + fees) / (mult * p["qty"]), 2)
        p["fees"] = fees
        self._book(st, px, why)

    def _floor_check(self, now):
        """Owner's pre-agreed checkpoint (Dec 14): when the balance is below pause_below_balance_usd[kind] and the bot
        is flat, it pauses (suspends) before the next trade and waits for the owner. Resuming (`qt.topstep resume`)
        acknowledges it; the checkpoint then does not fire again."""
        floor = (self.ad.e.bot.get("pause_below_balance_usd") or {}).get(self.ad.st.kind)
        if not floor or self.db.kv_get("topstep_floor_ack") or self.ctl().get("suspended"):
            return
        if self.load().get("pos") or self.ad.st.pending_entry:
            return
        acct, _ = self.ad.snapshot()
        if acct.balance is not None and acct.position == 0 and acct.balance < float(floor):
            self.suspend(self.load(), f"balance {acct.balance:,.2f} is below the agreed ${float(floor):,.0f} checkpoint: "
                                      "paused before the next trade until Kelvin decides")

    def _book(self, st, px, why):
        s = self.ad.st
        before = s.expected_balance
        super()._book(st, px, why)
        rec = st["trades"][-1]
        bal = None
        try:
            bal = self.ad.snapshot()[0].balance if self.cfg.orders else None
        except Exception:  # noqa: BLE001
            pass
        pnl = float(rec["pnl_usd"])
        tol = float(self.ad.e.bot.get("balance_tolerance_usd", 25))
        for _ in range(3 if self.cfg.orders else 0):          # the balance can lag the fill by a moment
            if bal is None or before is None or abs((bal - before) - pnl) <= tol:
                break
            try:
                self.ad.sleep(1.0)
                bal = self.ad.snapshot()[0].balance
            except Exception:  # noqa: BLE001
                break
        if bal is not None and before is not None and abs((bal - before) - pnl) > tol:
            # Topstep's balance decides the daily limit, the MLL and the target. A balance that has not caught up yet
            # must not make the day look better: take the worse of the two now; _resync() sets the exact day P&L
            # from Topstep once flat
            broker = round(bal - before, 2)
            use = min(pnl, broker)
            self.event("warning", f"P&L reconciled with Topstep: bot booked ${pnl:+.2f}, balance changed ${broker:+.2f}"
                                  f" ({why}); using ${use:+.2f}")
            rec["pnl_bot_usd"], rec["pnl_broker_usd"], rec["pnl_usd"] = pnl, broker, use
            pnl = use
        s.on_close(pnl, bal)
        s.save(self.ad.root)

    def step(self):
        s = self.ad.st
        root = Path(self.data_dir or "data-local/topstep")
        if s.kill_switch or (root / "KILL").exists() or (root / f"KILL_{s.account_id}").exists():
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
        if self.cfg.orders:
            try:
                self._resync(now)
            except Exception as e:  # noqa: BLE001 - a failed re-sync only delays it; the compliance engine still blocks
                log.warning("re-sync failed: %s", e)
            try:
                self._floor_check(now)
            except Exception as e:  # noqa: BLE001
                log.warning("balance floor check failed: %s", e)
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


def build(env, broker, engine, state, root, contracts: int, notify=None, others=lambda: ()):
    from .guard import GuardedBroker
    g = GuardedBroker(broker, engine, state, others=others, notify=notify, root=root)
    cfg = RunnerCfg(orders=str(env.get("TOPSTEP_ORDERS", "false")).lower() == "true", signal="mnq",
                    account="topstep", max_contracts=contracts, max_entries=int(engine.bot.get("max_entries_per_day", 6)),
                    day_loss_cap=float((engine.bot.get("daily_loss_cap_usd") or {}).get(state.kind) or 1000), prefix="topstep")
    r = TopstepRunner(cfg=cfg, ad=g, db=FileDB(root), bars=broker.bars, data_dir=str(root), notify=notify or (lambda k, t: None))
    r.contracts = contracts
    return r
