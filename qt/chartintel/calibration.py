"""Score -> probability calibration (kept strictly separate from the quality score).

Isotonic regression (monotone in the score) fitted ONLY on trades that closed before the period it is applied to.
With fewer than MIN_TRADES training trades, or if the fit does not beat the base rate on its own training data,
`ready` is False and every consumer must show "uncalibrated" instead of a probability.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np

MIN_TRADES = 200


def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2)) if len(y) else float("nan")


def reliability(p: np.ndarray, y: np.ndarray, bins=(0, .3, .4, .45, .5, .55, .6, .7, 1.0001)) -> list[dict]:
    p, y = np.asarray(p, float), np.asarray(y, float)
    out = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (p >= lo) & (p < hi)
        if m.sum():
            out.append({"bin": f"{lo:.2f}-{min(hi, 1):.2f}", "n": int(m.sum()), "predicted": round(float(p[m].mean()), 4),
                        "observed": round(float(y[m].mean()), 4)})
    return out


@dataclass
class Calibrator:
    xs: list = field(default_factory=list)     # isotonic breakpoints (score)
    ys: list = field(default_factory=list)     # fitted P(win) at breakpoints
    n: int = 0
    base_rate: float = float("nan")
    fitted_before: str = ""
    ready: bool = False

    @property
    def label(self) -> str:
        return f"isotonic fit on {self.n} trades before {self.fitted_before}" if self.ready else "uncalibrated"

    def fit(self, scores, wins, before: str = "") -> "Calibrator":
        from sklearn.isotonic import IsotonicRegression
        s = np.asarray(scores, float)
        y = np.asarray(wins, float)
        ok = np.isfinite(s) & np.isfinite(y)
        s, y = s[ok], y[ok]
        self.n, self.fitted_before = int(len(s)), before
        self.base_rate = float(y.mean()) if len(y) else float("nan")
        if len(s) < MIN_TRADES:
            self.ready = False
            return self
        ir = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(s, y)
        self.xs = [float(x) for x in ir.X_thresholds_]
        self.ys = [float(v) for v in ir.y_thresholds_]
        self.ready = brier(self.predict(s), y) < brier(np.full(len(y), self.base_rate), y)
        return self

    def predict(self, scores) -> np.ndarray:
        s = np.asarray(scores, float)
        if not self.xs:
            return np.full(s.shape, self.base_rate)
        return np.interp(s, self.xs, self.ys)

    def predict_one(self, score: float) -> float:
        return round(float(self.predict([score])[0]), 4)

    def to_json(self) -> str:
        return json.dumps(self.__dict__)

    @classmethod
    def from_json(cls, s: str) -> "Calibrator":
        return cls(**json.loads(s))
