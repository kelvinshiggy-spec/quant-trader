"""Prop-firm challenge + funded simulator driven by a firm profile (qt/core/config/firms/<firm>.json) and ANY trade log.

Broker-independent: the strategy, data source and broker that produced the trades do not matter. Feed it trades from
an IBKR historical replay, the IBKR paper runner's trades.csv, or the frozen champion's backtest log, and it replays
every possible start day through the firm's evaluation, then the funded account, and scores the deployment gate.

Generic trade CSV (one row per closed trade; extra columns ignored):
    date          session date, YYYY-MM-DD (US/Eastern)        [aliases: day]
    pnl_usd       net $ P&L of the whole trade after costs      [required]
    contracts     number of contracts (default 1)               [aliases: qty]
    mae_usd       worst open P&L during the trade, net of costs, <= 0 (optional; without it the intraday drawdown
                  check only sees closed-trade P&L, which is OPTIMISTIC and is flagged in the report)
    mfe_usd       best open P&L during the trade, net of costs (optional; needed for the random-direction baseline)
    cost_usd      round-trip costs included in pnl_usd (optional, default 0) [aliases: fees]
    entry_time, exit_time   ISO timestamps or HH:MM[:SS] in US/Eastern (optional; used for the 4:45 PM flat rule and
                  the microscalping check)

    python -m qt.core.propsim TRADES.csv [--firm lucid] [--plan flex_150k] [--format generic|champion]
                              [--sigma-now 646] [--out report.json]

Gate (Kelvin, 2026-12-01 8:35 PM PT): challenge pass > 50% (pref. 65-75%) AND beats a matched random-direction
baseline; funded survival > 60% at 120 trading days; positive payout EV after all fees.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ..propcmp.daily import nyse_full_days
from numba import njit

from ..propcmp.engine import challenge, funded

FIRMS = Path(__file__).resolve().parent / "config" / "firms"
GATE = {"pass_min": 0.50, "pass_pref": (0.65, 0.75), "survival_min": 0.60, "survival_days": 120}


# ----------------------------------------------------------------------------------------------- profile + trades
def load_plan(firm: str = "lucid", plan: str = "flex_150k") -> dict:
    prof = json.loads((FIRMS / f"{firm.lower()}.json").read_text())
    p = dict(prof["plans"][plan])
    p.update(firm=prof["firm"], key=plan, common=prof.get("common", {}), read_on=prof.get("read_on"))
    return p


_ALIASES = {"day": "date", "qty": "contracts", "fees": "cost_usd"}


def _clock(v, date) -> dt.time | None:
    if v is None or (isinstance(v, float) and math.isnan(v)) or v == "":
        return None
    s = str(v)
    try:
        if "T" in s or len(s) > 10:
            ts = pd.Timestamp(s)
            if ts.tzinfo is not None:
                ts = ts.tz_convert("America/New_York")
            return ts.time()
        return dt.time.fromisoformat(s)
    except ValueError:
        return None


def load_trades(path, fmt: str = "generic") -> pd.DataFrame:
    """Normalised trade frame: date (datetime.date), pnl, mae, mfe, cost, contracts, entry (time|None), exit (time|None)."""
    T = pd.read_csv(path)
    if fmt == "champion":                      # master-2026-12-02/champion_trade_log (QQQ points, 1 MNQ = 82 $/pt)
        from ..propcmp.daily import USD, COMM, HS
        cost = 2 * HS * USD + COMM
        open_ = pd.Timestamp("2000-01-01 09:30")
        return pd.DataFrame(dict(
            date=pd.to_datetime(T["date"]).dt.date, pnl=T["usd"].astype(float),
            mae=T["mae"] * USD - cost, mfe=T["mfe"] * USD - cost, cost=cost, contracts=1,
            entry=[(open_ + pd.Timedelta(minutes=int(m))).time() for m in T["entry_m"]],
            exit=[(open_ + pd.Timedelta(minutes=int(m))).time() for m in T["exit_m"]],
            entry_s=T["entry_m"] * 60.0, exit_s=T["exit_m"] * 60.0)).sort_values(["date", "entry_s"]).reset_index(drop=True)
    T = T.rename(columns={k: v for k, v in _ALIASES.items() if k in T.columns and v not in T.columns})
    if "date" not in T or "pnl_usd" not in T:
        raise ValueError("trade log needs 'date' (or 'day') and 'pnl_usd' columns")
    d = pd.to_datetime(T["date"]).dt.date
    out = pd.DataFrame(dict(date=d, pnl=T["pnl_usd"].astype(float),
                            mae=T["mae_usd"].astype(float) if "mae_usd" in T else np.nan,
                            mfe=T["mfe_usd"].astype(float) if "mfe_usd" in T else np.nan,
                            cost=T["cost_usd"].astype(float) if "cost_usd" in T else 0.0,
                            contracts=T["contracts"].astype(int) if "contracts" in T else 1))
    out["entry"] = [_clock(v, x) for v, x in zip(T.get("entry_time", [None] * len(T)), d)]
    out["exit"] = [_clock(v, x) for v, x in zip(T.get("exit_time", [None] * len(T)), d)]
    sec = lambda t: np.nan if t is None else t.hour * 3600 + t.minute * 60 + t.second
    out["entry_s"] = [sec(t) for t in out["entry"]]
    out["exit_s"] = [sec(t) for t in out["exit"]]
    return out.sort_values(["date", "entry_s"], na_position="last").reset_index(drop=True)


# ----------------------------------------------------------------------------------------------- rule compliance
def compliance(T: pd.DataFrame, plan: dict) -> dict:
    """Rules that are checks on the trades themselves (not on the account path)."""
    c = plan["common"]
    cut = dt.time.fromisoformat(c.get("flat_by_et", "16:45"))
    late = int(sum(1 for t in T["exit"] if t is not None and t > cut))
    hold = T["exit_s"] - T["entry_s"]
    known = hold.notna()
    short = known & (hold <= c.get("min_hold_seconds_flag", 5))
    prof = T["pnl"].clip(lower=0)
    share = float(prof[short].sum() / prof.sum()) if prof.sum() > 0 else 0.0
    mx = int(T["contracts"].max()) if len(T) else 0
    sc = plan["funded"].get("scaling")
    tier0 = sc[0][1] if sc else plan["eval"]["max_micros"]
    return {
        "trades": int(len(T)),
        "exits_after_flat_cutoff": late, "flat_cutoff_et": str(cut),
        "hold_time_known_share": round(float(known.mean()), 3) if len(T) else 0.0,
        "microscalp_profit_share_le_5s": round(share, 3),
        "microscalp_ok": share <= c.get("microscalp_max_profit_share_le_5s", 0.5),
        "max_contracts_used": mx, "eval_max_micros": plan["eval"]["max_micros"],
        "funded_first_scaling_tier_micros": tier0,
        "contracts_ok": mx <= min(plan["eval"]["max_micros"], tier0),
        "mae_known": bool(T["mae"].notna().all()) if len(T) else False,
        "notes": ("scaling plan never binds (max contracts used <= first tier)" if mx <= tier0 else
                  "WARNING: size exceeds the first funded scaling tier; the scaling plan is not modelled per path"),
    }


# ----------------------------------------------------------------------------------------------- daily arrays
def daily(T: pd.DataFrame, calendar=None, sigma_now: float | None = None) -> pd.DataFrame:
    """Per calendar session: P (day net $), W (worst intraday vs day start), wins etc. Days with no trades count."""
    if calendar is None:
        calendar = nyse_full_days(min(T["date"]), max(T["date"]))
    days = sorted(set(calendar) | set(T["date"]))
    P = dict.fromkeys(days, 0.0); W = dict.fromkeys(days, 0.0); N = dict.fromkeys(days, 0)
    mae = T["mae"].fillna(T["pnl"].clip(upper=0))          # unknown MAE -> only the closed loss is seen (optimistic)
    for d, g in T.groupby("date"):
        cum = 0.0; w = 0.0
        for p, m in zip(g["pnl"], mae[g.index]):
            w = min(w, cum + min(m, p, 0.0)); cum += p
        P[d] = cum; W[d] = min(w, cum); N[d] = len(g)
    S = pd.DataFrame(dict(date=days, P=[P[d] for d in days], W=[W[d] for d in days], n=[N[d] for d in days]))
    if sigma_now:                                         # same volatility normalisation as qt/propcmp/daily.py
        tr = S["P"][S["n"] > 0]
        U = tr.rolling(20, min_periods=10).std().shift(1).reindex(S.index).ffill()
        S = S[np.isfinite(U) & (U > 0)].copy()
        k = sigma_now / U[S.index]
        S["P"] *= k; S["W"] *= k
        S = S.reset_index(drop=True)
    return S


# ----------------------------------------------------------------------------------------------- replay
def _lock(v) -> float:
    """None = the drawdown never locks (e.g. Tradeify evaluations): an unreachable lock level."""
    return 1e18 if v is None else float(v)


def _args(plan, cushion):
    e, f = plan["eval"], plan["funded"]
    ce = (float(e["target"]), float(e["mdd"]), _lock(e["lock"]), float(e["dll"] or 0.0), False,
          float(e["consistency"] or 0.0), max(1, int(e["min_days"] or 0)))
    caps = np.array(f["caps"], dtype=np.float64)
    cf = (float(f["mdd"]), _lock(f["lock"]), float(f["dll"] or 0.0), False, int(f["win_days"]), float(f["win_usd"]),
          0 if f["pct_of"] == "profit" else 1, float(f["pct"]), float(caps[0]), float(f["min_payout"]), float(f["split"]),
          float(f["post_payout_floor"]), float(f.get("consistency") or 0.0), 0, float(cushion), int(f["max_payouts"]),
          float(f.get("buffer") or 0.0), float(f.get("min_cycle_profit") or 1.0), caps)
    return ce, cf


def replay(S: pd.DataFrame, plan: dict, cushion: float | None = None, step: int = 1, starts_from=None) -> dict:
    """Every start day -> evaluation; every pass -> funded account from the next session."""
    P = S["P"].to_numpy(np.float64); W = S["W"].to_numpy(np.float64); n = len(P)
    cushion = plan["funded"]["mdd"] if cushion is None else cushion
    ce, cf = _args(plan, cushion)
    hz = int(plan["eval"].get("horizon_days") or plan["common"].get("challenge_horizon_days", 250))
    H = GATE["survival_days"]
    fhz = 250                                                 # engine FUND_HZ
    res = []
    s0 = 0 if starts_from is None else int(np.searchsorted(np.array(S["date"]), starts_from))
    if plan.get("type") == "two_round":
        return _two_round(P, W, S, plan, s0, n, step, hz)
    if plan.get("type") == "instant":
        return _instant(P, W, S, plan, s0, n, step, cushion)
    for s in range(s0, n, step):
        st, used = challenge(P, W, s, n, hz, *ce, True)
        r = {"start": S["date"][s], "status": {1: "pass", 0: "fail", 2: "open"}[int(st)], "days": int(used)}
        if st == 2 and s + used >= n:
            r["status"] = "data_end"
        if st == 1:
            f0 = s + used
            fs, paid, npay, first, fail, famt = funded(P, W, f0, n, *cf)
            r.update(f_status=int(fs), paid=float(paid), payouts=int(npay), first_payout_day=int(first), f_fail_day=int(fail))
            if fail > 0:
                r["survived_120"] = fail > H
            elif f0 + H <= n:
                r["survived_120"] = True
            else:
                r["survived_120"] = None                     # data ended before day 120 without a failure
        r["fees"] = fees(plan, r, n - (s + r["days"]) if st == 1 else 0, fhz)
        res.append(r)
    return summarise(res, plan, cushion)


def _two_round(P, W, S, plan, s0, n, step, hz) -> dict:
    """Topstep Challenges: a Challenge Round, then a Payout Round from the next session with the same target and the
    same static max loss (each round starts at $0 and has its own time limit). Passing both pays a fixed amount once,
    then the account closes. No funded account, so no survival figure."""
    e = plan["eval"]
    ce = (float(e["target"]), float(e["mdd"]), -float(e["mdd"]), float(e["dll"] or 0.0), False,
          float(e["consistency"] or 0.0), max(1, int(e["min_days"] or 0)))
    resets = int(e.get("free_resets") or 0)
    res = []
    for s in range(s0, n, step):
        i, st1, used1 = s, 0, 0
        for _ in range(resets + 1):                    # free resets in the Challenge Round only
            st1, u = challenge(P, W, i, n, hz, *ce, True)
            used1 += int(u); i = s + used1
            if st1 != 0:
                break
        r = {"start": S["date"][s], "days": used1, "round1": {1: "pass", 0: "fail", 2: "open"}[int(st1)]}
        if st1 == 2 and i >= n:
            r["status"] = "data_end"
        elif st1 != 1:
            r["status"] = r["round1"] if st1 == 0 else "open"
        else:
            st2, used2 = challenge(P, W, i, n, hz, *ce, True)
            r["days"] = used1 + int(used2)
            if st2 == 2 and i + used2 >= n:
                r["status"] = "data_end"
            else:
                r["status"] = {1: "pass", 0: "fail", 2: "open"}[int(st2)]
        r["paid"] = float(plan["funded"]["fixed_payout"]) * float(plan["funded"]["split"]) if r["status"] == "pass" else 0.0
        r["payouts"] = int(r["status"] == "pass")
        r["fees"] = fees(plan, r, 0)
        res.append(r)
    out = summarise(res, plan, 0.0)
    R = pd.DataFrame(res); R = R[R["status"] != "data_end"]
    out["round1_pass_rate"] = round(float((R["round1"] == "pass").mean()), 3) if len(R) else None
    out["funded_survival_120d"] = None
    out["note"] = "two-round Challenge: pass = both rounds; payout is fixed and paid once; no funded account"
    return out


@njit(cache=True)
def funded_sched(P, W, s, end, hz, mdd, lock, dll, pct, minp, split, post_floor, cushion, max_pay, buffer_req,
                 caps, cons, goals):
    """Funded account whose payout rules change with the payout number (Tradeify Lightning): caps[k], cons[k] and
    goals[k] apply to the (k+1)-th payout, the last entry repeats. goals = profit since the last payout needed to
    request; cons = best day / profit since the last payout must be <= cons (0 = no rule). Soft daily loss limit
    (the day stops at -dll). Same frozen payout policy as qt/propcmp/engine.funded: request as soon as eligible, take
    min(pct x balance, cap, balance - post_floor - cushion). Returns (status 0 failed / 1 alive / 2 data ended, paid,
    n_pay, day of first payout (-1), day failed (-1))."""
    bal = 0.0; peak = 0.0; floor = -mdd; locked = False
    paid = 0.0; npay = 0; first = -1; cyc_best = 0.0; cyc_prof = 0.0
    for k in range(hz):
        i = s + k
        if i >= end:
            return 2, paid, npay, first, -1
        p = P[i]; w = W[i]
        if p == 0.0 and w == 0.0:
            continue
        if dll > 0 and w <= -dll:
            p = -dll; w = -dll
        if bal + w <= floor or bal + p <= floor:
            return 0, paid, npay, first, k + 1
        bal += p
        cyc_prof += p; cyc_best = max(cyc_best, p)
        peak = max(peak, bal)
        if not locked:
            floor = min(max(floor, peak - mdd), lock)
        j = min(npay, goals.shape[0] - 1); jc = min(npay, cons.shape[0] - 1); jk = min(npay, caps.shape[0] - 1)
        ok = cyc_prof >= goals[j] and cyc_prof > 0 and bal > buffer_req and (max_pay == 0 or npay < max_pay)
        if ok and cons[jc] > 0:
            ok = cyc_best <= cons[jc] * cyc_prof
        if ok:
            amt = min(pct * bal, caps[jk], bal - post_floor - cushion)
            if amt >= minp:
                bal -= amt; paid += split * amt; npay += 1
                cyc_best = 0.0; cyc_prof = 0.0
                if first < 0:
                    first = k + 1
                floor = post_floor; locked = True
    return 1, paid, npay, first, -1


def _instant(P, W, S, plan, s0, n, step, cushion) -> dict:
    """Instant-funded account (Tradeify Lightning): no evaluation, the funded account starts on the start day.
    'pass' here = the account reached its FIRST payout (the comparable milestone to passing a Combine), 'fail' = it
    breached before any payout, 'open' = still waiting at the horizon. Survival is counted from the start day."""
    f = plan["funded"]
    caps = np.array(f["caps"], dtype=np.float64)
    cons = np.array(f.get("consistency_by_payout") or [f.get("consistency") or 0.0], dtype=np.float64)
    goals = np.array(f.get("profit_goal_by_payout") or [1.0], dtype=np.float64)
    H = GATE["survival_days"]
    fhz = int(f.get("horizon_days") or 250)      # Lightning: 500 = the same 250 + 250 sessions a Combine path gets
    res = []
    for s in range(s0, n, step):
        fs, paid, npay, first, fail = funded_sched(
            P, W, s, n, fhz, float(f["mdd"]), _lock(f["lock"]), float(f["dll"] or 0.0), float(f["pct"]),
            float(f["min_payout"]), float(f["split"]), float(f["post_payout_floor"]), float(cushion), int(f["max_payouts"]),
            float(f.get("buffer") or 0.0), caps, cons, goals)
        r = {"start": S["date"][s], "paid": float(paid), "payouts": int(npay), "first_payout_day": int(first),
             "f_fail_day": int(fail), "f_status": int(fs)}
        if npay > 0:
            r["status"], r["days"] = "pass", int(first)
        elif fail > 0:
            r["status"], r["days"] = "fail", int(fail)
        else:
            r["status"], r["days"] = ("data_end" if fs == 2 else "open"), int(min(fhz, n - s))
        r["survived_120"] = (fail > H) if fail > 0 else (True if s + H <= n else None)
        r["fees"] = float(plan.get("price_usd") or 0.0) + float(plan.get("platform_monthly_usd") or 0.0) * math.ceil(
            max(int(fail) if fail > 0 else min(fhz, n - s), 1) / 21)
        res.append(r)
    R = pd.DataFrame(res)
    out = summarise([{**r, "status": "pass" if r["status"] != "data_end" else "data_end"} for r in res], plan, cushion)
    done = R[R["status"] != "data_end"]
    k = int((done["status"] == "pass").sum()); m = len(done)
    surv = done["survived_120"].dropna().astype(float)
    out.update(
        pass_rate=round(k / m, 3) if m else None, pass_ci90_naive=_wilson(k, m),
        fail_rate=round(float((done["status"] == "fail").mean()), 3) if m else None,
        timeout_rate=round(float((done["status"] == "open").mean()), 3) if m else None,
        median_days_to_pass=float(done.loc[done["status"] == "pass", "days"].median()) if k else None,
        funded_survival_120d=round(float(surv.mean()), 3) if len(surv) else None, funded_scored=int(len(surv)),
        expected_payout_per_funded_usd=round(float(done["paid"].mean()), 2) if m else 0.0,
        payout_count_mean=round(float(done["payouts"].mean()), 2) if m else 0.0,
        share_funded_with_payout=round(k / m, 3) if m else 0.0,
        expected_fees_per_attempt_usd=round(float(done["fees"].mean()), 2) if m else None,
        ev_per_attempt_usd=round(float((done["paid"] - done["fees"]).mean()), 2) if m else None,
        ev_buy_until_pass_usd=None,
        note="instant funded: no evaluation; pass = reached the first payout; survival and payouts counted from the start day")
    by = done.assign(y=[d.year for d in done["start"]]).groupby("y")["status"].apply(lambda x: round(float((x == "pass").mean()), 3))
    out["pass_rate_by_start_year"] = {int(a): b for a, b in by.items()}
    return out


def contracts_for(plan: dict, sigma_now: float | None, risk_frac: float = 0.15) -> int:
    """Frozen risk layer (FINAL_BOT_CONFIG): contracts = max(1, round(0.15 x max loss / daily sigma per contract))."""
    if not sigma_now or plan.get("fixed_contracts"):
        return int(plan.get("fixed_contracts") or 1)
    return max(1, int(round(risk_frac * float(plan["eval"]["mdd"]) / float(sigma_now))))


def fees(plan: dict, r: dict, sessions_left: int, fund_hz: int = 250) -> float:
    """All fees one attempt costs: one-time price, monthly subscription while the evaluation runs, activation when
    passed, and a platform/API subscription for every month the bot trades (evaluation + funded until it fails or the
    funded horizon ends). 21 sessions = 1 month."""
    months = lambda d: math.ceil(max(int(d), 1) / 21)
    f = float(plan.get("price_usd") or 0.0) + float(plan.get("monthly_usd") or 0.0) * months(r["days"])
    live = r["days"]
    if r["status"] == "pass":
        f += float(plan.get("activation_usd") or 0.0)
        live += r["f_fail_day"] if r.get("f_fail_day", -1) > 0 else min(fund_hz, max(sessions_left, 0))
    return f + float(plan.get("platform_monthly_usd") or 0.0) * months(live)


def _wilson(k, n, z=1.645):
    if n == 0:
        return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((c - h) / d, 3), round((c + h) / d, 3))


def summarise(res, plan, cushion) -> dict:
    R = pd.DataFrame(res)
    done = R[R["status"].isin(["pass", "fail", "open"])]
    n = len(done); k = int((done["status"] == "pass").sum())
    p = k / n if n else float("nan")
    F = done[done["status"] == "pass"]
    surv = F["survived_120"].dropna().astype(float) if "survived_120" in F else pd.Series(dtype=float)
    paid = F["paid"] if "paid" in F else pd.Series(dtype=float)
    e_paid = float(paid.mean()) if len(paid) else 0.0
    out = {
        "plan": f"{plan['firm']} {plan['plan']} {plan['size'] // 1000}K", "key": plan["key"], "rules_read_on": plan["read_on"],
        "price_usd": float(plan.get("price_usd") or 0.0), "price_verified": plan.get("price_verified", False), "payout_cushion": cushion,
        "starts": int(len(R)), "starts_scored": n, "starts_dropped_data_end": int((R["status"] == "data_end").sum()),
        "pass_rate": round(p, 3) if n else None,
        "pass_ci90_naive": _wilson(k, n),
        "fail_rate": round(float((done["status"] == "fail").sum() / n), 3) if n else None,
        "timeout_rate": round(float((done["status"] == "open").sum() / n), 3) if n else None,
        "median_days_to_pass": float(F["days"].median()) if len(F) else None,
        "funded_survival_120d": round(float(surv.mean()), 3) if len(surv) else None,
        "funded_scored": int(len(surv)),
        "expected_payout_per_funded_usd": round(e_paid, 2),
        "payout_count_mean": round(float(F["payouts"].mean()), 2) if len(F) else 0.0,
        "share_funded_with_payout": round(float((F["payouts"] > 0).mean()), 3) if len(F) else 0.0,
        "expected_fees_per_attempt_usd": round(float(done["fees"].mean()), 2) if n else None,
        "ev_per_attempt_usd": round(p * e_paid - float(done["fees"].mean()), 2) if n else None,
        "ev_buy_until_pass_usd": round(e_paid - float(done["fees"].mean()) / p, 2) if n and p > 0 else None,
        "fee_model": {k: plan.get(k) for k in ("price_usd", "monthly_usd", "activation_usd", "platform_monthly_usd")},
    }
    yrs = pd.Series([r["start"].year for r in res])
    by = (R.assign(y=yrs.values)[R["status"].isin(["pass", "fail", "open"])]
          .groupby("y")["status"].apply(lambda s: round(float((s == "pass").mean()), 3)))
    out["pass_rate_by_start_year"] = {int(k): v for k, v in by.items()}
    return out


# ----------------------------------------------------------------------------------------------- baselines + CI
def random_direction(T: pd.DataFrame, rng) -> pd.DataFrame:
    """Same trades, same times, same costs, coin-flip direction (needs mfe)."""
    flip = rng.random(len(T)) < 0.5
    g = T["pnl"] + T["cost"]
    R = T.copy()
    R.loc[flip, "pnl"] = -g[flip] - T["cost"][flip]
    mae_g, mfe_g = T["mae"] + T["cost"], T["mfe"] + T["cost"]
    R.loc[flip, "mae"] = -mfe_g[flip] - T["cost"][flip]
    R.loc[flip, "mfe"] = -mae_g[flip] - T["cost"][flip]
    return R


def block_bootstrap(S: pd.DataFrame, rng, block: int = 20) -> pd.DataFrame:
    n = len(S); idx = []
    while len(idx) < n:
        s = int(rng.integers(0, n - block)); idx.extend(range(s, s + block))
    B = S.iloc[idx[:n]].reset_index(drop=True)
    B["date"] = S["date"].values
    return B


def _scale(S: pd.DataFrame, k: int) -> pd.DataFrame:
    if k == 1:
        return S
    S = S.copy(); S["P"] *= k; S["W"] *= k
    return S


def evaluate(T, plan, calendar=None, sigma_now=None, cushion=None, n_random=100, n_boot=100, step=1, seed=7,
             starts_from=None) -> dict:
    k = contracts_for(plan, sigma_now)
    mk = lambda TT: _scale(daily(TT, calendar, sigma_now), k)  # noqa: E731
    S = mk(T)
    base = replay(S, plan, cushion, step, starts_from)
    base["contracts"] = k
    rng = np.random.default_rng(seed)
    out = {"result": base, "compliance": compliance(T.assign(contracts=T["contracts"] * k), plan),
           "data": {"first": str(S["date"].iloc[0]), "last": str(S["date"].iloc[-1]), "sessions": int(len(S)),
                    "trade_days": int((S["n"] > 0).sum()) if "n" in S else None, "trades": int(len(T)),
                    "sigma_now": sigma_now, "mean_day_usd": round(float(S["P"].mean()), 2),
                    "sd_day_usd": round(float(S["P"].std()), 2), "net_usd": round(float(S["P"].sum()), 2)}}
    if n_random and T["mfe"].notna().all():
        rp = [replay(mk(random_direction(T, rng)), plan, cushion, max(step, 5), starts_from)["pass_rate"]
              for _ in range(n_random)]
        rp = np.array(rp, dtype=float)
        out["random_baseline"] = {"n": n_random, "mean_pass": round(float(rp.mean()), 3),
                                  "p95_pass": round(float(np.quantile(rp, 0.95)), 3),
                                  "p_value": round(float((rp >= base["pass_rate"]).mean()), 3)}
    else:
        out["random_baseline"] = {"n": 0, "note": "needs mfe_usd for every trade"}
    if n_boot:
        bp, bs = [], []
        for _ in range(n_boot):
            r = replay(block_bootstrap(S, rng), plan, cushion, max(step, 5), starts_from)
            bp.append(r["pass_rate"]); bs.append(r["funded_survival_120d"])
        bp = np.array(bp, float); bs = np.array([x for x in bs if x is not None], float)
        out["bootstrap"] = {"n": n_boot, "block_days": 20,
                            "pass_ci90": [round(float(np.quantile(bp, 0.05)), 3), round(float(np.quantile(bp, 0.95)), 3)],
                            "survival_ci90": ([round(float(np.quantile(bs, 0.05)), 3), round(float(np.quantile(bs, 0.95)), 3)]
                                              if len(bs) else None)}
    out["gate"] = gate(out)
    return out


def gate(o) -> dict:
    r = o["result"]; rb = o.get("random_baseline", {}); bs = o.get("bootstrap", {})
    c = o["compliance"]
    checks = {
        "pass_rate_gt_50pct": bool(r["pass_rate"] is not None and r["pass_rate"] > GATE["pass_min"]),
        "pass_rate_lower90_gt_50pct": bool(bs.get("pass_ci90") and bs["pass_ci90"][0] > GATE["pass_min"]),
        "beats_random_p_lt_0_05": bool(rb.get("p_value") is not None and rb["p_value"] < 0.05),
        "funded_survival_120d_gt_60pct": bool(r.get("note", "").startswith("two-round") or (
            r["funded_survival_120d"] is not None and r["funded_survival_120d"] > GATE["survival_min"])),
        "payout_ev_positive": bool(r["ev_per_attempt_usd"] is not None and r["ev_per_attempt_usd"] > 0),
        "rules_compliant": bool(c["exits_after_flat_cutoff"] == 0 and c["microscalp_ok"] and c["contracts_ok"]),
        "intraday_drawdown_modelled": bool(c["mae_known"]),
    }
    return {"checks": checks, "verdict": "GO (paper only)" if all(checks.values()) else "NO-GO",
            "failed": [k for k, v in checks.items() if not v]}


def main(argv=None):  # pragma: no cover - CLI
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("trades"); a.add_argument("--firm", default="lucid"); a.add_argument("--plan", default="flex_150k")
    a.add_argument("--format", default="generic", choices=["generic", "champion"])
    a.add_argument("--sigma-now", type=float, default=None); a.add_argument("--cushion", type=float, default=None)
    a.add_argument("--random", type=int, default=100); a.add_argument("--boot", type=int, default=100)
    a.add_argument("--since", default=None, help="only trades on/after this date")
    a.add_argument("--starts-from", default=None, help="first challenge start date (earlier data still feeds the volatility scaling)")
    a.add_argument("--out", default=None)
    x = a.parse_args(argv)
    T = load_trades(x.trades, x.format)
    if x.since:
        T = T[T["date"] >= dt.date.fromisoformat(x.since)].reset_index(drop=True)
    o = evaluate(T, load_plan(x.firm, x.plan), sigma_now=x.sigma_now, cushion=x.cushion, n_random=x.random, n_boot=x.boot,
                 starts_from=dt.date.fromisoformat(x.starts_from) if x.starts_from else None)
    s = json.dumps(o, indent=1, default=str)
    if x.out:
        Path(x.out).write_text(s)
    print(s)


if __name__ == "__main__":  # pragma: no cover
    main()
