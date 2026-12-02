"""Forward-test bookkeeping for the frozen Improved Noise Area bot (strategy-, broker- and UI-independent).

Everything here is pure: trades and daily logs in, metrics / milestone verdicts / report text out. The milestone bands
come from qt/core/config/forward_baseline.json, written by qt/master/forward_baseline.py on 2026-12-02 BEFORE any
forward trade, so the acceptance criteria cannot drift with the results.

Two kinds of P&L are kept apart and labelled everywhere:
  proxy_pnl  what the Alpaca paper account actually made trading QQQ shares (the real paper record);
  mnq_pnl    the same trade restated as MNQ contracts (QQQ points x $82 per contract, minus the modelled $1.24
             round-trip MNQ commission). It is still derived from QQQ prices: NOT an MNQ futures result.
Actual MNQ results only exist once a futures platform (or real MNQ data replay) is connected; see LIVE_GATES.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from .risk import CFG

MNQ_USD_PER_QQQ = 82.0      # $ per 1 QQQ point per MNQ contract (NQ ~ 41 x QQQ, $2 per NQ point)
MNQ_ROUND_TRIP = 1.24       # modelled commission + exchange fees per MNQ round trip
HALF_SPREAD_QQQ = 0.003     # the champion's validated cost assumption per side, in QQQ $ per share (half an MNQ tick).
                            # QQQ's own 1-cent spread is ~1.7x this, so proxy fills will look somewhat worse than MNQ.
SEC_FEE = 0.0000278         # estimate, $ per $ of shares sold (Alpaca paper charges nothing; shown as an estimate)
TAF_FEE = 0.000166          # estimate, $ per share sold, capped at $8.30 per trade
CHECKS_PER_FULL_SESSION = 12

OPS_DAYS = 5
MILESTONES = (25, 50, 100)   # "20-30 trades" is evaluated at 25

LIVE_GATES = [
    ("forward_100", "100-trade forward review passed: net P&L, win rate, profit factor and drawdown all at or above "
                    "the pre-registered 5th percentile, and slippage no worse than 2x the modelled cost"),
    ("ops_clean", "No unresolved critical incident (unprotected position, duplicate order, position mismatch, "
                  "position left open after the close) in the last 20 sessions"),
    ("mnq_data", "Actual MNQ validation: the frozen rules replayed on real MNQ 1-minute data over the forward period "
                 "agree with the QQQ signals on at least 90% of checks, and the MNQ result is inside the same bands"),
    ("platform", "Futures execution adapter implemented and run on that platform's free simulator for at least 20 "
                 "trades with zero execution errors (stops, targets and flat-by-close confirmed)"),
    ("prop_permission", "Written confirmation from the chosen prop firm that this fully automated, self-hosted bot is "
                        "allowed on its account, kept on file"),
    ("historical_gate", "Owner's 2026-12-01 gate: challenge pass rate credibly above 50%. Currently NOT met "
                        "(57% estimate, 90% interval 40-75%). Forward trades may be added to the sample as unseen data "
                        "and recomputed with the same method; the gate itself does not change"),
    ("owner_approval", "Kelvin's explicit written approval for real-money execution"),
]


def baseline(path: Path | None = None) -> dict:
    return json.loads(Path(path or CFG / "forward_baseline.json").read_text())


def enrich(t: dict, contracts: int = 1) -> dict:
    """Adds MNQ-equivalent P&L, fee estimates and slippage to one closed trade record (idempotent)."""
    t = dict(t)
    side, qty = t.get("side", 0), float(t.get("qty") or 0)
    e, x = t.get("entry_px"), t.get("exit_px")
    t.setdefault("mnq_contracts", contracts)
    n = int(t["mnq_contracts"] or 1)
    if e is not None and x is not None:
        pts = side * (x - e)
        t["mnq_pnl"] = round(pts * MNQ_USD_PER_QQQ * n - MNQ_ROUND_TRIP * n, 2)
        sold = x if side > 0 else e
        t["fees_est"] = round(min(TAF_FEE * qty, 8.30) + SEC_FEE * sold * qty, 2)
        t["mnq_fees"] = round(MNQ_ROUND_TRIP * n, 2)
        slip = 0.0
        if t.get("entry_ref") is not None:
            slip += side * (e - t["entry_ref"])
        if t.get("exit_ref") is not None:
            slip += side * (t["exit_ref"] - x)
        t["slip_usd"] = round(slip * qty, 2)                     # positive = cost
        t["slip_model_usd"] = round(2 * HALF_SPREAD_QQQ * qty, 2)
    else:
        t.setdefault("mnq_pnl", 0.0)
    return t


def _pf(xs):
    g = sum(v for v in xs if v > 0); l_ = -sum(v for v in xs if v < 0)
    return round(g / l_, 3) if l_ > 0 else (None if g == 0 else 99.0)


def _maxdd(series):
    eq = peak = 0.0; dd = 0.0
    for v in series:
        eq += v; peak = max(peak, eq); dd = min(dd, eq - peak)
    return round(dd, 2)


def _week(d: str) -> str:
    x = dt.date.fromisoformat(d)
    return str(x - dt.timedelta(days=x.weekday()))


def summarize(trades: list[dict], days: list[dict]) -> dict:
    """trades: closed noise trades (enriched). days: one record per session the bot ran (zero-trade days included)."""
    tr = [enrich(t) for t in trades]
    out = {"trades": len(tr), "sessions": len(days)}
    for key in ("proxy", "mnq"):
        f = "pnl" if key == "proxy" else "mnq_pnl"
        xs = [float(t.get(f) or 0) for t in tr]
        wins = [v for v in xs if v > 0]; losses = [v for v in xs if v < 0]
        daily = {}
        for d in days:
            daily[d["date"]] = 0.0
        for t in tr:
            daily[t["exit_day"]] = daily.get(t["exit_day"], 0.0) + float(t.get(f) or 0)
        dser = [round(daily[k], 2) for k in sorted(daily)]
        weekly = {}
        for k in sorted(daily):
            weekly[_week(k)] = round(weekly.get(_week(k), 0.0) + daily[k], 2)
        out[key] = {"net": round(sum(xs), 2), "win_rate": round(len(wins) / len(xs), 3) if xs else None,
                    "profit_factor": _pf(xs), "avg_win": round(sum(wins) / len(wins), 2) if wins else None,
                    "avg_loss": round(sum(losses) / len(losses), 2) if losses else None,
                    "max_dd_trades": _maxdd(xs), "max_dd_days": _maxdd(dser),
                    "daily": [{"date": k, "pnl": round(daily[k], 2)} for k in sorted(daily)],
                    "weekly": [{"week": k, "pnl": v} for k, v in weekly.items()],
                    "today": round(daily[max(daily)], 2) if daily else 0.0,
                    "this_week": weekly[max(weekly)] if weekly else 0.0}
        cum = 0.0
        for r in out[key]["daily"]:
            cum += r["pnl"]; r["cum"] = round(cum, 2)
    out["fees_est"] = round(sum(t.get("fees_est") or 0 for t in tr), 2)
    out["mnq_fees_model"] = round(sum(t.get("mnq_fees") or 0 for t in tr), 2)
    sl = [t for t in tr if t.get("slip_usd") is not None]
    out["slippage"] = {"trades_measured": len(sl), "actual_usd": round(sum(t["slip_usd"] for t in sl), 2),
                       "modelled_usd": round(sum(t["slip_model_usd"] for t in sl), 2)}
    a, m = out["slippage"]["actual_usd"], out["slippage"]["modelled_usd"]
    out["slippage"]["ratio"] = round(a / m, 2) if m > 0 else None
    out["checks"] = {"run": sum(d.get("checks_run", 0) for d in days), "expected": sum(d.get("checks_expected", 0) for d in days),
                     "missed": sum(d.get("checks_missed", 0) for d in days)}
    out["incidents"] = [i for d in days for i in d.get("incidents", [])]
    out["errors"] = sum(d.get("errors", 0) for d in days)
    return out


def _band(v, q, higher_is_better=True):
    if v is None:
        return "n/a"
    if higher_is_better:
        return "fail" if v < q["p01"] else ("warning" if v < q["p05"] else "ok")
    return "fail" if v < q["p01"] else ("warning" if v < q["p05"] else "ok")   # drawdowns are negative numbers


def milestones(S: dict, B: dict | None = None) -> list[dict]:
    """Pre-registered checkpoints. Trade milestones use the MNQ-equivalent P&L of the FIRST n trades only."""
    B = B or baseline()
    out = []
    ops = {"name": f"First {OPS_DAYS} sessions: operational reliability", "due": f"{OPS_DAYS} sessions",
           "progress": f"{min(S['sessions'], OPS_DAYS)}/{OPS_DAYS} sessions"}
    if S["sessions"] < OPS_DAYS:
        ops["status"] = "pending"
    else:
        crit = [i for i in S["incidents"] if i.get("level") == "critical"]
        miss = S["checks"]["missed"]
        ops["status"] = "fail" if crit else ("warning" if miss > 2 or S["errors"] > 5 else "pass")
        ops["detail"] = f"{len(crit)} critical incidents, {miss} missed checks, {S['errors']} warnings/errors"
    ops["rule"] = "pass = no critical incident, at most 2 missed half-hour checks and at most 5 warnings"
    out.append(ops)
    for n in MILESTONES:
        m = {"name": {25: "20-30 trades: preliminary assessment", 50: "50 trades: intermediate review",
                      100: "100 trades: comprehensive forward review"}[n], "due": f"{n} trades",
             "progress": f"{min(S['trades'], n)}/{n} trades",
             "rule": "each metric vs the backtest's resampled distribution for the same number of trades: below the 5th "
                     "percentile = warning (review), below the 1st = fail (sleeve suspended, owner told)"}
        if S["trades"] < n or "_first" not in S:
            m["status"] = "pending"
        else:
            F = S["_first"][str(n)]; q = B["milestones"][str(n)]
            checks = {"net_usd": _band(F["net"], q["net_usd"]), "win_rate": _band(F["win_rate"], q["win_rate"]),
                      "profit_factor": _band(F["profit_factor"], q["profit_factor"]),
                      "max_dd_usd": _band(F["max_dd"], q["max_dd_usd"], higher_is_better=False)}
            if F.get("slip_ratio") is not None:
                checks["slippage"] = "ok" if F["slip_ratio"] <= 2 else ("warning" if F["slip_ratio"] <= 3 else "fail")
            m["checks"] = checks; m["values"] = F
            m["status"] = "fail" if "fail" in checks.values() else ("warning" if "warning" in checks.values() else "pass")
        out.append(m)
    return out


def first_n(trades: list[dict]) -> dict:
    tr = [enrich(t) for t in trades]
    res = {}
    for n in MILESTONES:
        if len(tr) < n:
            continue
        xs = [float(t.get("mnq_pnl") or 0) for t in tr[:n]]
        sl = [t for t in tr[:n] if t.get("slip_usd") is not None]
        mod = sum(t["slip_model_usd"] for t in sl)
        res[str(n)] = {"net": round(sum(xs), 2), "win_rate": round(sum(v > 0 for v in xs) / n, 3),
                       "profit_factor": _pf(xs) if _pf(xs) is not None else 0.0, "max_dd": _maxdd(xs),
                       "slip_ratio": round(sum(t["slip_usd"] for t in sl) / mod, 2) if mod > 0 else None}
    return res


def full(trades, days, B=None):
    S = summarize(trades, days)
    S["_first"] = first_n(trades)
    S["milestones"] = milestones(S, B)
    S["live_gates"] = [{"id": k, "rule": r, "met": False} for k, r in LIVE_GATES]
    S["live_enabled"] = False
    return S


def _m(v):
    return "-" if v is None else (f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}")


def daily_report(day: str, S: dict, rec: dict, guard: dict, account: str) -> str:
    p, q = S["proxy"], S["mnq"]
    lines = [f"NOISE AREA BOT, daily report {day} (PAPER; QQQ proxy for MNQ)",
             f"Today: {rec.get('trades', 0)} trades, paper P&L {_m(rec.get('pnl'))} (QQQ shares), "
             f"MNQ-equivalent {_m(rec.get('mnq_pnl'))}",
             f"Checks run {rec.get('checks_run', 0)}/{rec.get('checks_expected', 0)}; missed {rec.get('checks_missed', 0)}"
             + (f" ({'; '.join(rec.get('missed_why', []))})" if rec.get("missed_why") else ""),
             f"Week to date: {_m(q['this_week'])} MNQ-eq. Cumulative since start: {_m(q['net'])} MNQ-eq, {_m(p['net'])} paper",
             f"Trades {S['trades']}, win rate {'-' if q['win_rate'] is None else format(q['win_rate'], '.0%')}, "
             f"profit factor {q['profit_factor'] if q['profit_factor'] is not None else '-'}, "
             f"avg win {_m(q['avg_win'])}, avg loss {_m(q['avg_loss'])}, max drawdown {_m(q['max_dd_days'])}",
             f"Costs: est. regulatory fees {_m(S['fees_est'])} (paper charges none), modelled MNQ commissions "
             f"{_m(S['mnq_fees_model'])}, slippage {_m(S['slippage']['actual_usd'])} vs modelled "
             f"{_m(S['slippage']['modelled_usd'])}",
             f"Simulated {account}: balance {_m(guard.get('bal'))}, floor {_m(guard.get('floor'))}, "
             f"best day {_m(guard.get('best_day'))}, status {guard.get('status')}, day {guard.get('days')}"]
    for i in rec.get("incidents", []):
        lines.append(f"INCIDENT [{i.get('level')}]: {i.get('msg')}")
    nxt = [m for m in S["milestones"] if m["status"] == "pending"]
    if nxt:
        lines.append(f"Next milestone: {nxt[0]['name']} ({nxt[0]['progress']})")
    for m in S["milestones"]:
        if m["status"] not in ("pending",):
            lines.append(f"Milestone {m['name']}: {m['status'].upper()}")
    lines.append("Live trading: DISABLED (gates outstanding: MNQ data, futures platform, prop permission, "
                 "historical gate, owner approval)")
    return "\n".join(lines)


def weekly_report(week: str, S: dict, guard: dict, account: str) -> str:
    q = S["mnq"]
    wk = next((w for w in q["weekly"] if w["week"] == week), {"pnl": 0.0})
    days = [d for d in q["daily"] if _week(d["date"]) == week]
    best = max(days, key=lambda d: d["pnl"]) if days else None
    worst = min(days, key=lambda d: d["pnl"]) if days else None
    lines = [f"NOISE AREA BOT, weekly report, week of {week} (PAPER; QQQ proxy for MNQ)",
             f"Week: {_m(wk['pnl'])} MNQ-eq over {len(days)} sessions"
             + (f"; best {best['date']} {_m(best['pnl'])}, worst {worst['date']} {_m(worst['pnl'])}" if days else ""),
             f"Cumulative: {_m(q['net'])} MNQ-eq ({_m(S['proxy']['net'])} paper), {S['trades']} trades, "
             f"win rate {'-' if q['win_rate'] is None else format(q['win_rate'], '.0%')}, PF {q['profit_factor'] or '-'}, "
             f"max drawdown {_m(q['max_dd_days'])}",
             f"Checks run {S['checks']['run']}/{S['checks']['expected']}, missed {S['checks']['missed']}, "
             f"warnings/errors {S['errors']}, critical incidents {sum(1 for i in S['incidents'] if i.get('level') == 'critical')}",
             f"Simulated {account}: balance {_m(guard.get('bal'))}, status {guard.get('status')}; "
             f"previous attempts: {', '.join(h['result'] for h in guard.get('history', [])) or 'none'}"]
    for m in S["milestones"]:
        lines.append(f"Milestone {m['name']}: {m['status'].upper()} ({m['progress']})")
    lines.append("Live trading: DISABLED")
    return "\n".join(lines)
