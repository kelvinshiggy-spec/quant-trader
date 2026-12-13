"""Chronological 50K Combine replay of an actual trade sequence at 1-10 MNQ and the adaptive (taper) plan.

    python -m qt.topstep replay                 # on the Mac: real TopstepX MNQ trades (realmnq_trades_*.csv)
    python -m qt.topstep replay proxy           # 2016-2026 QQQ-proxy champion log, every start date (statistics)
    python -m qt.topstep replay FILE.csv        # any trade log with date, entry_m, exit_m, usd, mae_usd

Each trade is re-sized (n x the per-MNQ result: commissions scale with n because the per-MNQ figure is after its own
fee) - no profits are multiplied after the fact: the account is walked trade by trade with these rules
(topstep_rules.json, verified on help.topstep.com):
  * intraday: if balance + today's P&L + n x the trade's worst open loss (MAE) touches the Maximum Loss Limit the
    account FAILS at that trade's time (Topstep liquidates; later profitable trades do not count);
  * Daily Loss Limit $1,000 (bought at checkout): touching it ends the day at -$1,000 (not a failure);
  * MLL $2,000 trailing the end-of-day peak, locked at $50,000;
  * pass = profit >= max($3,000, best day / 0.55) with at least 2 trading days, judged at the day's close;
  * contract cap 50 micros.
Prices are TopstepX's own MNQ bars (on the Mac) with the frozen champion's fills: entry at the next bar's open after
the signal, stop/target at their price (+1 tick slippage on stops via the champion's half-spread model), $1.24 per
MNQ round trip. This is a replay of what the bars say, not a guarantee of live fills.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo("America/New_York")
ROOT = Path("data-local/topstep")
REPO = Path(__file__).resolve().parents[2]
TARGET, MLL, CONS, MIN_DAYS, START, DLL, MAX_N = 3000.0, 2000.0, 0.55, 2, 50000.0, 1000.0, 50
TAPER = dict(n=3, dps=1350.0, consec_L=2, consec_mult=0.5, near_x=1000.0, near_n=1)   # pre-registered pick


def load(path: Path | None):
    if path is None or str(path) == "proxy":
        P = pd.read_csv(REPO / "data" / "mb" / "trades_A_noise.csv")
        T = pd.DataFrame(dict(date=pd.to_datetime(P["date"]).dt.date, entry_m=P["eb"], exit_m=P["xb"],
                              usd=P["usd_now"], mae_usd=P["mae_usd_now"], side=P["side"], why=P["why"]))
        days = sorted(pd.to_datetime(pd.read_csv(REPO / "data" / "topstep" / "qqq_daily.csv")["date"]).dt.date)
        days = [d for d in days if T["date"].min() <= d <= T["date"].max()]
        return T, days, "proxy QQQ log (today's MNQ $)"
    T = pd.read_csv(path)
    T["date"] = pd.to_datetime(T["date"]).dt.date
    rep = ROOT / "realmnq_mnq_1m_topstep.json"
    days = None
    if rep.exists():
        r = json.loads(rep.read_text())
        days = [d.date() for d in pd.bdate_range(r["first"], r["last"])]
    days = days or sorted(T["date"].unique())
    return T, days, str(path)


def _stamp(d, m):
    t = dt.datetime.combine(d, dt.time(9, 30), ET) + dt.timedelta(minutes=int(m))
    return t.strftime("%Y-%m-%d %H:%M ET")


_CACHE: dict = {}


def _by(T):
    # keep a reference to the frame itself: keying by id() alone returned a stale grouping when Python reused the id
    # of a freed frame (found 2026-12-13: flaky replay results depending on what ran before)
    if _CACHE.get("T") is not T:
        _CACHE.clear()
        _CACHE["T"] = T
        _CACHE["by"] = {d: [dict(mae_usd=float(a), usd=float(b), entry_m=int(c)) for a, b, c in
                            zip(g["mae_usd"], g["usd"], g["entry_m"])] for d, g in T.groupby("date")}
    return _CACHE["by"]


def run_eval(T: pd.DataFrame, days: list, start_i: int, size, max_days: int = 260) -> dict:
    """size: int (fixed MNQ) or 'adaptive' (pre-registered taper plan). Returns the full record of one attempt."""
    by = _by(T)
    bal, peak, best = START, START, 0.0
    tdays, consec, worst, bestd = 0, 0, None, None
    eq_peak, max_dd, low_buf = START, 0.0, float("inf")
    wins, losses, viol = [], [], []
    status, when, reason = "incomplete", None, "data ended before the target was reached"
    n_used = []
    for k, d in enumerate(days[start_i:start_i + max_days]):
        mll = min(peak - MLL, START)
        g = by.get(d)
        day = 0.0
        if g is not None:
            for r in g:
                if size == "adaptive":
                    target = max(TARGET, best / CONS)
                    n = TAPER["n"]
                    if consec >= TAPER["consec_L"]:
                        n = max(1, int(n * TAPER["consec_mult"]))
                    if target - (bal + day - START) <= TAPER["near_x"]:
                        n = min(n, TAPER["near_n"])
                    if day >= TAPER["dps"]:
                        break
                else:
                    n = int(size)
                n = min(n, MAX_N // 1)
                n_used.append(n)
                low = bal + day + n * min(float(r["mae_usd"]), 0.0)
                buf = low - mll
                low_buf = min(low_buf, buf)
                max_dd = max(max_dd, eq_peak - low)
                if low <= mll:                               # liquidated at the MLL: account failed
                    day = mll - bal
                    status, when = "FAILED", _stamp(d, r["entry_m"])
                    reason = f"Maximum Loss Limit touched intraday ({n} MNQ, open loss {n * float(r['mae_usd']):.0f})"
                    viol.append("MLL")
                    break
                if day + n * min(float(r["mae_usd"]), 0.0) <= -DLL:      # daily loss limit: day over, not a failure
                    day = -DLL
                    losses.append(-DLL)
                    viol.append(f"DLL hit {d} (day stopped, account continues)")
                    break
                p = n * float(r["usd"])
                day += p
                (wins if p > 0 else losses).append(p)
                eq_peak = max(eq_peak, bal + day)
        if g is not None or day != 0:
            tdays += 1
        bal += day
        if g is not None:
            worst = day if worst is None else min(worst, day)
            bestd = day if bestd is None else max(bestd, day)
            consec = consec + 1 if day < 0 else 0
            best = max(best, day)
        if status == "FAILED":
            break
        peak = max(peak, bal)
        target = max(TARGET, best / CONS)
        if bal - START >= target and tdays >= MIN_DAYS:
            status, when, reason = "PASSED", f"{d} 16:00 ET (close of the {tdays}th trading day)", ""
            break
    prof = bal - START
    gw, gl = sum(wins), -sum(losses)
    return dict(size=size, start=str(days[start_i]), status=status, when=when, trading_days=tdays,
                sessions=k + 1 if days[start_i:] else 0, net_profit=round(prof, 0), max_drawdown=round(max_dd, 0),
                lowest_buffer_to_mll=round(low_buf, 0) if low_buf < float("inf") else None,
                worst_day=None if worst is None else round(worst, 0), best_day=None if bestd is None else round(bestd, 0),
                profit_factor=round(gw / gl, 2) if gl > 0 else None,
                win_rate=round(len(wins) / max(len(wins) + len(losses), 1), 3),
                avg_win=round(gw / len(wins), 0) if wins else None, avg_loss=round(-gl / len(losses), 0) if losses else None,
                reward_risk=round((gw / len(wins)) / (gl / len(losses)), 2) if wins and losses else None,
                consistency=round(best / prof, 3) if prof > 0 else None,
                target_at_end=round(max(TARGET, best / CONS), 0), violations=sorted(set(viol)), reason=reason,
                contracts_used=sorted(set(n_used)))


SIZES = list(range(1, 11)) + ["adaptive"]


def every_start(T, days, sizes=SIZES, horizon=260, keep_incomplete=False):
    """Every session as a start date: pass/fail/incomplete rates, days to pass, within 1-20 days. Attempts cut off by
    the end of the data are dropped (unknown outcome) unless keep_incomplete (short real-MNQ sample)."""
    out = {}
    for s in sizes:
        R = [run_eval(T, days, i, s, horizon) for i in range(len(days))]
        if not keep_incomplete:
            R = [r for r in R if r["status"] != "incomplete" or r["sessions"] >= horizon]
        st = np.array([r["status"] for r in R])
        dp = np.array([r["trading_days"] for r in R if r["status"] == "PASSED"])
        n = len(R)
        o = dict(attempts=n, incomplete_rate=round(float((st == "incomplete").mean()), 3) if n else None, pass_rate=round(float((st == "PASSED").mean()), 3) if n else None,
                 fail_rate=round(float((st == "FAILED").mean()), 3) if n else None,
                 median_days_to_pass=float(np.median(dp)) if len(dp) else None,
                 mean_days_to_pass=round(float(dp.mean()), 1) if len(dp) else None)
        for w in (1, 2, 3, 5, 10, 15, 20):
            o[f"pass_within_{w}d"] = round(float((dp <= w).sum() / n), 3) if n else None
        lo, hi = wilson(int((st == "PASSED").sum()), n)
        o["pass_ci90"] = [lo, hi]
        out[str(s)] = o
    return out


def wilson(k, n, z=1.645):
    if n == 0:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(c - h, 3), round(c + h, 3)


def compare_proxy(T: pd.DataFrame) -> dict:
    """Why real-MNQ $ differs from the proxy on the same sessions: trade-by-trade decomposition."""
    P = pd.read_csv(REPO / "data" / "mb" / "trades_A_noise.csv")
    P["date"] = pd.to_datetime(P["date"]).dt.date
    P = P[P["date"].isin(set(T["date"]))]
    a = T.assign(k=T.groupby("date").cumcount())
    b = P.assign(k=P.groupby("date").cumcount())
    M = a.merge(b, on=["date", "k"], how="outer", suffixes=("_r", "_p"), indicator=True)
    both = M[M["_merge"] == "both"]
    same_time = both[(both["entry_m"] == both["eb"]) & (both["exit_m"] == both["xb"])]
    diff_time = both.drop(same_time.index)
    out = dict(real_trades=len(T), proxy_trades=len(P), matched=len(both), only_real=int((M["_merge"] == "left_only").sum()),
               only_proxy=int((M["_merge"] == "right_only").sum()),
               real_total=round(float(T["usd"].sum()), 0), proxy_total_now=round(float(P["usd_now"].sum()), 0),
               same_entry_and_exit_minute=dict(n=len(same_time), real=round(float(same_time["usd_r"].sum()), 0)
                                               if len(same_time) else 0,
                                               proxy=round(float(same_time["usd_now"].sum()), 0) if len(same_time) else 0),
               different_timing=dict(n=len(diff_time), real=round(float(diff_time["usd_r"].sum()), 0) if len(diff_time) else 0,
                                     proxy=round(float(diff_time["usd_now"].sum()), 0) if len(diff_time) else 0),
               fees_real=round(1.24 * len(T), 2))
    if "why" in T and "why_p" in M:
        pass
    rows = []
    for _, r in both.iterrows():
        rows.append(dict(date=str(r["date"]), real=(int(r["entry_m"]), int(r["exit_m"]), round(float(r["usd_r"]), 0)),
                         proxy=(int(r["eb"]), int(r["xb"]), round(float(r["usd_now"]), 0))))
    rows.sort(key=lambda x: -abs(x["real"][2] - x["proxy"][2]))
    out["largest_differences"] = rows[:8]
    return out


def main(argv=None):
    a = argv or []
    if a and a[0] == "proxy":
        T, days, src = load(None)
    else:
        path = Path(a[0]) if a else None
        if path is None:
            c = sorted(ROOT.glob("realmnq_trades_mnq_1m_topstep.csv")) or sorted(ROOT.glob("realmnq_trades_*.csv"))
            path = c[0] if c else None
        if path is None or not path.exists():
            sys.exit("no real-MNQ trade log: run  python -m qt.topstep real-backtest  first")
        T, days, src = load(path)
    res = dict(source=src, sessions=len(days), first=str(days[0]), last=str(days[-1]), trades=len(T),
               verify=dict(total_usd_1mnq=round(float(T["usd"].sum()), 0), trades=len(T),
                           worst_day_1mnq=round(float(T.groupby("date")["usd"].sum().min()), 0)))
    res["from_first_session"] = [run_eval(T, days, 0, s) for s in SIZES]
    if src.startswith("proxy"):
        res["every_start"] = every_start(T, days)
    else:
        res["every_start_within_data"] = every_start(T, days, horizon=len(days), keep_incomplete=True)
        try:
            res["real_vs_proxy"] = compare_proxy(T)
        except Exception as ex:  # noqa: BLE001
            res["real_vs_proxy"] = f"{type(ex).__name__}: {ex}"
    out = (ROOT if not src.startswith("proxy") else REPO / "data" / "topstep" / "replay")
    out.mkdir(parents=True, exist_ok=True)
    name = "replay_real.json" if not src.startswith("proxy") else "replay_proxy.json"
    (out / name).write_text(json.dumps(res, indent=1, default=str))
    print(f"source {src}: {res['sessions']} sessions {res['first']}..{res['last']}, {res['trades']} trades; "
          f"1 MNQ total ${res['verify']['total_usd_1mnq']:,.0f}, worst day ${res['verify']['worst_day_1mnq']:,.0f}")
    print("size  result     when                              days  net$    maxDD  lowbuf worst  best   PF   win   RR   cons  reason")
    for r in res["from_first_session"]:
        print(f"{str(r['size']):>8} {r['status']:<10} {str(r['when'] or '-'):<34} {r['trading_days']:>4} {r['net_profit']:>7,.0f} "
              f"{r['max_drawdown']:>6,.0f} {r['lowest_buffer_to_mll'] or 0:>6,.0f} {r['worst_day'] or 0:>6,.0f} "
              f"{r['best_day'] or 0:>6,.0f} {r['profit_factor'] or 0:>4} {r['win_rate']:>5} {r['reward_risk'] or 0:>4} "
              f"{r['consistency'] or 0:>5}  {r['reason'][:60]}")
    es = res.get("every_start") or res.get("every_start_within_data")
    print("every start date: size pass% fail% median-days within 2/5/10/20 days")
    for k, o in es.items():
        print(f"  {k:>8} {o['pass_rate']} {o['fail_rate']} {o['median_days_to_pass']} "
              f"{o['pass_within_2d']}/{o['pass_within_5d']}/{o['pass_within_10d']}/{o['pass_within_20d']}  (n={o['attempts']})")
    if isinstance(res.get("real_vs_proxy"), dict):
        c = res["real_vs_proxy"]
        print("real vs proxy:", json.dumps({k: v for k, v in c.items() if k != "largest_differences"}))
    print(f"saved {out / name}")


if __name__ == "__main__":
    main(sys.argv[1:])
