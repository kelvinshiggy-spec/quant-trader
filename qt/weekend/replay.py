"""Candle-by-candle session replay of frozen intraday strategies on 1-minute bars, with costs.

Every strategy sees only completed bars; market entries fill at the NEXT 1-minute open; stops are checked on bar
lows/highs before targets (stop first on the same bar) and fill at the worse of stop and bar open; limit fills need a
trade-through; flat at the session's minute 385 (5 minutes before the window ends).

A "session" is a fixed 390-minute window in New York time per instrument class (cash equity hours for US stocks,
ETFs and equity-index futures; the liquid part of the day for metals, energy, FX, crypto). See SESSIONS.

Costs (per side, as a fraction of price) come from COSTS: half spread + slippage (+ commission). A stop exit pays one
extra slippage unit (stops fill worse than limits). Results are returns per trade; $ figures assume $10,000 notional
per trade (or 1 micro contract for futures, see FUT).
Strategy rules are FROZEN (copied from the Dec 1-2 protocols or textbook definitions fixed before this run): nothing
here is tuned on the data it is evaluated on.
"""
from __future__ import annotations
import numpy as np
import pandas as pd

from qt.daytrade.crt_orb import CRT_GRID, ORB_GRID, crt_day, orb_day, manage, agg, vname
from qt.core import noise_area as na

# session window start (minutes after midnight New York time); 390 minutes long
SESSIONS = {"us": 570, "metal": 500, "energy": 540, "fx": 480, "crypto": 570}

# per-side cost as fraction of price: (half spread + slippage + commission)
COSTS = {
    "etf_index": 0.5e-4 + 1.0e-4,       # SPY/QQQ class: 0.5 bp half spread + 1 bp slippage
    "etf": 1.0e-4 + 2.0e-4,
    "stock": 1.5e-4 + 2.0e-4,
    "fut_index": 0.6e-4,                 # MNQ ~ half tick (0.125 pt) + $0.62 commission at NQ 21,000 x $2 ~ 0.4+0.15 bp
    "fut_other": 1.5e-4,
    "fx": 0.4e-4 + 0.2e-4,               # IDEALPRO majors: ~0.4 bp half spread + 0.2 bp commission
    "crypto": 15e-4,                      # IBKR/Paxos ~0.12-0.18% commission + spread
}

# futures contract multipliers for $ P&L per micro contract (symbol -> ($ per point, round-trip commission $))
FUT = {"MNQ": (2.0, 1.24), "NQ": (2.0, 1.24), "MES": (5.0, 1.24), "ES": (5.0, 1.24), "RTY": (5.0, 1.24),
       "YM": (0.5, 1.24), "GC": (10.0, 1.24), "MGC": (10.0, 1.24), "SI": (1000.0, 1.24), "CL": (100.0, 1.24),
       "MCL": (100.0, 1.24), "NG": (1000.0, 1.24), "6E": (12500.0, 1.24), "6J": (1250000.0, 1.24),
       "6B": (6250.0, 1.24), "ZN": (100.0, 1.24), "ZB": (100.0, 1.24)}   # micro sizes where a micro exists


def day_arrays(df: pd.DataFrame, start_min: int, min_bars: int = 300):
    """Long 1-min frame (t UTC, o h l c v) -> list of (date, A[390x4], v[390]) per session + daily ATR14 (prior)."""
    et = df["t"].dt.tz_convert("America/New_York")
    m = (et.dt.hour * 60 + et.dt.minute - start_min).to_numpy()
    d = et.dt.date.to_numpy()
    keep = (m >= 0) & (m < 390)
    X = df.loc[keep, ["o", "h", "l", "c", "v"]].to_numpy(float)
    m, d = m[keep], d[keep]
    out = []
    if not len(d):
        return out, np.array([])
    cuts = np.flatnonzero(d[1:] != d[:-1]) + 1
    for a, b in zip(np.r_[0, cuts], np.r_[cuts, len(d)]):
        if b - a < min_bars:
            continue
        idx = m[a:b]
        A = np.full((390, 5), np.nan)
        A[idx] = X[a:b]
        last = idx.max()
        if last < 385:
            continue
        A = pd.DataFrame(A).ffill().bfill().to_numpy().copy()
        miss = np.setdiff1d(np.arange(390), idx)
        if len(miss):   # missing minute = flat bar at the previous close, no volume
            A[miss, 0] = A[miss, 1] = A[miss, 2] = A[miss, 3]
            A[miss, 4] = 0
        out.append((d[a], A[:, :4].copy(), A[:, 4].copy()))
    D = pd.DataFrame([(x[0], x[1][:, 1].max(), x[1][:, 2].min(), x[1][-1, 3]) for x in out], columns=["d", "h", "l", "c"])
    pc = D["c"].shift(1)
    tr = np.maximum(D["h"] - D["l"], np.maximum((D["h"] - pc).abs(), (D["l"] - pc).abs()))
    atr = tr.rolling(14, min_periods=14).mean().shift(1).to_numpy()
    return out, atr


# ---------------------------------------------------------------- strategies (each returns trade tuples)
# trade tuple: (side, entry_px, exit_px, risk_frac, entry_m, exit_m, how)  how in {'stop','target','eod','signal'}

def _how(A, d, stop, tgt, ex, xj):
    if xj >= 385 or xj == len(A) - 1:
        return "eod"
    if tgt is not None and ((d == 1 and ex >= tgt) or (d == -1 and ex <= tgt)):
        return "target"
    return "stop"


def orb_breakout(A, atr, prev, p):
    """Classic opening-range breakout: first 1-min close beyond the N-minute range before 12:00 (m<150), enter
    next open, stop at the opposite side of the range, target EOD or 1R. One trade per day."""
    N = p["N"]
    orh, orl = A[:N, 1].max(), A[:N, 2].min()
    c = A[:, 3]
    for j in range(N, 150):
        d = 1 if c[j] > orh else (-1 if c[j] < orl else 0)
        if d:
            e = A[j + 1, 0]
            stop = orl if d == 1 else orh
            risk = abs(e - stop)
            if risk <= 0 or d * (e - stop) <= 0:
                return []
            tgt = e + d * risk * p["R"] if p["R"] else None
            ex, xj = manage(A, j + 1, d, e, stop, tgt)
            return [(d, e, ex, risk / e, j + 1, xj, _how(A, d, stop, tgt, ex, xj))]
    return []


def pdhl_sweep(A, atr, prev, p):
    """Price-action liquidity sweep of the prior session's high/low: a 5-minute bar trades beyond the prior high
    (low) and CLOSES back inside -> fade at the next 1-min open; stop beyond the sweep extreme + 0.02 ATR;
    target p['R'] x risk. Before 15:00 (m < 330); one trade per day."""
    if prev is None or not np.isfinite(atr):
        return []
    ph, pl = prev[0], prev[1]
    fo, fh, fl, fc, fend = agg(A, 5)
    for k in range(1, len(fc)):
        if fend[k] >= 330:
            break
        if fh[k] > ph and fc[k] < ph:
            d, ext = -1, fh[:k + 1].max()
        elif fl[k] < pl and fc[k] > pl:
            d, ext = 1, fl[:k + 1].min()
        else:
            continue
        j = fend[k] + 1
        e = A[j, 0]
        stop = ext - d * 0.02 * atr
        risk = abs(e - stop)
        if risk <= 0 or d * (e - stop) <= 0:
            return []
        tgt = e + d * p["R"] * risk
        ex, xj = manage(A, j, d, e, stop, tgt)
        return [(d, e, ex, risk / e, j, xj, _how(A, d, stop, tgt, ex, xj))]
    return []


def gap_fade(A, atr, prev, p):
    """Opening gap fade: |open / prior close - 1| >= g -> at 09:35-equivalent (m=5) enter toward the prior close;
    target = prior close (gap filled), stop = open -/+ 1 gap; exit at EOD otherwise."""
    if prev is None:
        return []
    pc = prev[2]
    o0 = A[0, 0]
    gap = o0 / pc - 1
    if abs(gap) < p["g"]:
        return []
    d = -1 if gap > 0 else 1
    e = A[5, 0]
    if d * (pc - e) <= 0:      # already filled
        return []
    stop = o0 - d * abs(o0 - pc)
    if d * (e - stop) <= 0:
        return []
    ex, xj = manage(A, 5, d, e, stop, pc)
    return [(d, e, ex, abs(e - stop) / e, 5, xj, _how(A, d, stop, pc, ex, xj))]


def champion(A, v, sig, prev_close, ok):
    """Frozen Improved Noise Area champion (qt/master/champion.py logic, gross; costs applied by the caller)."""
    if not ok:
        return []
    o, h, l, c = A[:, 0], A[:, 1], A[:, 2], A[:, 3]
    tp = (h + l + c) / 3
    p = na.CHAMPION
    op = o[0]
    hi_b, lo_b = max(op, prev_close), min(op, prev_close)
    cv = ctv = 0.0
    vw_prev = op
    pos, ent, et, stp, tgt, rk = 0, 0.0, 0, 0.0, 0.0, 0.0
    out = []
    for t in range(390):
        if 30 <= t <= 360 and (t - 30) % 30 == 0:
            dd = t - 1
            px = c[dd]
            ub, lb = hi_b * (1 + sig[dd]), lo_b * (1 - sig[dd])
            vw = vw_prev
            if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                out.append((pos, ent, o[t], rk, et, t, "signal")); pos = 0
            if pos == 0:
                s = 1 if px > ub else (-1 if px < lb else 0)
                if s and ((s == 1 and px < vw) or (s == -1 and px > vw)):
                    s = 0
                if s:
                    pos, ent, et = s, o[t], t
                    w = sig[dd] * ent
                    stp, tgt, rk = ent - s * p["stop_k"] * w, ent + s * p["tgt_k"] * w, p["stop_k"] * sig[dd]
        if pos:
            if (pos == 1 and l[t] <= stp) or (pos == -1 and h[t] >= stp):
                out.append((pos, ent, min(o[t], stp) if pos == 1 else max(o[t], stp), rk, et, t, "stop")); pos = 0
            elif (pos == 1 and h[t] > tgt) or (pos == -1 and l[t] < tgt):
                out.append((pos, ent, max(o[t], tgt) if pos == 1 else min(o[t], tgt), rk, et, t, "target")); pos = 0
        cv += v[t]; ctv += tp[t] * v[t]
        vw_prev = ctv / cv if cv > 0 else c[t]
    if pos:
        out.append((pos, ent, c[389], rk, et, 389, "eod"))
    return out


ORB_CLASSIC = [dict(N=n, R=r) for n in (15, 30) for r in (0, 1)]
SWEEP = [dict(R=r) for r in (1, 2)]
GAP = [dict(g=g) for g in (0.003, 0.006)]


def variants():
    """All frozen variants: name -> (family, function, params)."""
    V = {"noise_champion": ("noise_champion", None, None)}
    for p in ORB_GRID:
        V[vname("orb", p)] = ("orb_retest", orb_day, p)
    for p in CRT_GRID:
        V[vname("crt", p)] = ("crt_fvg", crt_day, p)
    for p in ORB_CLASSIC:
        V[f"orb_break|or={p['N']}m|tgt={'EOD' if not p['R'] else str(p['R']) + 'R'}"] = ("orb_breakout", orb_breakout, p)
    for p in SWEEP:
        V[f"pdhl_sweep|tgt={p['R']}R"] = ("pdhl_sweep", pdhl_sweep, p)
    for p in GAP:
        V[f"gap_fade|min={p['g'] * 100:.1f}%"] = ("gap_fade", gap_fade, p)
    return V


def run_instrument(sym: str, df: pd.DataFrame, session: str, cost_key: str, only=None) -> pd.DataFrame:
    days, atr = day_arrays(df, SESSIONS[session])
    if len(days) < 16:
        return pd.DataFrame()
    cs = COSTS[cost_key]
    V = variants()
    if only:
        V = {k: v for k, v in V.items() if k in only}
    C = np.array([x[1][:, 3] for x in days]); O0 = np.array([x[1][0, 0] for x in days])
    rows = []
    for i, (d, A, v) in enumerate(days):
        prev = (days[i - 1][1][:, 1].max(), days[i - 1][1][:, 2].min(), days[i - 1][1][-1, 3]) if i else None
        for name, (fam, fn, p) in V.items():
            if fam == "noise_champion":
                if i < na.LOOKBACK or prev is None:
                    continue
                sig = na.sigma_curve(C[i - na.LOOKBACK:i], O0[i - na.LOOKBACK:i])
                tr = champion(A, v, sig, prev[2], True)
            elif fam in ("orb_retest", "crt_fvg"):
                if not np.isfinite(atr[i]):
                    continue
                tr = [(s, e, x, r, j, xj, "") for s, e, x, r, j, xj in fn(A, atr[i], p)]
            else:
                tr = fn(A, atr[i], prev, p)
            for s, e, x, r, j, xj, how in tr:
                gross = s * (x - e) / e
                extra = cs if how == "stop" else 0.0
                net = gross - 2 * cs - extra
                # adverse / favourable excursion while open (fraction of entry)
                seg = A[j:xj + 1]
                mae = min(0.0, s * ((seg[:, 2].min() if s == 1 else seg[:, 1].max()) - e) / e) if len(seg) else 0.0
                mfe = max(0.0, s * ((seg[:, 1].max() if s == 1 else seg[:, 2].min()) - e) / e) if len(seg) else 0.0
                rows.append((name, fam, sym, d, s, e, x, gross, net, net - 2 * cs - extra, r, j, xj, how, mae, mfe))
    return pd.DataFrame(rows, columns=["variant", "family", "symbol", "date", "side", "entry", "exit", "gross", "net",
                                       "net2x", "risk", "entry_m", "exit_m", "how", "mae", "mfe"])
