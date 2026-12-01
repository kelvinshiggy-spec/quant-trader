"""Staged 40-strategy research sprint (owner request 2026-12-01). Research only: never touches the live bot.

PRE-REGISTERED PROTOCOL (written before any result of this sprint was seen; not changed afterwards)
------------------------------------------------------------------------------------------------
Data: Alpaca SIP bars (split/dividend adjusted), free plan. Window 2024-12-02 .. 2026-11-27 (24 months).
  Stocks/ETFs: 1-min (20-symbol subset), 5-min, and 15/30/60-min built from 5-min regular-session bars; daily.
  Crypto: 15-min (7 coins), 1-hour and daily (built from hourly, UTC days).
Universes: A = symbols earlier research used (development). B = fresh symbols no research has touched
  (qt/research/sprint_universe.py).
Periods: DEV = 2024-12-02 .. 2026-05-29. FINAL = 2026-06-01 .. 2026-11-27.
Untouched final dataset = universe B over the whole window + universe A over FINAL. It is evaluated exactly once
  (stage 4/5), after every configuration has been frozen and written to `frozen_config.json`.
Execution realism: signal on a confirmed bar, fill at the next bar's open; stop checked first; gaps fill at the
  open; spread by liquidity tier + 2 bps slippage (equities) / 0.25% taker fee + spread + 5 bps (crypto);
  SEC/TAF fees; intraday positions flat before the close.

Stage 1  rapid test: every strategy x asset group x timeframe, deployed/default parameters, universe A, DEV.
Stage 2  eliminate combos with < 30 trades (INSUFFICIENT DATA) or net mean R <= 0 (FAIL).
Stage 3  optimise survivors' small grids (stop width, reward target, entry threshold) by walk-forward on DEV
         (train 6 months, test the next 3, rolling); the walk-forward OOS trades must have mean R > 0 and >= 30
         trades. Frozen parameters = best on the whole DEV period (>= 30 trades).
Stage 4  frozen finalists on the FINAL dataset. PASS needs: >= 40 trades, mean R > 0, Holm-adjusted bootstrap
         p <= 0.05 across all finalists, profit factor >= 1.2, profit factor without the top 5% winners >= 1.0.
Stage 5  stress on the FINAL dataset: 2x and 3x costs, entry delayed one bar, 20% missed fills; PASS also needs
         mean R > 0 at 2x costs and with the delayed entry. Crash windows and Monte Carlo are reported.
         ADDED 2026-12-01 ~06:00 UTC, after stage-1 DEV results and BEFORE the FINAL data was opened: every
         surviving strategy is a long-only daily stock strategy in a rising market, so a random-entry control is
         run (same symbols, same entry frequency, same stops/exits, random entry days). PASS also needs the
         strategy's FINAL mean R to beat the random-entry control's mean R (entry timing must add value).
Stage 6  the five strongest by DEV walk-forward (chosen before FINAL is opened) are combined by the master decision
         engine (regime-gated by DEV evidence, one position per symbol, highest-priority setup first, stays in cash
         otherwise) and compared with each alone and with buy-and-hold on FINAL.
Stage 7  strategies that PASS may be recommended for paper trading only (the live-bot thread applies it).

Run: python -m qt.research.sprint --stage all --workers 4
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import zlib
import json
import logging
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.engine import BTConfig, run_backtest
from ..backtest.metrics import bootstrap_mean, holm, monte_carlo_drawdown, trade_metrics
from ..costs import CostModel
from ..data.historical import to_rth
from ..markettime import ET
from ..regime import coarse, daily_regimes
from ..strategies.eighteen import DAILY_ONLY, INTRADAY_STOCK_ONLY, NEW_BY_NAME, STRATEGY_LIST
from ..strategies.features import daily_panel, hourly_crypto_features, intraday_features
from ..strategies.library import BY_NAME
from ..universe import SECTOR_ETFS
from . import sprint_universe as U
from .walkforward import make_windows

log = logging.getLogger("sprint")

WIN_START, DEV_END = dt.date(2024, 12, 2), dt.date(2026, 5, 29)
FINAL_START, WIN_END = dt.date(2026, 6, 1), dt.date(2026, 11, 27)
CACHE = Path("data/cache")
OUT = Path("data/sprint")
FEAT = OUT / "feat"
RUNS = OUT / "runs"

EXISTING_INTRADAY = ["A_momentum", "B_orb", "C1_vwap_reclaim", "C2_vwap_reversion", "D_mean_reversion",
                     "F_relative_strength", "G_volume_breakout", "H_pullback", "I_intraday_reversal",
                     "J_vol_expansion", "N_intraday_momentum"]
EXISTING_DAILY = ["E_trend_following", "K_sector_rotation", "M_swing_rsi2", "O_tsmom", "P_dual_momentum",
                  "Q_turn_of_month", "R_ibs_reversion", "S_52w_high"]
EXISTING_CRYPTO = ["L_crypto_trend", "L2_crypto_reversion", "L3_btc_15m_trend", "L4_crypto_washout"]
FIXED_SET_DAILY = {"K_sector_rotation", "P_dual_momentum"}   # cross-sectional on fixed ETF sets: no universe B
# params the live bot runs (research DB, round 2); new strategies use their defaults
DEPLOYED = {
    "A_momentum": {"relvol": 2.5, "roc_atr": 2.5, "trail": 2.0}, "B_orb": {"or_bars": 6, "relvol": 1.2, "stop": "low"},
    "C1_vwap_reclaim": {"lookback": 6, "relvol": 1.5}, "C2_vwap_reversion": {"k": 2.0, "rsi": 20},
    "D_mean_reversion": {"band": "bb_lo", "rsi2": 10}, "E_trend_following": {"adx": 15, "trail": 3.5},
    "F_relative_strength": {"relvol": 1.5, "rs": 0.006}, "G_volume_breakout": {"range_atr": 2.0, "relvol": 4.0},
    "H_pullback": {"adx": 30}, "I_intraday_reversal": {"drop_atr": 3.0, "rsi": 35},
    "J_vol_expansion": {"relvol": 2.0, "squeeze": 0.25}, "K_sector_rotation": {"top": 2},
    "L_crypto_trend": {"trail": 4.0, "volrel": 1.0}, "L2_crypto_reversion": {"rsi": 30},
    "M_swing_rsi2": {"days": 10, "rsi2": 5}, "N_intraday_momentum": {"min_ret": 0.0025},
    "O_tsmom": {"lookback": 126, "stop_atr": 3.0}, "P_dual_momentum": {"lookback": 252, "top": 2},
    "Q_turn_of_month": {"hold": 5, "trend": 1}, "R_ibs_reversion": {"ibs": 0.1}, "S_52w_high": {"trail": 4.0},
}
PAIRS_A = [("AMD", "NVDA"), ("GOOG", "META"), ("MSFT", "AAPL"), ("XLF", "JPM"), ("XLE", "XOM"), ("GLD", "SLV"),
           ("SPY", "IWM"), ("QQQ", "XLK"), ("MU", "INTC"), ("UNH", "LLY")]
PAIRS_B = [("KO", "PEP"), ("V", "MA"), ("HD", "LOW"), ("GS", "MS"), ("BAC", "WFC"), ("CVX", "COP"), ("MRK", "PFE"),
           ("T", "VZ"), ("DUK", "SO"), ("UNP", "UPS"), ("ABT", "MDT"), ("ORCL", "CRM")]
STOCK_TFS = ["5Min", "15Min", "30Min", "1Hour"]
CRYPTO_TFS = ["15Min", "1Hour", "1Day"]
VARIANTS = {"base": {}, "cost2x": {"stress": 2.0}, "cost3x": {"stress": 3.0}, "delay1": {"delay": 1},
            "miss20": {"reject": 0.2}, "random": {"random": True}}


def cls_of(name):
    return NEW_BY_NAME.get(name) or BY_NAME[name]


def pkey(p: dict) -> str:
    return json.dumps(p, sort_keys=True)


# ------------------------------------------------------------------ data
def _read(sym, tf, feed):
    p = CACHE / f"{sym.replace('/', '-')}_{tf}_{feed}.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def daily_raw(symbols):
    out = {}
    for s in symbols:
        d = _read(s, "1Day", "sip")
        if not d.empty:
            out[s] = d
    return out


def _agg(rth5: pd.DataFrame, n: int) -> pd.DataFrame:
    et = rth5.index.tz_convert(ET)
    mos = (et.hour * 60 + et.minute) - 570
    key = [rth5["session"].to_numpy(), (mos // n).to_numpy()]
    g = rth5.groupby(key, sort=True)
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                        "close": g["close"].last(), "volume": g["volume"].sum(), "ts": g.apply(lambda x: x.index[0])})
    out = out.set_index("ts").sort_index()
    out.index.name = None
    out["session"] = out.index.tz_convert(ET).date
    return out


def stock_intraday_features(sym: str, tf: str, daily: pd.DataFrame | None, bench: pd.DataFrame | None):
    p = FEAT / f"{sym}_{tf}.parquet"
    if p.exists():
        f = pd.read_parquet(p)
        f["session"] = pd.to_datetime(f["session"]).dt.date
        return f
    if tf == "1Min":
        raw = _read(sym, "1Min", "sip")
        if raw.empty:
            return pd.DataFrame()
        bars, n = to_rth(raw, 1), 1
    else:
        raw = _read(sym, "5Min", "sip")
        if raw.empty:
            return pd.DataFrame()
        rth5 = to_rth(raw, 5)
        n = {"5Min": 5, "15Min": 15, "30Min": 30, "1Hour": 60}[tf]
        bars = rth5 if n == 5 else _agg(rth5, n)
    f = intraday_features(bars, daily, bench, n)
    f["bars_left"] = f["bars_left"] * (n / 5.0)  # in 5-minute equivalents: engine cut-offs keep their time meaning
    num = f.select_dtypes(include=[np.float64]).columns
    f[num] = f[num].astype(np.float32)
    FEAT.mkdir(parents=True, exist_ok=True)
    f.to_parquet(p)
    return f


def crypto_features(sym: str, tf: str):
    p = FEAT / f"{sym.replace('/', '-')}_{tf}.parquet"
    if p.exists():
        f = pd.read_parquet(p)
        f["session"] = pd.to_datetime(f["session"]).dt.date
        return f
    if tf == "1Day":
        h = _read(sym, "1Hour", "crypto")
        if h.empty:
            return pd.DataFrame()
        d = h.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    else:
        d = _read(sym, tf, "crypto")
        if d.empty:
            return pd.DataFrame()
        d = d[["open", "high", "low", "close", "volume"]]
    f = hourly_crypto_features(d)
    f["session"] = f.index.date
    FEAT.mkdir(parents=True, exist_ok=True)
    f.to_parquet(p)
    return f


def add_pair_z(frames: dict, pairs) -> dict:
    out = dict(frames)
    for a, b in pairs:
        if a not in frames or b not in frames:
            continue
        ca, cb = frames[a]["close"], frames[b]["close"]
        r = np.log(ca / cb.reindex(ca.index))
        z = (r - r.rolling(60, min_periods=40).mean()) / r.rolling(60, min_periods=40).std()
        out[a] = out[a].copy()
        out[b] = out[b].copy()
        out[a]["pair_z"] = z
        out[b]["pair_z"] = -z.reindex(out[b].index)
    return out


# ------------------------------------------------------------------ one backtest
def _bt(name, params, frames, tf, variant, start, end):
    cls = cls_of(name)
    st = cls(params=params)
    v = VARIANTS[variant]
    sigs = {}
    for s, f in frames.items():
        if f is None or f.empty:
            continue
        sg = st.signals(f)
        if v.get("random"):
            # random-entry control: same symbols, same entry frequency, same stop/exit rules, entry timing random
            rng = np.random.default_rng(zlib.crc32(s.encode()))
            p = float(sg["entry"].mean())
            sg = sg.copy()
            fallback = f["close"] - 2.0 * f["atr"]
            sg["stop"] = sg["stop"].where(sg["stop"] < f["close"], fallback)
            sg["entry"] = (rng.random(len(sg)) < p) & (sg["stop"] < f["close"]).to_numpy()
            if "bars_left" in f:
                sg["entry"] &= (f["bars_left"] >= 6).to_numpy()
            if "target" in sg:
                sg["target"] = sg["target"].where(sg["target"] > f["close"])
        if v.get("delay"):
            sh = sg.shift(v["delay"])
            sh["entry"] = sh["entry"].fillna(False).astype(bool)
            sh["exit_sig"] = sh["exit_sig"].fillna(False).astype(bool)
            # a delayed order is placed one bar later with the original stop; drop if the stop is now above price
            sh.loc[~(sh["stop"] < f["close"]), "entry"] = False
            sg = sh
        sigs[s] = sg
    if not sigs:
        return pd.DataFrame()
    cfg = BTConfig(capital_constrained=False, costs=CostModel(stress=v.get("stress", 1.0)), start=start, end=end,
                   reject_prob=v.get("reject", 0.0), seed=11)
    t = run_backtest(st, {s: frames[s] for s in sigs}, cfg, signals=sigs).trades_df()
    if t.empty:
        return t
    keep = ["symbol", "signal_time", "entry_time", "exit_time", "entry_price", "exit_price", "exit_reason",
            "notional", "planned_risk", "pnl", "r", "fees", "bars_held", "session"]
    t = t[keep].copy()
    t["strategy"], t["tf"], t["pkey"], t["variant"] = name, tf, pkey(params), variant
    return t


def _job_id(kind, key, specs, start, end):
    h = hashlib.sha1(json.dumps([kind, key, specs, str(start), str(end)], sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def run_job(job):
    """job = (kind, key, specs, start, end, uni). kind: 'stock' (key = symbol), 'daily' (key = group), 'crypto'
    (key = (symbol, tf)). specs = list of (strategy, params, tf, variant). Results are cached on disk so a repeated
    experiment is never recomputed."""
    kind, key, specs, start, end, uni = job
    jid = _job_id(kind, key, specs, start, end)
    p = RUNS / f"{jid}.parquet"
    if p.exists():
        return pd.read_parquet(p)
    t0 = time.time()
    outs = []
    if kind == "stock":
        sym = key
        daily = _read(sym, "1Day", "sip")
        spy_d = _read("SPY", "1Day", "sip")
        feats = {}
        for name, params, tf, variant in specs:
            if tf not in feats:
                bench = None if sym == "SPY" else stock_intraday_features("SPY", tf, spy_d, None)
                feats[tf] = stock_intraday_features(sym, tf, daily, bench)
            f = feats[tf]
            if f.empty:
                continue
            outs.append(_bt(name, params, {sym: f}, tf, variant, start, end))
    elif kind == "crypto":
        sym, tf = key
        f = crypto_features(sym, tf)
        if not f.empty:
            for name, params, tf_, variant in specs:
                outs.append(_bt(name, params, {sym: f}, tf, variant, start, end))
    elif kind == "daily":
        syms, pairs = key
        frames = daily_panel(daily_raw(list(syms) + [x for x in SECTOR_ETFS if x not in syms]))
        frames = add_pair_z(frames, pairs)
        for name, params, tf, variant in specs:
            inst = cls_of(name)()
            use = [s for s in syms if s in frames]
            if name in FIXED_SET_DAILY or (uni == "A" and name in EXISTING_DAILY and inst.universe):
                use = [s for s in inst.universe if s in frames]
            outs.append(_bt(name, params, {s: frames[s] for s in use}, "1Day", variant, start, end))
    outs = [o for o in outs if o is not None and not o.empty]
    df = pd.concat(outs, ignore_index=True) if outs else pd.DataFrame()
    if not df.empty:
        df["uni"] = uni
    RUNS.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p)
    log.info("job %s %s %d specs -> %d trades in %.0fs", kind, key if kind != "daily" else uni, len(specs),
             len(df), time.time() - t0)
    return df


# ------------------------------------------------------------------ which strategy runs where
def combos():
    """(strategy, group, tf) combos tested. group: stock_intraday | stock_daily | crypto."""
    out = []
    generic = list(NEW_BY_NAME)
    for tf in ["1Min"] + STOCK_TFS:
        for n in EXISTING_INTRADAY + [g for g in generic if g not in DAILY_ONLY]:
            out.append((n, "stock_intraday", tf))
    for n in EXISTING_DAILY + [g for g in generic if g not in INTRADAY_STOCK_ONLY]:
        out.append((n, "stock_daily", "1Day"))
    for tf in CRYPTO_TFS:
        for n in EXISTING_CRYPTO + [g for g in generic if g not in INTRADAY_STOCK_ONLY | DAILY_ONLY]:
            out.append((n, "crypto", tf))
    return out


def base_params(name, group):
    p = dict(DEPLOYED.get(name, cls_of(name)().defaults))
    if name in NEW_BY_NAME:
        p["intraday"] = group == "stock_intraday"
    return p


def grid_params(name, group):
    out = []
    for p in cls_of(name).param_sets():
        p = dict(p)
        if name in NEW_BY_NAME:
            p["intraday"] = group == "stock_intraday"
        out.append(p)
    bp = base_params(name, group)
    if pkey(bp) not in {pkey(x) for x in out}:
        out.append(bp)
    return out


def build_jobs(specs_by_combo: dict, uni: str, start, end):
    """specs_by_combo: {(name, group, tf): [(params, variant), ...]} -> parallel jobs."""
    stock_syms = {"A": U.A_INTRADAY, "B": U.B_INTRADAY}[uni]
    one_min = {"A": U.ONE_MIN_A, "B": U.ONE_MIN_B}[uni]
    crypto_syms = {"A": U.A_CRYPTO + ["PAXG/USD"], "B": U.B_CRYPTO}[uni]
    daily_syms = {"A": U.A_DAILY, "B": U.B_DAILY}[uni]
    pairs = {"A": PAIRS_A, "B": PAIRS_B}[uni]
    by_sym, by_crypto, daily_specs = {}, {}, []
    for (name, group, tf), lst in specs_by_combo.items():
        for params, variant in lst:
            spec = (name, params, tf, variant)
            if group == "stock_intraday":
                for s in (one_min if tf == "1Min" else stock_syms):
                    by_sym.setdefault(s, []).append(spec)
            elif group == "crypto":
                for s in crypto_syms:
                    if tf == "15Min" and s not in U.CRYPTO_15:
                        continue
                    by_crypto.setdefault((s, tf), []).append(spec)
            else:
                if uni == "B" and name in FIXED_SET_DAILY:
                    continue
                daily_specs.append(spec)
    jobs = []
    # split big symbol jobs so 4 workers stay busy
    for s, sp in by_sym.items():
        for i in range(0, len(sp), 60):
            jobs.append(("stock", s, sp[i:i + 60], start, end, uni))
    for k, sp in by_crypto.items():
        jobs.append(("crypto", k, sp, start, end, uni))
    for i in range(0, len(daily_specs), 8):
        jobs.append(("daily", (tuple(daily_syms), tuple(pairs)), daily_specs[i:i + 8], start, end, uni))
    # heavy 1-minute jobs first
    jobs.sort(key=lambda j: 0 if (j[0] == "stock" and any(x[2] == "1Min" for x in j[2])) else 1)
    return jobs


def run_parallel(jobs, workers):
    with ProcessPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(run_job, jobs, chunksize=1))
    res = [r for r in res if r is not None and not r.empty]
    return pd.concat(res, ignore_index=True) if res else pd.DataFrame()


# ------------------------------------------------------------------ metrics
def group_of(row_tf, sym, strategy):
    if "/" in sym:
        return "crypto"
    return "stock_daily" if row_tf == "1Day" else "stock_intraday"


def tag(trades: pd.DataFrame, regimes: pd.Series) -> pd.DataFrame:
    if trades.empty:
        return trades
    t = trades.copy()
    t["group"] = [group_of(tf, s, n) for tf, s, n in zip(t["tf"], t["symbol"], t["strategy"])]
    sess = pd.to_datetime(t["session"].astype(str)).dt.date
    lab = regimes.sort_index()
    idx = np.searchsorted(np.array(lab.index), np.array(sess), side="right") - 1
    vals = lab.to_numpy()
    t["regime"] = [coarse(vals[i]) if i >= 0 else "unknown" for i in idx]
    t["sess_date"] = sess
    t["exit_date"] = pd.to_datetime(t["exit_time"], utc=True).dt.tz_convert(ET).dt.date
    return t


def daily_r_series(t: pd.DataFrame, start, end) -> pd.Series:
    days = pd.bdate_range(start, end).date
    s = t.groupby("exit_date")["r"].sum() if not t.empty else pd.Series(dtype=float)
    return s.reindex(days, fill_value=0.0).astype(float)


def summary(t: pd.DataFrame, start, end) -> dict:
    if t is None or t.empty:
        return {"trades": 0}
    m = trade_metrics(t)
    r = t["r"].to_numpy(float)
    b = bootstrap_mean(r, n=2000)
    dr = daily_r_series(t, start, end)
    sd = dr.std(ddof=1)
    eq = dr.cumsum()
    dd = float((eq.cummax() - eq).max())
    k = max(1, int(np.ceil(len(r) * 0.05)))
    top = np.sort(r)[::-1]
    mon = t.groupby(pd.to_datetime(t["exit_date"]).dt.to_period("M"))["r"].sum()
    return {
        "trades": int(len(t)), "win_rate": m["win_rate"], "mean_r": float(r.mean()), "median_r": float(np.median(r)),
        "total_r": float(r.sum()), "pf": m["profit_factor"], "pf_ex_top5": m["pf_ex_top5pct"],
        "mean_r_ex_top5": float(top[k:].mean()) if len(top) > k else None,
        "ci_lo": b["lo"], "ci_hi": b["hi"], "p": b["p_gt0"],
        "sharpe": float(dr.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0,
        "max_dd_r": dd, "pos_months": float((mon > 0).mean()) if len(mon) else None, "months": int(len(mon)),
        "trades_per_day": float(len(t) / max(1, len(dr))), "avg_bars": m["avg_bars_held"],
    }


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        o = float(o)
        return None if np.isnan(o) else (1e9 if o == np.inf else (-1e9 if o == -np.inf else round(o, 5)))
    if isinstance(o, np.integer):
        return int(o)
    return o


# ------------------------------------------------------------------ master decision engine / portfolio sim
def portfolio_sim(trades: pd.DataFrame, start, end, capital=1000.0, risk_pct=2.0, max_positions=12,
                  max_total_alloc=1.0, allowed: dict | None = None, priority: dict | None = None,
                  daily_loss_pct=16.0, seed: int | None = None) -> dict:
    """Trade-list portfolio simulation at the live sizing ($1000, 2% risk). Entries in time order; one position per
    symbol (no duplicate exposure, conflicting signals on a held symbol are skipped); at most `max_positions`;
    total notional <= equity (cash account, no margin); size = risk / stop distance, cut if cash is short.
    allowed: {strategy|tf: set(regimes)} -> trade only where development data showed a positive edge (stays in
    cash otherwise). priority: {strategy|tf|regime: dev mean R} -> best setup first when several fire at once."""
    if trades.empty:
        return {"trades": 0, "final": capital, "ret_pct": 0.0}
    t = trades.copy()
    t["et"] = pd.to_datetime(t["entry_time"], utc=True)
    t["xt"] = pd.to_datetime(t["exit_time"], utc=True)
    t["sk"] = t["strategy"] + "|" + t["tf"]
    if allowed is not None:
        t = t[[r in allowed.get(k, set()) for k, r in zip(t["sk"], t["regime"])]]
    pr = [(priority or {}).get(f"{k}|{r}", 0.0) for k, r in zip(t["sk"], t["regime"])]
    tb = np.random.default_rng(seed).random(len(t)) if seed is not None else np.arange(len(t))
    t = t.assign(pr=pr, tb=tb).sort_values(["et", "pr", "tb"], ascending=[True, False, True])
    eq = capital
    open_pos = []  # (exit_time, symbol, notional, pnl)
    taken, skipped = [], {"duplicate_symbol": 0, "max_positions": 0, "no_cash": 0, "daily_loss_halt": 0}
    day_pnl, cur_day = 0.0, None
    risk_d = capital * risk_pct / 100
    for row in t.itertuples():
        # close positions that exited before this entry
        still = []
        for o in open_pos:
            if o[0] <= row.et:
                eq += o[3]
                d = o[0].tz_convert(ET).date()
                if d == cur_day:
                    day_pnl += o[3]
            else:
                still.append(o)
        open_pos = still
        d = row.et.tz_convert(ET).date()
        if d != cur_day:
            cur_day, day_pnl = d, 0.0
        if day_pnl <= -daily_loss_pct / 100 * capital:
            skipped["daily_loss_halt"] += 1
            continue
        if any(o[1] == row.symbol for o in open_pos):
            skipped["duplicate_symbol"] += 1
            continue
        if len(open_pos) >= max_positions:
            skipped["max_positions"] += 1
            continue
        frac = row.planned_risk / row.notional if row.notional > 0 else np.nan
        if not np.isfinite(frac) or frac <= 0:
            continue
        want = risk_d / frac
        avail = eq * max_total_alloc - sum(o[2] for o in open_pos)
        notional = min(want, avail, eq)
        if notional < 5:
            skipped["no_cash"] += 1
            continue
        pnl = row.r * risk_d * (notional / want)
        open_pos.append((row.xt, row.symbol, notional, pnl))
        taken.append({"exit_date": row.xt.tz_convert(ET).date(), "pnl": pnl, "r": row.r, "sk": row.sk,
                      "symbol": row.symbol})
    for o in open_pos:
        eq += o[3]
    if not taken:
        return {"trades": 0, "final": capital, "ret_pct": 0.0, "skipped": skipped}
    tk = pd.DataFrame(taken)
    days = pd.bdate_range(start, end).date
    daily = tk.groupby("exit_date")["pnl"].sum().reindex(days, fill_value=0.0)
    curve = capital + daily.cumsum()
    ret = daily / curve.shift(1).fillna(capital)
    sd = ret.std(ddof=1)
    dn = ret[ret < 0].std(ddof=1)
    ddp = float(((curve.cummax() - curve) / curve.cummax()).max() * 100)
    return {"trades": int(len(tk)), "final": float(curve.iloc[-1]), "ret_pct": float((curve.iloc[-1] / capital - 1) * 100),
            "sharpe": float(ret.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0,
            "sortino": float(ret.mean() / dn * np.sqrt(252)) if dn and dn > 0 else 0.0,
            "max_dd_pct": ddp, "win_rate": float((tk["pnl"] > 0).mean()),
            "trades_per_day": float(len(tk) / len(days)), "skipped": skipped,
            "by_strategy": tk.groupby("sk")["pnl"].agg(["count", "sum"]).round(2).to_dict("index"),
            "curve": {str(k): round(float(v), 2) for k, v in curve.items()}}


def portfolio_mc(trades: pd.DataFrame, start, end, n: int = 100, **kw) -> dict:
    """Same-day signals compete for limited cash, so which ones a $1000 account takes is arbitrary. Run the
    simulation with n random tie-break orders and report the spread (added after the first stage-6 run showed
    single-order results swing by more than 60 points with the order alone)."""
    runs = [portfolio_sim(trades, start, end, seed=i, **kw) for i in range(n)]
    rets = np.array([r["ret_pct"] for r in runs])
    med = runs[int(np.argsort(rets)[len(rets) // 2])]
    out = dict(med)
    out.update({"ret_pct": float(np.median(rets)), "ret_p5": float(np.percentile(rets, 5)),
                "ret_p95": float(np.percentile(rets, 95)), "prob_loss": float((rets < 0).mean()),
                "sharpe": float(np.median([r.get("sharpe", 0) for r in runs])),
                "max_dd_pct": float(np.median([r.get("max_dd_pct", 0) for r in runs])),
                "trades": int(np.median([r["trades"] for r in runs])), "orders_tested": n})
    return out


def buy_hold(sym, start, end, capital=1000.0, crypto=False):
    d = _read(sym, "1Hour", "crypto").resample("1D").last().dropna() if crypto else _read(sym, "1Day", "sip")
    d = d.copy()
    d.index = [x.tz_convert(ET).date() if not crypto else x.date() for x in d.index]
    d = d[(d.index >= start) & (d.index <= end)]
    c = d["close"]
    curve = capital * c / c.iloc[0]
    r = curve.pct_change().dropna()
    return {"ret_pct": float((curve.iloc[-1] / capital - 1) * 100),
            "max_dd_pct": float(((curve.cummax() - curve) / curve.cummax()).max() * 100),
            "sharpe": float(r.mean() / r.std() * np.sqrt(365 if crypto else 252)),
            "curve": {str(k): round(float(v), 2) for k, v in curve.items()}}


def sma200_timing(sym, start, end, capital=1000.0):
    d = _read(sym, "1Day", "sip").copy()
    d.index = [x.tz_convert(ET).date() for x in d.index]
    c = d["close"]
    on = (c > c.rolling(200).mean()).shift(1).fillna(False)  # decided at yesterday's close
    ret = c.pct_change().fillna(0) * on - on.astype(float).diff().abs().fillna(0) * 0.0002
    ret = ret[(ret.index >= start) & (ret.index <= end)]
    curve = capital * (1 + ret).cumprod()
    return {"ret_pct": float((curve.iloc[-1] / capital - 1) * 100),
            "max_dd_pct": float(((curve.cummax() - curve) / curve.cummax()).max() * 100),
            "sharpe": float(ret.mean() / ret.std() * np.sqrt(252)) if ret.std() > 0 else 0.0,
            "curve": {str(k): round(float(v), 2) for k, v in curve.items()}}


# ------------------------------------------------------------------ stage driver
def regimes_series() -> pd.Series:
    raw = daily_raw(["SPY"] + SECTOR_ETFS)
    spy = raw["SPY"].copy()
    spy.index = [x.tz_convert(ET).date() for x in spy.index]
    sec = {}
    for k in SECTOR_ETFS:
        if k in raw:
            x = raw[k].copy()
            x.index = [y.tz_convert(ET).date() for y in x.index]
            sec[k] = x
    return daily_regimes(spy, sec)["label"]


def ckey(name, group, tf):
    return f"{name}|{group}|{tf}"


def _combo_trades(t, name, group, tf):
    return t[(t["strategy"] == name) & (t["group"] == group) & (t["tf"] == tf)]


def best_breakdowns(t: pd.DataFrame) -> dict:
    out = {}
    if t.empty:
        return out
    a = t.groupby("symbol")["r"].agg(["count", "mean", "sum"])
    a = a[a["count"] >= 10].sort_values("sum", ascending=False)
    out["best_assets"] = [{"symbol": s, "trades": int(r["count"]), "mean_r": float(r["mean"]), "total_r": float(r["sum"])}
                          for s, r in a.head(5).iterrows()]
    out["worst_assets"] = [{"symbol": s, "trades": int(r["count"]), "mean_r": float(r["mean"]), "total_r": float(r["sum"])}
                           for s, r in a.tail(3).iterrows()]
    g = t.groupby("regime")["r"].agg(["count", "mean", "sum"])
    out["by_regime"] = {k: {"trades": int(v["count"]), "mean_r": float(v["mean"]), "total_r": float(v["sum"])}
                        for k, v in g.iterrows()}
    return out


def stage1(workers, include_1min=True, only_1min=False):
    reg = regimes_series()
    cs = [c for c in combos() if (include_1min or c[2] != "1Min") and (not only_1min or c[2] == "1Min")]
    specs = {c: [(base_params(c[0], c[1]), "base")] for c in cs}
    t0 = time.time()
    t = tag(run_parallel(build_jobs(specs, "A", WIN_START, DEV_END), workers), reg)
    log.info("stage 1: %d trades in %.0fs", len(t), time.time() - t0)
    rows = []
    for name, group, tf in cs:
        x = _combo_trades(t, name, group, tf) if not t.empty else t
        s = summary(x, WIN_START, DEV_END)
        st = "INSUFFICIENT DATA" if s["trades"] < 30 else ("FAIL" if s["mean_r"] <= 0 else "SURVIVE")
        rows.append({"combo": ckey(name, group, tf), "strategy": name, "group": group, "tf": tf,
                     "stage1": s, "stage2": st})
    return t, rows


def walk_forward_combo(x: pd.DataFrame, base_k: str):
    wins = make_windows(WIN_START, DEV_END, 6, 3)
    oos, logw = [], []
    for w in wins:
        tr = x[(x["sess_date"] >= w.train_start) & (x["sess_date"] <= w.train_end)]
        g = tr.groupby("pkey")["r"].agg(["mean", "count"])
        g = g[g["count"] >= 30]
        best = g["mean"].idxmax() if len(g) else base_k
        te = x[(x["pkey"] == best) & (x["sess_date"] >= w.test_start) & (x["sess_date"] <= w.test_end)]
        oos.append(te)
        logw.append({"test": f"{w.test_start}..{w.test_end}", "chosen": best, "test_trades": int(len(te)),
                     "test_mean_r": float(te["r"].mean()) if len(te) else None})
    o = pd.concat(oos) if oos else x.iloc[0:0]
    g = x.groupby("pkey")["r"].agg(["mean", "count"])
    g = g[g["count"] >= 30]
    frozen = g["mean"].idxmax() if len(g) else base_k
    return o, logw, frozen, wins[0].test_start


def stage3(rows, workers, t1):
    reg = regimes_series()
    surv = [r for r in rows if r["stage2"] == "SURVIVE"]
    specs = {(r["strategy"], r["group"], r["tf"]): [(p, "base") for p in grid_params(r["strategy"], r["group"])]
             for r in surv}
    t0 = time.time()
    t = tag(run_parallel(build_jobs(specs, "A", WIN_START, DEV_END), workers), reg)
    log.info("stage 3: %d trades in %.0fs", len(t), time.time() - t0)
    frozen = {}
    for r in surv:
        x = _combo_trades(t, r["strategy"], r["group"], r["tf"])
        bk = pkey(base_params(r["strategy"], r["group"]))
        o, logw, fk, wf_start = walk_forward_combo(x, bk)
        r["wf"] = summary(o, wf_start, DEV_END)
        r["wf_windows"] = logw
        r["grid"] = {k: summary(v, WIN_START, DEV_END) for k, v in x.groupby("pkey")}
        r["frozen_params"] = json.loads(fk)
        fx = x[x["pkey"] == fk]
        r["dev_frozen"] = summary(fx, WIN_START, DEV_END)
        r["dev_breakdown"] = best_breakdowns(fx)
        ok = r["wf"]["trades"] >= 30 and r["wf"]["mean_r"] > 0
        r["stage3"] = "FINALIST" if ok else ("INSUFFICIENT DATA" if r["wf"]["trades"] < 30 else "FAIL")
        if ok:
            byreg = fx.groupby("regime")["r"].agg(["mean", "count"])
            allowed = sorted(byreg[(byreg["mean"] > 0) & (byreg["count"] >= 20)].index)
            frozen[r["combo"]] = {"strategy": r["strategy"], "group": r["group"], "tf": r["tf"], "params": json.loads(fk),
                                  "allowed_regimes": allowed,
                                  "priority": {k: float(v) for k, v in byreg["mean"].items()},
                                  "wf_sharpe": r["wf"]["sharpe"], "wf_mean_r": r["wf"]["mean_r"]}
    return t, rows, frozen


def pick_top5(frozen: dict, dev_trades: pd.DataFrame) -> list:
    """Pre-registered: rank finalists by dev walk-forward Sharpe; take greedily, skipping a candidate from an already
    chosen strategy family (list number) or whose dev daily R correlates > 0.7 with a chosen one."""
    fam = {}
    for num, (_, impls) in STRATEGY_LIST.items():
        for i in impls:
            fam.setdefault(i, num)
    order = sorted(frozen, key=lambda k: -(frozen[k]["wf_sharpe"] or -9))
    chosen, series = [], {}
    for k in order:
        f = frozen[k]
        x = dev_trades[(dev_trades["strategy"] == f["strategy"]) & (dev_trades["tf"] == f["tf"])
                       & (dev_trades["group"] == f["group"]) & (dev_trades["pkey"] == pkey(f["params"]))]
        s = daily_r_series(x, WIN_START, DEV_END)
        if any(fam.get(f["strategy"], f["strategy"]) == fam.get(frozen[c]["strategy"], frozen[c]["strategy"]) for c in chosen):
            continue
        if any(s.corr(series[c]) > 0.7 for c in chosen):
            continue
        chosen.append(k)
        series[k] = s
        if len(chosen) == 5:
            break
    return chosen


def stage45(frozen, workers):
    reg = regimes_series()
    specs = {}
    for k, f in frozen.items():
        specs[(f["strategy"], f["group"], f["tf"])] = [(f["params"], v) for v in VARIANTS]
    t0 = time.time()
    tb = run_parallel(build_jobs(specs, "B", WIN_START, WIN_END), workers)
    ta = run_parallel(build_jobs(specs, "A", FINAL_START, WIN_END), workers)
    t = tag(pd.concat([x for x in (ta, tb) if not x.empty], ignore_index=True), reg) if not (ta.empty and tb.empty) else pd.DataFrame()
    log.info("stage 4/5: %d trades in %.0fs", len(t), time.time() - t0)
    return t


def evaluate_final(frozen, tf_all: pd.DataFrame, dev3: pd.DataFrame):
    res, pvals = {}, {}
    for k, f in frozen.items():
        x = tf_all[(tf_all["strategy"] == f["strategy"]) & (tf_all["group"] == f["group"]) & (tf_all["tf"] == f["tf"])]
        r = {}
        for v in VARIANTS:
            xv = x[x["variant"] == v]
            r[v] = summary(xv, WIN_START, WIN_END)
        base = x[x["variant"] == "base"]
        r["final_B"] = summary(base[base["uni"] == "B"], WIN_START, WIN_END)
        r["final_A_lastmonths"] = summary(base[base["uni"] == "A"], FINAL_START, WIN_END)
        r["breakdown"] = best_breakdowns(base)
        gated = base[base["regime"].isin(f["allowed_regimes"])]
        r["regime_gated"] = summary(gated, WIN_START, WIN_END)
        r["mc"] = monte_carlo_drawdown(base["r"].to_numpy(), risk_per_trade=0.02,
                                       n_trades=int(min(2000, max(50, r["base"].get("trades_per_day", 0) * 252))) if r["base"]["trades"] else 50,
                                       sims=3000, start=1000.0, ruin_dd=0.25) if len(base) >= 20 else {}
        # crash windows: dev tariff sell-off (A), and the final dataset's high-vol / sell-off days
        d = dev3[(dev3["strategy"] == f["strategy"]) & (dev3["group"] == f["group"]) & (dev3["tf"] == f["tf"])
                 & (dev3["pkey"] == pkey(f["params"]))]
        cw = d[(d["sess_date"] >= dt.date(2025, 2, 19)) & (d["sess_date"] <= dt.date(2025, 4, 30))]
        r["crash_2025_tariff"] = summary(cw, dt.date(2025, 2, 19), dt.date(2025, 4, 30))
        r["final_stress_regimes"] = summary(base[base["regime"].isin(["high_vol", "selloff"])], WIN_START, WIN_END)
        res[k] = r
        pvals[k] = r["base"].get("p", 1.0) if r["base"]["trades"] >= 5 else 1.0
    adj = holm(pvals) if pvals else {}
    for k, r in res.items():
        b = r["base"]
        r["holm_p"] = adj.get(k, 1.0)
        if b["trades"] < 40:
            cls = "INSUFFICIENT DATA"
        else:
            checks = {"mean_r>0": b["mean_r"] > 0, "holm_p<=0.05": r["holm_p"] <= 0.05, "pf>=1.2": b["pf"] >= 1.2,
                      "pf_ex_top5>=1.0": b["pf_ex_top5"] >= 1.0,
                      "cost2x_mean_r>0": r["cost2x"].get("mean_r", -1) > 0,
                      "delay1_mean_r>0": r["delay1"].get("mean_r", -1) > 0,
                      "beats_random_entry": b["mean_r"] > (r["random"].get("mean_r") if r["random"].get("trades") else -9)}
            r["checks"] = checks
            cls = "PASS" if all(checks.values()) else "FAIL"
            if cls == "FAIL" and b["mean_r"] > 0 and b["pf"] >= 1.1 and b["p"] <= 0.10 and checks["cost2x_mean_r>0"]:
                cls = "FAIL (promising)"
        r["classification"] = cls
    return res


def stage6(frozen, top5, tf_all):
    base = tf_all[tf_all["variant"] == "base"].copy()
    base["sk"] = base["strategy"] + "|" + base["tf"]
    out = {}
    windows = {"B_full": ("B", WIN_START, WIN_END), "all_final6m": (None, FINAL_START, WIN_END)}
    def sel(df, k):
        return df[(df["strategy"] == frozen[k]["strategy"]) & (df["tf"] == frozen[k]["tf"]) & (df["group"] == frozen[k]["group"])]
    allowed = {frozen[k]["strategy"] + "|" + frozen[k]["tf"]: set(frozen[k]["allowed_regimes"]) for k in top5}
    prio = {}
    for k in top5:
        for rg, v in frozen[k]["priority"].items():
            prio[f'{frozen[k]["strategy"]}|{frozen[k]["tf"]}|{rg}'] = v
    for wname, (uni, a, b) in windows.items():
        w = base[(base["sess_date"] >= a) & (base["sess_date"] <= b)]
        if uni:
            w = w[w["uni"] == uni]
        o = {"alone": {}, "alone_gated": {}}
        for k in top5:
            x = sel(w, k)
            o["alone"][k] = portfolio_mc(x, a, b)
            o["alone_gated"][k] = portfolio_mc(x, a, b, allowed=allowed)
        m = pd.concat([sel(w, k) for k in top5]) if top5 else w.iloc[0:0]
        o["combined_ungated"] = portfolio_mc(m, a, b)
        o["master_engine"] = portfolio_mc(m, a, b, allowed=allowed, priority=prio)
        allf = pd.concat([sel(w, k) for k in frozen]) if frozen else w.iloc[0:0]
        o["all_finalists_ungated"] = portfolio_mc(allf, a, b, n=40)
        o["benchmarks"] = {"SPY_buy_hold": buy_hold("SPY", a, b), "QQQ_buy_hold": buy_hold("QQQ", a, b),
                           "BTC_buy_hold": buy_hold("BTC/USD", a, b, crypto=True),
                           "SPY_sma200_timing": sma200_timing("SPY", a, b), "cash": {"ret_pct": 0.0, "max_dd_pct": 0.0}}
        out[wname] = o
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-1min", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    OUT.mkdir(parents=True, exist_ok=True)
    T = time.time()
    if a.stage in ("all", "dev"):
        t1, rows = stage1(a.workers, include_1min=not a.no_1min)
        t1.to_parquet(OUT / "stage1_trades.parquet")
        t3, rows, frozen = stage3(rows, a.workers, t1)
        t3.to_parquet(OUT / "stage3_trades.parquet")
        top5 = pick_top5(frozen, t3) if frozen else []
        meta = {"frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "git_commit": os.popen("git rev-parse HEAD").read().strip(), "top5": top5, "finalists": frozen}
        (OUT / "frozen_config.json").write_text(json.dumps(_clean(meta), indent=1, default=str))
        (OUT / "dev_rows.json").write_text(json.dumps(_clean(rows), default=str))
        log.info("DEV DONE: %d combos, %d finalists, top5=%s, %.0fs", len(rows), len(frozen), top5, time.time() - T)
    if a.stage == "dev1m":
        rows0 = json.loads((OUT / "dev_rows.json").read_text())
        t30 = pd.read_parquet(OUT / "stage3_trades.parquet")
        t30["sess_date"] = pd.to_datetime(t30["sess_date"]).dt.date
        meta0 = json.loads((OUT / "frozen_config.json").read_text())
        t1, rows = stage1(a.workers, only_1min=True)
        t1.to_parquet(OUT / "stage1_trades_1min.parquet")
        t3, rows, frozen = stage3(rows, a.workers, t1)
        t3all = pd.concat([x for x in (t30, t3) if not x.empty], ignore_index=True)
        t3all.to_parquet(OUT / "stage3_trades.parquet")
        frozen_all = dict(meta0["finalists"])
        frozen_all.update(frozen)
        top5 = pick_top5(frozen_all, t3all) if frozen_all else []
        meta = {"frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "git_commit": os.popen("git rev-parse HEAD").read().strip(), "top5": top5, "finalists": frozen_all}
        (OUT / "frozen_config.json").write_text(json.dumps(_clean(meta), indent=1, default=str))
        (OUT / "dev_rows.json").write_text(json.dumps(_clean(rows0 + rows), default=str))
        log.info("DEV1M DONE: %d 1-min combos, %d new finalists, top5=%s", len(rows), len(frozen), top5)
    if a.stage == "stage6":
        meta = json.loads((OUT / "frozen_config.json").read_text())
        tfin = pd.read_parquet(OUT / "final_trades.parquet")
        tfin["sess_date"] = pd.to_datetime(tfin["sess_date"]).dt.date
        fin = json.loads((OUT / "final_results.json").read_text())
        fin["portfolio"] = _clean(stage6(meta["finalists"], meta["top5"], tfin))
        (OUT / "final_results.json").write_text(json.dumps(fin, default=str))
        log.info("STAGE6 DONE %.0fs", time.time() - T)
    if a.stage in ("all", "final"):
        meta = json.loads((OUT / "frozen_config.json").read_text())
        frozen, top5 = meta["finalists"], meta["top5"]
        t3 = pd.read_parquet(OUT / "stage3_trades.parquet")
        t3["sess_date"] = pd.to_datetime(t3["sess_date"]).dt.date
        tfin = stage45(frozen, a.workers)
        tfin.to_parquet(OUT / "final_trades.parquet")
        res = evaluate_final(frozen, tfin, t3)
        port = stage6(frozen, top5, tfin)
        (OUT / "final_results.json").write_text(json.dumps(_clean({"final": res, "portfolio": port}), default=str))
        log.info("FINAL DONE %.0fs", time.time() - T)


if __name__ == "__main__":
    main()
