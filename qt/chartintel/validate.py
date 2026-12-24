"""Validation of the chart-intelligence layer (protocol: qt/chartintel/PROTOCOL.md, fixed before any result).

    PYTHONPATH=. python -m qt.chartintel.validate --cache /path/to/alpaca/cache --out qt/chartintel/results

Stages
  1. per symbol (parallel): build the existing strategy features + aligned chart features; run every one of the 16
     original strategies (production defaults) in signal-level mode; score every entry-signal bar; run AI_chart.
  2. walk-forward: per test year fit the calibrator + threshold on earlier baseline trades only.
  3. per symbol again: re-run the strategies with entry signals masked by the fold's AI decision (confirm mode),
     at 1x and 2x costs.
  4. systems through the master coordinator (one position per symbol), metrics, matched-random test, verdict.
  5. secondary: the frozen Improved Noise Area champion's 2,554 logged trades with QQQ 1-minute bars.
Nothing is tuned after seeing test data; everything printed is computed from the downloaded bars.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.engine import BTConfig, run_backtest
from ..costs import CostModel
from ..strategies.features import daily_panel, hourly_crypto_features, intraday_features
from ..strategies.library import BY_NAME
from ..universe import CRYPTO, INTRADAY_UNIVERSE
from . import evaluator as ev
from . import mtf
from .calibration import Calibrator, brier, reliability
from .data import rth
from .master import system_trades
from .strategy import ChartAIStrategy, attach

log = logging.getLogger("chartintel.validate")

ORIGINAL_16 = ["A_momentum", "B_orb", "C1_vwap_reclaim", "C2_vwap_reversion", "D_mean_reversion", "E_trend_following",
               "F_relative_strength", "G_volume_breakout", "H_pullback", "I_intraday_reversal", "J_vol_expansion",
               "K_sector_rotation", "L_crypto_trend", "L2_crypto_reversion", "M_swing_rsi2", "N_intraday_momentum"]
TEST_YEARS = [2021, 2022, 2023, 2024, 2025, 2026]
THRESHOLDS = [45, 50, 55, 60]
MIN_KEEP = 0.30
NOTIONAL = 10_000.0
START = "2019-01-01"
END = "2026-12-04"


def _key(ts) -> str:
    return str(pd.Timestamp(ts).tz_localize(None) if pd.Timestamp(ts).tzinfo else pd.Timestamp(ts))


# ------------------------------------------------------------------ frames
def _cache_read(cache: Path, sym: str, tf: str) -> pd.DataFrame:
    fk = "crypto" if "/" in sym else "sip"
    p = cache / f"{sym.replace('/', '-')}_{tf}_{fk}.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def intraday_frame(cache: Path, sym: str, spy_f: pd.DataFrame | None, daily_raw: dict) -> pd.DataFrame:
    raw = _cache_read(cache, sym, "5Min")
    raw = raw[(raw.index >= pd.Timestamp(START, tz="UTC")) & (raw.index < pd.Timestamp(END, tz="UTC") + pd.Timedelta(days=1))]
    r = rth(raw, 5)
    if r.empty:
        return pd.DataFrame()
    d = daily_raw.get(sym)
    f = intraday_features(r, d, spy_f, 5)
    chart, _ = mtf.build(r, 5, ("5m", "15m", "1h"), d)
    return attach(f, chart)


def daily_frames(cache: Path, syms) -> tuple[dict, dict]:
    raw = {s: _cache_read(cache, s, "1Day") for s in syms}
    raw = {s: d for s, d in raw.items() if len(d)}
    feats = daily_panel(raw)
    out = {}
    for s, f in feats.items():
        d = raw[s].copy()
        d.index = pd.Index([x.date() for x in d.index.tz_convert("America/New_York")])
        ch = mtf.build_daily(d)
        ch.index = f.index
        cols = [c for c in ch.columns if c.startswith(("1d_", "c_", "p_"))]
        out[s] = f.join(ch[cols], how="left")
    return raw, out


def crypto_frames(cache: Path) -> dict:
    out = {}
    for s in CRYPTO:
        h = _cache_read(cache, s, "1Hour")
        if h.empty:
            continue
        f = hourly_crypto_features(h)
        f["session"] = f.index.date
        ch = mtf.build_hourly_crypto(h)
        cols = [c for c in ch.columns if c.startswith(("1h_", "1d_", "c_", "p_"))]
        out[s] = f.join(ch[cols], how="left")
    return out


# ------------------------------------------------------------------ per-symbol runs
def _style(name):
    return ev.STYLE.get(name, "trend")


def _score_entries(name: str, f: pd.DataFrame, sig: pd.DataFrame, base_tf: str) -> pd.DataFrame:
    m = sig["entry"].to_numpy(bool)
    if not m.any():
        return pd.DataFrame(columns=["signal_time", "score", "vetoed"])
    sub = f[m]
    sc = ev.score_frame(sub, 1, sub["close"], sig.loc[m, "stop"], None, _style(name), base_tf)
    return pd.DataFrame({"signal_time": [_key(t) for t in sub.index], "score": sc["score"].to_numpy(),
                         "vetoed": sc["vetoed"].to_numpy(bool),
                         **{f"c_{k}": sc[k].to_numpy() for k in ev.WEIGHTS}})


def _trades(res, sym, name, run):
    t = res.trades_df()
    if t.empty:
        return t
    t["symbol"] = sym
    t["strategy_name"] = name
    t["run"] = run
    return t[["symbol", "strategy_name", "run", "signal_time", "entry_time", "exit_time", "entry_price", "exit_price",
              "pnl", "r", "fees", "exit_reason", "notional"]]


def _bt(inst, sym, f, sig, stress):
    cfg = BTConfig(capital_constrained=False, fixed_notional=NOTIONAL, costs=CostModel(stress=stress))
    return run_backtest(inst, {sym: f}, cfg, signals={sym: sig})


def run_symbol(job: dict) -> dict:
    """Stage 1 (masks=None) or stage 3 (masks = {strategy: {signal_time: keep}})."""
    kind, sym, names, masks = job["kind"], job["sym"], job["names"], job.get("masks")
    cache = Path(job["cache"])
    t0 = time.time()
    if kind == "intraday":
        daily_raw = {sym: _daily_et(cache, sym)}
        spy = job.get("spy")
        spy_f = pd.read_parquet(spy) if spy else None
        if spy_f is not None and "session" in spy_f:
            spy_f["session"] = pd.to_datetime(spy_f["session"]).dt.date
        f = intraday_frame(cache, sym, spy_f, daily_raw)
        base_tf = "5m"
    elif kind == "daily":
        f = pd.read_parquet(job["frame"])
        f["session"] = pd.to_datetime(f["session"]).dt.date
        base_tf = "1d"
    else:
        f = pd.read_parquet(job["frame"])
        f["session"] = pd.to_datetime(f["session"]).dt.date
        base_tf = "1h"
    out = {"sym": sym, "trades": [], "scores": [], "secs": 0.0}
    if f.empty:
        return out
    if job.get("save_spy"):
        f[["close", "vwap", "roc6", "day_open", "session"]].to_parquet(job["save_spy"])
    for name in names:
        inst = BY_NAME[name]() if name != "AI_chart" else ChartAIStrategy()
        if inst.universe and sym not in inst.universe:
            continue
        sig = inst.signals(f)
        if masks is None:
            sc = _score_entries(name, f, sig, base_tf)
            sc["symbol"], sc["strategy_name"] = sym, name
            out["scores"].append(sc)
            for stress in (1.0, 2.0):
                out["trades"].append(_trades(_bt(inst, sym, f, sig, stress), sym, name,
                                             ("base" if name != "AI_chart" else "ai") + ("" if stress == 1 else "_2x")))
        else:
            keep = masks.get(name, {})
            ks = pd.Series([keep.get(_key(t), False) for t in f.index], index=f.index)
            sig2 = sig.copy()
            sig2["entry"] = sig2["entry"] & ks.to_numpy(bool)
            for stress in (1.0, 2.0):
                out["trades"].append(_trades(_bt(inst, sym, f, sig2, stress), sym, name,
                                             "confirm" + ("" if stress == 1 else "_2x")))
    out["secs"] = round(time.time() - t0, 1)
    return out


def _daily_et(cache: Path, sym: str) -> pd.DataFrame:
    d = _cache_read(cache, sym, "1Day")
    return d


# ------------------------------------------------------------------ walk-forward fitting
def fit_fold(train: pd.DataFrame) -> dict:
    """train: baseline trades (1x costs) with score/vetoed. Returns threshold + calibrator."""
    tr = train[np.isfinite(train["score"])]
    base = tr["r"].mean() if len(tr) else 0.0
    cands = []
    for th in THRESHOLDS:
        m = (tr["score"] >= th) & ~tr["vetoed"]
        if m.mean() >= MIN_KEEP and m.sum() > 0:
            cands.append((tr.loc[m, "r"].mean(), th, float(m.mean())))
    best = max(cands) if cands else None
    thr = best[1] if (best and best[0] > base) else 0
    cal = Calibrator().fit(tr["score"], (tr["r"] > 0).astype(float), before="")
    return {"threshold": thr, "train_mean_r": base, "candidates": cands, "cal": cal, "n": len(tr)}


# ------------------------------------------------------------------ metrics
def metrics(t: pd.DataFrame, start: str, end: str) -> dict:
    if t.empty:
        return {"trades": 0}
    t = t.copy()
    t["_d"] = pd.to_datetime(t["exit_time"], utc=True).dt.tz_convert("America/New_York").dt.date
    days = pd.bdate_range(start, end).date
    daily = t.groupby("_d")["pnl"].sum().reindex(days, fill_value=0.0)
    eq = daily.cumsum()
    dd = float((eq - eq.cummax()).min())
    gains, losses = t.loc[t["pnl"] > 0, "pnl"].sum(), -t.loc[t["pnl"] < 0, "pnl"].sum()
    r = t["r"].to_numpy(float)
    sd = r.std(ddof=1) if len(r) > 1 else float("nan")
    return {
        "trades": int(len(t)), "net_pnl": round(float(t["pnl"].sum()), 2),
        "expectancy_usd": round(float(t["pnl"].mean()), 3), "mean_r": round(float(r.mean()), 4),
        "t_stat_r": round(float(r.mean() / (sd / math.sqrt(len(r)))), 2) if len(r) > 1 and sd > 0 else None,
        "profit_factor": round(float(gains / losses), 3) if losses > 0 else None,
        "win_rate": round(float((t["pnl"] > 0).mean()), 4),
        "sharpe_daily_ann": round(float(daily.mean() / daily.std(ddof=1) * math.sqrt(252)), 3) if daily.std() > 0 else None,
        "max_drawdown_usd": round(dd, 2), "trades_per_day": round(len(t) / max(1, len(days)), 3),
    }


def matched_random(base: pd.DataFrame, filt: pd.DataFrame, n: int = 2000, seed: int = 11) -> dict:
    """Random filters with the same per-(strategy, year) acceptance counts, drawn from the baseline trades."""
    rng = np.random.default_rng(seed)
    b = base.assign(_y=pd.to_datetime(base["entry_time"], utc=True).dt.year)
    f = filt.assign(_y=pd.to_datetime(filt["entry_time"], utc=True).dt.year)
    groups = []
    for (s, y), g in b.groupby(["strategy_name", "_y"]):
        k = int(((f["strategy_name"] == s) & (f["_y"] == y)).sum())
        groups.append((g["r"].to_numpy(float), min(k, len(g))))
    total = sum(k for _, k in groups)
    if total == 0:
        return {"p_value": None, "random_mean_r": None}
    obs = float(f["r"].mean())
    sims = np.empty(n)
    for i in range(n):
        s = 0.0
        for arr, k in groups:
            if k:
                s += arr[rng.choice(len(arr), k, replace=False)].sum()
        sims[i] = s / total
    return {"observed_mean_r": round(obs, 4), "random_mean_r": round(float(sims.mean()), 4),
            "random_p95": round(float(np.quantile(sims, 0.95)), 4),
            "p_value": round(float((np.sum(sims >= obs) + 1) / (n + 1)), 4), "draws": n}


def by_year(t: pd.DataFrame) -> dict:
    if t.empty:
        return {}
    y = pd.to_datetime(t["entry_time"], utc=True).dt.year
    return {int(k): {"trades": int(len(g)), "mean_r": round(float(g["r"].mean()), 4), "net_pnl": round(float(g["pnl"].sum()), 2)}
            for k, g in t.groupby(y)}


# ------------------------------------------------------------------ champion (frozen Noise Area) test
def champion_test(cache: Path, log_csv: Path) -> dict:
    tl = pd.read_csv(log_csv)
    q1 = _cache_read(cache, "QQQ", "1Min")
    qd = _cache_read(cache, "QQQ", "1Day")
    if q1.empty or tl.empty:
        return {"status": "skipped: data missing"}
    r1 = rth(q1, 1)
    d = qd.copy()
    d.index = pd.Index([x.date() for x in d.index.tz_convert("America/New_York")])
    t0 = time.time()
    f, _ = mtf.build(r1, 1, ("1m", "5m", "15m", "1h"), d)
    build_s = time.time() - t0
    sess_open = {s: g.index[0] for s, g in r1.groupby("session")}
    rows, keys = [], []
    for i, tr in tl.iterrows():
        day = pd.Timestamp(tr["date"]).date()
        o = sess_open.get(day)
        if o is None:
            continue
        sig_bar = o + pd.Timedelta(minutes=int(tr["entry_m"]) - 1)    # bar that ENDS at the decision minute
        if sig_bar not in f.index:
            continue
        rows.append(f.index.get_loc(sig_bar))
        keys.append(i)
    sub = f.iloc[rows]
    t = tl.loc[keys].reset_index(drop=True)
    side = t["side"].to_numpy(float)
    entry = sub["close"].to_numpy(float)
    risk = 2.0 * t["sigma"].to_numpy(float) * entry
    stop = entry - side * risk
    tgt = entry + side * 1.5 * risk
    sc = ev.score_frame(sub.reset_index(drop=True), pd.Series(side), pd.Series(entry), pd.Series(stop),
                        pd.Series(tgt), "trend", "1m")
    t["score"] = sc["score"].to_numpy()
    t["vetoed"] = sc["vetoed"].to_numpy(bool)
    t["r"] = t["pnl"] / (2.0 * t["sigma"] * t["entry"])
    t["pnl_usd"] = t["usd"]
    t["year"] = pd.to_datetime(t["date"]).dt.year
    t["strategy_name"] = "NOISE"
    t["entry_time"] = pd.to_datetime(t["date"]).dt.tz_localize("UTC")
    folds, kept = {}, []
    for y in range(2018, 2027):
        tr_, te = t[t["year"] < y], t[t["year"] == y]
        if te.empty:
            continue
        ff = fit_fold(tr_)
        m = (te["score"] >= ff["threshold"]) & ~te["vetoed"]
        kept.append(te[m])
        folds[y] = {"threshold": ff["threshold"], "kept": int(m.sum()), "of": int(len(te)),
                    "base_mean_r": round(float(te["r"].mean()), 4),
                    "confirm_mean_r": round(float(te.loc[m, "r"].mean()), 4) if m.any() else None}
    oos = t[t["year"] >= 2018]
    conf = pd.concat(kept) if kept else oos.iloc[:0]

    def mm(x):
        days = pd.bdate_range("2018-01-01", "2026-12-04").date
        daily = x.groupby(pd.to_datetime(x["date"]).dt.date)["pnl_usd"].sum().reindex(days, fill_value=0.0)
        eq = daily.cumsum()
        g, l_ = x.loc[x["pnl_usd"] > 0, "pnl_usd"].sum(), -x.loc[x["pnl_usd"] < 0, "pnl_usd"].sum()
        return {"trades": int(len(x)), "mean_r": round(float(x["r"].mean()), 4),
                "net_usd": round(float(x["pnl_usd"].sum()), 2), "win_rate": round(float((x["pnl_usd"] > 0).mean()), 4),
                "profit_factor": round(float(g / l_), 3) if l_ > 0 else None,
                "sharpe_daily_ann": round(float(daily.mean() / daily.std() * math.sqrt(252)), 3),
                "max_drawdown_usd": round(float((eq - eq.cummax()).min()), 2)}
    better_years = sum(1 for v in folds.values() if v["confirm_mean_r"] is not None and v["confirm_mean_r"] > v["base_mean_r"])
    return {"status": "ok", "trades_matched": int(len(t)), "trades_in_log": int(len(tl)), "feature_build_s": round(build_s, 1),
            "baseline_2018_2026": mm(oos), "confirm_2018_2026": mm(conf), "folds": folds,
            "years_improved": f"{better_years}/{len(folds)}",
            "matched_random": matched_random(oos.assign(entry_time=oos["entry_time"]), conf),
            "note": ("trade-level filter on the frozen log: a skipped trade is not replaced by a later entry the same "
                     "day (the champion holds one position at a time), so this slightly understates what a live "
                     "filter could do in either direction. The champion's config is untouched.")}


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="data/cache")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "results"))
    ap.add_argument("--work", default="/tmp/chartintel-work")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--champion-log", default="/mnt/project-files/quant-trader/master-2026-12-02/champion_trade_log_2016_2026.csv")
    ap.add_argument("--symbols", default="")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    cache, out, work = Path(a.cache), Path(a.out), Path(a.work)
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    t_all = time.time()
    syms = [s for s in (a.symbols.split(",") if a.symbols else INTRADAY_UNIVERSE) if s]
    intraday = [n for n in ORIGINAL_16 if BY_NAME[n]().timeframe == "5Min"]
    daily_n = [n for n in ORIGINAL_16 if BY_NAME[n]().timeframe == "1Day"]
    crypto_n = [n for n in ORIGINAL_16 if BY_NAME[n]().timeframe == "1Hour"]

    # frames for daily + crypto (small) saved for workers
    from ..universe import DAILY_UNIVERSE
    _, dfr = daily_frames(cache, DAILY_UNIVERSE)
    jobs = []
    for s, f in dfr.items():
        p = work / f"daily_{s}.parquet"
        f.to_parquet(p)
        jobs.append({"kind": "daily", "sym": s, "names": daily_n, "frame": str(p), "cache": str(cache)})
    for s, f in crypto_frames(cache).items():
        p = work / f"crypto_{s.replace('/', '-')}.parquet"
        f.to_parquet(p)
        jobs.append({"kind": "crypto", "sym": s, "names": crypto_n, "frame": str(p), "cache": str(cache)})
    spy_p = work / "spy_feats.parquet"
    run_symbol({"kind": "intraday", "sym": "SPY", "names": [], "cache": str(cache), "save_spy": str(spy_p)})
    for s in syms:
        jobs.append({"kind": "intraday", "sym": s, "names": intraday + ["AI_chart"], "cache": str(cache),
                     "spy": str(spy_p) if s != "SPY" else None})
    log.info("stage 1: %d jobs", len(jobs))
    res1 = []
    with ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(run_symbol, jobs):
            log.info("  %s done in %ss", r["sym"], r["secs"])
            res1.append(r)
    trades = pd.concat([t for r in res1 for t in r["trades"] if len(t)], ignore_index=True)
    scores = pd.concat([s for r in res1 for s in r["scores"] if len(s)], ignore_index=True)
    trades.to_parquet(work / "trades_stage1.parquet")
    scores.to_parquet(work / "scores.parquet")

    base = trades[trades["run"] == "base"].merge(scores, on=["symbol", "strategy_name", "signal_time"], how="left")
    base["year"] = pd.to_datetime(base["entry_time"], utc=True).dt.year
    base["score"] = base["score"].astype(float)
    base["vetoed"] = base["vetoed"].fillna(True).astype(bool)

    # stage 2: walk-forward fits
    folds, cal_oos = {}, []
    sc_year = pd.to_datetime(scores["signal_time"]).dt.year
    masks: dict = {}
    for y in TEST_YEARS:
        ff = fit_fold(base[base["year"] < y])
        te = base[base["year"] == y]
        p = ff["cal"].predict(te["score"].fillna(50)) if ff["cal"].xs else np.full(len(te), ff["cal"].base_rate)
        cal_oos.append(pd.DataFrame({"p": p, "y": (te["r"] > 0).astype(float).to_numpy(),
                                     "base_rate": ff["cal"].base_rate, "ready": ff["cal"].ready}))
        folds[y] = {"threshold": ff["threshold"], "train_trades": ff["n"], "train_mean_r": round(float(ff["train_mean_r"]), 4),
                    "candidates": [{"thr": th, "train_mean_r": round(float(m), 4), "keep": round(k, 3)} for m, th, k in ff["candidates"]],
                    "calibrator_ready": ff["cal"].ready}
        sel = scores[sc_year == y]
        ok = (sel["score"] >= ff["threshold"]) & ~sel["vetoed"].astype(bool)
        for (sym, name), g in sel.assign(ok=ok).groupby(["symbol", "strategy_name"]):
            masks.setdefault((sym, name), {}).update(dict(zip(g["signal_time"], g["ok"])))
    final_cal = Calibrator().fit(base["score"], (base["r"] > 0).astype(float), before=END)
    (out / "calibration.json").write_text(final_cal.to_json())

    # stage 3: confirm-mode reruns (only the 16; AI_chart is not filtered by itself)
    jobs3 = []
    for j in jobs:
        names = [n for n in j["names"] if n != "AI_chart"]
        if not names:
            continue
        m = {n: masks.get((j["sym"], n), {}) for n in names}
        jobs3.append({**j, "names": names, "masks": m})
    log.info("stage 3: %d jobs", len(jobs3))
    res3 = []
    with ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(run_symbol, jobs3):
            res3.append(r)
    trades3 = pd.concat([t for r in res3 for t in r["trades"] if len(t)], ignore_index=True)
    allt = pd.concat([trades, trades3], ignore_index=True)
    allt.to_parquet(work / "trades_all.parquet")

    # stage 4: systems, metrics, tests
    oos_start, oos_end = f"{TEST_YEARS[0]}-01-01", END
    ent = pd.to_datetime(allt["entry_time"], utc=True)
    oos = allt[(ent >= pd.Timestamp(oos_start, tz="UTC")) & (ent <= pd.Timestamp(END, tz="UTC") + pd.Timedelta(days=1))]
    pr = {"AI_chart": 1}

    def sysx(runs):
        return system_trades(oos[oos["run"].isin(runs)], pr)
    systems = {}
    for cost, sfx in (("1x", ""), ("2x", "_2x")):
        systems[cost] = {
            "strategy_only": sysx(["base" + sfx]),
            "confirm": sysx(["confirm" + sfx]),
            "ai_only": sysx(["ai" + sfx]),
            "combined": sysx(["base" + sfx, "ai" + sfx]),
            "combined_confirm": sysx(["confirm" + sfx, "ai" + sfx]),
        }
    summary = {c: {k: metrics(v, oos_start, oos_end) for k, v in d.items()} for c, d in systems.items()}
    yearly = {k: by_year(v) for k, v in systems["1x"].items()}
    per_strategy = {}
    for k in ("strategy_only", "confirm"):
        t = systems["1x"][k]
        per_strategy[k] = {n: {"trades": int(len(g)), "mean_r": round(float(g["r"].mean()), 4),
                               "net_pnl": round(float(g["pnl"].sum()), 2)} for n, g in t.groupby("strategy_name")}
    mr = matched_random(systems["1x"]["strategy_only"], systems["1x"]["confirm"])
    co = pd.concat(cal_oos, ignore_index=True)
    cal_report = {"oos_brier": round(brier(co["p"], co["y"]), 5),
                  "oos_brier_base_rate": round(brier(co["base_rate"], co["y"]), 5),
                  "reliability": reliability(co["p"].to_numpy(), co["y"].to_numpy()),
                  "folds_ready": int(sum(1 for v in folds.values() if v["calibrator_ready"]))}
    so, cf, ai = summary["1x"]["strategy_only"], summary["1x"]["confirm"], summary["1x"]["ai_only"]
    so2, cf2, ai2 = summary["2x"]["strategy_only"], summary["2x"]["confirm"], summary["2x"]["ai_only"]
    yr_better = sum(1 for y in TEST_YEARS if yearly["confirm"].get(y, {}).get("mean_r", -9) > yearly["strategy_only"].get(y, {}).get("mean_r", 9))
    ai_years = sum(1 for y in TEST_YEARS if yearly["ai_only"].get(y, {}).get("mean_r", -1) > 0)
    crit_confirm = {
        "a_mean_r_and_sharpe_higher": bool(cf.get("mean_r", -9) > so.get("mean_r", 9) and (cf.get("sharpe_daily_ann") or -9) > (so.get("sharpe_daily_ann") or 9)),
        "b_beats_matched_random_p_lt_0.05": bool(mr.get("p_value") is not None and mr["p_value"] < 0.05),
        "c_improves_in_4_of_6_years": bool(yr_better >= 4), "years_improved": yr_better,
        "d_higher_mean_r_at_2x_costs": bool(cf2.get("mean_r", -9) > so2.get("mean_r", 9)),
    }
    crit_ai = {
        "mean_r_positive_t_gt_2": bool(ai.get("mean_r", -1) > 0 and (ai.get("t_stat_r") or 0) > 2),
        "profit_factor_gt_1.1": bool((ai.get("profit_factor") or 0) > 1.1),
        "positive_in_4_of_6_years": bool(ai_years >= 4), "years_positive": ai_years,
        "positive_at_2x_costs": bool(ai2.get("mean_r", -1) > 0),
    }
    cal_ok = cal_report["oos_brier"] < cal_report["oos_brier_base_rate"]
    confirm_pass = all(v for k, v in crit_confirm.items() if k[0] in "abcd")
    ai_pass = all(v for k, v in crit_ai.items() if k != "years_positive")
    champ = champion_test(cache, Path(a.champion_log)) if Path(a.champion_log).exists() else {"status": "skipped: no log"}
    verdict = {
        "status": "validated" if (confirm_pass or ai_pass) else "REJECTED",
        "confirm_layer": "PASS" if confirm_pass else "FAIL", "ai_only_strategy": "PASS" if ai_pass else "FAIL",
        "probabilities": "calibrated (OOS Brier beats base rate)" if cal_ok else "uncalibrated (OOS Brier does not beat base rate)",
        "recommended_mode": ("confirm" if confirm_pass else "shadow"), "generated": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "protocol": "qt/chartintel/PROTOCOL.md", "oos": f"{oos_start}..{oos_end}",
    }
    report = {"verdict": verdict, "criteria_confirm": crit_confirm, "criteria_ai_only": crit_ai, "summary": summary,
              "yearly": yearly, "per_strategy": per_strategy, "matched_random": mr, "folds": folds,
              "calibration": cal_report, "champion_noise_area": champ,
              "data": {"intraday_symbols": len(syms), "daily_symbols": len(dfr), "crypto": [j["sym"] for j in jobs if j["kind"] == "crypto"],
                       "period": f"{START}..{END}", "source": "Alpaca SIP (split/dividend adjusted), free plan"},
              "runtime_s": round(time.time() - t_all, 1)}
    (out / "validation.json").write_text(json.dumps(report, indent=1, default=str))
    (out / "verdict.json").write_text(json.dumps(verdict, indent=1))
    log.info("verdict: %s", verdict)
    return report


if __name__ == "__main__":
    main()
