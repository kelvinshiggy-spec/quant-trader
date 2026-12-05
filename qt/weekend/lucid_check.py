"""Independent re-implementation of the LucidFlex 150K challenge + funded simulation (written from the rules in
LUCID_FINDINGS.md, not from qt/core/propsim.py), to check the Lucid thread's 61-64% pass / ~$2,500 EV numbers.

Rules modelled (LucidFlex 150K, read 2026-12-05 by the Lucid thread):
  evaluation: target +$9,000; max loss $4,500 end-of-day trailing, breached in real time (open P&L via each trade's
  worst excursion), floor locks at start + $100 once the EOD balance has reached start + $4,600; best day <= 40% of
  total profit at the moment of passing (otherwise keep trading); no minimum days; 250 sessions then give up.
  funded: same max loss and lock; a payout needs 5 days of >= $250 since the last payout; amount = min(50% of profit,
  $3,000), min $500, and (frozen payout policy) only what keeps $4,500 above the post-payout floor of start + $100;
  trader keeps 90%; after 5 payouts the account moves to live (counted as survived); 250 sessions horizon.
  price $379 per attempt (third-party, unverified). Flat by 4:45 PM ET is always satisfied (bot is flat by 16:00).

Scalings of the 2016-2026 QQQ-proxy trade log (all clearly hypothetical):
  raw     1 MNQ, P&L in the dollars of the day (QQQ points x $82)
  price   1 MNQ at today's price level: each trade x (QQQ price on 2026-12-04 / QQQ price at that trade)
  sigma   frozen sizing idea: each day x ($646 / trailing 20-session std of daily P&L, prior days only)

  python -m qt.weekend.lucid_check TRADES.csv
"""
from __future__ import annotations
import json, sys
import numpy as np
import pandas as pd

TARGET, MDD, LOCK, CONS, HORIZON, PRICE = 9000.0, 4500.0, 100.0, 0.40, 250, 379.0
WIN_DAYS, WIN_USD, PAY_PCT, PAY_CAP, PAY_MIN, SPLIT, MAX_PAYOUTS = 5, 250.0, 0.5, 3000.0, 500.0, 0.9, 5


def daily_paths(T: pd.DataFrame, sessions: pd.DatetimeIndex, scale: pd.Series):
    """Per session: list of (pnl, mae) trade tuples, scaled."""
    T = T.copy()
    T["k"] = scale.reindex(pd.to_datetime(T["date"])).to_numpy()
    T["p"] = T["pnl_usd"] * T["k"]
    T["m"] = np.minimum(T["mae_usd"] * T["k"], T["p"].clip(upper=0))
    by = {d: list(zip(g.p, g.m)) for d, g in T.groupby(pd.to_datetime(T["date"]))}
    return [by.get(d, []) for d in sessions]


def evaluation(days, s):
    bal = peak = best = 0.0
    floor = -MDD
    for k in range(HORIZON):
        i = s + k
        if i >= len(days):
            return "data_end", i
        day = 0.0
        for p, m in days[i]:
            if bal + m <= floor:              # open loss touches the trailing floor
                return "fail", i
            bal += p; day += p
            if bal <= floor:
                return "fail", i
        best = max(best, day)
        if bal >= TARGET and best <= CONS * bal:
            return "pass", i
        peak = max(peak, bal)
        floor = min(peak - MDD, LOCK) if peak - MDD < LOCK else LOCK
    return "timeout", s + HORIZON


def funded(days, s):
    bal = peak = 0.0
    floor = -MDD
    paid, n_pay, wins = 0.0, 0, 0
    alive120 = True
    for k in range(HORIZON):
        i = s + k
        if i >= len(days):
            return dict(paid=paid, payouts=n_pay, survived_120=None if k < 120 else alive120, end="data_end")
        day = 0.0
        for p, m in days[i]:
            if bal + m <= floor:
                return dict(paid=paid, payouts=n_pay, survived_120=False if k < 120 else alive120, end="breach")
            bal += p; day += p
        if bal <= floor:
            return dict(paid=paid, payouts=n_pay, survived_120=False if k < 120 else alive120, end="breach")
        wins += day >= WIN_USD
        peak = max(peak, bal)
        floor = LOCK if peak - MDD >= LOCK else peak - MDD
        if wins >= WIN_DAYS and bal > 0:
            amt = min(PAY_PCT * bal, PAY_CAP, bal - LOCK - MDD)
            if amt >= PAY_MIN:
                bal -= amt; paid += SPLIT * amt; n_pay += 1; wins = 0
                floor, peak = LOCK, bal       # max loss moves to start + $100 after a payout
                if n_pay >= MAX_PAYOUTS:
                    return dict(paid=paid, payouts=n_pay, survived_120=True, end="moved_live")
    return dict(paid=paid, payouts=n_pay, survived_120=True, end="horizon")


def run(days, starts):
    ev = [evaluation(days, s) for s in starts]
    scored = [(s, r, i) for s, (r, i) in zip(starts, ev) if r != "data_end"]
    n = len(scored)
    pas = [(s, i) for s, r, i in scored if r == "pass"]
    F = [funded(days, i + 1) for s, i in pas]
    surv = [f["survived_120"] for f in F if f["survived_120"] is not None]
    pay = float(np.mean([f["paid"] for f in F])) if F else 0.0
    pr = len(pas) / n if n else float("nan")
    return dict(starts=n, pass_rate=round(pr, 4), fail_rate=round(sum(r == "fail" for _, r, _ in scored) / n, 4),
                timeout_rate=round(sum(r == "timeout" for _, r, _ in scored) / n, 4),
                median_days_to_pass=float(np.median([i - s + 1 for s, i in pas])) if pas else None,
                funded_survival_120=round(float(np.mean(surv)), 4) if surv else None,
                payout_per_funded_after_split=round(pay, 0), ev_per_attempt=round(pr * pay - PRICE, 0))


def main(path):
    T = pd.read_csv(path)
    T["date"] = pd.to_datetime(T["date"])
    # every full RTH session in the data span counts as a day (no-trade days included)
    sess = pd.bdate_range(T["date"].min(), T["date"].max())
    sess = sess[sess.isin(pd.DatetimeIndex(_sessions()))] if _sessions() is not None else sess
    d = T.groupby("date")["pnl_usd"].sum().reindex(sess, fill_value=0.0)
    out = {}
    px_now = float(T.sort_values("date")["entry"].iloc[-1])
    scal = {
        "raw": pd.Series(1.0, index=sess),
        "price": (px_now / T.groupby("date")["entry"].first()).reindex(sess).ffill().bfill(),
        "sigma": (646.0 / d.rolling(20, min_periods=20).std().shift(1)).reindex(sess).bfill(),
        # same idea, trailing std over the last 20 days WITH a trade (what the frozen sizing rule measures)
        "sigma_tradedays": (646.0 / d[d != 0].rolling(20, min_periods=20).std().shift(1)).reindex(sess).ffill().bfill(),
    }
    only = [a for a in sys.argv[3:]]
    if only:
        scal = {k: v for k, v in scal.items() if k in only}
    starts_from = pd.Timestamp("2017-01-01")
    for name, k in scal.items():
        days = daily_paths(T, sess, k)
        st = [i for i, x in enumerate(sess) if x >= starts_from and x <= pd.Timestamp("2026-12-01")]
        r = run(days, st)
        r["starts_2023_plus"] = run(days, [i for i in st if sess[i] >= pd.Timestamp("2023-01-01")])["pass_rate"]
        # random-direction baseline: same trade times and sizes, coin-flip side (cost paid either way)
        rng = np.random.default_rng(7)
        cost = 2 * 0.125 / 41 * 82 + 1.24
        rp = []
        for _ in range(30):
            flip = rng.random(len(T)) < 0.5
            R = T.copy()
            gross = R["pnl_usd"] + cost
            R["pnl_usd"] = np.where(flip, -gross - cost, R["pnl_usd"])
            R["mae_usd"] = np.where(flip, -(R["mfe_usd"] + cost) - cost, R["mae_usd"])
            rp.append(run(daily_paths(R, sess, k), st)["pass_rate"])
        r["random_direction_pass_mean"] = round(float(np.mean(rp)), 4)
        r["random_direction_pass_p95"] = round(float(np.percentile(rp, 95)), 4)
        # 20-session block bootstrap of whole days (keeps volatility clustering)
        B = []
        for b in range(60):
            idx = []
            while len(idx) < len(days):
                j = rng.integers(0, len(days) - 20)
                idx += list(range(j, j + 20))
            dd = [days[j] for j in idx[:len(days)]]
            B.append(run(dd, st[::5])["pass_rate"])
        r["bootstrap_pass_90ci"] = [round(float(np.percentile(B, 5)), 3), round(float(np.percentile(B, 95)), 3)]
        r["mean_day_usd"] = round(float(sum(sum(p for p, _ in x) for x in days) / len(days)), 2)
        r["sd_day_usd"] = round(float(np.std([sum(p for p, _ in x) for x in days])), 1)
        out[name] = r
        print(name, json.dumps(r), flush=True)
    return out


def _sessions():
    """Full RTH sessions observed in the QQQ 1-minute download (no-trade days included)."""
    try:
        return pd.read_csv("data-local/weekend/results/qqq_sessions.csv")["date"].pipe(pd.to_datetime)
    except FileNotFoundError:
        return None


if __name__ == "__main__":
    res = main(sys.argv[1])
    json.dump(res, open(sys.argv[2] if len(sys.argv) > 2 else "lucid_check.json", "w"), indent=1)
