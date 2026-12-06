"""Tradeify vs Topstep on the frozen Noise champion log (qt/core/propsim). Writes one JSON per plan + summary.csv.

    python -m scripts.tradeify_compare CHAMPION_LOG.csv OUT_DIR [--random 100] [--boot 100]
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
from pathlib import Path

import pandas as pd

from qt.core import propsim as ps

PLANS = [("topstep", "combine_150k"), ("topstep", "combine_100k"), ("topstep", "combine_50k")] + [
    ("tradeify", f"{p}_{k}k") for k in (150, 100, 50) for p in ("select_flex", "select_daily", "growth", "lightning")]
KEYS = ["pass_rate", "fail_rate", "timeout_rate", "median_days_to_pass", "funded_survival_120d",
        "expected_payout_per_funded_usd", "payout_count_mean", "expected_fees_per_attempt_usd", "ev_per_attempt_usd"]


def variants(firm, key, plan):
    """150K sensitivities: Elite/Live call-up after 3 payouts, a paid $50/month bridge, the 30% DEC code."""
    if not key.endswith("150k"):
        return []
    out = []
    v = copy.deepcopy(plan); v["funded"]["max_payouts"] = 3; v["key"] = key + "__3_payouts"; out.append(v)
    if firm == "tradeify":
        v = copy.deepcopy(plan); v["platform_monthly_usd"] = 50.0; v["key"] = key + "__bridge_50mo"; out.append(v)
        v = copy.deepcopy(plan); v["price_usd"] = round(plan["price_usd"] * 0.7, 2); v["key"] = key + "__dec_30pct"; out.append(v)
    return out


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("log"); a.add_argument("out")
    a.add_argument("--random", type=int, default=100); a.add_argument("--boot", type=int, default=100)
    a.add_argument("--sigma-now", type=float, default=646.0); a.add_argument("--starts-from", default="2017-01-01")
    x = a.parse_args(argv)
    out = Path(x.out); out.mkdir(parents=True, exist_ok=True)
    T = ps.load_trades(x.log, "champion")
    sf = dt.date.fromisoformat(x.starts_from)
    rows = []
    for firm, key in PLANS:
        base = ps.load_plan(firm, key)
        for i, plan in enumerate([base] + variants(firm, key, base)):
            full = i == 0
            o = ps.evaluate(T, plan, sigma_now=x.sigma_now, n_random=x.random if full else 0,
                            n_boot=x.boot if full else 0, starts_from=sf)
            (out / f"{firm}_{plan['key']}.json").write_text(json.dumps(o, indent=1, default=str))
            r = o["result"]
            rows.append({"firm": firm, "plan": plan["key"], "contracts": r["contracts"], **{k: r.get(k) for k in KEYS},
                         "pass_ci90_boot": o.get("bootstrap", {}).get("pass_ci90"),
                         "random_mean_pass": o.get("random_baseline", {}).get("mean_pass"),
                         "random_p": o.get("random_baseline", {}).get("p_value"),
                         "verdict": o["gate"]["verdict"] if full else "",
                         "failed": ",".join(o["gate"]["failed"]) if full else ""})
            print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(out / "summary.csv", index=False)


if __name__ == "__main__":
    main()
