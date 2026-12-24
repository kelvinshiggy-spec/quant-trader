"""Deterministic trade evaluation: setup-quality score, vetoes, levels and explanations.

The score is a fixed, pre-registered weighted sum (qt/chartintel/PROTOCOL.md); nothing here is fitted to data.
It is a QUALITY SCORE (0-100, 50 neutral), not a probability. A probability is only reported when a calibrator
fitted on earlier trades exists (calibration.py), and it is labelled with its source.

One vectorised implementation (`score_frame`) serves backtests (all bars at once) and live (one row), so research
and production cannot drift apart.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

VERSION = "1.0.0"
WEIGHTS = {"htf_trend": 20, "structure": 15, "location": 15, "vwap": 10, "momentum": 10, "patterns": 10,
           "volume": 10, "regime_fit": 10}
MIN_ROOM_R = 0.5

# strategy style: trend/breakout/momentum vs mean reversion (decides how VWAP, momentum, volume, regime are read)
STYLE = {
    "A_momentum": "trend", "B_orb": "trend", "C1_vwap_reclaim": "trend", "C2_vwap_reversion": "mr",
    "D_mean_reversion": "mr", "E_trend_following": "trend", "F_relative_strength": "trend",
    "G_volume_breakout": "trend", "H_pullback": "trend", "I_intraday_reversal": "mr", "J_vol_expansion": "trend",
    "K_sector_rotation": "trend", "L_crypto_trend": "trend", "L2_crypto_reversion": "mr", "M_swing_rsi2": "mr",
    "N_intraday_momentum": "trend", "O_tsmom": "trend", "P_dual_momentum": "trend", "Q_turn_of_month": "trend",
    "R_ibs_reversion": "mr", "S_52w_high": "trend", "L3_btc_15m_trend": "trend", "L4_crypto_washout": "mr",
    "T15_demand_zone": "mr", "AI_chart": "trend", "NOISE": "trend",
}

# which aligned timeframe prefixes to read, by base timeframe
LAYOUT = {
    "1m": {"base": "1m", "mid": ["5m", "15m"], "htf": ["1h", "1d"]},
    "5m": {"base": "5m", "mid": ["15m"], "htf": ["1h", "1d"]},
    "15m": {"base": "15m", "mid": ["1h"], "htf": ["1d"]},
    "1h": {"base": "1h", "mid": [], "htf": ["1d"]},
    "1d": {"base": "1d", "mid": [], "htf": ["1d"]},
}


def config_hash() -> str:
    return hashlib.sha1(json.dumps({"w": WEIGHTS, "room": MIN_ROOM_R, "v": VERSION}, sort_keys=True).encode()).hexdigest()[:10]


def _col(f: pd.DataFrame, name: str, default=np.nan) -> pd.Series:
    return f[name].astype(float) if name in f else pd.Series(default, index=f.index, dtype=float)


def _clip(x, lo=-1.0, hi=1.0):
    return x.clip(lo, hi) if isinstance(x, pd.Series) else max(lo, min(hi, x))


def score_frame(f: pd.DataFrame, side, entry, stop, target=None, style: str = "trend", base_tf: str = "5m",
                opposite=None) -> pd.DataFrame:
    """Score every row of an aligned frame for a trade on `side` (+1 long / -1 short).

    side/entry/stop/target/opposite: scalars or Series aligned with f. Returns components, score, vetoes, room_r."""
    lay = LAYOUT[base_tf]
    b = lay["base"]
    idx = f.index
    s = pd.Series(side, index=idx, dtype=float) if not isinstance(side, pd.Series) else side.astype(float)
    entry = pd.Series(entry, index=idx, dtype=float) if not isinstance(entry, pd.Series) else entry.astype(float)
    stop = pd.Series(stop, index=idx, dtype=float) if not isinstance(stop, pd.Series) else stop.astype(float)
    risk = (entry - stop) * s
    mr = style == "mr"
    comp = pd.DataFrame(index=idx)

    # 1. higher-timeframe trend
    parts = []
    for tf in lay["htf"]:
        parts.append(0.6 * s * _col(f, f"{tf}_trend", 0).fillna(0) + 0.4 * s * np.sign(_col(f, f"{tf}_last_break", 0).fillna(0)))
    comp["htf_trend"] = sum(parts) / len(parts) if parts else 0.0

    # 2. market structure on the base and mid timeframes (recent breaks count fully)
    parts = []
    for tf in [b] + lay["mid"]:
        lb = _col(f, f"{tf}_last_break", 0).fillna(0)
        age = _col(f, f"{tf}_last_break_age", 1e6).fillna(1e6)
        w = np.where(age <= 10, 1.0, 0.5)
        ev = _col(f, f"{tf}_bos", 0).fillna(0) + _col(f, f"{tf}_choch", 0).fillna(0)
        parts.append(_clip(s * lb * w + 0.5 * s * ev))
    comp["structure"] = sum(parts) / len(parts)

    # 3. location: room to the nearest opposing level in R, zones
    res = _col(f, f"{b}_res")
    sup = _col(f, f"{b}_sup")
    opp = pd.Series(np.where(s > 0, res, sup), index=idx)
    room = (opp - entry) * s
    room_r = (room / risk.where(risk > 0)).where(opp.notna(), 10.0)
    loc = _clip(room_r - 1.0)
    in_dem = _col(f, f"{b}_in_demand", 0).fillna(0)
    in_sup = _col(f, f"{b}_in_supply", 0).fillna(0)
    loc = _clip(loc + 0.5 * np.where(s > 0, in_dem - in_sup, in_sup - in_dem))
    comp["location"] = loc.fillna(-1.0)

    # 4. VWAP side (intraday only; not applicable to mean reversion entries, which buy below VWAP by design)
    vd = _col(f, f"{b}_vwap_dev")
    comp["vwap"] = 0.0 if mr else _clip(s * vd).fillna(0.0)

    # 5. momentum
    rsi = _col(f, f"{b}_rsi", 50).fillna(50)
    if mr:
        comp["momentum"] = _clip(s * (50 - rsi) / 20)
    else:
        parts = []
        for tf in [b] + lay["mid"]:
            parts.append(0.5 * s * np.sign(_col(f, f"{tf}_macd_h", 0).fillna(0))
                         + 0.5 * _clip(s * (_col(f, f"{tf}_rsi", 50).fillna(50) - 50) / 20))
        comp["momentum"] = sum(parts) / len(parts)

    # 6. pattern confluence (sweeps, candles, FVGs, zones, chart patterns) on the base timeframe
    def c(name):
        return _col(f, name, 0).fillna(0)
    bull = (c(f"{b}_sweep").clip(lower=0) + c("c_bull_engulf") + c("c_hammer") + c("c_morning") + c(f"{b}_in_bull_fvg")
            + c(f"{b}_in_demand") + c("p_double_bottom") + c("p_bull_flag"))
    bear = ((-c(f"{b}_sweep")).clip(lower=0) + c("c_bear_engulf") + c("c_star") + c("c_evening") + c(f"{b}_in_bear_fvg")
            + c(f"{b}_in_supply") + c("p_double_top") + c("p_bear_flag"))
    comp["patterns"] = _clip(s * (bull - bear) / 2)

    # 7. volume
    rv = _col(f, f"{b}_rvol", 1.0).fillna(1.0)
    if mr:
        comp["volume"] = _clip(rv - 1.0) * 0.5
    else:
        comp["volume"] = pd.Series(np.select([rv >= 1.5, rv >= 1.0, rv >= 0.5], [1.0, 0.5, -0.25], -1.0), index=idx)

    # 8. regime suitability
    reg = _col(f, f"{b}_regime", 0).fillna(0)
    if mr:
        rf = np.select([reg == 2, reg == 1, reg == 3], [1.0, -0.5, -0.5], 0.0)
    else:
        rf = np.select([reg == 1, reg == 2, reg == 3], [1.0, -0.5, -0.5], 0.0)
    comp["regime_fit"] = rf

    tot = sum(WEIGHTS.values())
    comp["score"] = 50 + 50 * sum(WEIGHTS[k] * comp[k] for k in WEIGHTS) / tot
    comp["room_r"] = room_r
    v_lowliq = reg == 4
    v_stop = ~(risk > 0)
    v_room = room_r < MIN_ROOM_R
    v_warm = _col(f, f"{b}_atr").isna() | _col(f, f"{lay['htf'][0]}_trend").isna()
    v_conf = pd.Series(False, index=idx) if opposite is None else pd.Series(opposite, index=idx).astype(bool)
    comp["veto_low_liquidity"] = v_lowliq
    comp["veto_bad_stop"] = v_stop
    comp["veto_no_room"] = v_room.fillna(False)
    comp["veto_warmup"] = v_warm
    comp["veto_conflict"] = v_conf
    comp["vetoed"] = v_lowliq | v_stop | comp["veto_no_room"] | v_warm | v_conf
    return comp


# ---------------------------------------------------------------- single-decision API (live + reports)
@dataclass
class Candidate:
    symbol: str
    strategy: str
    side: int                 # +1 buy, -1 sell
    entry: float              # reference price (last close / quote); the fill is the next bar
    stop: float
    target: float | None = None
    ts: str = ""


@dataclass
class Recommendation:
    symbol: str
    strategy: str
    ts: str
    action: str               # BUY | SELL | NO_TRADE
    side: int
    entry: float
    stop: float
    target: float | None
    rr: float | None
    invalidation: str
    score: float
    probability: float | None
    probability_source: str   # "uncalibrated" or "isotonic fit on N trades before <date>"
    regime: str
    components: dict
    vetoes: list
    reasons: list
    facts: dict
    version: str = VERSION
    config: str = field(default_factory=config_hash)

    def to_dict(self) -> dict:
        return asdict(self)


def _fmt(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), 4)


EXPLAIN = {
    "htf_trend": ("higher timeframes trend with the trade", "higher timeframes trend against the trade"),
    "structure": ("recent break of structure in the trade's direction", "market structure points the other way"),
    "location": ("room to the next opposing level", "next opposing level is close (little room)"),
    "vwap": ("price on the trade's side of VWAP", "price on the wrong side of VWAP"),
    "momentum": ("momentum supports the trade", "momentum against the trade"),
    "patterns": ("supporting patterns (sweep / candle / gap / zone)", "opposing patterns"),
    "volume": ("volume confirms", "weak or opposing volume"),
    "regime_fit": ("regime suits this strategy style", "regime does not suit this strategy style"),
}


def evaluate(row: pd.Series, cand: Candidate, base_tf: str = "5m", threshold: float = 50.0, calibrator=None,
             opposite: bool = False) -> Recommendation:
    """Evaluate one candidate against the latest CLOSED bar's aligned features."""
    f = row.to_frame().T
    f.index = [0]
    for col in f.columns:
        f[col] = pd.to_numeric(f[col], errors="coerce") if col != "session" else f[col]
    style = STYLE.get(cand.strategy.split("@")[0].split("+")[0], "trend")
    comp = score_frame(f, cand.side, cand.entry, cand.stop, cand.target, style, base_tf, opposite=[opposite]).iloc[0]
    b = LAYOUT[base_tf]["base"]
    risk = (cand.entry - cand.stop) * cand.side
    tgt = cand.target
    opp = row.get(f"{b}_res") if cand.side > 0 else row.get(f"{b}_sup")
    if tgt is None or not np.isfinite(tgt):
        if risk > 0 and opp is not None and np.isfinite(opp) and (opp - cand.entry) * cand.side >= 1.0 * risk:
            tgt = float(opp)
        elif risk > 0:
            tgt = cand.entry + 2.0 * risk * cand.side
    rr = ((tgt - cand.entry) * cand.side / risk) if (tgt is not None and risk > 0) else None
    vetoes = [k.replace("veto_", "") for k in ("veto_low_liquidity", "veto_bad_stop", "veto_no_room", "veto_warmup",
                                               "veto_conflict") if bool(comp[k])]
    score = float(round(comp["score"], 2))
    ok = not vetoes and score >= threshold
    action = ("BUY" if cand.side > 0 else "SELL") if ok else "NO_TRADE"
    contrib = sorted(((WEIGHTS[k] * float(comp[k]), k) for k in WEIGHTS), reverse=True)
    pos = [EXPLAIN[k][0] for v, k in contrib if v > 0][:3]
    neg = [EXPLAIN[k][1] for v, k in contrib[::-1] if v < 0][:3]
    reasons = ([f"+ {x}" for x in pos] + [f"- {x}" for x in neg] + [f"veto: {v}" for v in vetoes]
               + ([f"score {score} below threshold {threshold}"] if score < threshold and not vetoes else []))
    swing = row.get(f"{b}_sl_last") if cand.side > 0 else row.get(f"{b}_sh_last")
    inv = (f"{'close below' if cand.side > 0 else 'close above'} {round(cand.stop, 4)} (stop)")
    if swing is not None and np.isfinite(swing) and (cand.entry - swing) * cand.side > 0 and (swing - cand.stop) * cand.side > 0:
        inv += f"; structure fails on a {b} close {'below' if cand.side > 0 else 'above'} swing {round(float(swing), 4)}"
    p, psrc = (None, "uncalibrated")
    if calibrator is not None and calibrator.ready:
        p, psrc = calibrator.predict_one(score), calibrator.label
    reg_code = row.get(f"{b}_regime")
    from .features import REGIMES
    facts = {k: _fmt(row.get(k)) for k in (f"{b}_close", f"{b}_atr", f"{b}_sup", f"{b}_res", f"{b}_sl_last",
                                           f"{b}_sh_last", f"{b}_rsi", f"{b}_rvol", f"{b}_vwap_dev")
             if k in row.index}
    return Recommendation(
        symbol=cand.symbol, strategy=cand.strategy, ts=cand.ts, action=action, side=cand.side,
        entry=round(cand.entry, 4), stop=round(cand.stop, 4), target=None if tgt is None else round(float(tgt), 4),
        rr=None if rr is None else round(rr, 2), invalidation=inv, score=score, probability=p,
        probability_source=psrc,
        regime=REGIMES.get(int(reg_code), "neutral") if reg_code is not None and np.isfinite(reg_code) else "unknown",
        components={k: round(float(comp[k]), 3) for k in WEIGHTS}, vetoes=vetoes, reasons=reasons, facts=facts)
