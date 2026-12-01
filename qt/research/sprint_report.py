"""Turns sprint outputs (data/sprint) into the dashboard datasets and a markdown report. Nothing is re-estimated
here: every number is read from the sprint's saved results.

Run: python -m qt.research.sprint_report
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies.eighteen import STRATEGY_LIST
from .sprint import FINAL_START, OUT, WIN_END, WIN_START, _clean

REP = OUT / "report"
FAMILY = {**{i: "Trend following" for i in (1, 2, 3, 4, 5)}, **{i: "Mean reversion" for i in (6, 7, 8, 9, 10)},
          **{i: "Breakout" for i in (11, 12, 13)}, **{i: "Price action" for i in (14, 15, 16, 17, 18)},
          **{i: "Advanced trend" for i in range(19, 25)}, **{i: "Advanced price action" for i in range(25, 31)},
          **{i: "Quantitative" for i in range(31, 37)}, **{i: "Advanced intraday" for i in range(37, 41)}}
STYLE = {"1Min": "Scalping", "5Min": "Day trading", "15Min": "Day trading", "30Min": "Day trading",
         "1Hour": "Day trading", "1Day": "Swing"}
GROUP_LABEL = {"stock_intraday": "Stocks/ETFs intraday", "stock_daily": "Stocks/ETFs daily", "crypto": "Crypto"}
NOTES = {
    18: "Not tested: needs order-book or tick-level bid/ask volume, which our Alpaca data does not include.",
    31: "Long leg only: a cash account cannot sell short, so the market-neutral version was not tested.",
    32: "Long leg only: a cash account cannot sell short, so the market-neutral version was not tested.",
    37: "Approximation: value area built from bar volume; true volume-at-price data is not available.",
    17: "Double bottom only: double tops need short selling.",
    28: "Failed breakdowns only: failed upside breakouts need short selling.",
    33: "Same rule as #9 (Z-score mean reversion); tested once.",
}
RANK = {"PASS": 0, "FAIL (promising)": 1, "FAIL": 2, "INSUFFICIENT DATA": 3, "UNTESTED": 4}


def _r(x, n=3):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), n)


def build():
    REP.mkdir(parents=True, exist_ok=True)
    rows = json.loads((OUT / "dev_rows.json").read_text())
    meta = json.loads((OUT / "frozen_config.json").read_text())
    fin = json.loads((OUT / "final_results.json").read_text())
    final, port = fin["final"], fin["portfolio"]
    frozen, top5 = meta["finalists"], meta["top5"]

    # ---------------- every combo
    combos = []
    for r in rows:
        k = r["combo"]
        s1 = r["stage1"]
        f = final.get(k)
        stage = "Stage 1-2" if r["stage2"] != "SURVIVE" else ("Stage 3" if r.get("stage3") != "FINALIST" else "Stage 4-5")
        if r["stage2"] != "SURVIVE":
            cls = r["stage2"]
        elif r.get("stage3") != "FINALIST":
            cls = r["stage3"]
        else:
            cls = f["classification"] if f else "UNTESTED"
        b = (f or {}).get("base", {})
        combos.append({
            "combo": k, "strategy": r["strategy"], "asset": GROUP_LABEL[r["group"]], "tf": r["tf"],
            "style": STYLE[r["tf"]] if r["group"] != "crypto" else "Crypto " + STYLE[r["tf"]].lower(),
            "stage": stage, "result": cls,
            "dev_trades": s1.get("trades", 0), "dev_mean_r": _r(s1.get("mean_r")), "dev_win_rate": _r(s1.get("win_rate")),
            "dev_pf": _r(s1.get("pf")),
            "wf_trades": (r.get("wf") or {}).get("trades"), "wf_mean_r": _r((r.get("wf") or {}).get("mean_r")),
            "final_trades": b.get("trades"), "final_mean_r": _r(b.get("mean_r")), "final_pf": _r(b.get("pf")),
            "final_win_rate": _r(b.get("win_rate")), "final_sharpe": _r(b.get("sharpe"), 2),
            "final_max_dd_r": _r(b.get("max_dd_r"), 1), "final_ci_lo": _r(b.get("ci_lo")), "final_ci_hi": _r(b.get("ci_hi")),
            "holm_p": _r((f or {}).get("holm_p"), 4),
            "cost2x_mean_r": _r((f or {}).get("cost2x", {}).get("mean_r")),
            "delay1_mean_r": _r((f or {}).get("delay1", {}).get("mean_r")),
            "random_mean_r": _r((f or {}).get("random", {}).get("mean_r")),
            "params": json.dumps({kk: vv for kk, vv in (r.get("frozen_params") or {}).items() if kk != "intraday"}),
        })
    cdf = pd.DataFrame(combos)

    # ---------------- the owner's 40, best implementation each
    strat_rows = []
    for num, (title, impls) in STRATEGY_LIST.items():
        sub = cdf[cdf["strategy"].isin(impls)].copy()
        if sub.empty:
            strat_rows.append({"num": num, "name": title, "family": FAMILY[num], "result": "UNTESTED",
                               "note": NOTES.get(num, ""), "combos_tested": 0, "total_trades": 0})
            continue
        sub["rk"] = sub["result"].map(RANK).fillna(5)
        sub["sr"] = sub["stage"].map({"Stage 4-5": 0, "Stage 3": 1, "Stage 1-2": 2})
        sub["score"] = sub["final_mean_r"].fillna(sub["wf_mean_r"]).fillna(sub["dev_mean_r"]).fillna(-9)
        best = sub.sort_values(["rk", "sr", "score"], ascending=[True, True, False]).iloc[0]
        f = final.get(best["combo"], {})
        bd = (f.get("breakdown") or {})
        regs = bd.get("by_regime") or {}
        reg_best = max(regs.items(), key=lambda kv: kv[1]["mean_r"])[0] if regs else None
        tf_rank = sub.groupby("tf")["dev_mean_r"].mean().sort_values(ascending=False)
        strat_rows.append({
            "num": num, "name": title, "family": FAMILY[num], "implementation": best["strategy"],
            "best_asset": best["asset"], "best_tf": best["tf"], "style": best["style"], "result": best["result"],
            "stage": best["stage"], "combos_tested": int(len(sub)), "total_trades": int(sub["dev_trades"].sum()),
            "dev_mean_r": best["dev_mean_r"], "dev_win_rate": best["dev_win_rate"], "wf_mean_r": best["wf_mean_r"],
            "final_trades": best["final_trades"], "final_mean_r": best["final_mean_r"], "final_pf": best["final_pf"],
            "final_win_rate": best["final_win_rate"], "final_sharpe": best["final_sharpe"],
            "final_max_dd_r": best["final_max_dd_r"], "final_ci_lo": best["final_ci_lo"], "final_ci_hi": best["final_ci_hi"],
            "holm_p": best["holm_p"],
            "net_usd_at_20_risk": _r((best["final_mean_r"] or 0) * (best["final_trades"] or 0) * 20, 0)
            if best["final_trades"] else None,
            "best_assets": ", ".join(a["symbol"] for a in (bd.get("best_assets") or [])[:3]),
            "best_regime": reg_best, "timeframes_by_dev_r": ", ".join(tf_rank.index[:3]),
            "note": NOTES.get(num, ""),
        })
    sdf = pd.DataFrame(strat_rows)
    sdf["rk"] = sdf["result"].map(RANK).fillna(5)
    sdf["sr"] = sdf["stage"].map({"Stage 4-5": 0, "Stage 3": 1, "Stage 1-2": 2}).fillna(3)
    sdf["score"] = sdf["final_mean_r"].fillna(sdf["dev_mean_r"]).fillna(-9)
    sdf = sdf.sort_values(["rk", "sr", "score"], ascending=[True, True, False]).drop(columns=["rk", "sr", "score"])
    sdf.insert(0, "rank", range(1, len(sdf) + 1))

    # ---------------- finalists detail
    fins = []
    for k, f in final.items():
        b = f["base"]
        fins.append({"combo": k, "strategy": frozen[k]["strategy"], "tf": frozen[k]["tf"], "result": f["classification"],
                     "top5": k in top5, "trades": b.get("trades"), "win_rate": _r(b.get("win_rate")),
                     "mean_r": _r(b.get("mean_r")), "ci_lo": _r(b.get("ci_lo")), "ci_hi": _r(b.get("ci_hi")),
                     "pf": _r(b.get("pf")), "pf_ex_top5": _r(b.get("pf_ex_top5")), "sharpe": _r(b.get("sharpe"), 2),
                     "max_dd_r": _r(b.get("max_dd_r"), 1), "holm_p": _r(f.get("holm_p"), 4),
                     "p_raw": _r(b.get("p"), 4),
                     "cost2x": _r(f["cost2x"].get("mean_r")), "cost3x": _r(f["cost3x"].get("mean_r")),
                     "delay1": _r(f["delay1"].get("mean_r")), "miss20": _r(f["miss20"].get("mean_r")),
                     "random": _r(f["random"].get("mean_r")),
                     "uni_B_mean_r": _r(f["final_B"].get("mean_r")), "uni_B_trades": f["final_B"].get("trades"),
                     "lastmonths_mean_r": _r(f["final_A_lastmonths"].get("mean_r")),
                     "lastmonths_trades": f["final_A_lastmonths"].get("trades"),
                     "crash_2025_mean_r": _r(f["crash_2025_tariff"].get("mean_r")),
                     "crash_2025_trades": f["crash_2025_tariff"].get("trades"),
                     "stress_regime_mean_r": _r(f["final_stress_regimes"].get("mean_r")),
                     "gated_mean_r": _r(f["regime_gated"].get("mean_r")),
                     "mc_p5_final": _r((f.get("mc") or {}).get("p5_final"), 0),
                     "mc_median_final": _r((f.get("mc") or {}).get("median_final"), 0),
                     "mc_p95_dd": _r((f.get("mc") or {}).get("p95_max_dd_pct"), 1),
                     "mc_prob_loss": _r((f.get("mc") or {}).get("prob_loss"), 3),
                     "params": json.dumps({kk: vv for kk, vv in frozen[k]["params"].items() if kk != "intraday"}),
                     "allowed_regimes": ", ".join(frozen[k]["allowed_regimes"])})
    fdf = pd.DataFrame(fins).sort_values(["result", "mean_r"], ascending=[True, False]) if fins else pd.DataFrame()

    # ---------------- regimes (final data, base)
    reg_rows = []
    for k, f in final.items():
        for rg, v in ((f.get("breakdown") or {}).get("by_regime") or {}).items():
            reg_rows.append({"combo": k, "strategy": frozen[k]["strategy"], "regime": rg, "trades": v["trades"],
                             "mean_r": _r(v["mean_r"])})

    # ---------------- systems
    sys_rows, curve_rows = [], []
    for w, o in port.items():
        def add(name, kind, d):
            sys_rows.append({"window": w, "system": name, "kind": kind, "return_pct": _r(d.get("ret_pct"), 1),
                             "sharpe": _r(d.get("sharpe"), 2), "max_dd_pct": _r(d.get("max_dd_pct"), 1),
                             "trades": d.get("trades"), "win_rate": _r(d.get("win_rate")),
                             "ret_p5": _r(d.get("ret_p5"), 1), "ret_p95": _r(d.get("ret_p95"), 1),
                             "prob_loss": _r(d.get("prob_loss"), 2)})
        add("Master decision engine (top 5, regime-gated)", "system", o["master_engine"])
        add("Top 5 combined, no regime gate", "system", o["combined_ungated"])
        add("All finalists combined", "system", o["all_finalists_ungated"])
        for k, d in o["alone"].items():
            add(frozen[k]["strategy"] + " alone", "single", d)
        for k, d in o["benchmarks"].items():
            add(k.replace("_", " "), "benchmark", d)
        if w == "B_full":
            for name, d in (("Master decision engine (median run)", o["master_engine"]),
                            ("SPY buy and hold", o["benchmarks"]["SPY_buy_hold"]),
                            ("SPY 200-day timing", o["benchmarks"]["SPY_sma200_timing"])):
                for day, v in (d.get("curve") or {}).items():
                    curve_rows.append({"date": day, "series": name, "equity": v})

    # ---------------- funnel / trade counts
    t_all = 0
    for p in ("stage1_trades.parquet", "stage1_trades_1min.parquet", "stage3_trades.parquet", "final_trades.parquet"):
        if (OUT / p).exists():
            t_all += len(pd.read_parquet(OUT / p, columns=["r"]))
    fb = pd.read_parquet(OUT / "final_trades.parquet", columns=["variant"]) if (OUT / "final_trades.parquet").exists() else pd.DataFrame({"variant": []})
    funnel = [
        {"stage": "1. Rapid test", "combos": int(len(cdf))},
        {"stage": "2. Positive after costs", "combos": int((cdf["stage"] != "Stage 1-2").sum())},
        {"stage": "3. Survived walk-forward", "combos": int((cdf["stage"] == "Stage 4-5").sum())},
        {"stage": "4-5. Passed untouched data and stress", "combos": int((cdf["result"] == "PASS").sum())},
    ]
    by_tf = cdf.groupby(["asset", "tf"]).agg(combos=("combo", "count"),
                                             positive=("dev_mean_r", lambda x: int((x > 0).sum()))).reset_index()
    w_mean = []
    t1 = pd.concat([pd.read_parquet(OUT / p, columns=["group", "tf", "r"]) for p in ("stage1_trades.parquet", "stage1_trades_1min.parquet") if (OUT / p).exists()])
    g = t1.groupby(["group", "tf"])["r"].agg(["mean", "count"]).reset_index()
    for _, x in g.iterrows():
        w_mean.append({"asset": GROUP_LABEL[x["group"]], "tf": x["tf"], "mean_r": _r(x["mean"]), "trades": int(x["count"])})
    by_tf = by_tf.merge(pd.DataFrame(w_mean), on=["asset", "tf"], how="left")

    passed = sdf[sdf["result"] == "PASS"]
    me = port["B_full"]["master_engine"]
    spy = port["B_full"]["benchmarks"]["SPY_buy_hold"]
    summary = {
        "combos_tested": int(len(cdf)), "strategies_listed": 40,
        "strategies_tested": int((sdf["result"] != "UNTESTED").sum()),
        "total_simulated_trades": int(t_all), "final_base_trades": int((fb["variant"] == "base").sum()),
        "finalists": int(len(final)), "passed_combos": int((cdf["result"] == "PASS").sum()),
        "passed_strategies": int(len(passed)),
        "master_return_pct": _r(me.get("ret_pct"), 1), "master_sharpe": _r(me.get("sharpe"), 2),
        "master_max_dd_pct": _r(me.get("max_dd_pct"), 1), "master_trades": me.get("trades"),
        "spy_return_pct": _r(spy.get("ret_pct"), 1), "spy_max_dd_pct": _r(spy.get("max_dd_pct"), 1),
        "window": f"{WIN_START}..{WIN_END}", "final_window": f"{FINAL_START}..{WIN_END}",
        "frozen_at_utc": meta["frozen_at_utc"], "git_commit": meta["git_commit"],
    }
    verdict = [{
        "verdict": "NO-GO",
        "headline": (f"No strategy has a validated edge. {summary['passed_strategies']} of {summary['strategies_tested']} tested "
                     f"strategies passed on untouched data, and the combined system's median result on fresh symbols was "
                     f"{summary['master_return_pct']:+.1f}% while SPY buy-and-hold made {summary['spy_return_pct']:+.1f}%."),
        "detail": ("Every intraday, scalping and crypto version lost money after spreads and fees. A few daily swing "
                   "strategies made a small profit per trade on fresh symbols, but it vanished from June to November 2026, "
                   "leaned on a handful of big winners and was too small for a $1,000 account to capture reliably. "
                   "The closest candidates, IBS mean reversion and demand-zone bounces on daily bars, are worth paper-testing "
                   "forward; nothing here justifies real money."),
    }]
    out = {"summary": [summary], "verdict": verdict, "strategies": sdf.to_dict("records"), "combos": cdf.to_dict("records"),
           "finalists": fdf.to_dict("records") if not fdf.empty else [], "regimes": reg_rows, "systems": sys_rows,
           "curves": curve_rows, "funnel": funnel, "by_timeframe": by_tf.to_dict("records")}
    for k, v in out.items():
        (REP / f"{k}.json").write_text(json.dumps(_clean(v), default=str))
    return out


def main():
    o = build()
    candidates()
    print(json.dumps(o["summary"], indent=1, default=str))


CANDIDATES = ["R_ibs_reversion", "T15_demand_zone", "T19_supertrend", "T26_choch", "T01_ema_cross"]


def candidates():
    """Account-level view of the strategies closest to passing. Chosen AFTER the untouched data was seen (the
    'FAIL (promising)' group with the highest untouched average R and R_ibs, the only one significant after Holm and
    better than random entry), so these numbers are a shortlist for forward paper testing, not validation."""
    from .sprint import FINAL_START, WIN_END, WIN_START, portfolio_mc
    fin = json.loads((OUT / "final_results.json").read_text())["final"]
    t = pd.read_parquet(OUT / "final_trades.parquet")
    t["sess_date"] = pd.to_datetime(t["sess_date"]).dt.date
    b = t[t["variant"] == "base"]
    rows = []
    for name in CANDIDATES:
        k = f"{name}|stock_daily|1Day"
        f = fin[k]
        x = b[(b["strategy"] == name) & (b["tf"] == "1Day")]
        o1 = portfolio_mc(x[x["uni"] == "B"], WIN_START, WIN_END, n=100)
        o2 = portfolio_mc(x[x["sess_date"] >= FINAL_START], FINAL_START, WIN_END, n=100)
        rows.append({"strategy": name, "result": f["classification"], "trades": f["base"]["trades"],
                     "mean_r": _r(f["base"]["mean_r"]), "ci_lo": _r(f["base"]["ci_lo"]), "ci_hi": _r(f["base"]["ci_hi"]),
                     "holm_p": _r(f["holm_p"], 3), "random_r": _r(f["random"].get("mean_r")),
                     "failed_checks": ", ".join(k2 for k2, v in (f.get("checks") or {}).items() if not v),
                     "fresh24_med": _r(o1["ret_pct"], 1), "fresh24_p5": _r(o1["ret_p5"], 1), "fresh24_p95": _r(o1["ret_p95"], 1),
                     "fresh24_dd": _r(o1["max_dd_pct"], 1),
                     "last6_med": _r(o2["ret_pct"], 1), "last6_p5": _r(o2["ret_p5"], 1), "last6_p95": _r(o2["ret_p95"], 1),
                     "last6_dd": _r(o2["max_dd_pct"], 1)})
    (REP / "candidates.json").write_text(json.dumps(_clean(rows)))
    return rows


if __name__ == "__main__":
    main()
