"""Stage 1 + stage 2 of the astro-only tests (protocol sections 5 and 8).

    PYTHONPATH=. python -m qt.astro.run_astro ROOT OUT [daily|hourly]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import panel as pn
from . import signals as sg
from . import study as st
from .ephemeris import hourly_positions


def astro_context(root: Path):
    H = hourly_positions(root / "ephem")
    return H, sg.events(H), sg.voc_moon(H), sg.bradley(H)


def close_times(index: pd.DatetimeIndex, hour_utc: int | None) -> pd.DatetimeIndex:
    ix = pd.DatetimeIndex(index)
    if hour_utc is None:
        return ix.tz_localize("UTC") if ix.tz is None else ix.tz_convert("UTC")
    ix = ix.tz_localize(None) if ix.tz is not None else ix
    return (ix.normalize() + pd.Timedelta(hours=hour_utc)).tz_localize("UTC")


def daily_panels(root: Path) -> list[dict]:
    eq = pn.equity_daily(root)
    ref = pn.reference_daily(root)
    cr = pn.crypto_panel(root, "1Day")
    fx_cols = [c for c in ref["ret"].columns if c.startswith("FX:")]
    en_cols = [c for c in ref["ret"].columns if not c.startswith("FX:")]
    out = [
        {"label": "1D_us_equity_etf", "ret": eq["ret"], "info": eq["info"], "rt": eq["rt_cost"], "excl": eq["excl"],
         "times": close_times(eq["ret"].index, 21), "bpy": 252},
        {"label": "1D_forex_ref", "ret": ref["ret"][fx_cols].dropna(how="all"), "info": {k: ref["info"][k] for k in fx_cols},
         "rt": ref["rt_cost"][fx_cols], "excl": [e for e in ref["excl"] if e["category"] == "forex"], "hour": 17, "bpy": 250},
        {"label": "1D_energy_spot_ref", "ret": ref["ret"][en_cols].dropna(how="all"), "info": {k: ref["info"][k] for k in en_cols},
         "rt": ref["rt_cost"][en_cols], "excl": [e for e in ref["excl"] if e["category"] != "forex"], "hour": 19, "bpy": 250},
        # crypto daily bars are stamped at the bar START; the close is 24 h later
        {"label": "1D_crypto", "ret": cr["ret"], "info": cr["info"], "rt": cr["rt_cost"], "excl": cr["excl"],
         "times": close_times(cr["ret"].index, None) + pd.Timedelta(days=1), "bpy": 365},
    ]
    for p in out:
        if "times" not in p:
            p["times"] = close_times(p["ret"].index, p["hour"])
    return out


def hourly_panels(root: Path) -> list[dict]:
    cr = pn.crypto_panel(root, "1Hour")
    out = [{"label": "1H_crypto", "ret": cr["ret"], "info": cr["info"], "rt": cr["rt_cost"], "excl": cr["excl"],
            "times": close_times(cr["ret"].index, None) + pd.Timedelta(hours=1), "bpy": 24 * 365}]
    hp = root / "hourly_equity.parquet"
    if hp.exists():
        d = pd.read_parquet(hp)
        info = json.loads((root / "hourly_equity_info.json").read_text())
        rt = pd.Series({k: v["rt_cost"] for k, v in info.items()})
        out.append({"label": "1H_us_equity_etf_rth", "ret": d, "info": info, "rt": rt, "excl": [],
                    "times": close_times(d.index, None), "bpy": 252 * 6.5})
    return out


def run(root: Path, out: Path, tf: str):
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    H, evs, voc, brad = astro_context(root)
    panels = daily_panels(root) if tf == "daily" else hourly_panels(root)
    results, excl, meta = [], [], {}
    for i, p in enumerate(panels):
        ret, info, rt = st.add_pools(p["ret"], p["info"], p["rt"])
        cats = pd.Series({k: v["category"] for k, v in info.items()})
        S = sg.all_signals(H, evs, voc, brad, p["times"], hourly=(tf == "hourly"))
        S.index = ret.index
        ix = ret.index.tz_localize(None) if getattr(ret.index, "tz", None) is not None else ret.index
        dev = np.asarray(ix <= pn.DEV_END + pd.Timedelta(days=1))
        hold = np.asarray((ix >= pn.HOLD_START) & (ix <= pn.HOLD_END + pd.Timedelta(days=1)))
        r = st.run_panel(ret, S, rt, cats, dev, min_ep=10, min_bars=30, seed=100 + i, label=p["label"])
        r.update({"ret": ret, "S": S, "rt": rt, "hold": hold, "info": info, "bpy": p["bpy"]})
        results.append(r)
        excl += [{**e, "panel": p["label"]} for e in p["excl"]]
        meta[p["label"]] = {"instruments": int(p["ret"].shape[1]), "pools": int(ret.shape[1] - p["ret"].shape[1]),
                            "dev_bars": int(dev.sum()), "holdout_bars": int(hold.sum()),
                            "dev_start": str(ix[dev][0]) if dev.any() else None, "signals_tested": r["n_signals"],
                            "signals_insufficient_events": r["signals_dropped"], "tests": int(len(r["tests"])),
                            "placebo_max_abs_t_p95": float(np.quantile(r["maxabs"], 0.95))}
        print(p["label"], meta[p["label"]]["tests"], f"{time.time() - t0:.0f}s", flush=True)
    tests = pd.concat([r["tests"] for r in results], ignore_index=True)
    thr = st.bh_threshold(tests["p"].to_numpy())
    # category placebo 99th percentile of |t|
    q99 = {}
    for r in results:
        for c, name in enumerate(r["cat_names"]):
            q99[(r["tests"]["panel"].iloc[0] if len(r["tests"]) else "", name)] = st.placebo_quantile(r["hist_t"][c], 0.99)
    tests["placebo_q99_abs_t"] = [q99.get((a, b), np.inf) for a, b in zip(tests["panel"], tests["category"])]
    tests["bh_pass"] = tests["p"] <= thr
    tests["placebo_pass"] = tests["t"].abs() > tests["placebo_q99_abs_t"]
    tests["stage1"] = tests["bh_pass"] & tests["placebo_pass"] & (tests["edge_net"] > 0)
    # global information test: BH discoveries with the real calendar vs each placebo calendar
    hp = sum(r["hist_p"] for r in results)
    plc = np.array([st.bh_count_from_hist(h) for h in hp])
    real_bh = int(tests["bh_pass"].sum()) if thr > 0 else 0
    real_bh_hist = st.bh_count_from_hist(sum(r["real_hist_p"] for r in results))
    glob = {"tests": int(len(tests)), "bh_p_threshold": thr, "real_bh_discoveries": real_bh,
            "real_bh_discoveries_hist_method": real_bh_hist,
            "placebo_bh_discoveries_mean": float(plc.mean()), "placebo_bh_discoveries_p95": float(np.quantile(plc, 0.95)),
            "placebo_bh_discoveries_max": int(plc.max()),
            "p_real_vs_placebo": float((np.sum(plc >= real_bh_hist) + 1) / (len(plc) + 1)),
            "stage1_survivors": int(tests["stage1"].sum()), "placebo_pass_only": int(tests["placebo_pass"].sum()),
            "nominal_p_lt_0.05_share": float((tests["p"] < 0.05).mean())}
    print(json.dumps(glob), flush=True)
    # stage 2
    surv = tests[tests["stage1"]]
    hold_rows = []
    for r in results:
        s = surv[surv["panel"] == r["tests"]["panel"].iloc[0]] if len(r["tests"]) else surv.iloc[0:0]
        if len(s):
            hold_rows.append(st.holdout_eval(r["ret"], r["S"], r["rt"], r["hold"], s, r["bpy"], seed=7))
    hold = pd.concat(hold_rows, ignore_index=True) if hold_rows else pd.DataFrame()
    nsurv = max(len(surv), 1)
    if len(hold):
        h = hold
        h["validated"] = ((h.get("h_status").isna() if "h_status" in h else True)
                          & (h["h_p_one_sided"] < 0.05 / nsurv) & (h["h_edge_net_1x"] > 0) & (h["h_edge_net_2x"] > 0)
                          & (h["h_abs_net_1x"] > 0) & (h["h_abs_net_2x"] > 0) & (h["h_edge_net_1x"] > h["h_placebo_p95_edge"])
                          & (h["h_years_edge_pos"] >= np.minimum(3, h["h_years"])))
        h["executable_at_alpaca"] = ~((h["direction"] < 0) & h["category"].isin(["crypto"]))
    # EXPLORATORY (not part of validation): do the 100 strongest development results replicate in the holdout?
    # Under no effect about half keep the same sign and ~5% reach one-sided p < 0.05.
    top = tests[tests["edge_net"] > 0].sort_values("p").head(100)
    exp_rows = []
    for r in results:
        if not len(r["tests"]):
            continue
        s_ = top[top["panel"] == r["tests"]["panel"].iloc[0]]
        if len(s_):
            exp_rows.append(st.holdout_eval(r["ret"], r["S"], r["rt"], r["hold"], s_, r["bpy"], seed=8))
    expl = pd.concat(exp_rows, ignore_index=True) if exp_rows else pd.DataFrame()
    if len(expl) and "h_t_dir" in expl:
        e = expl.dropna(subset=["h_t_dir"])
        glob["exploratory_top100"] = {"evaluated": int(len(e)), "same_sign_share": float((e["h_t_dir"] > 0).mean()),
                                      "holdout_p05_share": float((e["h_p_one_sided"] < 0.05).mean()),
                                      "net_positive_1x_share": float((e["h_abs_net_1x"] > 0).mean()),
                                      "beats_placebo_p95_share": float((e["h_edge_net_1x"] > e["h_placebo_p95_edge"]).mean())}
        expl.to_json(out / f"astro_{tf}_exploratory_top100_holdout.json", orient="records", indent=1, default_handler=str)
        print("exploratory", json.dumps(glob["exploratory_top100"]), flush=True)
    # per-signal family summary
    fam = tests.assign(family=tests["signal"].str.split(":").str[1].str.replace(r"_(in_)?(aries|taurus|gemini|cancer|leo|virgo|libra|scorpio|sagittarius|capricorn|aquarius|pisces)$", "_sign", regex=True))
    fam_sum = fam.groupby(["panel", "family"]).agg(tests=("p", "size"), nominal_p05=("p", lambda x: float((x < 0.05).mean())),
                                                   bh=("bh_pass", "sum"), stage1=("stage1", "sum")).reset_index()
    tag = tf
    tests[tests["p"] < 0.01].to_parquet(out / f"astro_{tag}_tests_p01.parquet")
    tests.sort_values("p").head(500).to_csv(out / f"astro_{tag}_top500_dev.csv", index=False)
    fam_sum.to_csv(out / f"astro_{tag}_family_summary.csv", index=False)
    if len(hold):
        hold.to_json(out / f"astro_{tag}_holdout.json", orient="records", indent=1, default_handler=str)
    asset_resp = (tests.assign(abs_t=tests["t"].abs()).sort_values("abs_t", ascending=False)
                  .groupby("instrument").head(1).head(300))
    asset_resp.to_csv(out / f"astro_{tag}_strongest_response_per_instrument.csv", index=False)
    (out / f"astro_{tag}_summary.json").write_text(json.dumps({"global": glob, "panels": meta,
                                                               "validated": int(hold["validated"].sum()) if len(hold) else 0,
                                                               "runtime_s": round(time.time() - t0)}, indent=1, default=str))
    pd.DataFrame(excl).to_csv(out / f"exclusions_{tag}.csv", index=False)
    print("done", round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "daily")
