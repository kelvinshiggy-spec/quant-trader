"""Phase 4 section 4: new complementary families C1-C5 (qt/phase4/PROTOCOL.md section 4).

python -m qt.phase4.complements dev        -> DEV grid + gates, data/phase4/complements_dev.csv
python -m qt.phase4.complements val        -> VAL check of DEV survivors, writes qt/phase4/selection.json
python -m qt.phase4.complements test       -> TEST (once, only after selection.json is committed)

Returns-space conventions of qt/complement/kernels.py (decision at bar t uses bars < t, fill at the open of bar t;
half a tick per market fill, one extra tick on stops, a limit target needs a one-tick trade-through). VWAP at bar t
uses bars < t. Implementation details the protocol left open are fixed here BEFORE any result:
  C1  breakout = Noise's own band test at a 30-min check 10:00-15:00; failure = a 1-minute close back inside the band
      within k minutes; entry next bar, one per session, last entry 15:30. VWAP exit = trade through the running VWAP.
  C2  quiet = no close outside the band at checks 10:00-12:00; minute scan 12:30-15:25; one per session.
  C3  spread z uses the same check time's spread over the prior 20 sessions (std about 0); leader = larger |return|;
      the laggard is traded in the leader's direction; stop 2 band widths of the laggard; one per session.
  C4  value area from the prior session's 1-minute volume at typical price, 0.02% bins, 70% around the POC; entry after
      the 2nd consecutive 30-min close inside (checks 10:00-15:00); stop 1 tick beyond the session extreme so far.
  C5  drive = close of minute m-1 vs open in band widths sig[m-1]; retrace measured at minute m+29 vs the drive's
      extreme close; entry at m+30 against the drive, stop 1 tick beyond the extreme high/low so far, hold to close."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit
from scipy import stats

from qt.complement import data as CD
from qt.complement import kernels as K
from qt.complement import strategies as S

OUT = Path('data/phase4'); OUT.mkdir(parents=True, exist_ok=True)
DEV = ('2016-03-01', '2021-12-31'); VAL = ('2022-01-01', '2023-12-31'); TEST = ('2024-01-01', '2026-12-31')
SEL = Path('qt/phase4/selection.json')


@njit(cache=True)
def _vwap_row(tp, v, i, L):
    out = np.empty(L)        # out[t] = VWAP of bars < t (out[0] = open proxy tp[0])
    cv = 0.0; ctv = 0.0
    for t in range(L):
        out[t] = ctv / cv if cv > 0 else tp[i, 0]
        cv += v[i, t]; ctv += v[i, t] * tp[i, t]
    return out


@njit(cache=True)
def _hold(o, h, l, c, i, t0, L, side, ent, stp, tgt, vw, use_vw, tex, hs, tick):
    """From bar t0: stop, fixed target (tgt != 0), running-VWAP target (use_vw), time exit tex, else session close."""
    mae = 0.0; mfe = 0.0
    for t in range(t0, L):
        if t >= tex:
            return t, o[i, t], side * (o[i, t] - ent) - 2 * hs, mae, mfe, 4
        if (side == 1 and l[i, t] <= stp) or (side == -1 and h[i, t] >= stp):
            fill = min(o[i, t], stp) if side == 1 else max(o[i, t], stp)
            mae = min(mae, side * ((l[i, t] if side == 1 else h[i, t]) - ent))
            return t, fill, side * (fill - ent) - 2 * hs - tick, mae, mfe, 1
        g = tgt
        if use_vw:
            g = vw[t]
            if side * (g - ent) <= 0:      # VWAP already behind the entry: no profit target this bar
                g = 0.0
        if g != 0.0 and ((side == 1 and h[i, t] > g + tick) or (side == -1 and l[i, t] < g - tick)):
            fill = max(o[i, t], g) if side == 1 else min(o[i, t], g)
            return t, fill, side * (fill - ent) - hs, mae, side * (fill - ent), 2
        mae = min(mae, side * ((l[i, t] if side == 1 else h[i, t]) - ent))
        mfe = max(mfe, side * ((h[i, t] if side == 1 else l[i, t]) - ent))
    return L - 1, c[i, L - 1], side * (c[i, L - 1] - ent) - 2 * hs, mae, mfe, 3


@njit(cache=True)
def c1_failed_breakout(o, h, l, c, v, tp, sig, pref, ok, kmin, stop_k, exit_mode, hs, tick):
    n, L = o.shape
    out = np.full((n, K.NF), np.nan); k = 0
    for i in range(n):
        if not ok[i]:
            continue
        hi_b = max(o[i, 0], pref[i]); lo_b = min(o[i, 0], pref[i])
        vw = _vwap_row(tp, v, i, L)
        done = False
        for t in range(30, 331, 30):
            if done:
                break
            d = t - 1
            ub = hi_b * (1 + sig[i, d]); lb = lo_b * (1 - sig[i, d])
            s = 0
            if c[i, d] > ub:
                s = 1
            elif c[i, d] < lb:
                s = -1
            if s == 0:
                continue
            for u in range(t, min(t + kmin, L - 2)):
                if (s == 1 and c[i, u] < ub) or (s == -1 and c[i, u] > lb):
                    e = u + 1
                    if e > 360:
                        break
                    side = -s; ent = o[i, e]; w = sig[i, d] * ent
                    stp = ent - side * stop_k * w
                    tgt = 0.0
                    if exit_mode == 1:
                        tgt = lb if side == -1 else ub
                    xb, xp, pnl, mae, mfe, why = _hold(o, h, l, c, i, e, L, side, ent, stp, tgt, vw, exit_mode == 0,
                                                       10 ** 6, hs, tick)
                    K._put(out, k, i, side, e, xb, ent, xp, stop_k * w, pnl, mae, mfe, why, 1.0); k += 1
                    done = True
                    break
            if not done:
                done = True        # only the session's first breakout is eligible
    return out[:k]


@njit(cache=True)
def c2_quiet_reversion(o, h, l, c, v, tp, sig, pref, ok, z, hs, tick):
    n, L = o.shape
    out = np.full((n, K.NF), np.nan); k = 0
    for i in range(n):
        if not ok[i]:
            continue
        hi_b = max(o[i, 0], pref[i]); lo_b = min(o[i, 0], pref[i])
        quiet = True
        for t in range(30, 151, 30):
            d = t - 1
            if c[i, d] > hi_b * (1 + sig[i, d]) or c[i, d] < lo_b * (1 - sig[i, d]):
                quiet = False
        if not quiet:
            continue
        vw = _vwap_row(tp, v, i, L)
        for t in range(180, 356):
            d = t - 1
            dev = c[i, d] - vw[t]
            if abs(dev) > z * sig[i, d] * c[i, d]:
                side = -1 if dev > 0 else 1
                ent = o[i, t]; w = sig[i, d] * ent
                stp = ent - side * w
                xb, xp, pnl, mae, mfe, why = _hold(o, h, l, c, i, t, L, side, ent, stp, 0.0, vw, True, 385, hs, tick)
                K._put(out, k, i, side, t, xb, ent, xp, w, pnl, mae, mfe, why, 1.0); k += 1
                break
    return out[:k]


@njit(cache=True)
def c3_divergence(oA, hA, lA, cA, sigA, oB, hB, lB, cB, sigB, ok, zthr, hold, hsA, tkA, hsB, tkB):
    """A = MNQ (QQQ), B = MES (SPY), same sessions. Output side>0 rows carry instrument in F_STR (0 = A, 1 = B)."""
    n, L = oA.shape
    out = np.full((n, K.NF), np.nan); k = 0
    checks = np.arange(60, 331, 30)
    nc = len(checks)
    spr = np.full((n, nc), np.nan)
    for i in range(n):
        for j in range(nc):
            d = checks[j] - 1
            spr[i, j] = (cA[i, d] - 1.0) - (cB[i, d] - 1.0)
    for i in range(20, n):
        if not ok[i]:
            continue
        for j in range(nc):
            ss = 0.0; m = 0
            for q in range(i - 20, i):
                if np.isfinite(spr[q, j]):
                    ss += spr[q, j] ** 2; m += 1
            if m < 15:
                continue
            sd = np.sqrt(ss / m)
            if sd <= 0:
                continue
            zz = spr[i, j] / sd
            if abs(zz) < zthr:
                continue
            t = checks[j]; d = t - 1
            ra = cA[i, d] - 1.0; rb = cB[i, d] - 1.0
            if abs(ra) >= abs(rb):
                lead = ra; inst = 1
            else:
                lead = rb; inst = 0
            side = 1 if lead > 0 else -1
            tex = t + hold if hold > 0 else 10 ** 6
            if inst == 0:
                ent = oA[i, t]; w = sigA[i, d] * ent; stp = ent - side * 2 * w
                xb, xp, pnl, mae, mfe, why = K._manage(oA, hA, lA, cA, i, t, L, side, ent, stp, 0.0, tex, hsA, tkA)
            else:
                ent = oB[i, t]; w = sigB[i, d] * ent; stp = ent - side * 2 * w
                xb, xp, pnl, mae, mfe, why = K._manage(oB, hB, lB, cB, i, t, L, side, ent, stp, 0.0, tex, hsB, tkB)
            K._put(out, k, i, side, t, xb, ent, xp, 2 * w, pnl, mae, mfe, why, float(inst)); k += 1
            break
    return out[:k]


@njit(cache=True)
def _value_area(tp, v, i, L, binw):
    lo = 1e18; hi = -1e18
    for t in range(L):
        lo = min(lo, tp[i, t]); hi = max(hi, tp[i, t])
    nb = int((hi - lo) / binw) + 1
    if nb < 3 or nb > 5000:
        return np.nan, np.nan
    hist = np.zeros(nb)
    tot = 0.0
    for t in range(L):
        b = int((tp[i, t] - lo) / binw)
        hist[b] += v[i, t]; tot += v[i, t]
    if tot <= 0:
        return np.nan, np.nan
    p = int(np.argmax(hist)); a = p; z = p; acc = hist[p]
    while acc < 0.7 * tot and (a > 0 or z < nb - 1):
        up = hist[z + 1] if z < nb - 1 else -1.0
        dn = hist[a - 1] if a > 0 else -1.0
        if up >= dn:
            z += 1; acc += up
        else:
            a -= 1; acc += dn
    return lo + a * binw, lo + (z + 1) * binw


@njit(cache=True)
def c4_value_area(o, h, l, c, v, tp, ok, scale, hs, tick):
    """scale[i] = open[i-1] / open[i] converts the prior session's returns-space prices into today's."""
    n, L = o.shape
    out = np.full((n, K.NF), np.nan); k = 0
    for i in range(1, n):
        if not ok[i] or not np.isfinite(scale[i]):
            continue
        val, vah = _value_area(tp, v, i - 1, L, 0.0002)
        if not np.isfinite(val):
            continue
        val *= scale[i]; vah *= scale[i]
        op = o[i, 0]
        if op > vah:
            side = -1; tgt = val
        elif op < val:
            side = 1; tgt = vah
        else:
            continue
        inside = 0
        for t in range(30, 331, 30):
            d = t - 1
            if val < c[i, d] < vah:
                inside += 1
            else:
                inside = 0
            if inside >= 2:
                hh = -1e18; ll = 1e18
                for u in range(t):
                    hh = max(hh, h[i, u]); ll = min(ll, l[i, u])
                ent = o[i, t]
                stp = hh + tick if side == -1 else ll - tick
                if side * (tgt - ent) <= 0 or side * (ent - stp) <= 0:
                    break
                xb, xp, pnl, mae, mfe, why = K._manage(o, h, l, c, i, t, L, side, ent, stp, tgt, 10 ** 6, hs, tick)
                K._put(out, k, i, side, t, xb, ent, xp, abs(ent - stp), pnl, mae, mfe, why, 1.0); k += 1
                break
    return out[:k]


@njit(cache=True)
def c5_drive_failure(o, h, l, c, sig, ok, m, thr, retr, hs, tick):
    n, L = o.shape
    out = np.full((n, K.NF), np.nan); k = 0
    for i in range(n):
        if not ok[i]:
            continue
        drive = c[i, m - 1] - 1.0
        if abs(drive) <= thr * sig[i, m - 1]:
            continue
        s = 1 if drive > 0 else -1
        ext = 1.0
        for u in range(m):
            ext = max(ext, c[i, u]) if s == 1 else min(ext, c[i, u])
        e = m + 30
        r = (ext - c[i, e - 1]) / (ext - 1.0)
        if r <= retr:
            continue
        hh = -1e18; ll = 1e18
        for u in range(e):
            hh = max(hh, h[i, u]); ll = min(ll, l[i, u])
        side = -s; ent = o[i, e]
        stp = hh + tick if side == -1 else ll - tick
        if side * (ent - stp) <= 0:
            continue
        xb, xp, pnl, mae, mfe, why = K._manage(o, h, l, c, i, e, L, side, ent, stp, 0.0, 10 ** 6, hs, tick)
        K._put(out, k, i, side, e, xb, ent, xp, abs(ent - stp), pnl, mae, mfe, why, 1.0); k += 1
    return out[:k]


# ------------------------------------------------------------------------------------------------- grid and frames
def configs():
    C = []
    for micro in ('MNQ', 'MES'):
        for km in (10, 20, 30):
            for sk in (1.0, 2.0):
                for ex, en in ((0, 'vwap'), (1, 'oppband'), (2, 'close')):
                    C.append(dict(fam='C1', micro=micro, k=km, stop=sk, exit=ex, name=f'C1_{micro}_k{km}_s{sk:g}_{en}'))
        for z in (0.5, 0.75):
            C.append(dict(fam='C2', micro=micro, z=z, name=f'C2_{micro}_z{z}'))
        C.append(dict(fam='C4', micro=micro, name=f'C4_{micro}_80pct'))
        for m in (15, 30):
            for th in (0.5, 1.0):
                for rt in (0.5, 0.75):
                    C.append(dict(fam='C5', micro=micro, m=m, thr=th, retr=rt, name=f'C5_{micro}_m{m}_d{th}_r{rt}'))
    for z in (1.5, 2.0, 2.5):
        for hold, hn in ((30, '30m'), (60, '60m'), (0, 'close')):
            C.append(dict(fam='C3', micro='MNQ+MES', z=z, hold=hold, name=f'C3_z{z}_{hn}'))
    return C


def _frame(N, T, fam):
    return S.frame(N, T, dict(tgt_mult=0.0, tex=10 ** 6, fam=fam)).drop(columns=['tgt_dist'], errors='ignore')


def run(cfg) -> pd.DataFrame:
    fam = cfg['fam']
    if fam == 'C3':
        A = CD.load('MNQ'); B = CD.load('MES')
        assert (A['days'] == B['days']).all()
        ok = A['ok'] & B['ok']
        T = c3_divergence(A['o'], A['h'], A['l'], A['c'], A['sig'], B['o'], B['h'], B['l'], B['c'], B['sig'], ok,
                          cfg['z'], cfg['hold'], 0.5 * A['tick_ret'], A['tick_ret'], 0.5 * B['tick_ret'], B['tick_ret'])
        parts = []
        for inst, N in ((0, A), (1, B)):
            Ti = T[T[:, K.F_STR] == inst]
            if len(Ti):
                parts.append(_frame(N, Ti, fam).assign(micro=N['micro']))
        X = pd.concat(parts).sort_values(['date', 'eb']).reset_index(drop=True) if parts else pd.DataFrame()
        return X
    N = CD.load(cfg['micro'])
    hs = 0.5 * N['tick_ret']; tk = N['tick_ret']
    if fam == 'C1':
        T = c1_failed_breakout(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['sig'], N['prev_ref'], N['ok'],
                               cfg['k'], cfg['stop'], cfg['exit'], hs, tk)
    elif fam == 'C2':
        T = c2_quiet_reversion(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['sig'], N['prev_ref'], N['ok'],
                               cfg['z'], hs, tk)
    elif fam == 'C4':
        op = CD.load_raw_open(cfg['micro'])
        scale = np.r_[np.nan, op[:-1] / op[1:]]
        T = c4_value_area(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['ok'], scale, hs, tk)
    elif fam == 'C5':
        T = c5_drive_failure(N['o'], N['h'], N['l'], N['c'], N['sig'], N['ok'], cfg['m'], cfg['thr'], cfg['retr'], hs, tk)
    else:
        raise KeyError(fam)
    return _frame(N, T, fam)


def period(X, lo, hi):
    if len(X) == 0:
        return X
    d = pd.to_datetime(X['date'])
    return X[(d >= lo) & (d <= hi)]


def sessions(lo, hi):
    N = CD.load('MNQ')
    d = pd.to_datetime(pd.Series(N['days']))[N['ok']]
    return d[(d >= lo) & (d <= hi)].values


def stats_for(X, lo, hi) -> dict:
    Y = period(X, lo, hi)
    n = len(Y)
    if n < 3:
        return dict(n=n, mean=np.nan, pf=np.nan, t=np.nan, p=1.0, total=0.0)
    d = Y.groupby(pd.to_datetime(Y['date']))['usd'].sum().reindex(sessions(lo, hi), fill_value=0.0)
    t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    w = Y['usd'][Y['usd'] > 0].sum(); l = -Y['usd'][Y['usd'] < 0].sum()
    return dict(n=n, mean=round(float(Y['usd'].mean()), 2), pf=round(float(w / l), 3) if l > 0 else np.nan,
                t=round(float(t), 2), p=float(1 - stats.norm.cdf(t)), total=round(float(Y['usd'].sum()), 0),
                win=round(float((Y['usd'] > 0).mean()), 3))


def bh(p, q=0.10):
    p = np.asarray(p); m = len(p); o = np.argsort(p)
    thr = q * (np.arange(1, m + 1)) / m
    ok = p[o] <= thr
    keep = np.zeros(m, bool)
    if ok.any():
        keep[o[:np.flatnonzero(ok).max() + 1]] = True
    return keep


def dev():
    rows = []
    for cfg in configs():
        X = run(cfg)
        r = dict(name=cfg['name'], fam=cfg['fam'], micro=cfg['micro'])
        for k, v in stats_for(X, *DEV).items():
            r[f'dev_{k}'] = v
        rows.append(r)
        print(r['name'], r['dev_n'], r['dev_mean'], r['dev_t'], flush=True)
    G = pd.DataFrame(rows)
    G['bh'] = bh(G['dev_p'].fillna(1).to_numpy())
    G['dev_pass'] = G['bh'] & (G['dev_n'] >= 100) & (G['dev_pf'] >= 1.10) & (G['dev_t'] >= 2)
    G.to_csv(OUT / 'complements_dev.csv', index=False)
    print(G['dev_pass'].sum(), 'of', len(G), 'pass DEV')
    return G


def val():
    G = pd.read_csv(OUT / 'complements_dev.csv')
    C = {c['name']: c for c in configs()}
    surv = G[G['dev_pass']]
    rows = []
    for _, r in surv.iterrows():
        X = run(C[r['name']])
        v = stats_for(X, *VAL)
        rows.append(dict(name=r['name'], fam=r['fam'], **{f'val_{k}': x for k, x in v.items()},
                         dev_t=r['dev_t'], dev_mean=r['dev_mean']))
    V = pd.DataFrame(rows)
    if len(V):
        V['val_pass'] = (V['val_mean'] > 0) & (V['val_pf'] >= 1.05)
        best = V[V['val_pass']].sort_values('dev_t', ascending=False).groupby('fam').head(1)
        frozen = [C[n] for n in best['name']]
    else:
        frozen = []
    V.to_csv(OUT / 'complements_val.csv', index=False)
    SEL.write_text(json.dumps(dict(written='before TEST was opened', dev_tested=int(len(G)),
                                   dev_passed=int(G['dev_pass'].sum()), val_rows=V.to_dict('records'),
                                   frozen=frozen), indent=1, default=float))
    print(V.to_string() if len(V) else 'no DEV survivors', '\nfrozen:', [f['name'] for f in frozen])


def test():
    sel = json.loads(SEL.read_text())
    out = []
    for cfg in sel['frozen']:
        X = run(cfg)
        out.append(dict(name=cfg['name'], **{f'test_{k}': v for k, v in stats_for(X, *TEST).items()}))
    pd.DataFrame(out).to_csv(OUT / 'complements_test.csv', index=False)
    print(out)


if __name__ == '__main__':
    dict(dev=dev, val=val, test=test)[sys.argv[1]]()
