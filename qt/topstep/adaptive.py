"""Topstep 50K follow-up study (Dec 6 2026, Kelvin's 10-point brief). Noise champion entries/exits unchanged; only the
risk layer (how many MNQ, 0-3, on which day) is studied.

  why_size()   item 3: why 1 MNQ passes more often than 3 MNQ (barrier maths + zero-edge control + time/cost)
  features()   pre-open features per session (QQQ daily from Alpaca SIP + the champion's own prior results)
  regimes()    item 6: champion P&L by regime bucket, buckets fixed on 2017-22, avoid-rules chosen on 2017-22 only
  search()     items 4-5: adaptive 1-3 MNQ sizing x regime caps, scored on a joint objective (one account slot for a
               year: Combine fees + API, pass speed, funded survival, payouts) on 2017-22 starts; 2023-26 reported once

python -m qt.topstep.adaptive     -> data/topstep/adaptive/*.json|csv

Selection uses attempts started 2017-2022 only (DEV). 2023-26 (CONF) was already looked at on Dec 6 for other
questions, so it is confirmation, not a holdout. Genuinely unseen data = real MNQ bars (qt/topstep/realmnq.py, never
used for any choice) and the forward Practice run, both judged by the pre-registered rules in preregistration.json."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from . import sim
from .study import CONF, DEV, PLAN, load

OUT = Path("data/topstep/adaptive")
MONTHLY, API, HZ = 85.0, 14.5, 260
FUND_CUSHION, FUND_CAP = 2500.0, 4000.0
BASE_EVAL = dict(n=3, dps=1350, firm_dll=1000, consec_L=2, consec_mult=0.5)   # the Dec 6 pick
BASE_FUND = dict(n=1, firm_dll=1000)


# ----------------------------------------------------------------------------------------------- daily P&L, features
def daily(H, haircut=1.0):
    """Champion P&L per 1 MNQ per session (0 on sessions without trades)."""
    p = np.add.reduceat(np.r_[H["pnl"], 0.0], H["ptr"][:-1]) if len(H["pnl"]) else np.zeros(len(H["dates"]))
    cnt = np.diff(H["ptr"])
    p = np.where(cnt > 0, p, 0.0)
    return pd.Series(p * haircut, index=pd.to_datetime(pd.Series(H["dates"])))


def features(H) -> pd.DataFrame:
    """Everything is known before the session's first decision (10:00 ET): prior-day QQQ data, today's open gap,
    and the champion's results up to the prior session."""
    q = pd.read_csv("data/topstep/qqq_daily.csv", parse_dates=["date"]).set_index("date").sort_index()
    c = q["c"]
    ret = c.pct_change()
    tr = pd.concat([q["h"] - q["l"], (q["h"] - c.shift()).abs(), (q["l"] - c.shift()).abs()], axis=1).max(1)
    f = pd.DataFrame(index=q.index)
    rv20 = ret.rolling(20).std()
    f["rv20"] = rv20.shift(1) * math.sqrt(252)
    f["rv_pct"] = rv20.rolling(252, min_periods=200).rank(pct=True).shift(1)
    f["atr_ratio"] = (tr.rolling(14).mean() / tr.rolling(100).mean()).shift(1)
    f["er20"] = (c.diff(20).abs() / c.diff().abs().rolling(20).sum()).shift(1)
    f["trend50"] = (c / c.rolling(50).mean() - 1).shift(1)
    f["trend200"] = (c / c.rolling(200).mean() - 1).shift(1)
    f["dd52"] = (c / c.rolling(252, min_periods=100).max() - 1).shift(1)
    f["gap"] = (q["o"] / c.shift() - 1).abs()
    d = daily(H)
    f = f.reindex(d.index)
    eq = d.cumsum()
    f["h20"] = d.rolling(20).sum().shift(1)
    f["h60"] = d.rolling(60).sum().shift(1)
    f["h120"] = d.rolling(120).sum().shift(1)
    f["sig20"] = d.rolling(20).std().shift(1)
    f["sig60"] = d.rolling(60).std().shift(1)
    f["cdd"] = (eq - eq.cummax()).shift(1)          # champion drawdown from its equity high, per MNQ
    f["pnl"] = d.values
    return f


def masks(idx):
    i = pd.to_datetime(pd.Series(idx))
    return ((i >= DEV[0]) & (i <= DEV[1])).to_numpy(), (i >= CONF[0]).to_numpy(), (i.dt.year == 2025).to_numpy()


# ------------------------------------------------------------------------------------------------------ item 3
def gamblers_ruin(mu, sd, up, down):
    """P(hit +up before -down) for drift mu, sd per step (Brownian approximation, fixed barriers)."""
    if abs(mu) < 1e-12:
        return down / (up + down)
    k = 2 * mu / sd ** 2
    return (1 - math.exp(-k * down)) / (1 - math.exp(-k * (up + down)))


def why_size(H):
    d = daily(H)
    dv, cf, _ = masks(d.index)
    out = {"daily_per_mnq": {}}
    for lab, m in (("DEV", dv), ("CONF", cf)):
        x = d[m]
        out["daily_per_mnq"][lab] = dict(mean=round(float(x.mean()), 1), sd=round(float(x.std()), 1),
                                         sharpe_daily=round(float(x.mean() / x.std()), 4))
    mu, sd = float(d[cf].mean()), float(d[cf].std())
    rows = []
    zero = dict(H)
    zero["pnl"] = H["pnl"] - H["pnl"].mean()            # same trades, edge removed (control)
    for n in (1, 2, 3, 4, 6):
        for lab, HH in (("champion", H), ("zero-edge control", zero)):
            p = sim.policy(n=n, firm_dll=1000)
            from .study import eval_stats, run_eval, split
            R = run_eval(HH, p, horizon=500)
            a, b = split(R)
            sb = eval_stats(b)
            u = b["used"].to_numpy()
            rows.append(dict(n=n, trades=lab, pass_conf=sb["pass_rate"], fail_conf=sb["fail_rate"],
                             pass_dev=eval_stats(a)["pass_rate"], median_days_pass=sb["median_days"],
                             mean_sessions_per_attempt=round(float(u.mean()), 1),
                             sessions_per_pass=sb["sessions_per_pass"], fee_per_pass=sb["eval_cost_per_pass"],
                             in_20=sb["in_20"], in_60=round(float(((b["st"] == 1) & (b["used"] <= 60)).mean()), 3),
                             analytic=round(gamblers_ruin(n * mu if lab == "champion" else 0.0, n * sd, 3000, 2000), 3),
                             edge_to_barrier=round(n * mu * 2000 / (n * sd) ** 2, 3) if lab == "champion" else 0.0))
    out["table"] = rows
    out["explanation"] = (
        "Topstep's barriers are fixed dollars ($3,000 up, $2,000 trailing down). With n contracts the daily drift is "
        "n*mu but the daily swing is n*sd, so the edge measured against the barrier (2*mu*n*$2,000/(n*sd)^2) shrinks "
        "as 1/n. At 1 MNQ the barrier is ~5 daily standard deviations away and the small edge has time to compound "
        "before noise reaches it; at 3 MNQ it is ~1.8 sd away and the outcome is mostly decided by luck, so the pass "
        "rate falls toward the zero-edge coin flip (~40% = 2,000/5,000). 1 MNQ pays for it in time: median ~85 "
        "trading days and more months of fees per pass.")
    return out


# ------------------------------------------------------------------------------------------------------ item 6
FEATS = ["rv_pct", "rv20", "atr_ratio", "er20", "trend50", "trend200", "dd52", "gap", "h20", "h60", "h120", "cdd"]


def regimes(F):
    dv, cf, y25 = masks(F.index)
    rows = []
    for k in FEATS:
        x = F[k]
        q = x[dv].quantile([1 / 3, 2 / 3]).to_numpy()          # buckets fixed on DEV
        b = np.where(x.isna(), -1, np.where(x <= q[0], 0, np.where(x <= q[1], 1, 2)))
        for j in range(3):
            r = {"feature": k, "bucket": ["low", "mid", "high"][j], "lo": None if j == 0 else round(float(q[j - 1]), 4),
                 "hi": None if j == 2 else round(float(q[j]), 4)}
            for lab, m in (("dev", dv), ("conf", cf), ("y2025", y25)):
                s = F["pnl"][m & (b == j)]
                r[f"{lab}_days"] = int(len(s))
                r[f"{lab}_mean"] = round(float(s.mean()), 1) if len(s) else None
                r[f"{lab}_t"] = round(float(s.mean() / s.std() * math.sqrt(len(s))), 2) if len(s) > 5 and s.std() > 0 else None
            r["y2025_share"] = round(float((m := (y25 & (b == j))).sum() / max(y25.sum(), 1)), 3)
            rows.append(r)
    T = pd.DataFrame(rows)
    # pre-declared DEV rule: avoid a bucket when its DEV mean is below 0 with t <= -1.0, or below 30% of the DEV
    # average day with t <= 0.5 (weak); CONF/2025 are only reported
    avg = float(F["pnl"][dv].mean())
    T["dev_flag"] = np.where((T["dev_mean"] < 0) & (T["dev_t"] <= -1.0), "avoid",
                             np.where((T["dev_mean"] < 0.3 * avg) & (T["dev_t"] <= 0.5), "weak", ""))
    return T, avg


def year_table(F):
    d = F["pnl"]
    g = d.groupby(d.index.year)
    out = pd.DataFrame(dict(sum=g.sum().round(0), mean=g.mean().round(1), sd=g.std().round(0),
                            worst_60d=d.rolling(60).sum().groupby(d.index.year).min().round(0)))
    for k in ("rv_pct", "er20", "atr_ratio", "trend50"):
        out[k] = F[k].groupby(F.index.year).mean().round(3)
    return out


# ----------------------------------------------------------------------------------------------- items 4 + 5 search
def cap_rule(F, rule) -> np.ndarray:
    """Per-session contract cap from pre-open features. rule: dict(kind, ...). -1 = no cap."""
    n = len(F)
    cap = np.full(n, -1.0)
    kind = rule.get("kind", "none")
    if kind == "none":
        return cap
    if kind in ("vol", "vol+avoid", "vol+health"):
        s = F["sig20"].to_numpy()
        v = np.floor(rule["K"] / np.where(np.isfinite(s) & (s > 0), s, 1e9))
        cap = np.clip(v, 1, 3)
        cap[~np.isfinite(s)] = 1
    if kind in ("avoid", "vol+avoid"):
        for feat, lo, hi, to in rule["avoid"]:
            x = F[feat].to_numpy()
            m = np.isfinite(x) & (x > (lo if lo is not None else -np.inf)) & (x <= (hi if hi is not None else np.inf))
            cap = np.where(m, np.where(cap < 0, to, np.minimum(cap, to)), cap)
    if kind in ("health", "vol+health"):
        x = F[rule["feat"]].to_numpy()
        m = np.isfinite(x) & (x < rule["thr"])
        cap = np.where(m, np.where(cap < 0, rule["to"], np.minimum(cap, rule["to"])), cap)
    return cap


def precompute(H, pe, pf, cap_e, cap_f, hz=HZ):
    N = len(H["dates"])
    E = np.zeros((N, 2), int)
    Fb = np.full(N, -1)
    Fp = {}
    pay = np.zeros(hz)
    for s in range(N):
        st, u, _, _ = sim.eval_run(pe, s, hz, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["target"], PLAN["mdd"],
                                   PLAN["cons"], PLAN["min_days"], cap_e)
        E[s] = st, u
        pay[:] = 0
        b, _ = sim.funded_run(pf, s, hz, H["ptr"], H["pnl"], H["mae"], H["risk"], PLAN["mdd"], 0, FUND_CAP,
                              FUND_CUSHION, pay, cap_f)
        Fb[s] = b
        nz = np.nonzero(pay)[0]
        Fp[s] = list(zip(nz.tolist(), pay[nz].tolist()))
    return E, Fb, Fp


def score(H, E, Fb, Fp, idx, slots=1, stagger=0):
    from .lifecycle import programme, summarise
    rows = [programme(P, E, Fb, Fp, slots=slots, stagger=stagger) for P in idx]
    return summarise(rows)


def eval_funded_stats(E, Fb, Fp, idx, hz=HZ):
    st, u = E[idx, 0], E[idx, 1]
    ps = st == 1
    months = np.ceil(np.maximum(u, 1) / 21.0)
    pr = float(ps.mean())
    fb = Fb[idx]
    alive120 = float(((fb < 0) | (fb >= 120)).mean())
    first = np.mean([1.0 if Fp[s] and (Fb[s] < 0 or Fp[s][0][0] <= Fb[s]) else 0.0 for s in idx])
    paid = np.mean([sum(a for k, a in Fp[s] if Fb[s] < 0 or k <= Fb[s]) for s in idx])
    return dict(pass_rate=round(pr, 3), median_days=float(np.median(u[ps])) if ps.any() else None,
                in_10=round(float((ps & (u <= 10)).mean()), 3), in_20=round(float((ps & (u <= 20)).mean()), 3),
                in_30=round(float((ps & (u <= 30)).mean()), 3),
                fee_per_pass=round(float((months * MONTHLY).mean()) / pr) if pr else None,
                sessions_per_pass=round(float(u.mean()) / pr, 1) if pr else None,
                alive120=round(alive120, 3), first_payout=round(float(first), 3), funded_paid_year=round(float(paid)))


def wilson(p, n, z=1.645):
    if n <= 0:
        return (None, None)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return round(c - h, 3), round(c + h, 3)


def candidates(avoid_rules):
    ev = []
    for n in (1, 2, 3):
        for dps in ((0, 450 * n) if n > 1 else (0,)):
            for cl in ((0, 2) if n > 1 else (0,)):
                ev.append(dict(n=n, dps=dps, firm_dll=1000, consec_L=cl, consec_mult=0.5 if cl else 1.0))
    ev.append(dict(BASE_EVAL))
    ev.append(dict(n=3, dps=1350, firm_dll=1000, consec_L=2, consec_mult=0.5, near_x=1000, near_n=1))
    ev.append(dict(mode="dd", f=0.5, max_n=3, firm_dll=1000, dps=1350))
    ev.append(dict(mode="dd", f=0.35, max_n=3, firm_dll=1000, dps=1350))
    ev.append(dict(mode="target", D=1000, max_n=3, firm_dll=1000, dps=1350))
    ev.append(dict(mode="risk", R=1200, max_n=3, firm_dll=1000, dps=1350))
    ev.append(dict(mode="risk", R=900, max_n=3, firm_dll=1000, dps=1350))
    caps = [dict(kind="none")]
    for K in (500, 700, 900, 1100, 1300):
        caps.append(dict(kind="vol", K=K))
    for feat, thr in (("h60", 0.0), ("h120", 0.0), ("cdd", -2000.0), ("cdd", -3000.0)):
        caps.append(dict(kind="health", feat=feat, thr=thr, to=1))
    if avoid_rules:
        caps.append(dict(kind="avoid", avoid=[(f, lo, hi, 1) for f, lo, hi in avoid_rules]))
        caps.append(dict(kind="avoid", avoid=[(f, lo, hi, 0) for f, lo, hi in avoid_rules]))
        caps.append(dict(kind="vol+avoid", K=900, avoid=[(f, lo, hi, 1) for f, lo, hi in avoid_rules]))
    fcaps = [dict(kind="none")]
    if avoid_rules:
        fcaps.append(dict(kind="avoid", avoid=[(f, lo, hi, 0) for f, lo, hi in avoid_rules]))
    fcaps.append(dict(kind="health", feat="h60", thr=0.0, to=0))
    return ev, caps, fcaps


def search(H, F, avoid_rules, haircut=1.0, log=print):
    D = H["dates"]
    dv, cf, _ = masks(D)
    ok = np.arange(len(D)) + HZ < len(D)
    idx_dev = np.where(dv & ok)[0]
    idx_conf = np.where(cf & (np.arange(len(D)) + 130 < len(D)))[0]
    ev, caps, fcaps = candidates(avoid_rules)
    rows = []
    for e in ev:
        pe = sim.policy(haircut=haircut, **e)
        for c in caps:
            ce = cap_rule(F, c)
            for fc in fcaps:
                pf = sim.policy(haircut=haircut, **BASE_FUND)
                cfu = cap_rule(F, fc)
                E, Fb, Fp = precompute(H, pe, pf, ce, cfu)
                sd = score(H, E, Fb, Fp, idx_dev)
                xd = eval_funded_stats(E, Fb, Fp, idx_dev)
                rows.append(dict(eval=json.dumps(e), cap=json.dumps(c), fcap=json.dumps(fc),
                                 **{f"dev_{k}": v for k, v in {**xd, **sd}.items()}))
        log(f"eval {e} done ({len(rows)})")
    T = pd.DataFrame(rows)
    return T, idx_dev, idx_conf


def pick(T):
    ok = (T["dev_pass_rate"] >= 0.50) & (T["dev_alive120"] >= 0.60)
    U = T[ok].copy() if ok.any() else T.copy()
    # joint objective on DEV: mean one-slot net per year; ties (within $100) -> lower P(loss) -> faster median pass
    U["obj"] = U["dev_net_mean"]
    U = U.sort_values(["obj", "dev_p_loss"], ascending=[False, True])
    return U


def report(H, F, row, idx_dev, idx_conf, haircut=1.0):
    e, c, fc = json.loads(row["eval"]), json.loads(row["cap"]), json.loads(row["fcap"])
    pe, pf = sim.policy(haircut=haircut, **e), sim.policy(haircut=haircut, **BASE_FUND)
    E, Fb, Fp = precompute(H, pe, pf, cap_rule(F, c), cap_rule(F, fc))
    D = H["dates"]
    y25 = np.where(pd.to_datetime(pd.Series(D)).dt.year.to_numpy() == 2025)[0]
    y25 = y25[y25 + 130 < len(D)]
    o = {}
    for lab, idx in (("DEV", idx_dev), ("CONF", idx_conf), ("2025 starts", y25)):
        x = eval_funded_stats(E, Fb, Fp, idx)
        neff = len(idx) / max(float(np.mean(E[idx, 1])), 1.0)
        x["pass_ci90"] = wilson(x["pass_rate"], neff)
        x["alive120_ci90"] = wilson(x["alive120"], len(idx) / 120.0)
        x["one_slot"] = score(H, E, Fb, Fp, idx[idx + HZ < len(D)]) if (idx + HZ < len(D)).any() else None
        x["five_slots_weekly"] = score(H, E, Fb, Fp, idx[idx + HZ < len(D)], slots=5, stagger=5) if (idx + HZ < len(D)).any() else None
        o[lab] = x
    return o


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    H = load("noise")
    F = features(H)
    w = why_size(H)
    (OUT / "why_size.json").write_text(json.dumps(w, indent=1))
    print(pd.DataFrame(w["table"]).to_string())
    T, avg = regimes(F)
    T.to_csv(OUT / "regimes.csv", index=False)
    yt = year_table(F)
    yt.to_csv(OUT / "years.csv")
    print(yt.to_string())
    flagged = T[T["dev_flag"] == "avoid"]
    print(T[T["dev_flag"] != ""].to_string())
    avoid = [(r.feature, r.lo, r.hi) for r in flagged.itertuples()]
    S, idx_dev, idx_conf = search(H, F, avoid)
    S.to_csv(OUT / "search.csv", index=False)
    P = pick(S)
    best = P.iloc[0]
    base = S[(S["eval"] == json.dumps(BASE_EVAL)) & (S["cap"] == json.dumps({"kind": "none"})) &
             (S["fcap"] == json.dumps({"kind": "none"}))].iloc[0]
    res = dict(dev_avg_day=avg, avoid_rules=avoid, chosen=dict(eval=json.loads(best["eval"]), cap=json.loads(best["cap"]),
                                                               fcap=json.loads(best["fcap"])),
               top10_dev=P.head(10)[["eval", "cap", "fcap", "dev_pass_rate", "dev_median_days", "dev_alive120",
                                     "dev_net_mean", "dev_p_loss"]].to_dict("records"),
               chosen_report=report(H, F, best, idx_dev, idx_conf),
               chosen_report_haircut=report(H, F, best, idx_dev, idx_conf, haircut=0.875),
               dec6_pick_report=report(H, F, base, idx_dev, idx_conf),
               dec6_pick_report_haircut=report(H, F, base, idx_dev, idx_conf, haircut=0.875))
    (OUT / "result.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res["chosen"], indent=1))
    print(json.dumps(res["chosen_report"], indent=1, default=float))


if __name__ == "__main__":
    main()


FAMILIES = {
    "fixed 1 MNQ": lambda e, c: e.get("n") == 1 and "mode" not in e and c["kind"] == "none",
    "fixed 2 MNQ (+day stop / loss-day cut)": lambda e, c: e.get("n") == 2 and "mode" not in e and c["kind"] == "none",
    "fixed 3 MNQ (+day stop / loss-day cut) = Dec 6 family": lambda e, c: e.get("n") == 3 and "mode" not in e and "near_x" not in e and c["kind"] == "none",
    "profit-target taper (1 MNQ within $1,000 of target)": lambda e, c: "near_x" in e and c["kind"] == "none",
    "remaining-drawdown sizing": lambda e, c: e.get("mode") == "dd" and c["kind"] == "none",
    "distance-to-target sizing": lambda e, c: e.get("mode") == "target" and c["kind"] == "none",
    "volatility-adjusted $ risk per trade": lambda e, c: e.get("mode") == "risk" and c["kind"] == "none",
    "volatility cap (1-3 MNQ by recent daily swing)": lambda e, c: c["kind"] == "vol",
    "strategy-health cap (1 MNQ after a weak stretch)": lambda e, c: c["kind"] == "health",
}


def family_table(H, F, S):
    D = H["dates"]
    dv, cf, _ = masks(D)
    idx_dev = np.where(dv & (np.arange(len(D)) + HZ < len(D)))[0]
    idx_conf = np.where(cf & (np.arange(len(D)) + 130 < len(D)))[0]
    S = S[S["fcap"] == json.dumps({"kind": "none"})]
    rows = []
    for fam, f in FAMILIES.items():
        m = [f(json.loads(a), json.loads(b)) for a, b in zip(S["eval"], S["cap"])]
        U = pick(S[m])
        if not len(U):
            continue
        r = U.iloc[0]
        rep = report(H, F, r, idx_dev, idx_conf)
        rh = report(H, F, r, idx_dev, idx_conf, haircut=0.875)
        row = dict(family=fam, eval=r["eval"], cap=r["cap"], n_variants=int(sum(m)))
        for lab in ("DEV", "CONF", "2025 starts"):
            x = rep[lab]
            row[f"{lab}_pass"] = x["pass_rate"]
            row[f"{lab}_median_days"] = x["median_days"]
            row[f"{lab}_fee_per_pass"] = x["fee_per_pass"]
            row[f"{lab}_alive120"] = x["alive120"]
            row[f"{lab}_one_slot_net"] = x["one_slot"]["net_mean"] if x["one_slot"] else None
            row[f"{lab}_five_net"] = x["five_slots_weekly"]["net_mean"] if x["five_slots_weekly"] else None
            row[f"{lab}_five_ploss"] = x["five_slots_weekly"]["p_loss"] if x["five_slots_weekly"] else None
        row["CONF_pass_haircut"] = rh["CONF"]["pass_rate"]
        row["CONF_five_net_haircut"] = rh["CONF"]["five_slots_weekly"]["net_mean"]
        rows.append(row)
    return pd.DataFrame(rows)
