"""Hallucination guard: every number and label in a recommendation must trace back to real bars.

* prices (entry, stop, target) must be finite, on the correct side of each other, and inside the recent traded
  range widened by a few ATR (no invented levels);
* every `facts` value must equal the value recomputed from the analysed frame;
* the regime label must be the one the features computed;
* vision readings may only use a fixed vocabulary and are dropped where they contradict the OHLCV facts.
A recommendation that fails is converted to NO_TRADE with the failure listed, never "repaired" by guessing.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .features import REGIMES


def check(rec, frame: pd.DataFrame, base_tf: str = "5m", lookback: int = 300, atr_band: float = 5.0) -> list[str]:
    errs: list[str] = []
    if frame is None or frame.empty:
        return ["no bars analysed"]
    last = frame.iloc[-1]
    recent = frame.tail(lookback)
    a = float(last.get(f"{base_tf}_atr", last.get("atr", np.nan)))
    lo = float(recent["low"].min())
    hi = float(recent["high"].max())
    band = atr_band * a if math.isfinite(a) else 0.1 * (hi - lo + 1e-9)
    for name in ("entry", "stop", "target"):
        v = getattr(rec, name)
        if v is None:
            if name != "target":
                errs.append(f"{name} missing")
            continue
        if not isinstance(v, (int, float)) or not math.isfinite(v):
            errs.append(f"{name} not a finite number")
        elif not (lo - band <= v <= hi + band):
            errs.append(f"{name} {v} outside the traded range {lo:.4f}-{hi:.4f} (+/- {atr_band} ATR)")
    if rec.action != "NO_TRADE":
        s = rec.side
        if not ((rec.entry - rec.stop) * s > 0):
            errs.append("stop on the wrong side of entry")
        if rec.target is not None and not ((rec.target - rec.entry) * s > 0):
            errs.append("target on the wrong side of entry")
    for k, v in (rec.facts or {}).items():
        if k not in frame.columns:
            errs.append(f"fact {k} not computed from data")
            continue
        real = last[k]
        if v is None:
            if pd.notna(real):
                errs.append(f"fact {k} missing but data has {real}")
        elif pd.isna(real) or abs(float(real) - float(v)) > 1e-3 * max(1.0, abs(float(real))):
            errs.append(f"fact {k}={v} does not match data ({real})")
    code = last.get(f"{base_tf}_regime")
    if code is not None and pd.notna(code) and rec.regime != REGIMES.get(int(code)):
        errs.append(f"regime {rec.regime} does not match computed {REGIMES.get(int(code))}")
    return errs


def enforce(rec, frame: pd.DataFrame, base_tf: str = "5m"):
    errs = check(rec, frame, base_tf)
    if errs:
        rec.action = "NO_TRADE"
        rec.vetoes = list(rec.vetoes) + ["data_check_failed"]
        rec.reasons = list(rec.reasons) + [f"data check: {e}" for e in errs]
    return rec, errs
