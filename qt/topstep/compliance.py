"""Central Topstep compliance + risk engine. EVERY order goes through `ComplianceEngine.check()` before it reaches the
broker (qt/topstep/guard.GuardedAdapter enforces that; nothing else in qt/topstep talks to the adapter).

Fail-closed: when a rule, the account, the market data or the connection cannot be verified, an opening order is
refused. Orders that only reduce or close an existing position are always allowed on an authorized account (blocking
an exit can only make a breach more likely).

Rules come from config/topstep_rules.json (official help centre, verified_on) and config/news_calendar.json.
Bot limits come from config/topstep_bot.json (our own, stricter than the firm's)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

CFG = Path(__file__).resolve().parent / "config"
CT = ZoneInfo("America/Chicago")
ET = ZoneInfo("America/New_York")
MNQ_USD_PER_POINT = 2.0
TICK = 0.25


def load_json(name: str) -> dict:
    return json.loads((CFG / name).read_text())


# ------------------------------------------------------------------------------------------------ data passed in
@dataclass
class Order:
    account_id: str
    cid: str                         # our client id (unique, persisted)
    side: int                        # +1 buy, -1 sell
    qty: int
    kind: str = "MKT"                # MKT | STP | LMT
    purpose: str = "entry"           # entry | exit | stop | target | flatten
    stop_px: float | None = None     # mandatory for entries
    ref_px: float | None = None      # price the signal was computed on (slippage check)
    limit_px: float | None = None


@dataclass
class Account:
    id: str
    kind: str                        # practice | combine | xfa | live | unknown (from the broker + our config)
    name: str = ""
    can_trade: bool = True
    balance: float | None = None     # broker balance (absolute $)
    balance_at: dt.datetime | None = None
    position: int = 0                # signed contracts held now (broker)
    avg_px: float | None = None
    fresh: bool = True               # peers only: False when the peer's published snapshot is missing or stale


@dataclass
class Market:
    last: float | None = None
    last_at: dt.datetime | None = None
    bid: float | None = None
    ask: float | None = None
    connected: bool = False
    last_api_ok_at: dt.datetime | None = None


@dataclass
class Decision:
    allow: bool
    reasons: list = field(default_factory=list)       # failed checks (empty when allowed)
    passed: list = field(default_factory=list)        # checks that ran and passed
    worst_loss: float = 0.0

    def __bool__(self):
        return self.allow


# ------------------------------------------------------------------------------------------------ the engine
class ComplianceEngine:
    """check(order, account, market, state, now, others) -> Decision.

    state: qt/topstep/state.AccountState for this account (persisted: EOD peak, day P&L, best day, trading days,
    consecutive losses, used client ids, kill switch, ...). others: list of (Account, AccountState) for the trader's
    other Topstep accounts (hedging + aggregate risk)."""

    def __init__(self, rules: dict | None = None, bot: dict | None = None, news: dict | None = None, env=None,
                 rules_text: str | None = None):
        self.rules = rules or load_json("topstep_rules.json")
        self.bot = bot or load_json("topstep_bot.json")
        self.news = news or load_json("news_calendar.json")
        self.env = os.environ if env is None else env
        self.limit_ref: tuple[str, float] | None = None    # (NY date, prior session's close), set by the runner
        raw = rules_text if rules_text is not None else json.dumps(self.rules, sort_keys=True)
        self.rules_sha = hashlib.sha256(raw.encode()).hexdigest()[:16]

    # ---------------------------------------------------------------- helpers
    @property
    def plan(self) -> dict:
        return self.rules["plans"][self.bot["plan"]]

    def mll_level(self, kind: str, st) -> float | None:
        """Absolute balance (in the broker's units) at which the account is liquidated, or None if unknown.
        st.start_balance = what the broker showed for this account before its first trade (Combine 50,000; XFA as shown
        at activation; Practice 150,000); st.peak_eod = highest end-of-day balance seen (same units)."""
        p = self.plan
        if st.peak_eod is None or st.start_balance is None:
            return None
        start = st.start_balance
        if kind == "combine":
            return min(st.peak_eod - p["combine"]["mll"], start)
        if kind == "practice":
            return min(st.peak_eod - float(self.bot.get("practice_mll", 4500)), start)
        if kind == "xfa":
            if st.payouts > 0:
                return start
            return min(st.peak_eod - p["xfa"]["mll"], start)
        return None

    def max_micros(self, kind: str, balance: float) -> int:
        p = self.plan
        if kind == "combine":
            return int(p["combine"]["max_micros"])
        if kind == "practice":
            return 150
        if kind == "xfa":
            tiers = p["xfa"]["scaling_micros"]
            cap = tiers[0][1]                 # the first tier applies from the start, also below it (account in loss)
            for lvl, n in tiers:
                if balance >= lvl:
                    cap = n
            return int(cap)
        return 0

    def news_window(self, now: dt.datetime) -> str | None:
        """Name of the Tier 1 event whose restricted window (plus our buffer) contains `now`, else None."""
        d = now.astimezone(CT)
        ds = d.date().isoformat()
        buf = dt.timedelta(minutes=float(self.bot.get("news_buffer_min", 5)))
        win = self.rules["news_windows_ct"]
        for ev in ("CPI", "NFP", "PPI", "FOMC"):
            if ds not in self.news.get(ev, []):
                continue
            spans = win[ev] if isinstance(win[ev][0], list) else [win[ev]]
            for a, b in spans:
                t0 = dt.datetime.combine(d.date(), dt.time.fromisoformat(a), CT) - buf
                t1 = dt.datetime.combine(d.date(), dt.time.fromisoformat(b), CT) + buf
                if t0 <= d <= t1:
                    return ev
        return None

    # ---------------------------------------------------------------- CME price limits (Topstep's 2% rule)
    def limit_cfg(self) -> dict | None:
        """bot config "price_limit" when switched on, else None. During the strategy's hours CME's MNQ limits are
        downside only (-7%, then -13% and -20%, from the prior day's 3:00 PM CT price) and Topstep prohibits holding
        a position within 2% of one, i.e. from -5%. We stay out from there down, at every deeper level too."""
        pl = self.bot.get("price_limit") or {}
        return pl if pl.get("enabled") else None

    def limit_move(self, now: dt.datetime, px: float | None) -> float | None:
        """Price vs the prior session's close, or None when that close is not known for today."""
        r = self.limit_ref
        if not r or not px or not r[1] or r[0] != now.astimezone(ET).date().isoformat():
            return None
        return float(px) / float(r[1]) - 1

    def session_ok(self, now: dt.datetime) -> tuple[bool, str]:
        e = now.astimezone(ET)
        c = now.astimezone(CT)
        ds = c.date().isoformat()
        hol = self.rules.get("holidays_2026_2027", {}).get(ds)
        if hol and hol.get("closed"):
            return False, f"Topstep holiday closure {ds}"
        if hol and hol.get("flat_by_ct"):
            return False, f"early close {ds} (flat by {hol['flat_by_ct']} CT): no entries"
        if e.weekday() >= 5:
            return False, "weekend"
        a = dt.time.fromisoformat(self.bot["entry_window_et"][0])
        b = dt.time.fromisoformat(self.bot["entry_window_et"][1])
        if not (a <= e.time() <= b):
            return False, f"outside entry window {a}-{b} ET"
        flat = dt.datetime.combine(c.date(), dt.time.fromisoformat(self.rules["session"]["flat_by"]), CT)
        if c > flat - dt.timedelta(minutes=float(self.bot.get("no_entry_before_flat_min", 30))):
            return False, "too close to Topstep's 3:10 PM CT flat time"
        return True, "session"

    def on_cloud(self) -> str | None:
        env = self.env
        if str(env.get("QT_DEPLOYMENT", "")).lower() in ("cloud", "server", "vps"):
            return "QT_DEPLOYMENT says cloud/server"
        for k in ("KUBERNETES_SERVICE_HOST", "CLAUDE_CODE_REMOTE", "ECS_CONTAINER_METADATA_URI", "GOOGLE_CLOUD_PROJECT",
                  "AWS_EXECUTION_ENV", "FLY_APP_NAME", "RENDER", "DYNO"):
            if env.get(k):
                return f"cloud marker {k}"
        want = self.bot.get("required_platform")
        if want and platform.system().lower() != want.lower() and not env.get("QT_TEST_PLATFORM_OK"):
            return f"platform {platform.system()} is not the owner's own computer ({want})"
        return None

    # ---------------------------------------------------------------- authorisation
    def authorized(self, acct: Account, st, now: dt.datetime | None = None) -> tuple[bool, str]:
        """Practice: enabled in topstep_bot.json. Combine / XFA: an authorization file written by the owner, naming this
        account id, AND a passed Practice safeguard self-test within N days. Live / unknown: never."""
        kinds = self.bot.get("allowed_kinds", ["practice"])
        if acct.kind in ("live", "unknown"):
            return False, f"account kind {acct.kind}: the API may not trade it (Topstep bans API on Live Funded)"
        if acct.kind not in kinds:
            return False, f"account kind {acct.kind} not enabled in topstep_bot.json (allowed: {kinds})"
        allow = [str(a) for a in self.bot.get("account_allowlist", [])]
        if str(acct.id) not in allow:
            return False, f"account {acct.id} not in the allowlist"
        if acct.kind == "practice":
            return True, "practice account allowlisted"
        auth = Path(self.bot.get("authorization_file", "data-local/topstep/AUTHORIZATION.json"))
        per = auth.with_name(f"AUTHORIZATION_{acct.id}.json")
        if per.exists():
            auth = per
        try:
            a = json.loads(auth.read_text())
        except (OSError, ValueError):
            return False, f"no owner authorization file ({auth}) for a {acct.kind} account"
        ok = (str(a.get("account_id")) == str(acct.id) and a.get("kind") == acct.kind
              and a.get("statement") == "I authorize the bot to trade this account" and a.get("by"))
        if not ok:
            return False, "owner authorization file does not match this account"
        st_path = Path(self.bot.get("selftest_report", "data-local/topstep/selftest_report.json"))
        try:
            r = json.loads(st_path.read_text())
            # the self-test must have passed within N days before the owner's authorization (the authorization then
            # stands until revoked; re-run the self-test and re-authorize after any code or rules change)
            age = (dt.date.fromisoformat(a.get("date")) - dt.date.fromisoformat(r["date"])).days
        except (OSError, ValueError, KeyError, TypeError):
            return False, "no Practice safeguard self-test report"
        if not r.get("all_critical_passed") or age > int(self.bot.get("selftest_max_age_days", 7)):
            return False, (f"Practice self-test not passed within {self.bot.get('selftest_max_age_days', 7)} days "
                           "before the authorization")
        return True, f"owner authorized {acct.kind} {acct.id} on {a.get('date')}"

    # ---------------------------------------------------------------- main check
    def check(self, o: Order, acct: Account, mkt: Market, st, now: dt.datetime, others=()) -> Decision:
        bad, good = [], []

        def need(cond, name, why):
            (good if cond else bad).append(name if cond else f"{name}: {why}")

        # ---- account identity + permission: applies to every order, exits included
        need(str(o.account_id) == str(acct.id), "account_match", "order account differs from the checked account")
        ok, why = self.authorized(acct, st, now)
        need(ok, "account_authorized", why)
        need(acct.can_trade, "broker_can_trade", "broker says the account cannot trade")
        c = self.on_cloud()
        need(c is None, "own_device", f"orders must originate from the owner's computer ({c})")
        need(o.qty > 0 and int(o.qty) == o.qty, "qty_valid", f"qty {o.qty}")

        reduces = o.purpose in ("exit", "stop", "target", "flatten") and acct.position != 0 and \
            o.side == (-1 if acct.position > 0 else 1) and o.qty <= abs(acct.position)
        if o.purpose in ("stop", "target") and acct.position == 0 and st.pending_entry == o.cid.rsplit("-", 1)[0]:
            reduces = True        # protective legs placed right after the entry fill is reported
        if o.purpose != "entry":
            need(reduces, "reduce_only", f"{o.purpose} order would not reduce the position ({acct.position})")
            return Decision(not bad, bad, good)

        # ---- opening orders: everything below must pass
        need(not st.kill_switch, "kill_switch", "kill switch is ON")
        need(not st.suspended, "not_suspended", f"suspended: {st.suspend_reason}")
        age = (now.date() - dt.date.fromisoformat(self.rules["verified_on"])).days
        need(age <= int(self.rules.get("max_age_days", 14)), "rules_fresh",
             f"rules last verified {self.rules['verified_on']} ({age} days): re-read help.topstep.com")
        need(bool(self.plan.get("verified")), "rules_verified", "plan rules not marked verified")
        cov = self.news.get("covered_through", "1970-01-01")
        need(now.astimezone(CT).date().isoformat() <= cov, "news_calendar_covers_today", f"calendar ends {cov}")
        if self.bot.get("selftest_any_time") and acct.kind == "practice":
            ok, why = True, "practice self-test override"
        else:
            ok, why = self.session_ok(now)
        need(ok, "session_window", why)
        ev = self.news_window(now)
        need(ev is None, "tier1_news", f"inside the {ev} restricted window (+ buffer)")
        need(mkt.connected, "connected", "broker connection down")
        lim = float(self.bot.get("max_api_silence_s", 30))
        need(mkt.last_api_ok_at is not None and (now - mkt.last_api_ok_at).total_seconds() <= lim, "api_fresh",
             f"no successful API call in {lim:.0f}s")
        stale = float(self.bot.get("stale_data_s", 90))
        need(mkt.last is not None and mkt.last_at is not None and (now - mkt.last_at).total_seconds() <= stale,
             "market_data_fresh", f"last price older than {stale:.0f}s or missing")
        pl = self.limit_cfg()
        if pl and not (self.bot.get("selftest_any_time") and acct.kind == "practice"):
            mv = self.limit_move(now, mkt.last)
            need(mv is not None, "price_limit_known", "yesterday's close is unknown: cannot rule out a CME price limit")
            if mv is not None:
                need(mv > float(pl["no_entry_at"]), "price_limit",
                     f"MNQ is {mv:+.2%} from yesterday's close, too near the CME price limit (Topstep 2% rule)")
        need(acct.balance is not None and acct.balance_at is not None and
             (now - acct.balance_at).total_seconds() <= float(self.bot.get("stale_account_s", 60)),
             "account_fresh", "account balance unknown or stale")
        # broker vs our books
        need(acct.position == st.expected_position, "position_reconciled",
             f"broker position {acct.position} != expected {st.expected_position}")
        need(acct.position == 0, "flat_before_entry", "already in a position (no pyramiding)")
        need(st.pending_entry is None, "no_working_entry", f"entry {st.pending_entry} still working")
        need(o.cid not in st.used_cids, "duplicate_cid", f"client id {o.cid} already used")
        if st.expected_balance is not None and acct.balance is not None:
            tol = float(self.bot.get("balance_tolerance_usd", 25))
            need(abs(acct.balance - st.expected_balance) <= tol, "balance_reconciled",
                 f"broker balance {acct.balance:.2f} vs expected {st.expected_balance:.2f}")
        # protective stop + per-trade risk
        px = mkt.last or 0.0
        has_stop = o.stop_px is not None and px > 0 and ((o.side > 0 and o.stop_px < px) or (o.side < 0 and o.stop_px > px))
        need(has_stop, "protective_stop", "entry without a valid protective stop on the correct side")
        dist = abs(px - o.stop_px) if has_stop else 0.0
        slip = float(self.bot.get("stop_slippage_ticks", 8)) * TICK
        fees = float(self.bot.get("fees_per_contract_rt", 1.5))
        worst = o.qty * ((dist + slip) * MNQ_USD_PER_POINT + fees)
        if has_stop:
            need(dist <= float(self.bot.get("max_stop_points", 600)), "stop_distance", f"stop {dist:.1f} pts too wide")
        # slippage vs the signal price
        if o.ref_px:
            sl = abs(px - o.ref_px) / o.ref_px
            need(sl <= float(self.bot.get("max_signal_drift_frac", 0.0015)), "slippage_guard",
                 f"price moved {sl:.3%} since the signal")
        need(o.kind == "MKT" or (o.kind == "LMT" and o.limit_px is not None and mkt.bid and mkt.ask and
                                 mkt.bid <= o.limit_px <= mkt.ask), "inside_bbo",
             "limit price outside the best bid/offer (prohibited)")
        # size limits
        cap_firm = self.max_micros(acct.kind, (acct.balance or 0) - (st.start_balance or 0))
        cap_bot = int(self.bot["max_contracts"][acct.kind]) if acct.kind in self.bot["max_contracts"] else 0
        need(o.qty <= cap_firm, "firm_position_limit", f"{o.qty} > firm limit {cap_firm} micros")
        need(o.qty <= cap_bot, "bot_position_limit", f"{o.qty} > bot limit {cap_bot}")
        need(o.qty < max(cap_firm, 1) or acct.kind == "practice", "never_full_max_size", "full max position size")
        # entries per day / pacing (anti-HFT, loop protection)
        need(st.entries_today < int(self.bot.get("max_entries_per_day", 6)), "entries_per_day",
             f"{st.entries_today} entries today")
        if st.last_order_at:
            gap = (now - dt.datetime.fromisoformat(st.last_order_at)).total_seconds()
            need(gap >= float(self.bot.get("min_seconds_between_entries", 60)), "pacing", f"last order {gap:.0f}s ago")
        # loss limits. The firm Daily Loss Limit (bought at checkout, enforced by Topstep's servers) flattens the account
        # at -DLL, so it bounds the worst case of this trade; our own daily cap only stops new entries once reached.
        day = st.day_pnl
        eff = worst
        dll = self.bot.get("firm_dll_usd") if acct.kind in ("combine", "xfa") else None
        if dll:
            room_firm = float(dll) + day
            need(room_firm > float(self.bot.get("dll_buffer_usd", 50)), "firm_dll_room", f"day ${day:.0f}: DLL nearly used")
            eff = min(worst, room_firm + o.qty * slip * MNQ_USD_PER_POINT)
        if has_stop:
            mr = float(self.bot["max_risk_per_trade_usd_by_kind"].get(acct.kind, 0))
            need(eff <= mr, "risk_per_trade", f"worst loss ${eff:.0f} > ${mr:.0f}")
        cap = (self.bot.get("daily_loss_cap_usd") or {}).get(acct.kind)
        need(not cap or day > -float(cap), "daily_loss_cap", f"day ${day:.0f} reached the daily loss cap ${cap}")
        mll = self.mll_level(acct.kind, st)
        need(mll is not None, "mll_known", "MLL level unknown (no EOD history): confirm it with `qt.topstep.connect set-mll`")
        if mll is not None and acct.balance is not None:
            room = acct.balance - mll - float(self.bot.get("mll_buffer_usd", 150))
            if self.bot.get("mll_room_policy", "liquidation_floor") == "strict":
                need(eff <= room, "mll_room", f"worst loss ${eff:.0f} > room to MLL ${room:.0f}")
                need(room >= float(self.bot.get("min_room_risk_multiple", 1.25)) * eff, "mll_room_multiple",
                     f"room ${room:.0f} < {self.bot.get('min_room_risk_multiple', 1.25)}x worst loss ${eff:.0f}")
            else:
                # Topstep liquidates at the MLL, which caps any loss at the room left; a trade whose stop lies beyond
                # the MLL is allowed (freezing the account instead ends it just the same, see the Dec 6 follow-up
                # study), but never within mll_buffer_usd of the MLL
                need(room > 0, "mll_room", f"balance within ${self.bot.get('mll_buffer_usd', 150)} of the MLL")
        # risk allowance (owner, 2026-12-14): the trade's FULL worst loss (stop + slippage + fees, not capped by the firm
        # DLL) must fit what is left of the daily limit and/or the cushion above the MLL; the runner sizes down to the
        # largest size that fits, and skips the trade when even 1 MNQ does not (study: qt/riskadj, PROTOCOL.md)
        ra = (self.bot.get("risk_allowance") or {}).get(acct.kind) or {}
        if has_stop and (ra.get("daily_room") or ra.get("mll_cushion") or ra.get("floor_usd")):
            allow, parts = float("inf"), []
            if ra.get("daily_room"):
                if dll:
                    allow = min(allow, float(dll) + day - float(self.bot.get("dll_buffer_usd", 50)))
                if cap:
                    allow = min(allow, float(cap) + day)
                parts.append("daily room")
            if ra.get("mll_cushion") and mll is not None and acct.balance is not None:
                allow = min(allow, acct.balance - mll - float(self.bot.get("mll_buffer_usd", 150)))
                parts.append("MLL cushion")
            if ra.get("floor_usd") and acct.balance is not None:
                # owner's internal floor (e.g. the agreed $48,400 checkpoint): a full stop may not take the balance below it
                allow = min(allow, acct.balance - float(ra["floor_usd"]))
                parts.append(f"floor ${float(ra['floor_usd']):,.0f}")
            need(worst <= allow, "risk_allowance",
                 f"full worst loss ${worst:.0f} (stop + slippage + fees) > allowance ${allow:.0f} ({' / '.join(parts)})")
        dps = self.bot.get("daily_profit_stop_usd", {}).get(acct.kind)
        need(not dps or day < dps, "daily_profit_stop", f"day already +${day:.0f}")
        if acct.kind == "combine":
            target = max(self.plan["combine"]["profit_target"],
                         st.best_day / self.plan["combine"]["consistency_max_best_day_share"])
            cc = float(self.bot.get("consistency_guard_share", 0.45))
            need(day < cc * target, "consistency_guard", f"day +${day:.0f} >= {cc:.0%} of target ${target:.0f}")
            prof = (acct.balance or 0) - (st.start_balance or self.plan["start_balance"])
            need(not (prof >= target and st.trading_days >= self.plan["combine"]["min_trading_days"]),
                 "target_reached", "profit target met: stop trading, wait for the pass")
        need(st.consec_losses < int(self.bot.get("max_consecutive_losses", 3)), "loss_streak_breaker",
             f"{st.consec_losses} losing trades in a row: paused until next session")
        # cross-account: hedging + aggregate risk
        agg = worst
        for a2, s2 in others:
            if a2.id == acct.id:
                continue
            need(a2.fresh, f"peer_fresh_{a2.id}", f"no fresh position report from account {a2.id}: cannot rule out "
                 "hedging / aggregate risk")
            need(not (a2.position and (a2.position > 0) != (o.side > 0)), f"no_hedge_vs_{a2.id}",
                 f"opposite position in account {a2.id} (cross-account hedging is prohibited)")
            agg += s2.open_risk_usd
        need(agg <= float(self.bot.get("aggregate_risk_usd", 3000)), "aggregate_risk",
             f"risk across accounts ${agg:.0f} > ${self.bot.get('aggregate_risk_usd', 3000)}")
        return Decision(not bad, bad, good, eff)
