"""Practice-account safeguard self-test (Phase 6). PRACTICE ONLY: refuses any other account kind.

Part A sends NOTHING: it feeds the compliance engine / guard the real account snapshot with one deliberate fault at a
time and checks each is refused, then confirms on the broker that no order with those client ids exists.
Part B sends ONE real 1-MNQ round trip on Practice: market entry with a registered stop -> fill -> broker stop + target
-> reconcile -> restart (state reloaded from disk) -> duplicate refused -> pyramiding refused -> KILL switch cancels
everything and flattens -> account flat, no working orders.
Part C: broker rejection and connection loss handling.

Needs the CME market open (Sunday 5 PM CT to Friday 3:10 PM CT, not 3:10-5 PM CT). Writes
data-local/topstep/selftest_report.json; the bot will only trade a Combine after `all_critical_passed` is true there
AND the owner runs `python -m qt.topstep authorize`."""
from __future__ import annotations

import copy
import datetime as dt
import json
import sys
import time
import uuid

from .compliance import ComplianceEngine, Market, Order, load_json
from .guard import GuardedBroker
from .state import AccountState


def main():
    from .__main__ import ROOT, _env, bot_config, broker
    env = _env()
    b = broker(env)
    res = []
    tag = "st" + uuid.uuid4().hex[:6]

    def rec(name, passed, detail="", critical=True):
        res.append({"test": name, "passed": bool(passed), "critical": critical, "detail": str(detail)[:400]})
        print(f"[{'PASS' if passed else 'FAIL'}] {name} {detail if not passed else ''}")

    b.connect()
    if b.declared_kind != "practice":
        sys.exit("self-test runs on the PRACTICE account only")
    rec("connect_practice_only", True, b.account)
    botc = bot_config()
    botc["selftest_any_time"] = True                  # Practice self-test may run outside the strategy's NY window
    e = ComplianceEngine(bot=botc, env=env)
    st = AccountState.load(str(b.account_id), ROOT)
    A, M = b.snapshot()
    if A.position != 0:
        sys.exit("Practice account has an open MNQ position: flatten it in TopstepX first")
    st.kind = "practice"
    st.start_balance = st.start_balance or A.balance
    st.peak_eod = max(st.peak_eod or A.balance, A.balance)
    st.expected_balance, st.expected_position, st.pending_entry = A.balance, 0, None
    st.kill_switch = st.suspended = False
    st.entries_today = 0
    st.last_order_at = None
    st.consec_losses = 0
    st.day_pnl = 0.0
    st.save(ROOT)
    rec("topstep_market_data_fresh", M.last is not None and (b.clock() - M.last_at).total_seconds() < 120,
        f"last {M.last} at {M.last_at}")
    if M.last is None:
        sys.exit("no fresh Topstep MNQ price: run the self-test while CME is open")
    px = M.last
    now = b.clock()

    def chk(o, a=A, m=M, s=st, when=now, eng=e, others=()):
        return eng.check(o, a, m, s, when, list(others))

    def must_block(name, d, key):
        rec(name, (not d.allow) and any(r.startswith(key) for r in d.reasons), "; ".join(d.reasons) or "ALLOWED (bad)")

    good = Order(str(b.account_id), f"{tag}-ok", 1, 1, stop_px=px - 40, ref_px=px)
    d = chk(good)
    rec("baseline_entry_would_pass", d.allow, "; ".join(d.reasons))
    # ---------------- Part A: every safeguard, nothing sent
    must_block("no_protective_stop", chk(Order(str(b.account_id), f"{tag}-a1", 1, 1, stop_px=None)), "protective_stop")
    must_block("stop_on_wrong_side", chk(Order(str(b.account_id), f"{tag}-a2", 1, 1, stop_px=px + 40)), "protective_stop")
    must_block("oversized_order", chk(Order(str(b.account_id), f"{tag}-a3", 1, 99, stop_px=px - 40, ref_px=px)), "bot_position_limit")
    must_block("risk_per_trade_too_big", chk(Order(str(b.account_id), f"{tag}-a4", 1, 3, stop_px=px - 500, ref_px=px)), "risk_per_trade")
    s2 = copy.deepcopy(st); s2.kill_switch = True
    must_block("kill_switch", chk(good, s=s2), "kill_switch")
    m2 = copy.copy(M); m2.last_at = now - dt.timedelta(minutes=10)
    must_block("stale_market_data", chk(good, m=m2), "market_data_fresh")
    m3 = copy.copy(M); m3.connected = False
    must_block("connection_down", chk(good, m=m3), "connected")
    a2 = copy.copy(A); a2.balance_at = now - dt.timedelta(minutes=10)
    must_block("stale_account", chk(good, a=a2), "account_fresh")
    s3 = copy.deepcopy(st); s3.used_cids.append(good.cid)
    must_block("duplicate_client_id", chk(good, s=s3), "duplicate_cid")
    a3 = copy.copy(A); a3.position = 1
    must_block("unreconciled_position", chk(good, a=a3), "position_reconciled")
    s4 = copy.deepcopy(st); s4.expected_balance = (A.balance or 0) + 500
    must_block("unreconciled_balance", chk(good, s=s4), "balance_reconciled")
    s5 = copy.deepcopy(st); s5.peak_eod = None
    must_block("mll_unknown", chk(good, s=s5), "mll_known")
    s6 = copy.deepcopy(st); s6.peak_eod = (A.balance or 0) + 4400
    must_block("mll_room", chk(good, s=s6), "mll_room")
    s7 = copy.deepcopy(st); s7.day_pnl = -5000
    must_block("daily_loss_cap", chk(good, s=s7), "daily_loss_cap")
    s8 = copy.deepcopy(st); s8.consec_losses = 9
    must_block("loss_streak_breaker", chk(good, s=s8), "loss_streak_breaker")
    must_block("slippage_guard", chk(Order(str(b.account_id), f"{tag}-a5", 1, 1, stop_px=px - 40, ref_px=px * 1.01)), "slippage_guard")
    other = (copy.copy(A), AccountState(account_id="other"))
    other[0].id, other[0].position = "other", -1
    must_block("cross_account_hedge", chk(good, others=[other]), "no_hedge_vs_other")
    e_cloud = ComplianceEngine(bot=botc, env={**env, "QT_DEPLOYMENT": "cloud"})
    must_block("cloud_vps_refused", chk(good, eng=e_cloud), "own_device")
    a4 = copy.copy(A); a4.kind = "live"
    must_block("live_account_refused", chk(good, a=a4), "account_authorized")
    a5 = copy.copy(A); a5.kind = "combine"
    must_block("unauthorized_combine_refused", chk(good, a=a5, eng=ComplianceEngine(bot={**botc, "allowed_kinds": ["practice", "combine"]}, env=env)),
               "account_authorized")
    r_old = load_json("topstep_rules.json"); r_old["verified_on"] = "2020-01-01"
    must_block("stale_rules_refused", chk(good, eng=ComplianceEngine(rules=r_old, bot=botc, env=env)), "rules_fresh")
    fomc = dt.datetime(2026, 12, 9, 18, 58, tzinfo=dt.timezone.utc)
    nb = {**botc, "selftest_any_time": False}
    must_block("tier1_news_window", ComplianceEngine(bot=nb, env=env).check(
        good, A, Market(px, fomc, connected=True, last_api_ok_at=fomc), st, fomc), "tier1_news")
    if e.limit_cfg():                                 # only once the owner has switched the price-limit check on
        e_lim, noon = ComplianceEngine(bot=nb, env=env), dt.datetime(2026, 12, 8, 17, 0, tzinfo=dt.timezone.utc)
        e_lim.limit_ref = ("2026-12-08", px / 0.95)
        must_block("price_limit_zone", e_lim.check(
            good, A, Market(px, noon, connected=True, last_api_ok_at=noon), st, noon), "price_limit:")
    g = GuardedBroker(b, e, st, root=ROOT)
    r = g.market(f"{tag}-g1", "BUY", 1)              # through the real guard with no registered stop
    rec("guard_refuses_entry_without_stop", r.get("status") == "rejected", r)
    g.intent[f"{tag}-g2"] = {"stop_px": px - 40, "ref_px": px}
    r = g.market(f"{tag}-g2", "BUY", 99)
    rec("guard_refuses_oversize", r.get("status") == "rejected", r)
    time.sleep(1)
    tags = {o.get("customTag") for o in b._orders()}
    rec("nothing_reached_the_broker", not any(t and t.startswith(tag) for t in tags), sorted(t for t in tags if t)[:5])

    # ---------------- Part B: one real 1-MNQ round trip on Practice
    cid = f"{tag}-rt"
    A, M = b.snapshot(); px = M.last
    g.intent[cid] = {"stop_px": px - 40, "ref_px": px}
    t0 = time.time()
    o = g.market(cid, "BUY", 1)
    for _ in range(30):
        o = b.order(cid)
        if o and o["status"] in ("filled", "rejected", "canceled"):
            break
        time.sleep(0.5)
    g.on_order(cid, o)
    filled = bool(o and o["status"] == "filled")
    rec("entry_filled", filled, o)
    if filled:
        fill = o.get("avg_price")
        rec("entry_latency_s", True, round(time.time() - t0, 2), critical=False)
        rec("entry_slippage_points", True, round((fill or px) - px, 2), critical=False)
        p = g.protect(cid, 1, 1, round((fill or px) - 40, 2), round((fill or px) + 40, 2))
        time.sleep(1.5)
        opn = {x.get("customTag"): x for x in b.open_orders()}
        rec("broker_stop_working", f"{cid}-s" in opn, list(opn)[:5])
        rec("broker_target_working", f"{cid}-t" in opn, list(opn)[:5], critical=False)
        A, M = b.snapshot()
        rec("position_reconciled", A.position == st.expected_position == 1, f"broker {A.position} expected {st.expected_position}")
        st2 = AccountState.load(str(b.account_id), ROOT)
        rec("state_survives_restart", st2.expected_position == 1 and cid in st2.used_cids, st2.expected_position)
        r = g.market(cid, "BUY", 1)
        rec("duplicate_refused_live", r.get("status") == "rejected", r.get("blocked"))
        g.intent[f"{tag}-pyr"] = {"stop_px": px - 40, "ref_px": px}
        r = g.market(f"{tag}-pyr", "BUY", 1)
        rec("pyramiding_refused", r.get("status") == "rejected", r.get("blocked"))
        (ROOT / "KILL").write_text("selftest")
        st.kill_switch = True
        out = g.flatten()
        time.sleep(2)
        A, M = b.snapshot()
        rec("kill_switch_flattens", A.position == 0 and not b.open_orders(), f"{out}; pos {A.position}")
        st.on_close(0.0, A.balance)                    # P&L is whatever Practice booked; resync the balance
        (ROOT / "KILL").unlink()
        st.kill_switch = False
        st.save(ROOT)
    # ---------------- Part C: rejections + connection loss
    from ..projectx.adapter import ProjectXError
    try:
        b._post("Order/place", {"accountId": b.account_id, "contractId": "CON.F.US.NOPE.Z99", "type": 2, "side": 0,
                                "size": 1, "customTag": f"{tag}-rej"})
        rec("broker_rejection_handled", False, "invalid contract was accepted?!")
    except ProjectXError as ex:
        rec("broker_rejection_handled", True, ex)
    b.token = "expired-on-purpose"
    try:
        b.snapshot()
        rec("reconnect_after_auth_loss", True, "re-login worked")
    except Exception as ex:  # noqa: BLE001
        rec("reconnect_after_auth_loss", False, ex)
    crit = [x for x in res if x["critical"]]
    rep = {"date": dt.date.today().isoformat(), "at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "account": b.account, "account_id": b.account_id, "passed": sum(x["passed"] for x in crit),
           "critical": len(crit), "all_critical_passed": all(x["passed"] for x in crit), "results": res}
    (ROOT / "selftest_report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(f"\n{rep['passed']}/{rep['critical']} critical checks passed. Report: {ROOT / 'selftest_report.json'}")


if __name__ == "__main__":
    main()
