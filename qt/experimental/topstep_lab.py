"""EXPERIMENTAL improvement loop for the Topstep 50K brief (Dec 6 2026). The frozen champion is never modified:
variants are run through qt.master.engine (whose default reproduces the champion exactly) with changed settings.

    python -m qt.experimental.topstep_lab     -> data/topstep/lab/{variants.csv, journal.json}

Protocol (fixed before any result was looked at in this run):
  * Each variant -> one P&L row per session at 1 MNQ in today's MNQ $ (QQQ move scaled to today's price, $1.24/side
    round trip per leg, champion half-spread + 1 tick stop slippage).
  * Scored on attempts STARTED 2017-2022 (DEV) only: 50K Combine pass rate with the pre-registered plan (3 MNQ, day
    stop $1,350, 1 MNQ after 2 losing days, 1 MNQ within $1,000 of target, firm DLL $1,000), median days to pass, funded
    1 MNQ Standard ($2,500 cushion) payouts/yr, plus PF and Sharpe.
  * ACCEPT only if, on DEV, the Combine pass rate improves by >= 5 points AND funded net/yr does not fall AND a
    stationary block bootstrap (10,000 resamples of 20-day blocks of the DEV daily difference) puts P(improvement in mean
    daily $ > 0) >= 0.90. 2023-26 (CONF) is then reported as confirmation (already seen in earlier studies, so NOT a
    holdout). The only untouched holdout is forward data from 7 Dec 2026 on (pre-registered rules apply).
  * Cost stress: x2 slippage/commission for every accepted variant.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from qt.master import engine as E
from qt.topstep import sim
from qt.topstep.study import PLAN

OUT = Path("data/topstep/lab")
DEV, CONF = ("2017-01-01", "2022-12-31"), ("2023-01-01", "2026-12-31")
EVAL = dict(n=3, dps=1350, firm_dll=1000, consec_L=2, consec_mult=0.5, near_x=1000, near_n=1)
FUND = dict(n=1, firm_dll=1000)
HZ = 260

# name -> (engine filter codes, param overrides, rationale)
VARIANTS = {
    "champion": ((), {}, "frozen baseline (stop 2 sigma-widths, target 3 = 1:1.5)"),
    "rr_1to1": ((), dict(tgt_k=2.0), "R:R 1:1"),
    "rr_1to1.25": ((), dict(tgt_k=2.5), "R:R 1:1.25"),
    "rr_1to2": ((), dict(tgt_k=4.0), "R:R 1:2"),
    "rr_1to2.5": ((), dict(tgt_k=5.0), "R:R 1:2.5"),
    "rr_1to3": ((), dict(tgt_k=6.0), "R:R 1:3"),
    "rr_dynamic_no_target": ((), dict(tgt_k=0.0), "dynamic R:R: no fixed target, exit on the noise-area signal/close"),
    "stop_tight_1.5": ((), dict(stop_k=1.5, tgt_k=2.25), "tighter stop, same 1:1.5"),
    "stop_wide_3": ((), dict(stop_k=3.0, tgt_k=4.5), "wider stop, same 1:1.5"),
    "breakeven_1w": ((), dict(be_k=1.0), "break-even protection after +1 width"),
    "trail_2w": ((), dict(trail_k=2.0), "trailing stop 2 widths"),
    "trail_1.5w_no_target": ((), dict(trail_k=1.5, tgt_k=0.0), "trailing stop, no target"),
    "time_exit_15h": ((), dict(tex=330), "flat by 15:00 ET"),
    "no_entry_before_1030": ((), dict(first=59), "skip the first hour (NY open)"),
    "no_entry_after_14h": ((), dict(last=269), "NY morning/midday only"),
    "open_only_before_12h": ((), dict(last=149), "NY open session only (entries 10:00-12:00)"),
    "breakout_strength": ((), dict(min_ex=0.25), "price-action confirmation: close beyond band by 0.25 width"),
    "skip_fomc": (("F1",), {}, "skip FOMC days"),
    "skip_cpi_nfp": (("F2",), {}, "skip CPI/payroll days"),
    "skip_low_vol": (("F3",), {}, "skip bottom-third volatility regime"),
    "skip_extreme_vol": (("F4",), {}, "skip top-10% volatility regime"),
    "skip_gap_1pct": (("F5",), {}, "skip opening gaps > 1%"),
    "trend_align_20d": (("F6",), {}, "trade only with the 20-day trend"),
    "rel_strength": (("F7",), {}, "Nasdaq-vs-S&P strength confirmation"),
}


def daily(flt, over, cost=1.0) -> pd.DataFrame:
    D = E.data("QQQ")
    p = E.params(flt)
    p.update(over)
    allow = E.masks(D, flt)
    rsr = E.rel_strength("QQQ", "SPY") if p["rs"] else np.zeros((1, 1))
    _, mult, hs, tick = E.INST["QQQ"]
    r = E.kernel(D["o"], D["h"], D["l"], D["c"], D["v"], D["tp"], D["sig"], D["prev_close"], D["ok"], allow, rsr,
                 p["stop_k"], p["tgt_k"], p["be_k"], p["trail_k"], p["first"], p["last"], p["tex"], p["min_ex"],
                 p["rs"], 0, 0, hs * cost, tick * cost)
    ok = D["ok"]
    today = float(D["c"][ok][-1, 389])
    scale = today / D["o"][:, 0]                         # a QQQ point then = scale points today
    legs = r[3]
    usd = r[0] * mult * scale - E.COMM * cost * legs
    worst = np.minimum(r[1], r[0]) * mult * scale - E.COMM * cost * legs
    S = pd.DataFrame(dict(date=pd.to_datetime(pd.Series(D["days"])), usd=usd, worst=worst, legs=legs))
    return S[ok].reset_index(drop=True)


def topstep(S: pd.DataFrame) -> dict:
    T = S[S.legs > 0]
    X = pd.DataFrame(dict(date=T.date.dt.date, pnl=T.usd, mae=T.worst, risk=np.abs(T.worst).clip(lower=50)))
    H = sim.prepare(X, list(S.date.dt.date))
    return _sims(H)


def _sims(H) -> dict:
    d = pd.to_datetime(pd.Series(H["dates"]))
    pe, pf = sim.policy(**EVAL), sim.policy(**FUND)
    out = {}
    for lab, (a, b) in (("DEV", DEV), ("CONF", CONF)):
        idx = np.nonzero(((d >= a) & (d <= b)).to_numpy())[0]
        R, P, A = [], [], []
        pay = np.zeros(250)
        for s in idx:
            st, u, _, _ = sim.eval_run(pe, int(s), HZ, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["target"],
                                       PLAN["mdd"], PLAN["cons"], PLAN["min_days"], H["ncap"])
            if st != 2:
                R.append((st, u))
            pay[:] = 0
            br, _ = sim.funded_run(pf, int(s), 250, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["mdd"], 0, 4000.0,
                                   2500.0, pay, H["ncap"])
            if br != -2:
                P.append(pay.sum())
                A.append(br < 0 or br >= 120)
        R = np.array(R)
        ps = R[:, 0] == 1
        out[lab] = dict(pass_rate=round(float(ps.mean()), 3), n=len(R),
                        median_days=float(np.median(R[ps, 1])) if ps.any() else None,
                        within10=round(float(((R[:, 1] <= 10) & ps).mean()), 3),
                        funded_net_yr=round(float(np.mean(P)), 0), alive120=round(float(np.mean(A)), 3))
    return out


def stats(S, a, b):
    x = S[(S.date >= a) & (S.date <= b)]
    u = x.usd
    gw, gl = u[u > 0].sum(), -u[u < 0].sum()
    t = x[x.legs > 0].usd
    return dict(mean_day=round(float(u.mean()), 2), sharpe=round(float(u.mean() / u.std() * np.sqrt(252)), 2),
                pf=round(float(gw / gl), 2) if gl else None, win=round(float((t > 0).mean()), 3),
                worst_day=round(float(u.min()), 0), days_traded=round(float((x.legs > 0).mean()), 3))


def boot_p(diff: np.ndarray, B=10000, block=20, seed=7) -> float:
    rng = np.random.default_rng(seed)
    n = len(diff)
    k = int(np.ceil(n / block))
    starts = rng.integers(0, n - block, size=(B, k))
    idx = (starts[:, :, None] + np.arange(block)).reshape(B, -1)[:, :n]
    return round(float((diff[idx].mean(1) > 0).mean()), 3)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base = daily((), {})
    rows, journal = [], []
    for name, (flt, over, why) in VARIANTS.items():
        S = base if name == "champion" else daily(flt, over)
        r = dict(variant=name, rationale=why)
        for lab, (a, b) in (("DEV", DEV), ("CONF", CONF)):
            for k, v in stats(S, a, b).items():
                r[f"{lab}_{k}"] = v
        ts = topstep(S)
        for lab in ("DEV", "CONF"):
            for k, v in ts[lab].items():
                r[f"{lab}_{k}"] = v
        m = ((S.date >= DEV[0]) & (S.date <= DEV[1])).to_numpy()
        r["DEV_p_better_mean"] = boot_p(S.usd.to_numpy()[m] - base.usd.to_numpy()[m]) if name != "champion" else None
        rows.append(r)
        print(name, {k: r[k] for k in ("DEV_pass_rate", "DEV_median_days", "DEV_funded_net_yr", "DEV_pf", "CONF_pass_rate",
                                         "CONF_funded_net_yr", "CONF_pf")}, flush=True)
    V = pd.DataFrame(rows)
    b = V.iloc[0]
    for i, r in V.iterrows():
        if r.variant == "champion":
            continue
        acc = (r.DEV_pass_rate >= b.DEV_pass_rate + 0.05 and r.DEV_funded_net_yr >= b.DEV_funded_net_yr
               and (r.DEV_p_better_mean or 0) >= 0.90)
        V.loc[i, "accepted"] = bool(acc)
        journal.append(dict(variant=r.variant, rationale=r.rationale,
                            dev=dict(pass_rate=r.DEV_pass_rate, median_days=r.DEV_median_days, funded=r.DEV_funded_net_yr,
                                     pf=r.DEV_pf, p_better=r.DEV_p_better_mean),
                            conf=dict(pass_rate=r.CONF_pass_rate, funded=r.CONF_funded_net_yr, pf=r.CONF_pf),
                            decision="ACCEPT (candidate, shadow only)" if acc else "REJECT"))
    acc = V[V.accepted == True]  # noqa: E712
    stress = {}
    for name in ["champion"] + list(acc.variant):
        flt, over, _ = VARIANTS[name]
        S2 = daily(flt, over, cost=2.0)
        stress[name] = dict(DEV=stats(S2, *DEV), CONF=stats(S2, *CONF), topstep=topstep(S2))
    V.to_csv(OUT / "variants.csv", index=False)
    (OUT / "journal.json").write_text(json.dumps(dict(protocol=__doc__, journal=journal, cost_x2=stress), indent=1,
                                                 default=str))
    print(V[["variant", "DEV_pass_rate", "DEV_median_days", "DEV_funded_net_yr", "DEV_pf", "DEV_p_better_mean",
             "CONF_pass_rate", "CONF_median_days", "CONF_funded_net_yr", "CONF_pf", "accepted"]].to_string(index=False))


if __name__ == "__main__":
    main()


def topstep_trades(T: pd.DataFrame) -> dict:
    """Same sims on a trade-level log (date, pnl, mae, risk, entry_min), trades in entry order within a day."""
    S = pd.DataFrame(dict(date=pd.to_datetime(sorted(set(E.data("QQQ")["days"])))))
    H = sim.prepare(T, list(S.date.dt.date))
    return _sims(H)


def orb_combo():
    """Noise champion alone, ORB alone, and both on one account (trades interleaved by entry time; overlapping
    positions are treated one after the other, which understates the combined open loss: optimistic for the combo)."""
    def load(p):
        X = pd.read_csv(p)
        return pd.DataFrame(dict(date=pd.to_datetime(X["date"]).dt.date, pnl=X["usd_now"], mae=X["mae_usd_now"],
                                 risk=X["risk_usd_now"], entry_min=X["entry_min"], usd=X["usd_now"]))
    A, B = load("data/mb/trades_A_noise.csv"), load("data/mb/trades_B_orb.csv")
    out = {}
    for name, T in (("noise", A), ("orb", B), ("noise+orb", pd.concat([A, B]))):
        d = T.assign(date=pd.to_datetime(T["date"])).groupby("date")["usd"].sum()
        S = pd.DataFrame(dict(date=pd.to_datetime(sorted(set(E.data("QQQ")["days"])))))
        S["usd"] = S["date"].map(d).fillna(0.0).to_numpy()
        S["legs"] = S["date"].map(T.assign(date=pd.to_datetime(T["date"])).groupby("date").size()).fillna(0).to_numpy()
        out[name] = dict(DEV=stats(S, *DEV), CONF=stats(S, *CONF), topstep=topstep_trades(T))
        print(name, out[name]["topstep"], out[name]["DEV"]["pf"], out[name]["CONF"]["pf"], flush=True)
    (OUT / "orb_combo.json").write_text(json.dumps(out, indent=1, default=str))
    return out
