# Phase 5: frozen Noise on REAL NQ and MNQ futures, for the QuantConnect cloud (free plan). Research only.
#
# Paste this whole file into a new QuantConnect Python project (main.py) and click Backtest. It does not trade a
# strategy: it rebuilds each regular session (09:30-16:00 New York time) of the contract that production would
# trade, replays the frozen Noise rules on it exactly as qt/core/noise_area.py + qt/masterbot/engine.py do, and
# exports one compact text record per session through the tag of one 1-contract market order (alternating buy/sell, so
# the QuantConnect equity curve is meaningless and should be ignored). Download: Overview tab ->
# "Download Results" (JSON with the orders and their tags).
#
# Rules (frozen 2026-12-02): sigma(t) = mean over the prior 14 sessions of the SAME contract of |close(t)/open - 1|;
# UB = max(open, prior close of the same contract) x (1 + sigma), LB = min(...) x (1 - sigma); checks on the closes of
# 09:59, 10:29, ..., 15:29 bars; long if close > UB and > VWAP, short if close < LB and < VWAP; fill at the next
# minute's open; exit long when close < max(UB, VWAP) (short: > min(LB, VWAP)) at a check; stop 2 band widths and
# target 3 band widths from the fill, checked on every minute from the fill minute (stop first; target needs a
# one-tick trade-through); flat at the 15:59 close. Shortened sessions (no print in the last 5 minutes) are skipped.
# Contract choice (no look-ahead): the contract with the largest regular-session volume on the PRIOR session.
# Prices are raw contract prices (no back-adjustment), so rolls cannot create artificial profits.
#
# Record format, sessions joined by ';' :
#   ROOT,YYYYMMDD,CONTRACT,FULL,OPEN,PREVCLOSE,CLOSE,HIGH,LOW,VOLUME,NTRADES[,side,em,ep,xm,xp,why,sig_e6,mae,mfe]*
#   em/xm = minute index from 09:30 (entry fill minute / exit minute), why 0 signal 1 stop 2 target 3 close,
#   sig_e6 = sigma at the decision x 1e6, mae/mfe in points.  Costs are applied afterwards (qt/phase5/analyze.py).
#   After '|': points per contract (spread model applied, no commission) for the 18 walk-forward grid cells
#   (stop 1.5/2/2.5 x target 2/3/4 x VWAP off/on, GRID order) and for 1- and 2-minute execution delay.
#   Log lines P5R|ROOT|YEAR|points x10 seeds|trades x10 seeds = random-direction null (same signal times).
from collections import deque, defaultdict
import math
import random

LOOKBACK = 14
L = 390
STOP_K, TGT_K = 2.0, 3.0
TICK = 0.25


def ffill(arr, fallback=None):
    out = list(arr)
    last = None
    for i, x in enumerate(out):
        if x is None:
            out[i] = last
        else:
            last = x
    first = next((x for x in out if x is not None), fallback)
    return [first if x is None else x for x in out]


def build_session(rows):
    """rows: dict minute -> (o, h, l, c, v). Returns arrays (o, h, l, c, v, tp) of length 390 and the full flag."""
    present = sorted(rows)
    if not present:
        return None
    full = present[-1] >= 385
    c = ffill([rows[m][3] if m in rows else None for m in range(L)])
    o = [rows[m][0] if m in rows else c[m] for m in range(L)]
    h = [rows[m][1] if m in rows else c[m] for m in range(L)]
    lo = [rows[m][2] if m in rows else c[m] for m in range(L)]
    v = [rows[m][4] if m in rows else 0.0 for m in range(L)]
    tp = [(h[m] + lo[m] + c[m]) / 3.0 if m in rows else c[m] for m in range(L)]
    return o, h, lo, c, v, tp, full


def sigma_curve(hist):
    """hist: list of LOOKBACK lists of |c/o0 - 1| (length 390)."""
    n = len(hist)
    return [sum(r[m] for r in hist) / n for m in range(L)]


def session_sim(o, h, lo, c, v, tp, sig, pc, tick=TICK, stop_k=STOP_K, tgt_k=TGT_K, vwap=True, delay=0, flip=None):
    """Exact replica of qt/masterbot/engine.noise_kernel (champion when defaults; no costs) in price space.
    delay: entries and signal exits fill at the open of minute t + delay (stops/targets only after the fill).
    flip: optional callable() -> +1/-1 replacing the direction of each new signal (random-direction null)."""
    hi_b = max(o[0], pc); lo_b = min(o[0], pc)
    trades = []
    pos = 0; ent = stp = tgt = 0.0; eb = 0; mae = mfe = 0.0; sig_e = 0.0
    pend_exit = -1; pend_side = 0; pend_t = -1; pend_sig = 0.0
    cv = ctv = 0.0; vw_prev = o[0]
    for t in range(L):
        if 30 <= t <= L - 30 and t % 30 == 0:
            d = t - 1; px = c[d]
            ub = hi_b * (1 + sig[d]); lb = lo_b * (1 - sig[d]); vw = vw_prev
            tf = min(t + delay, L - 1)
            held = pos
            if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                if delay == 0:
                    trades.append((pos, eb, ent, t, o[t], 0, sig_e, mae, mfe)); pos = 0
                else:
                    pend_exit = tf
                held = 0
            if held == 0 and pend_side == 0 and 29 <= d <= 359:
                sd = 1 if px > ub else (-1 if px < lb else 0)
                if vwap and ((sd == 1 and px < vw) or (sd == -1 and px > vw)):
                    sd = 0
                if sd != 0 and flip is not None:
                    sd = flip()
                if sd != 0:
                    pend_side = sd; pend_t = tf; pend_sig = sig[d]
        if pos != 0 and pend_exit == t:
            trades.append((pos, eb, ent, t, o[t], 0, sig_e, mae, mfe)); pos = 0; pend_exit = -1
        if pend_side != 0 and pend_t == t and pos == 0:
            pos = pend_side; ent = o[t]; eb = t; sig_e = pend_sig
            w = sig_e * ent
            stp = ent - pos * stop_k * w; tgt = ent + pos * tgt_k * w
            mae = mfe = 0.0; pend_side = 0
        if pos != 0:
            if (pos == 1 and lo[t] <= stp) or (pos == -1 and h[t] >= stp):
                fill = min(o[t], stp) if pos == 1 else max(o[t], stp)
                mae = min(mae, pos * ((lo[t] if pos == 1 else h[t]) - ent))
                trades.append((pos, eb, ent, t, fill, 1, sig_e, mae, mfe)); pos = 0; pend_exit = -1
            elif (pos == 1 and h[t] > tgt + tick) or (pos == -1 and lo[t] < tgt - tick):
                fill = max(o[t], tgt) if pos == 1 else min(o[t], tgt)
                mfe = max(mfe, pos * ((h[t] if pos == 1 else lo[t]) - ent))
                trades.append((pos, eb, ent, t, fill, 2, sig_e, mae, mfe)); pos = 0; pend_exit = -1
        if pos != 0:
            mae = min(mae, pos * ((lo[t] if pos == 1 else h[t]) - ent))
            mfe = max(mfe, pos * ((h[t] if pos == 1 else lo[t]) - ent))
        cv += v[t]; ctv += v[t] * tp[t]
        vw_prev = ctv / cv if cv > 0 else c[t]
    if pos != 0:
        trades.append((pos, eb, ent, L - 1, c[L - 1], 3, sig_e, mae, mfe))
    return trades


def gross_points(trades, tick=TICK):
    """Points per contract net of the engine's spread model: half a tick per market fill, one extra tick on stops,
    limit targets pay nothing on exit."""
    out = 0.0
    for (s, em, ep, xm, xp, why, sg, mae, mfe) in trades:
        cost = 0.5 * tick + (0.0 if why == 2 else 0.5 * tick) + (tick if why == 1 else 0.0)
        out += s * (xp - ep) - cost
    return out


GRID = [(sk, tk, vw) for sk in (1.5, 2.0, 2.5) for tk in (2.0, 3.0, 4.0) for vw in (0, 1)]
N_RAND = 10


def fmt(x, nd=2):
    return ('%.' + str(nd) + 'f') % x


def session_record(root, date, contract, full, o, h, lo, c, v, pc, trades):
    head = [root, date, contract, '1' if full else '0', fmt(o[0]), fmt(pc) if pc else 'nan', fmt(c[-1]),
            fmt(max(h)), fmt(min(lo)), str(int(sum(v))), str(len(trades))]
    for (s, em, ep, xm, xp, why, sg, mae, mfe) in trades:
        head += [str(s), str(em), fmt(ep), str(xm), fmt(xp), str(why), str(int(round(sg * 1e6))), fmt(mae), fmt(mfe)]
    return ','.join(head)


class Book:
    """Per-root bookkeeping, independent of QuantConnect (unit-testable)."""

    def __init__(self, root, tick=TICK):
        self.root = root
        self.tick = tick
        self.hist = defaultdict(lambda: deque(maxlen=LOOKBACK))   # contract -> rows of |c/o0 - 1|
        self.last_close = {}                                       # contract -> prior session 15:59 close
        self.prev_vol = {}                                         # contract -> prior session RTH volume
        self.day = defaultdict(dict)                               # contract -> minute -> (o,h,l,c,v)
        self.rand = defaultdict(float)                             # (year, seed) -> points, random direction
        self.rand_n = defaultdict(int)

    def add_bar(self, contract, m, o, h, l, c, v):
        if 0 <= m < L:
            self.day[contract][m] = (o, h, l, c, v)

    def finish_day(self, date):
        built = {k: build_session(rows) for k, rows in self.day.items()}
        ranked = sorted(self.prev_vol, key=self.prev_vol.get, reverse=True)
        chosen = next((k for k in ranked if built.get(k)), None)
        rec = None
        if chosen and built.get(chosen):
            o, h, lo, c, v, tp, full = built[chosen]
            pc = self.last_close.get(chosen)
            ok = full and pc is not None and len(self.hist[chosen]) == LOOKBACK
            tr, var = [], []
            if ok:
                sg = sigma_curve(self.hist[chosen])
                args = (o, h, lo, c, v, tp, sg, pc)
                tr = session_sim(*args, tick=self.tick)
                for (sk, tk, vw) in GRID:
                    var.append(gross_points(session_sim(*args, tick=self.tick, stop_k=sk, tgt_k=tk, vwap=bool(vw)), self.tick))
                for dl in (1, 2):
                    var.append(gross_points(session_sim(*args, tick=self.tick, delay=dl), self.tick))
                if tr:
                    yr = date[:4]
                    for k in range(N_RAND):
                        rng = random.Random(int(date) * 100 + k)
                        rt = session_sim(*args, tick=self.tick, flip=lambda r=rng: 1 if r.random() < 0.5 else -1)
                        self.rand[(yr, k)] += gross_points(rt, self.tick)
                        self.rand_n[(yr, k)] += len(rt)
            rec = session_record(self.root, date, chosen, ok, o, h, lo, c, v, pc, tr)
            if var:
                rec += '|' + ','.join(fmt(x) for x in var)
        vols = {}
        for k, b in built.items():
            if b is None:
                continue
            o, h, lo, c, v, tp, full = b
            self.hist[k].append([abs(c[m] / o[0] - 1) for m in range(L)])
            self.last_close[k] = c[-1]
            vols[k] = sum(v)
        if vols:
            self.prev_vol = vols
        self.day = defaultdict(dict)
        return rec


try:
    from AlgorithmImports import *   # noqa: F401,F403  (QuantConnect cloud)

    class NoisePhase5(QCAlgorithm):
        def Initialize(self):
            self.SetStartDate(2009, 5, 1)
            self.SetCash(10000000)
            self.SetTimeZone(TimeZones.NewYork)
            self.books = {}
            self.canon = {}
            for root, ticker in (('NQ', Futures.Indices.NASDAQ_100_E_MINI), ('MNQ', Futures.Indices.MICRO_NASDAQ_100_E_MINI)):
                f = self.AddFuture(ticker, Resolution.Minute, extendedMarketHours=True,
                                   dataNormalizationMode=DataNormalizationMode.Raw,
                                   dataMappingMode=DataMappingMode.OpenInterest, contractDepthOffset=0)
                f.SetFilter(0, 120)
                self.books[root] = Book(root)
                self.canon[f.Symbol] = root
            self.cur_date = None
            self.sent = 0

        def _root(self, sym):
            if sym in self.canon:
                return None
            if sym.SecurityType != SecurityType.Future:
                return None
            if sym.HasUnderlying:
                return None
            tick = sym.ID.Symbol
            return 'MNQ' if tick == 'MNQ' else ('NQ' if tick == 'NQ' else None)

        def OnData(self, data):
            for sym, bar in data.Bars.items():
                root = self._root(sym)
                if root is None:
                    continue
                t = bar.Time
                if self.cur_date is None:
                    self.cur_date = t.date()
                if t.date() != self.cur_date:
                    self._finish(self.cur_date, sym)
                    self.cur_date = t.date()
                m = t.hour * 60 + t.minute - 570
                self.books[root].add_bar(sym.Value, m, float(bar.Open), float(bar.High), float(bar.Low),
                                         float(bar.Close), float(bar.Volume))

        def _finish(self, date, sym):
            ds = date.strftime('%Y%m%d')
            for root in ('NQ', 'MNQ'):
                r = self.books[root].finish_day(ds)
                if r:
                    self._emit(sym, r)

        def _emit(self, sym, rec):
            q = 1 if self.sent % 2 == 0 else -1          # alternate so the export position stays 0 or 1 contract
            tag = 'P5|' + rec
            t = self.MarketOrder(sym, q, False, tag)
            self.sent += 1
            if self.sent == 1:
                self.first_len = len(tag)
                self.first_id = t.OrderId

        def OnEndOfAlgorithm(self):
            got = self.Transactions.GetOrderById(self.first_id).Tag if self.sent else ''
            self.Log('P5 records %d; tag check sent %d chars, stored %d chars' % (self.sent, getattr(self, 'first_len', 0), len(got or '')))
            for root, b in self.books.items():
                for yr in sorted(set(y for (y, k) in b.rand)):
                    self.Log('P5R|%s|%s|%s|%s' % (root, yr, ','.join(fmt(b.rand[(yr, k)]) for k in range(N_RAND)),
                                                 ','.join(str(b.rand_n[(yr, k)]) for k in range(N_RAND))))
except ImportError:
    pass
