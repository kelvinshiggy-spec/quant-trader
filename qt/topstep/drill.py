"""Lifecycle drill (Kelvin's item 9): the bot's OWN safety code driven through Combine -> pass -> Express Funded ->
payouts -> personal IBKR reinvestment ledger, on real champion trades.

Every historical champion trade (today's-value $ per MNQ, worst intraday point, stop distance) is replayed on a
synthetic 2027 session (so Topstep's holiday table and the Tier 1 news calendar apply as they will live) through the
real ComplianceEngine + AccountState + payout code. Nothing is simplified away: authorization files, rules freshness
(assumed re-verified every session), news windows, daily profit stop, consistency guard, firm DLL, MLL room,
loss-streak breaker, risk per trade, target-reached stop, payout eligibility, MLL drop to $0 after a payout.
Not covered (needs TopstepX): fills, slippage, connectivity -> the Practice self-test.

It also measures how closely the fast simulator (qt/topstep/sim.py, used for every statistic in the reports) agrees
with the engine-driven replay over many start dates.

python -m qt.topstep.drill  -> data/topstep/drill/drill_report.json"""
from __future__ import annotations

import datetime as dt
import json
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import payouts as PO
from . import sim
from .compliance import Account, ComplianceEngine, Market, Order, load_json
from .state import AccountState

ET = ZoneInfo("America/New_York")
OUT = Path("data/topstep/drill")
REF = 21000.0


def future_sessions(n=260, start="2027-01-04"):
    import exchange_calendars as xc
    c = xc.get_calendar("XNYS")
    s = c.sessions_in_range(start, c.last_session)
    rules = load_json("topstep_rules.json")
    out = []
    for d in s:
        h = rules.get("holidays_2026_2027", {}).get(d.date().isoformat())
        if h and (h.get("closed") or h.get("flat_by_ct")):
            continue
        out.append(d.date())
    return out[:n]


def trades_by_session():
    X = pd.read_csv("data/mb/trades_A_noise.csv")
    X["date"] = pd.to_datetime(X["date"]).dt.date
    from .study import sessions
    S = sessions()
    g = {d: x for d, x in X.groupby("date")}
    return S, g


class Replay:
    def __init__(self, root: Path):
        self.root = root
        b = load_json("topstep_bot.json")
        b.update(allowed_kinds=["practice", "combine", "xfa"], account_allowlist=["C1", "X1"], required_platform=None,
                 authorization_file=str(root / "AUTHORIZATION.json"), selftest_report=str(root / "selftest_report.json"))
        self.e = ComplianceEngine(bot=b, env={})
        self.blocks: dict[str, int] = {}
        self.k = 0
        self.stalled = False                 # even 1 MNQ would break the MLL-room rule: the account is frozen

    def authorize(self, aid, kind, day):
        (self.root / "selftest_report.json").write_text(json.dumps({"date": day.isoformat(), "all_critical_passed": True}))
        (self.root / f"AUTHORIZATION_{aid}.json").write_text(json.dumps({
            "account_id": aid, "kind": kind, "by": "drill", "date": day.isoformat(),
            "statement": "I authorize the bot to trade this account"}))

    def session(self, st: AccountState, kind: str, day, T: pd.DataFrame | None, n_base: int, dll: float = 1000.0):
        """One session for one account. Returns (breached, day_pnl)."""
        st.roll(day)
        self.e.rules["verified_on"] = day.isoformat()          # drill assumption: rules re-read every session
        if T is None or not len(T):
            return False, 0.0
        n0 = n_base
        if kind == "combine" and st.consec_loss_days >= 2:
            n0 = max(1, int(n_base * 0.5))
        for r in T.sort_values("entry_min").itertuples():
            n = n0
            t = (self.e.bot.get("near_target_taper") or {}).get(kind)
            if t:
                c = self.e.plan["combine"]
                target = max(c["profit_target"], max(st.best_day, st.day_pnl) / c["consistency_max_best_day_share"])
                if target - (st.expected_balance - st.start_balance) <= t["within_usd"]:
                    n = min(n, int(t["contracts"]))
            now = dt.datetime.combine(day, dt.time(9, 30), ET) + dt.timedelta(minutes=int(r.entry_min))
            now = now.astimezone(dt.timezone.utc)
            pts = float(r.risk_usd_now) / 2.0
            self.k += 1
            o = Order(account_id=st.account_id, cid=f"d{self.k}", side=int(r.side), qty=n, stop_px=REF - r.side * pts,
                      ref_px=REF)
            a = Account(id=st.account_id, kind=kind, name=kind.upper(), balance=st.expected_balance, balance_at=now,
                        position=0)
            m = Market(last=REF, last_at=now - dt.timedelta(seconds=3), connected=True, last_api_ok_at=now)
            d = self.e.check(o, a, m, st, now)
            q = n
            while not d.allow and q > 1:                     # the runner sizes down to what the rules allow
                q -= 1
                o.qty = q
                d = self.e.check(o, a, m, st, now)
            if not d.allow:
                if any(x.startswith("mll_room") for x in d.reasons) and o.qty == 1:
                    self.stalled = True
                for x in d.reasons:
                    key = x.split(":")[0].split(" ")[0]
                    self.blocks[key] = self.blocks.get(key, 0) + 1
                continue
            st.on_entry_sent(o.cid, now, d.worst_loss)
            n_used = o.qty
            st.on_entry_filled(o.side * n_used)
            mll = self.e.mll_level(kind, st)
            worst = n_used * float(r.mae_usd_now)
            if st.expected_balance + worst <= mll:                     # MLL touched intraday (real time, unrealized)
                st.on_close(mll - st.expected_balance)
                return True, st.day_pnl
            if dll and st.day_pnl + worst <= -dll:                      # firm DLL: flattened, day over, not a breach
                st.on_close(-dll - st.day_pnl - n_used * 0.5)
                break
            st.on_close(n_used * float(r.usd_now))
        return False, st.day_pnl


def run_episode(hist_start: int, S, G, root: Path, n_eval=3, n_fund=1, fund_sessions=120, cushion=2500.0):
    """Combine from historical session index hist_start, then (if passed) an XFA, on synthetic 2027 sessions."""
    R = Replay(root)
    fut = future_sessions()
    plan = R.e.plan
    out = dict(hist_start=str(S[hist_start]), combine=None, xfa=None, payouts=[], ledger=None)
    c = AccountState(account_id="C1", kind="combine", start_balance=50000.0, peak_eod=50000.0, expected_balance=50000.0)
    R.authorize("C1", "combine", fut[0] - dt.timedelta(days=3))
    k = 0
    passed = None
    while k < min(len(fut), len(S) - hist_start) and passed is None:
        day, h = fut[k], S[hist_start + k]
        br, _ = R.session(c, "combine", day, G.get(h), n_eval)
        if br or R.stalled:
            passed = False
            break
        c.record_eod(day, c.expected_balance)
        best = max(c.best_day, c.day_pnl)
        target = max(plan["combine"]["profit_target"], best / plan["combine"]["consistency_max_best_day_share"])
        days = c.trading_days + (1 if c.traded_today else 0)
        if c.expected_balance - 50000.0 >= target and days >= plan["combine"]["min_trading_days"]:
            passed = True
        k += 1
    out["combine"] = dict(result="stalled near the MLL (reset)" if R.stalled else
                          {True: "pass", False: "fail", None: "open"}[passed], sessions=k + 1,
                          trading_days=c.trading_days + (1 if c.traded_today else 0),
                          profit=round(c.expected_balance - 50000.0, 2), best_day=round(max(c.best_day, c.day_pnl), 2))
    if not passed:
        out["blocks"] = R.blocks
        return out
    # ---- Express Funded (new account, separately authorized)
    x = AccountState(account_id="X1", kind="xfa", start_balance=50000.0, peak_eod=50000.0, expected_balance=50000.0)
    R.authorize("X1", "xfa", fut[k] - dt.timedelta(days=1))
    j0 = k + 1
    ledger = root / "capital_ledger.json"
    breach = None
    j = -1
    for j in range(fund_sessions):
        if j0 + j >= len(fut) or hist_start + j0 + j >= len(S):
            break
        day, h = fut[j0 + j], S[hist_start + j0 + j]
        br, _ = R.session(x, "xfa", day, G.get(h), n_fund)
        if br or R.stalled:
            breach = j + 1
            break
        x.record_eod(day, x.expected_balance)
        el = PO.standard_eligibility(x, x.expected_balance, cushion=cushion)
        if el["eligible"]:
            PO.record_payout(x, el["amount"], day, ledger)
            out["payouts"].append(dict(session=j + 1, amount=el["amount"], trader=el["trader_share"],
                                       mll_after=R.e.mll_level("xfa", x)))
    out["xfa"] = dict(sessions=j + 1, breached_at=breach, balance=round(x.expected_balance - 50000.0, 2),
                      mll_level_end=R.e.mll_level("xfa", x))
    out["ledger"] = json.loads(ledger.read_text()) if ledger.exists() else None
    out["blocks"] = R.blocks
    return out


def agreement(S, G, starts):
    """Engine-driven replay vs the fast simulator on the same Combine starts."""
    from .study import load, PLAN
    H = load("noise")
    p = sim.policy(n=3, dps=1350, firm_dll=1000, consec_L=2, consec_mult=0.5, near_x=1000, near_n=1)
    rows = []
    for s in starts:
        with tempfile.TemporaryDirectory() as td:
            ep = run_episode(s, S, G, Path(td), fund_sessions=0)
        hs = int(np.searchsorted(H["dates"], S[s]))
        st, u, days, _ = sim.eval_run(p, hs, 260, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["target"], PLAN["mdd"],
                                      PLAN["cons"], PLAN["min_days"], H["ncap"])
        rows.append(dict(start=str(S[s]), drill="fail" if ep["combine"]["result"].startswith("stalled") else ep["combine"]["result"], drill_sessions=ep["combine"]["sessions"],
                         sim={1: "pass", 0: "fail", 2: "open"}[int(st)], sim_sessions=int(u)))
    D = pd.DataFrame(rows)
    return D, dict(n=len(D), same_outcome=round(float((D.drill == D.sim).mean()), 3),
                   drill_pass=round(float((D.drill == "pass").mean()), 3), sim_pass=round(float((D.sim == "pass").mean()), 3),
                   median_abs_session_diff=float((D.drill_sessions - D.sim_sessions).abs().median()))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    S, G = trades_by_session()
    S = list(S)
    i0 = S.index(min(d for d in S if d >= dt.date(2017, 1, 3)))
    # showcase: first 2023+ start whose Combine passes and whose XFA pays out at least twice
    show = None
    for s in range(S.index(min(d for d in S if d >= dt.date(2023, 1, 3))), len(S) - 200, 5):
        with tempfile.TemporaryDirectory() as td:
            ep = run_episode(s, S, G, Path(td))
        if ep["combine"]["result"] == "pass" and len(ep["payouts"]) >= 2:
            show = ep
            break
    rng = np.random.default_rng(7)
    starts = sorted(rng.choice(np.arange(i0, len(S) - 270), 120, replace=False).tolist())
    D, agr = agreement(S, G, starts)
    D.to_csv(OUT / "agreement.csv", index=False)
    rep = dict(showcase=show, agreement=agr)
    (OUT / "drill_report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
