"""Noise-area intraday momentum (Zarattini, Aziz & Barbon 2024, "Beat the Market"), exactly as tested in
qt/fastlane (PROTOCOL.md, 2026-12-02). Pure functions: no broker, no instrument, no account.

sigma(t) = mean over the prior 14 sessions of |close(t)/open - 1| (t = minute of the session, 0..389)
UB = max(open, prior close) * (1 + sigma), LB = min(open, prior close) * (1 - sigma)
Decisions only at HH:00/HH:30 from 10:00 to 15:30 (minute index t = 29, 59, ..., 359 bar closes):
  long: exit when price < max(UB, VWAP); short: exit when price > min(LB, VWAP)
  flat: long if price > UB, short if price < LB.  Orders fill at the next minute. Flat at the close."""
from __future__ import annotations
import numpy as np

LOOKBACK = 14
CHECKS = tuple(range(29, 360, 30))          # bar-close minute indices; decision effective from t + 1


def sigma_curve(prior_close: np.ndarray, prior_open: np.ndarray) -> np.ndarray:
    """prior_close: (LOOKBACK, 390) minute closes of the prior sessions, prior_open: (LOOKBACK,) session opens."""
    pc = np.asarray(prior_close, float)
    return np.mean(np.abs(pc / np.asarray(prior_open, float)[:, None] - 1), 0)


def bands(open_: float, prev_close: float, sigma: np.ndarray):
    return max(open_, prev_close) * (1 + sigma), min(open_, prev_close) * (1 - sigma)


# Frozen champion (2026-12-02, qt/master): published rules + 2-band-width stop + 3-band-width target + VWAP-side entries
CHAMPION = dict(stop_k=2.0, tgt_k=3.0, vwap_confirm=True)


def decide(pos: int, price: float, ub: float, lb: float, vwap: float, vwap_confirm: bool = False) -> tuple[bool, int]:
    """Returns (exit_now, new_position_after_this_check). vwap_confirm: long entries only above VWAP, shorts below."""
    ex = (pos == 1 and price < max(ub, vwap)) or (pos == -1 and price > min(lb, vwap))
    if ex:
        pos = 0
    if pos == 0:
        pos = 1 if price > ub else (-1 if price < lb else 0)
        if vwap_confirm and ((pos == 1 and price < vwap) or (pos == -1 and price > vwap)):
            pos = 0
    return ex, pos


def brackets(side: int, entry: float, sigma_t: float, stop_k: float = 2.0, tgt_k: float = 3.0):
    """Protective stop and profit target in price, in band widths (sigma_t x entry) from the fill."""
    w = sigma_t * entry
    return entry - side * stop_k * w, entry + side * tgt_k * w


def session_legs(c, o, v, tp, sigma, prev_close):
    """Replays one session on minute arrays. Returns legs [(side, entry_idx, entry_px, exit_idx, exit_px)]."""
    ub, lb = bands(o[0], prev_close, sigma)
    vw = np.cumsum(tp * v) / np.maximum(np.cumsum(v), 1)
    legs, pos, ent, et = [], 0, 0.0, 0
    for t in CHECKS:
        old = pos
        ex, pos = decide(pos, c[t], ub[t], lb[t], vw[t])
        if ex:
            legs.append((old, et, ent, t + 1, o[t + 1]))
        if pos != 0 and (ex or old == 0):
            ent, et = o[t + 1], t + 1
    if pos:
        legs.append((pos, et, ent, 389, c[389]))
    return legs


def day_pnl(legs, half_spread: float) -> float:
    """Net P&L per unit (share / point) of one session's legs, crossing the half spread on each side."""
    return float(sum(s * (x - e) - 2 * half_spread for s, _, e, _, x in legs))


def minute_matrix(df):
    """Long 1-min frame (t UTC, o, h, l, c, v) of one symbol -> (dates, dict of (n_days, 390) arrays, full_day mask).
    Missing minutes are forward-filled; full_day is False for shortened sessions."""
    import pandas as pd
    et = df["t"].dt.tz_convert("America/New_York")
    b = df.assign(date=et.dt.date, m=et.dt.hour * 60 + et.dt.minute - 570, tp=(df["h"] + df["l"] + df["c"]) / 3)
    b = b[(b["m"] >= 0) & (b["m"] < 390)]
    P = {k: b.pivot_table(index="date", columns="m", values=k).reindex(columns=range(390)) for k in ("o", "c", "v", "tp")}
    last = P["c"].notna().to_numpy()[:, ::-1].argmax(1)
    full = (389 - last) >= 385
    P["c"] = P["c"].ffill(axis=1).bfill(axis=1)
    P["o"] = P["o"].fillna(P["c"]); P["tp"] = P["tp"].fillna(P["c"]); P["v"] = P["v"].fillna(0)
    return list(P["c"].index), {k: v.to_numpy() for k, v in P.items()}, full


def history_unit_sigma(df, half_spread: float, n: int = 20):
    """Trailing std of the strategy's net daily P&L per unit over the last n traded full sessions, plus what the
    live session needs (sigma curve from the last LOOKBACK sessions, prior close)."""
    days, M, full = minute_matrix(df)
    c, o, v, tp = M["c"], M["o"], M["v"], M["tp"]
    pnl = []
    for i in range(LOOKBACK, len(days)):
        if not full[i]:
            continue
        L = session_legs(c[i], o[i], v[i], tp[i], sigma_curve(c[i - LOOKBACK:i], o[i - LOOKBACK:i, 0]), c[i - 1, 389])
        if L:
            pnl.append(day_pnl(L, half_spread))
    tail = pnl[-n:]
    unit = float(np.std(tail, ddof=1)) if len(tail) >= 10 else float("nan")
    return dict(unit=unit, n=len(tail), sigma=sigma_curve(c[-LOOKBACK:], o[-LOOKBACK:, 0]).tolist(),
                prev_close=float(c[-1, 389]), last_day=str(days[-1]))
