"""Topstep bot command line (run on Kelvin's Mac only; see docs/TOPSTEP_SETUP.md).

  python -m qt.topstep setup        one time: TopstepX username + API key (stored in data-local/topstep/.env, chmod 600),
                                    pick the PRACTICE account, write data-local/topstep/bot_local.json
  python -m qt.topstep check        read-only: login, accounts, MNQ contract, Topstep bars, latency (no orders)
  python -m qt.topstep selftest     Practice account only: deliberately trips every safeguard and runs one real
                                    1-MNQ round trip with a stop; writes data-local/topstep/selftest_report.json
  python -m qt.topstep run          the bot (TOPSTEP_ORDERS=true to send orders; dry run otherwise)
  python -m qt.topstep status       state, MLL level, today's P&L, last decisions
  python -m qt.topstep replay [proxy|FILE]  50K Combine replay of the real trade sequence at 1-10 MNQ + adaptive
  python -m qt.topstep dashboard    local status page http://127.0.0.1:8765 (read-only; --once = text + html file)
  python -m qt.topstep kill         KILL switch: cancel all orders + flatten + block new entries (also: touch
                                    data-local/topstep/KILL)
  python -m qt.topstep unkill       clear the kill switch (owner only)
  python -m qt.topstep mnq-check [topstep|ibkr] [START]   real MNQ bars vs the QQQ-proxy champion trades
  python -m qt.topstep mnq-history [topstep yahoo ibkr]   download free real MNQ minute history (Mac only)
  python -m qt.topstep real-backtest [FILE]               frozen champion on MNQ's own bars + Topstep sims
  python -m qt.topstep fleet status|run|kill|unkill       five-account launcher (one process per account + monitor)
  python -m qt.topstep set-mll ID LEVEL   owner confirms the current MLL level shown in TopstepX (blocks until set)
  python -m qt.topstep authorize ID KIND  owner authorizes a Combine/XFA account (after a passed self-test)
  python -m qt.topstep go-combine   find the 50K Combine, typed YES, authorize it and make it the bot's account
  python -m qt.topstep resume       clear a bot suspension (owner)
  python -m qt.topstep repair-day DATE   fill in a trade booked without an exit price from Topstep's balances
  python -m qt.topstep set-size N [KIND]   contracts per trade for the account kind (default combine)
  python -m qt.topstep set-guard mll|checkpoint|off [KIND]  pre-trade guard: skip an entry whose full stop + slippage
                                              + fees could reach the MLL (mll) or the owner's checkpoint floor
  python -m qt.topstep set-skip on|off [KIND]  risk-allowance rule: skip/size down entries whose full worst loss does
                                    not fit the daily room and the MLL cushion (owner rule 2026-12-14)
"""
from __future__ import annotations

import datetime as dt
import getpass
import json
import logging
import os
import sys
import time
from pathlib import Path

from .compliance import ComplianceEngine, load_json
from .state import AccountState

ROOT = Path(os.environ.get("QT_TOPSTEP_DIR", "data-local/topstep"))
log = logging.getLogger("topstep")


def _env() -> dict:
    env = dict(os.environ)
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    return env


def bot_config() -> dict:
    b = load_json("topstep_bot.json")
    p = ROOT / "bot_local.json"
    if p.exists():
        b.update(json.loads(p.read_text()))
    b["authorization_file"] = str(ROOT / "AUTHORIZATION.json")
    b["selftest_report"] = str(ROOT / "selftest_report.json")
    return b


def _local() -> dict:
    p = ROOT / "bot_local.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _save_local(d: dict):
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "bot_local.json").write_text(json.dumps(d, indent=1))


def broker(env=None, account=None, kind=None):
    from .broker import TopstepBroker
    env = env or _env()
    loc = _local()
    return TopstepBroker(user=env.get("TOPSTEPX_USER", ""), api_key=env.get("TOPSTEPX_API_KEY", ""),
                         account=str(account or env.get("TOPSTEPX_ACCOUNT") or loc.get("active_account", "")),
                         declared_kind=kind or env.get("TOPSTEPX_KIND") or loc.get("kinds", {}).get(
                             str(account or env.get("TOPSTEPX_ACCOUNT") or "")) or loc.get("active_kind", "practice"),
                         env=env)


def setup():
    from .setup_key import main as setup_key
    return setup_key()


def _setup_old():
    ROOT.mkdir(parents=True, exist_ok=True)
    print("TopstepX API setup (Practice account first). Nothing is traded by this step.")
    user = input("TopstepX / ProjectX username: ").strip()
    key = getpass.getpass("API key (hidden): ").strip()
    p = ROOT / ".env"
    p.write_text(f"TOPSTEPX_USER={user}\nTOPSTEPX_API_KEY={key}\n")
    os.chmod(p, 0o600)
    from .broker import TopstepBroker, name_kind
    b = TopstepBroker(user=user, api_key=key, env=_env())
    try:
        accts = b._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []
    except Exception as e:  # noqa: BLE001 - explain instead of a traceback
        p.unlink(missing_ok=True)
        sys.exit(f"\nLogin to TopstepX failed: {e}\nNothing was saved. Fix the username / key and run setup again.")
    print("\nActive accounts on this login:")
    for a in accts:
        print(f"  id {a.get('id')}  {a.get('name')}  balance {a.get('balance')}  canTrade {a.get('canTrade')}"
              f"  (looks like: {name_kind(a.get('name', ''))})")
    pid = input("\nType the id of the PRACTICE account (the one named PRACTICE): ").strip()
    row = next((a for a in accts if str(a.get("id")) == pid), None)
    if row is None or name_kind(row.get("name", "")) not in ("practice", "unknown"):
        sys.exit(f"{pid} is not a practice account on this login; nothing changed")
    loc = _local()
    loc.update(active_account=pid, active_kind="practice", allowed_kinds=["practice"],
               account_allowlist=sorted(set(loc.get("account_allowlist", []) + [pid])))
    _save_local(loc)
    st = AccountState.load(pid, ROOT)
    if st.start_balance is None:
        st.kind, st.start_balance = "practice", float(row.get("balance") or 150000)
        st.peak_eod = st.expected_balance = st.start_balance
        st.save(ROOT)
    print(f"\nSaved. Practice account {pid} allowlisted. Next: python -m qt.topstep check")


def check():
    t0 = time.time()
    b = broker()
    out = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "steps": {}}
    try:
        b.connect()
        out["steps"]["login_and_account"] = {"ok": True, "account": b.account, "id": b.account_id, "kind": b.declared_kind,
                                             "all": [(a.get("id"), a.get("name"), a.get("balance"), a.get("canTrade"))
                                                     for a in b.accounts_raw]}
        c = b.front()
        out["steps"]["contract"] = {"ok": True, "id": c, "tick": b.tick, "usd_per_point": b.multiplier}
        now = dt.datetime.now(dt.timezone.utc)
        B = b.bars(now - dt.timedelta(days=3), now, partial=True)
        last = B["t"].max() if len(B) else None
        out["steps"]["topstep_bars"] = {"ok": len(B) > 0, "bars": len(B), "last_bar": str(last),
                                        "age_s": (now - last.to_pydatetime()).total_seconds() if last is not None else None}
        A, M = b.snapshot()
        out["steps"]["snapshot"] = {"ok": A.balance is not None, "balance": A.balance, "position": A.position,
                                    "can_trade": A.can_trade, "last": M.last}
        out["steps"]["open_orders"] = {"ok": True, "n": len(b.open_orders())}
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
    out["seconds"] = round(time.time() - t0, 2)
    ROOT.mkdir(parents=True, exist_ok=True)
    (ROOT / "connect_report.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


def status():
    loc = _local()
    e = ComplianceEngine(bot=bot_config())
    for aid in loc.get("account_allowlist", []):
        st = AccountState.load(aid, ROOT)
        print(f"account {aid} ({st.kind}): start {st.start_balance} peak EOD {st.peak_eod} MLL {e.mll_level(st.kind, st)} "
              f"day {st.day} P&L {st.day_pnl:+.2f} best day {st.best_day:.2f} trading days {st.trading_days} "
              f"kill {st.kill_switch} suspended {st.suspended} {st.suspend_reason}")
        for t, x in st.log[-10:]:
            print("   ", t, x)


def kill(on=True):
    ROOT.mkdir(parents=True, exist_ok=True)
    k = ROOT / "KILL"
    loc = _local()
    if on:
        k.write_text(dt.datetime.now(dt.timezone.utc).isoformat())
        for aid in loc.get("account_allowlist", []):
            st = AccountState.load(aid, ROOT); st.kill_switch = True; st.save(ROOT)
        try:
            b = broker(); b.connect()
            print("flattened:", b.flatten_all())
        except Exception as e:  # noqa: BLE001
            print("could not reach TopstepX to flatten; flatten in TopstepX by hand NOW:", e)
        print("KILL switch ON: the bot will not open positions until `python -m qt.topstep unkill`.")
    else:
        if k.exists():
            k.unlink()
        for aid in loc.get("account_allowlist", []):
            st = AccountState.load(aid, ROOT); st.kill_switch = False; st.save(ROOT)
        print("kill switch cleared")


def resume():
    """Owner's resume after a bot suspension: clears the suspension flags. The bot re-syncs its expected position and
    balance with TopstepX on its own at the next start (only when the account is flat)."""
    from .runner import FileDB
    db = FileDB(ROOT)
    ctl = db.kv_get("topstep_ctl") or {}
    print("was:", ctl or "not suspended")
    db.kv_set("topstep_ctl", {"suspended": False, "resumed_at": dt.datetime.now(dt.timezone.utc).isoformat(), "by": "owner",
                              "previous": ctl})
    for aid in _local().get("account_allowlist", []):
        st = AccountState.load(aid, ROOT)
        if st.suspended:
            print(f"account {aid}: clearing suspension ({st.suspend_reason})")
        st.suspended, st.suspend_reason = False, ""
        st.save(ROOT)
    if (ctl.get("reason") or "").find("checkpoint") >= 0:
        db.kv_set("topstep_floor_ack", {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "by": "owner"})
        print("balance checkpoint acknowledged: it will not pause again")
    print("resumed: new entries allowed again (kill switch untouched)")


def set_size(n, kind="combine"):
    n = int(n)
    cap = int(load_json("topstep_bot.json")["max_contracts"].get(kind, 1))
    if not 1 <= n <= cap:
        raise SystemExit(f"size must be 1..{cap} for {kind}")
    loc = _local()
    loc["contracts"] = {**load_json("topstep_bot.json").get("contracts", {}), **loc.get("contracts", {}), kind: n}
    _save_local(loc)
    print(f"{kind}: {n} MNQ per trade (takes effect when the bot starts)")


def set_skip(on, kind="combine"):
    on = str(on).lower() in ("on", "true", "1", "yes")
    loc = _local()
    ra = dict(load_json("topstep_bot.json").get("risk_allowance", {}), **loc.get("risk_allowance", {}))
    ra[kind] = {"daily_room": on, "mll_cushion": on}
    loc["risk_allowance"] = ra
    _save_local(loc)
    print(f"{kind}: skip trades that do not fit the room left = {'ON' if on else 'OFF'} (takes effect when the bot starts)")


def set_guard(mode, kind="combine"):
    """Pre-trade guard (owner, 2026-12-18): skip an entry whose FULL stop loss + slippage + fees could reach
    mll  = the Maximum Loss Limit (with mll_buffer_usd), checkpoint = the owner's pause_below_balance_usd floor
    (and the MLL), off = no guard (trade every signal)."""
    mode = str(mode).lower()
    if mode not in ("mll", "checkpoint", "off"):
        raise SystemExit("guard must be mll, checkpoint or off")
    loc = _local()
    ra = dict(load_json("topstep_bot.json").get("risk_allowance", {}), **loc.get("risk_allowance", {}))
    g = {"daily_room": False, "mll_cushion": mode != "off"}
    if mode == "checkpoint":
        floor = bot_config().get("pause_below_balance_usd", {}).get(kind)
        if not floor:
            raise SystemExit(f"no checkpoint balance set for {kind}")
        g["floor_usd"] = float(floor)
    ra[kind] = g
    loc["risk_allowance"] = ra
    _save_local(loc)
    print(f"{kind}: pre-trade guard = {mode.upper()} (takes effect when the bot starts)")


def repair_day(day, aid=None):
    """Fills in a trade the bot booked without an exit price (2026-12-14: Topstep's daily limit liquidated the short)
    from Topstep's own end-of-day balances: that trade's P&L = day's balance change - the other trades' P&L. Updates the
    trade ledger, the bot state and trades.csv. Safe to run twice."""
    import pandas as pd
    from .runner import FileDB
    aid = str(aid or _local().get("active_account", ""))
    st = AccountState.load(aid, ROOT)
    eod = dict(st.eod)
    if day not in eod:
        print(f"no end-of-day balance recorded for {day}; nothing repaired"); return 0
    prev = [b for d, b in st.eod if d < day]
    start = prev[-1] if prev else st.start_balance
    db = FileDB(ROOT)
    allt = db.kv_get("topstep_noise_trades") or []
    state = db.kv_get("topstep_noise_state") or {}
    mine = [t for t in allt if t.get("day") == day]
    unknown = [t for t in mine if t.get("price_unknown")]
    if len(unknown) != 1 or start is None:
        print(f"{day}: {len(unknown)} trades without a price; repair needs exactly one"); return 0
    t = unknown[0]
    pnl = round(float(eod[day]) - float(start) - sum(float(x["pnl_usd"]) for x in mine if x is not t), 2)
    side = 1 if t["side"] == "long" else -1
    fees = float(t.get("fees") or 0.0)
    px = round(float(t["entry_px"]) + side * (pnl + fees) / (2.0 * int(t["qty"])), 2)
    fix = dict(exit_px=px, pnl_usd=pnl, points=round(side * (px - float(t["entry_px"])), 2), price_unknown=False,
               why=f"{t['why']} (repaired from Topstep balance)", repaired_at=dt.datetime.now(dt.timezone.utc).isoformat())

    def same(x):
        return x.get("day") == t["day"] and x.get("entry_time") == t.get("entry_time") and x.get("side") == t["side"]
    for lst in (allt, state.get("trades", [])):
        for x in lst:
            if same(x):
                x.update(fix)
    db.kv_set("topstep_noise_trades", allt)
    if state:
        db.kv_set("topstep_noise_state", state)
    f = ROOT / "topstep" / "trades.csv"
    if f.exists():
        T = pd.read_csv(f)
        m = (T["day"].astype(str) == t["day"]) & (T["entry_time"].astype(str) == str(t.get("entry_time")))
        for k, v in fix.items():
            T.loc[m, k] = v
        T.to_csv(f, index=False)
    if st.day == day:                                   # the bot's own day P&L for that session, too
        st.day_pnl = round(float(eod[day]) - float(start), 2)
        st.save(ROOT)
    print(f"{day}: {t['side']} {t['qty']} @ {t['entry_px']} -> exit {px}, P&L {pnl:+.2f} "
          f"(day {float(eod[day]) - float(start):+.2f} from Topstep balances)")
    return 1


def set_mll(aid, level):
    st = AccountState.load(aid, ROOT)
    kind = _local().get("kinds", {}).get(aid, st.kind)
    plan = load_json("topstep_rules.json")["plans"]["50K"]
    mdd = plan["combine"]["mll"] if kind == "combine" else plan["xfa"]["mll"]
    st.peak_eod = float(level) + mdd       # the peak implied by the MLL level the owner reads in TopstepX
    st.save(ROOT)
    print(f"account {aid}: MLL level set to {level} (peak EOD {st.peak_eod})")


def _selftest_passed() -> bool:
    rep = ROOT / "selftest_report.json"
    return rep.exists() and bool(json.loads(rep.read_text()).get("all_critical_passed"))


def _write_authorization(aid, kind, who):
    doc = json.dumps({"account_id": str(aid), "kind": kind, "by": who, "date": dt.date.today().isoformat(),
                      "statement": "I authorize the bot to trade this account"}, indent=1)
    (ROOT / "AUTHORIZATION.json").write_text(doc)
    (ROOT / f"AUTHORIZATION_{aid}.json").write_text(doc)          # one file per account (five-account fleet)
    loc = _local()
    loc.update(active_account=str(aid), active_kind=kind,
               allowed_kinds=sorted(set(loc.get("allowed_kinds", ["practice"]) + [kind])),
               account_allowlist=sorted(set(loc.get("account_allowlist", []) + [str(aid)])))
    loc.setdefault("kinds", {})[str(aid)] = kind
    _save_local(loc)
    st = AccountState.load(str(aid), ROOT)
    if st.start_balance is None:
        st.kind = kind
        st.start_balance = 50000.0 if kind == "combine" else None
        st.peak_eod = st.start_balance
        st.expected_balance = st.start_balance
        st.save(ROOT)


def authorize(aid, kind):
    if kind not in ("combine", "xfa"):
        sys.exit("kind must be combine or xfa (Live accounts can never be traded by the API)")
    if not _selftest_passed():
        sys.exit("run `python -m qt.topstep selftest` on the Practice account first; it must pass")
    print(f"This lets the bot trade {kind} account {aid} with the evaluation settings in topstep_bot.json.")
    if input('Type exactly "I authorize the bot to trade this account": ').strip() != "I authorize the bot to trade this account":
        sys.exit("not authorized")
    who = input("Your name: ").strip()
    _write_authorization(aid, kind, who)
    print("authorized. If the account has already traded, also run set-mll with the MLL shown in TopstepX.")


def practice_id() -> str:
    """The allowlisted Practice account (the self-test always runs there, whatever account the bot trades)."""
    loc = _local()
    kinds = loc.get("kinds", {})
    ids = [a for a in loc.get("account_allowlist", []) if kinds.get(a, "practice") == "practice"]
    return ids[0] if ids else ""


def go_combine():
    """The owner's one step to trade the Topstep 50K Combine: finds the Combine on this TopstepX login, shows it, asks
    for a typed YES, then authorizes it and makes it the bot's only trading account (Practice keeps the self-test).
    Exit codes: 0 ready, 2 no Combine found / not authorized (the bot then stays on Practice)."""
    if not _selftest_passed():
        print("The Practice self-test has not passed, so the Combine cannot be switched on.")
        sys.exit(2)
    from .broker import TopstepBroker, name_kind
    env = _env()
    b = TopstepBroker(user=env.get("TOPSTEPX_USER", ""), api_key=env.get("TOPSTEPX_API_KEY", ""), account="",
                      declared_kind="practice", env=env)
    accts = b._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []
    combos = [a for a in accts if name_kind(a.get("name", "")) == "combine"]
    others = [a for a in accts if name_kind(a.get("name", "")) not in ("practice", "live", "combine", "xfa")]
    if len(combos) != 1:
        print("\nAccounts on your TopstepX login:")
        for a in accts:
            print(f"   id {a.get('id')}   {a.get('name')}   balance {a.get('balance')}")
        pool = combos or others
        if not pool:
            print("\nNo Combine account was found (is it bought and active in TopstepX?).")
            sys.exit(2)
        pick = input("\nType the id number of your 50K COMBINE account (or press Enter to stay on Practice): ").strip()
        combos = [a for a in pool if str(a.get("id")) == pick]
        if not combos:
            print("No Combine chosen."); sys.exit(2)
    a = combos[0]
    aid, name, bal = str(a.get("id")), a.get("name"), float(a.get("balance") or 0)
    loc = _local()
    if loc.get("active_account") == aid and (ROOT / f"AUTHORIZATION_{aid}.json").exists():
        print(f"Combine {name} is already switched on."); return 0
    print(f"\n  Combine found: {name}   (id {aid})   balance ${bal:,.2f}")
    print("  The bot will place real orders on this Topstep evaluation account: Noise strategy only,")
    print("  1 to 3 MNQ, every Topstep safety rule on, broker-side stop on every trade. Practice stops trading.")
    if input("\n  Type YES to allow it: ").strip() != "YES":
        print("Not allowed: the bot stays on Practice."); sys.exit(2)
    import getpass as _gp
    _write_authorization(aid, "combine", f"{_gp.getuser()} (typed YES on this Mac)")
    if abs(bal - 50000.0) > 1.0:
        print(f"\n  This Combine has already traded (balance ${bal:,.2f}, not $50,000).")
        lvl = input("  Type the Maximum Loss Limit level that TopstepX shows for it (for example 48000): ").strip()
        try:
            set_mll(aid, float(lvl.replace(",", "").replace("$", "")))
        except ValueError:
            print("That was not a number: the bot will not trade until the MLL level is set."); sys.exit(2)
        st = AccountState.load(aid, ROOT)
        st.expected_balance = bal
        st.save(ROOT)
    print(f"\n  Combine {name} switched on.")
    return 0


def _status(b, A, M, r, contracts, res):
    """status_<id>.json for the local status page (python -m qt.topstep dashboard)."""
    f = lambda x: x.isoformat() if hasattr(x, "isoformat") else x  # noqa: E731
    try:
        lab = r.ad.label()
    except Exception:  # noqa: BLE001
        lab = None
    doc = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "pid": os.getpid(), "account": b.account,
           "kind": A.kind, "connected": bool(M.connected) if M.connected is not None else None,
           "last": M.last, "last_at": f(M.last_at), "bid": M.bid, "ask": M.ask, "position": A.position,
           "balance": A.balance, "can_trade": A.can_trade, "orders": bool(r.cfg.orders), "contracts": contracts,
           "contract": lab, "strategy": "Noise champion (frozen)", "step": res}
    p = ROOT / f"status_{A.id}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, default=str))
    tmp.replace(p)


def run():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    env = _env()
    loc = _local()
    b = broker(env)
    b.connect()
    e = ComplianceEngine(bot=bot_config(), env=env)
    st = AccountState.load(str(b.account_id), ROOT)
    st.kind = b.declared_kind
    contracts = int(e.bot["max_contracts"].get(st.kind, 1))
    contracts = int(loc.get("contracts", {}).get(st.kind, e.bot.get("contracts", {}).get(st.kind, contracts)))
    from . import fleet
    from .runner import build
    from .alerts import make_notify
    notify = make_notify(ROOT, title=f"Topstep bot ({st.kind})")
    r = build(env, b, e, st, ROOT, contracts, notify=notify, others=lambda: fleet.peers(ROOT, str(b.account_id)))
    last_pub = 0.0
    fails = 0
    log.info("Topstep bot on %s (%s), %d MNQ, orders %s", b.account, st.kind, contracts, r.cfg.orders)
    notify("info", f"bot started on {b.account} ({st.kind}), {contracts} MNQ, orders {'ON' if r.cfg.orders else 'OFF'}")
    while True:
        try:
            res = r.step()
            if time.time() - last_pub > 15:
                A, M = b.snapshot()
                fleet.publish(ROOT, A, st)
                _status(b, A, M, r, contracts, res)
                last_pub = time.time()
            if fails >= 3:
                notify("info", f"connection back after {fails} failed cycles")
            fails = 0
        except Exception as ex:  # noqa: BLE001 - connection loss etc.: log, back off, keep the stop at the broker
            log.exception("step failed: %s", ex)
            res = "error"
            fails += 1
            if fails == 3:
                notify("disconnect", f"3 cycles failed in a row ({type(ex).__name__}: {str(ex)[:120]}); retrying. "
                                     "Stops and targets stay at Topstep.")
            if fails >= 3 and fails % 3 == 0:
                try:
                    b.token = None                      # force a fresh login on the next call
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(10)
        time.sleep(5 if res == "session" else 30)


def main():
    a = sys.argv[1:] or ["status"]
    cmd = a[0]
    if cmd == "mnq-check":
        from .mnq_check import main as mc
        return mc(a[1:])
    if cmd == "mnq-history":
        from .realmnq import history
        return history(a[1:])
    if cmd == "real-backtest":
        from .realmnq import backtest
        return backtest(a[1:])
    if cmd == "replay":
        from .replay import main as rm
        return rm(sys.argv[2:])
    if cmd == "dashboard":
        from .dashboard import main as dm
        return dm(sys.argv[2:])
    if cmd == "fleet":
        from .fleet import main as fleet_main
        return fleet_main(a[1:])
    if cmd == "selftest":
        from .selftest import main as st_main
        return st_main()
    fn = {"setup": setup, "check": check, "status": status, "run": run, "kill": lambda: kill(True),
          "unkill": lambda: kill(False), "resume": resume,
          "go-combine": go_combine, "practice-id": lambda: print(practice_id())}.get(cmd)
    if fn:
        return fn()
    if cmd == "set-mll":
        return set_mll(a[1], a[2])
    if cmd == "authorize":
        return authorize(a[1], a[2])
    if cmd == "repair-day":
        return repair_day(*a[1:3])
    if cmd == "set-size":
        return set_size(*a[1:3])
    if cmd == "set-skip":
        return set_skip(*a[1:3])
    if cmd == "set-guard":
        return set_guard(*a[1:3])
    print(__doc__)


if __name__ == "__main__":
    main()
