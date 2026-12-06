"""Five-account launcher with independent compliance monitoring and aggregate risk controls (Kelvin's item 8).

Layout (all on Kelvin's Mac; Topstep: orders only from the owner's own device):
  * one bot process per account (python -m qt.topstep run with TOPSTEPX_ACCOUNT/TOPSTEPX_KIND set), each with its own
    compliance engine, risk state (state_<id>.json) and TopstepX session. Every 15 s it publishes its broker-reported
    position and open risk to peer_<id>.json;
  * before every entry each bot reads its peers' reports (peers()): an opposite position anywhere blocks the entry
    (cross-account hedging is prohibited), open risk is summed against aggregate_risk_usd, and a missing or stale
    peer report blocks entries (fail closed);
  * one MONITOR process with its own read-only TopstepX login checks every account independently of the bots every
    20 s: account kind/name (never Live), contracts vs the plan limit, opposite positions across accounts, total
    contracts vs the fleet cap, MLL room from the account's own state, bot heartbeat. On a violation it writes
    KILL_<id> (that bot cancels everything, flattens and stops entering) and flattens the account itself; a fleet-wide
    problem (hedge, total cap) writes KILL for every account;
  * the launcher supervises the processes (restart with back-off, at most 3 restarts an hour per account, then that
    account is killed and left for the owner).

Nothing here buys accounts, enables a kind (Combine needs AUTHORIZATION_<id>.json from `authorize`; XFA is refused by
the adapter until enabled in code) or touches a Live account.

  python -m qt.topstep fleet add ID KIND        put an account in data-local/topstep/fleet.json (max 5 + Practice)
  python -m qt.topstep fleet status             per-account state, peer reports, monitor findings
  python -m qt.topstep fleet run                start all bots + the monitor and supervise them
  python -m qt.topstep fleet monitor            the monitor alone (one pass with --once)
  python -m qt.topstep fleet kill | unkill      fleet-wide kill switch"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .compliance import Account, ComplianceEngine, load_json
from .state import AccountState

PEER_STALE_S = 45
MAX_FUNDED_OR_COMBINE = 5


def _root(root=None) -> Path:
    return Path(root or os.environ.get("QT_TOPSTEP_DIR", "data-local/topstep"))


def _now():
    return dt.datetime.now(dt.timezone.utc)


def load_fleet(root=None) -> dict:
    p = _root(root) / "fleet.json"
    return json.loads(p.read_text()) if p.exists() else {"accounts": []}


def save_fleet(f: dict, root=None):
    p = _root(root) / "fleet.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(f, indent=1))
    tmp.replace(p)


def add(aid: str, kind: str, root=None) -> dict:
    if kind not in ("practice", "combine", "xfa"):
        raise SystemExit("kind must be practice, combine or xfa (Live can never be traded by the API)")
    f = load_fleet(root)
    accts = [a for a in f["accounts"] if a["id"] != str(aid)]
    paid = [a for a in accts if a["kind"] != "practice"]
    if kind != "practice" and len(paid) >= MAX_FUNDED_OR_COMBINE:
        raise SystemExit(f"fleet already has {MAX_FUNDED_OR_COMBINE} Combine/XFA accounts")
    if kind != "practice" and not (_root(root) / f"AUTHORIZATION_{aid}.json").exists():
        raise SystemExit(f"run `python -m qt.topstep authorize {aid} {kind}` first (owner only)")
    accts.append({"id": str(aid), "kind": kind})
    f["accounts"] = accts
    save_fleet(f, root)
    return f


# ----------------------------------------------------------------------------------- peer reports (bots)
def publish(root, acct: Account, st: AccountState):
    p = _root(root) / f"peer_{acct.id}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"id": str(acct.id), "kind": acct.kind, "position": acct.position,
                               "balance": acct.balance, "open_risk_usd": st.open_risk_usd, "pid": os.getpid(),
                               "at": _now().isoformat()}))
    tmp.replace(p)


def peers(root, me: str, now: dt.datetime | None = None) -> list:
    """(Account, AccountState) for every OTHER fleet account. Missing/stale report -> Account(fresh=False)."""
    now = now or _now()
    out = []
    for a in load_fleet(root)["accounts"]:
        if a["id"] == str(me):
            continue
        st = AccountState.load(a["id"], _root(root))
        p = _root(root) / f"peer_{a['id']}.json"
        try:
            r = json.loads(p.read_text())
            age = (now - dt.datetime.fromisoformat(r["at"])).total_seconds()
            fresh = age <= PEER_STALE_S
            acc = Account(id=a["id"], kind=a["kind"], position=int(r.get("position") or 0),
                          balance=r.get("balance"), fresh=fresh)
            st.open_risk_usd = float(r.get("open_risk_usd") or st.open_risk_usd or 0.0)
        except (OSError, ValueError, KeyError):
            acc = Account(id=a["id"], kind=a["kind"], position=0, fresh=False)
        out.append((acc, st))
    return out


# ----------------------------------------------------------------------------------- independent monitor
def audit(snaps: dict, states: dict, engine: ComplianceEngine, now: dt.datetime, heartbeats: dict | None = None) -> dict:
    """Pure check of a fleet snapshot. snaps: id -> Account (from the monitor's OWN broker sessions);
    states: id -> AccountState. Returns {"kill": [ids], "kill_all": bool, "findings": [...]}."""
    find, kill = [], set()
    plan = engine.plan
    longs = [i for i, a in snaps.items() if a and a.position and a.position > 0]
    shorts = [i for i, a in snaps.items() if a and a.position and a.position < 0]
    kill_all = False
    if longs and shorts:
        find.append(f"HEDGE: long in {longs} and short in {shorts} at the same time (prohibited)")
        kill_all = True
    total = sum(abs(a.position or 0) for a in snaps.values() if a)
    cap = int(engine.bot.get("fleet_max_total_contracts", 15))
    if total > cap:
        find.append(f"fleet holds {total} MNQ > cap {cap}")
        kill_all = True
    for i, a in snaps.items():
        st = states.get(i)
        if a is None:
            find.append(f"{i}: monitor could not read the account")
            continue
        if a.kind in ("live", "unknown"):
            find.append(f"{i}: account kind {a.kind} must never be traded by the API")
            kill.add(i)
        lim = int(engine.bot.get("max_contracts", {}).get(a.kind, 1))
        if abs(a.position or 0) > lim:
            find.append(f"{i}: {abs(a.position)} MNQ > bot limit {lim} for {a.kind}")
            kill.add(i)
        if st is not None and a.balance is not None and st.start_balance is not None and a.kind != "practice":
            mll = engine.mll_level(a.kind, st)
            if mll is None:
                find.append(f"{i}: MLL level unknown")
                kill.add(i)
            elif a.balance - mll < float(engine.bot.get("mll_buffer_usd", 150)):
                room = a.balance - mll
                find.append(f"{i}: only ${room:.0f} above the MLL ({mll:.0f})")
                kill.add(i)
        hb = (heartbeats or {}).get(i)
        if a.position and (hb is None or (now - hb).total_seconds() > 120):
            find.append(f"{i}: holds {a.position} MNQ but its bot has not reported for > 120 s")
            kill.add(i)
    return {"kill": sorted(kill), "kill_all": kill_all, "findings": find, "total_contracts": total,
            "at": now.isoformat()}


def _heartbeats(root) -> dict:
    hb = {}
    for p in _root(root).glob("peer_*.json"):
        try:
            r = json.loads(p.read_text())
            hb[r["id"]] = dt.datetime.fromisoformat(r["at"])
        except (OSError, ValueError, KeyError):
            pass
    return hb


def monitor(once=False, root=None, brokers=None, sleep=time.sleep):
    """brokers: id -> object with connect()/snapshot()/flatten_all() (tests pass fakes); default: own TopstepX logins."""
    root = _root(root)
    from .__main__ import bot_config, broker
    eng = ComplianceEngine(bot=bot_config())
    f = load_fleet(root)
    if brokers is None:
        brokers = {}
        for a in f["accounts"]:
            b = broker(account=a["id"], kind=a["kind"])
            b.connect()
            brokers[a["id"]] = b
    while True:
        snaps, states = {}, {}
        for i, b in brokers.items():
            try:
                snaps[i] = b.snapshot()[0]
            except Exception:  # noqa: BLE001
                snaps[i] = None
            states[i] = AccountState.load(i, root)
        now = _now()
        r = audit(snaps, states, eng, now, _heartbeats(root))
        (root / "fleet_monitor.json").write_text(json.dumps(r, indent=1))
        targets = list(brokers) if r["kill_all"] else r["kill"]
        for i in targets:
            (root / f"KILL_{i}").write_text(now.isoformat() + " " + "; ".join(r["findings"])[:500])
            try:
                brokers[i].flatten_all()
            except Exception:  # noqa: BLE001 - the bot also flattens on KILL_<id>
                pass
        if once:
            return r
        sleep(20)


# ----------------------------------------------------------------------------------- launcher
def run(root=None, python=sys.executable):
    root = _root(root)
    f = load_fleet(root)
    if not f["accounts"]:
        raise SystemExit("no accounts: python -m qt.topstep fleet add ID KIND")
    procs, restarts = {}, {a["id"]: [] for a in f["accounts"]}

    def start(a):
        env = dict(os.environ, TOPSTEPX_ACCOUNT=a["id"], TOPSTEPX_KIND=a["kind"])
        log = open(root / f"bot_{a['id']}.log", "a")
        return subprocess.Popen([python, "-m", "qt.topstep", "run"], env=env, stdout=log, stderr=subprocess.STDOUT)

    mon = subprocess.Popen([python, "-m", "qt.topstep", "fleet", "monitor"],
                           stdout=open(root / "fleet_monitor.log", "a"), stderr=subprocess.STDOUT)
    for a in f["accounts"]:
        procs[a["id"]] = start(a)
    print(f"fleet: {len(procs)} bots + monitor started; logs in {root}")
    try:
        while True:
            time.sleep(10)
            if mon.poll() is not None:            # no monitor -> no fleet: stop entries everywhere
                for a in f["accounts"]:
                    (root / f"KILL_{a['id']}").write_text(_now().isoformat() + " monitor stopped")
                mon = subprocess.Popen([python, "-m", "qt.topstep", "fleet", "monitor"],
                                       stdout=open(root / "fleet_monitor.log", "a"), stderr=subprocess.STDOUT)
            for a in f["accounts"]:
                p = procs[a["id"]]
                if p.poll() is None:
                    continue
                t = time.time()
                restarts[a["id"]] = [x for x in restarts[a["id"]] if t - x < 3600] + [t]
                if len(restarts[a["id"]]) > 3:
                    (root / f"KILL_{a['id']}").write_text(_now().isoformat() + " bot crashed > 3 times in an hour")
                    continue
                time.sleep(min(60, 5 * 2 ** len(restarts[a["id"]])))
                procs[a["id"]] = start(a)
    except KeyboardInterrupt:
        for p in list(procs.values()) + [mon]:
            p.terminate()


def status(root=None):
    root = _root(root)
    eng = ComplianceEngine(bot=load_json("topstep_bot.json"))
    for a in load_fleet(root)["accounts"]:
        st = AccountState.load(a["id"], root)
        killed = (root / f"KILL_{a['id']}").exists() or (root / "KILL").exists()
        print(f"{a['id']} {a['kind']}: MLL {eng.mll_level(a['kind'], st) if st.start_balance else '?'} day {st.day_pnl:+.0f} "
              f"trading days {st.trading_days} killed {killed}")
    p = root / "fleet_monitor.json"
    if p.exists():
        print("monitor:", p.read_text())


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "add":
        print(add(argv[1], argv[2]))
    elif cmd == "status":
        status()
    elif cmd == "run":
        run()
    elif cmd == "monitor":
        monitor(once="--once" in argv)
    elif cmd in ("kill", "unkill"):
        root = _root()
        for a in load_fleet(root)["accounts"]:
            k = root / f"KILL_{a['id']}"
            if cmd == "kill":
                k.write_text(_now().isoformat() + " owner")
            elif k.exists():
                k.unlink()
        from .__main__ import kill
        kill(cmd == "kill")
    else:
        print(__doc__)
