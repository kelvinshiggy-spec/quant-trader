"""Big-gap first-candle breakout (BG5), assembled from the sprint's two DEV-positive families (gap-and-go and
gap fade on 7%+ gaps both say: trade big liquid gappers in the direction of the first 5-minute candle).
Rules: |gap| >= g, ADV >= $1B scanner universe, first 5-min candle direction, stop-entry at the 5-min range
extreme until 11:30, stop 0.5 x ATR14, exit at the close. Costs: measured spreads + 2 bps + fees."""
import sys, json
import numpy as np, pandas as pd
from .sweep import load, k_orb


def run(uni='1b', gap=0.07, stop_k=0.5, cutoff=120, extra_bps=0.0, long_only=0):
    X, M = load(uni)
    g = (M['o'] / M['prev_c'] - 1).abs().to_numpy() if 'o' in M else np.abs(M['gap'].to_numpy())
    keep = np.abs(M['gap'].to_numpy()) >= gap
    Xk = X[keep].astype(np.float64)
    Mk = M[keep].reset_index(drop=True)
    co = Mk['c_open'].to_numpy() + extra_bps / 1e4
    cd = Mk['c_day'].to_numpy() + extra_bps / 1e4
    res = k_orb(Xk, Mk['prev_atr14'].to_numpy(np.float64), co, cd, 5, stop_k, 0.0, cutoff, long_only, 389)
    T = Mk.assign(ret=res[:, 0], risk=res[:, 1], entry_m=res[:, 2]).dropna(subset=['ret'])
    return T
