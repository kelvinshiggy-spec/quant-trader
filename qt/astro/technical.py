"""The 16 original technical strategies across the expanded universe (protocol section 6).

Production defaults, signal-level mode ($10,000 per trade), next-bar fills, 1x and 2x costs.
    PYTHONPATH=. python -m qt.astro.technical ROOT OUT
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.engine import BTConfig, run_backtest
from ..chartintel.data import rth
from ..costs import CostModel
from ..strategies.features import daily_panel, hourly_crypto_features, intraday_features
from ..strategies.library import BY_NAME
from ..universe import SECTOR_ETFS

ORIGINAL_16 = ["A_momentum", "B_orb", "C1_vwap_reclaim", "C2_vwap_reversion", "D_mean_reversion", "E_trend_following",
               "F_relative_strength", "G_volume_breakout", "H_pullback", "I_intraday_reversal", "J_vol_expansion",
               "K_sector_rotation", "L_crypto_trend", "L2_crypto_reversion", "M_swing_rsi2", "N_intraday_momentum"]
DAILY = ["E_trend_following", "M_swing_rsi2"]
INTRADAY = ["A_momentum", "B_orb", "C1_vwap_reclaim", "C2_vwap_reversion", "D_mean_reversion", "F_relative_strength",
            "G_volume_breakout", "H_pullback", "I_intraday_reversal", "J_vol_expansion", "N_intraday_momentum"]
CRYPTO = ["L_crypto_trend", "L2_crypto_reversion"]
NOTIONAL = 10_000.0
COLS = ["symbol", "strategy_name", "run", "signal_time", "entry_time", "exit_time", "entry_price", "exit_price",
        "pnl", "r", "fees", "exit_reason", "notional"]


def _bt(inst, sym, f, sig, stress):
    cfg = BTConfig(capital_constrained=False, fixed_notional=NOTIONAL, costs=CostModel(stress=stress))
    t = run_backtest(inst, {sym: f}, cfg, signals={sym: sig}).trades_df()
    if t.empty:
        return t
    t["symbol"], t["strategy_name"] = sym, inst.name
    t["run"] = "base" if stress == 1 else "2x"
    return t[COLS]


def _run(inst, sym, f):
    sig = inst.signals(f)
    if not sig["entry"].any():
        return []
    return [_bt(inst, sym, f, sig, s) for s in (1.0, 2.0)]


def daily_job(args) -> list:
    path, syms, names = args
    raw = pd.read_parquet(path)
    out = []
    frames = {}
    for s, g in raw.groupby("symbol"):
        if s in syms:
            d = g.set_index("t")[["open", "high", "low", "close", "volume"]].sort_index()
            frames[s] = d
    feats = daily_panel(frames, min_len=210)
    for s, f in feats.items():
        for n in names:
            inst = BY_NAME[n]()
            if n == "K_sector_rotation" and s not in SECTOR_ETFS:
                continue
            out += _run(inst, s, f)
    return [t for t in out if len(t)]


def intraday_job(args) -> list:
    path, daily, spy_path, names, save_spy = args
    raw = pd.read_parquet(path)
    raw.index = pd.DatetimeIndex(raw.index).tz_convert("UTC")
    r = rth(raw[["open", "high", "low", "close", "volume"]], 5)
    if r.empty:
        return []
    spy_f = None
    if spy_path and Path(spy_path).exists():
        spy_f = pd.read_parquet(spy_path)
        spy_f["session"] = pd.to_datetime(spy_f["session"]).dt.date
    f = intraday_features(r, daily, spy_f, 5)
    if save_spy:
        f[["close", "vwap", "roc6", "day_open", "session"]].to_parquet(save_spy)
    sym = Path(path).stem
    out = []
    for n in names:
        out += _run(BY_NAME[n](), sym, f)
    return [t for t in out if len(t)]


def crypto_job(args) -> list:
    sym, h = args
    f = hourly_crypto_features(h)
    f["session"] = f.index.date
    out = []
    for n in CRYPTO:
        out += _run(BY_NAME[n](), sym, f)
    return [t for t in out if len(t)]


def run(root: Path, out: Path, stage: str, sel: dict, workers=4):
    out.mkdir(parents=True, exist_ok=True)
    work = root / "tech_work"
    work.mkdir(exist_ok=True)
    t0 = time.time()
    trades = []
    if stage == "daily":
        raw = pd.concat([pd.read_parquet(p) for p in sorted((root / "daily_raw").glob("batch_*.parquet"))], ignore_index=True)
        raw = raw[raw["symbol"].isin(set(sel["daily_eligible"]) | set(SECTOR_ETFS))]
        syms = sorted(raw["symbol"].unique())
        jobs = []
        for k, i in enumerate(range(0, len(syms), 60)):
            ch = syms[i:i + 60]
            p = work / f"daily_{k:03d}.parquet"
            raw[raw["symbol"].isin(ch)].to_parquet(p)
            jobs.append((str(p), set(ch), DAILY))
        sec = work / "daily_sector.parquet"
        raw[raw["symbol"].isin(SECTOR_ETFS)].to_parquet(sec)
        jobs.append((str(sec), set(SECTOR_ETFS), ["K_sector_rotation"]))
        del raw
        with ProcessPoolExecutor(workers) as ex:
            for k, res in enumerate(ex.map(daily_job, jobs)):
                trades += res
                if k % 10 == 0:
                    print(f"daily chunk {k}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
    elif stage == "crypto":
        ch = pd.read_parquet(root / "crypto" / "crypto_1Hour.parquet")
        cj = [(s, g.set_index("t")[["open", "high", "low", "close", "volume"]].sort_index()) for s, g in ch.groupby("symbol")]
        with ProcessPoolExecutor(workers) as ex:
            for res in ex.map(crypto_job, cj):
                trades += res
    else:
        syms = sel["intraday_5min"]
        raw = pd.concat([pd.read_parquet(p) for p in sorted((root / "daily_raw").glob("batch_*.parquet"))], ignore_index=True)
        daily_by_sym = {s: g.set_index("t")[["open", "high", "low", "close", "volume"]].sort_index()
                        for s, g in raw[raw["symbol"].isin(syms)].groupby("symbol")}
        del raw
        spy_p = work / "spy_feats.parquet"
        m5 = root / "min5"
        trades += intraday_job((str(m5 / "SPY.parquet"), daily_by_sym.get("SPY"), None, INTRADAY, str(spy_p)))
        ij = [(str(m5 / f"{s}.parquet"), daily_by_sym.get(s), str(spy_p), INTRADAY, None)
              for s in syms if s != "SPY" and (m5 / f"{s}.parquet").exists()]
        with ProcessPoolExecutor(workers) as ex:
            for k, res in enumerate(ex.map(intraday_job, ij)):
                trades += res
                print(f"intraday {k + 1}/{len(ij)} {time.time() - t0:.0f}s", flush=True)
    T = pd.concat(trades, ignore_index=True) if trades else pd.DataFrame(columns=COLS)
    T.to_parquet(out / f"technical_trades_{stage}.parquet")
    print(stage, "technical done", len(T), f"{time.time() - t0:.0f}s", flush=True)
    return T


if __name__ == "__main__":
    root, outp, stage = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    sel = json.loads((root / "meta" / "selection.json").read_text())
    run(root, outp, stage, sel, workers=int(sys.argv[4]) if len(sys.argv) > 4 else 4)
