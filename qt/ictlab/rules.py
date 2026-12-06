"""Numba trade generators for every rule in PROTOCOL.md section 3, plus the one shared exit simulator.

Each generator scans sessions [lo, hi) only (so a DEV run never touches holdout bars), places at most the stated
number of non-overlapping trades per session and writes one row per trade into `out`:
  0 sess, 1 fill bar, 2 dir, 3 entry, 4 stop, 5 exit px, 6 exit bar, 7 stopped, 8 mirror exit px,
  9 mirror stopped, 10 MAE (price, <=0), 11 MFE (price, >=0), 12 target (nan = none/EOD)
Mirror = the same fill time and price with the opposite direction and mirrored stop/target (random baseline).
Same bar touching stop and target counts as the stop. Limit/stop-entry fill bars are checked for the stop only.
"""
from __future__ import annotations

import numpy as np
from numba import njit

NCOL = 15


@njit(cache=True)
def kzwin(code, is24):
    # 0 ALL, 1 NY AM, 2 NY PM, 3 London, 4 SB AM, 5 SB PM, 6 SB London
    if code == 0:
        return (120 if is24 else 570), 930
    if code == 1:
        return (420 if is24 else 570), 660
    if code == 2:
        return 810, 930
    if code == 3:
        return 120, 300
    if code == 4:
        return 600, 660
    if code == 5:
        return 840, 900
    return 180, 240


@njit(cache=True)
def inwin(e, a, b):
    return e >= a and e < b and e < 1080


@njit(cache=True)
def _sim(i0, intrabar, d, entry, stop, tgt, flat_i, o, h, l, c, tick, slip):
    mae = 0.0; mfe = 0.0
    for j in range(i0, flat_i + 1):
        first = (j == i0) and intrabar
        if d > 0:
            if l[j] <= stop:
                px = stop if first else min(o[j], stop)
                return px - slip, j, 1, min(mae, px - slip - entry), mfe
            if (not first) and tgt == tgt and h[j] >= tgt + tick:
                return max(tgt, o[j]) if o[j] > tgt else tgt, j, 0, mae, max(mfe, tgt - entry)
            mae = min(mae, l[j] - entry); mfe = max(mfe, h[j] - entry)
        else:
            if h[j] >= stop:
                px = stop if first else max(o[j], stop)
                return px + slip, j, 1, min(mae, entry - px - slip), mfe
            if (not first) and tgt == tgt and l[j] <= tgt - tick:
                return min(tgt, o[j]) if o[j] < tgt else tgt, j, 0, mae, max(mfe, entry - tgt)
            mae = min(mae, entry - h[j]); mfe = max(mfe, entry - l[j])
    return c[flat_i], flat_i, 0, mae, mfe


@njit(cache=True)
def record(out, k, si, i0, intrabar, d, entry, stop, tgt, flat_i, o, h, l, c, tick, slip):
    """Simulate a trade and its mirror; returns exit bar or -1 if invalid."""
    if i0 > flat_i or k >= out.shape[0]:
        return -1
    if d > 0:
        if stop >= entry:
            return -1
        if entry - stop < 2 * tick:
            stop = entry - 2 * tick
    else:
        if stop <= entry:
            return -1
        if stop - entry < 2 * tick:
            stop = entry + 2 * tick
    if tgt == tgt and (tgt - entry) * d <= 0:
        tgt = np.nan
    ex, xi, st, mae, mfe = _sim(i0, intrabar, d, entry, stop, tgt, flat_i, o, h, l, c, tick, slip)
    mstop = 2 * entry - stop
    mtgt = 2 * entry - tgt if tgt == tgt else np.nan
    # Random-direction baseline must treat both directions alike. On a limit/stop-entry fill bar the order of the
    # bar's prices is unknown and checking the opposite side would wrongly stop the mirror out on prices that
    # happened BEFORE the fill, so both the 'symmetric' real trade and its mirror start at the next bar.
    if intrabar:
        if i0 + 1 <= flat_i:
            sx, _, sst, _, _ = _sim(i0 + 1, False, d, entry, stop, tgt, flat_i, o, h, l, c, tick, slip)
            mex, mxi, mst, _, _ = _sim(i0 + 1, False, -d, entry, mstop, mtgt, flat_i, o, h, l, c, tick, slip)
        else:
            sx = c[flat_i]; sst = 0; mex = c[flat_i]; mst = 0
    else:
        sx = ex; sst = st
        mex, mxi, mst, _, _ = _sim(i0, intrabar, -d, entry, mstop, mtgt, flat_i, o, h, l, c, tick, slip)
    r = out[k]
    r[0] = si; r[1] = i0; r[2] = d; r[3] = entry; r[4] = stop; r[5] = ex; r[6] = xi; r[7] = st
    r[8] = mex; r[9] = mst; r[10] = mae; r[11] = mfe; r[12] = tgt; r[13] = sx; r[14] = sst
    return xi


@njit(cache=True)
def record_lim(out, k, si, i0, d, entry, stop, tgt, flat_i, et, o, h, l, c, tick, slip, place_i, exp_i, lim):
    """Limit-order trade. The random-direction mirror is a limit order on the OTHER side of the placement price
    (c[place_i]) at the same distance, same expiry, mirrored stop/target distances, simulated with the same
    conservative fill rules. Mirror exit px is nan when the mirror order would not have filled."""
    xi = record(out, k, si, i0, True, d, entry, stop, tgt, flat_i, o, h, l, c, tick, slip)
    if xi < 0:
        return xi
    r = out[k]
    stop = r[4]; tgt = r[12]
    risk = abs(entry - stop)
    td = (tgt - entry) * d if tgt == tgt else np.nan
    P0 = c[place_i]
    mlim = 2 * P0 - lim
    md = -d
    r[8] = np.nan; r[9] = 0.0
    for m in range(place_i + 1, min(exp_i, flat_i) + 1):
        if et[m] >= 930 and et[m] < 1080:
            break
        if (md > 0 and l[m] <= mlim - tick) or (md < 0 and h[m] >= mlim + tick):
            me = min(o[m], mlim) if md > 0 else max(o[m], mlim)
            ms = me - md * risk
            mt = me + md * td if td == td else np.nan
            ex, _, st, _, _ = _sim(m, True, md, me, ms, mt, flat_i, o, h, l, c, tick, slip)
            # stored so that trade_frame's -d*(mex-entry) equals the mirror's own P&L md*(ex-me)
            r[8] = entry + (ex - me)
            r[9] = st
            break
    r[13] = r[5]; r[14] = r[7]
    return xi


@njit(cache=True)
def flat_index(et, a0, a1):
    for j in range(a1 - 1, a0 - 1, -1):
        if et[j] < 955:
            return j
    return -1


@njit(cache=True)
def tgt_price(d, entry, stop, R):
    if R <= 0:
        return np.nan
    return entry + d * R * abs(entry - stop)


@njit(cache=True)
def liq_target(d, entry, stop, a, b, c_, e_, fallbackR):
    """nearest of up to 4 liquidity levels beyond entry in direction d, else fallback R."""
    best = np.nan
    for L in (a, b, c_, e_):
        if L == L and (L - entry) * d > 0:
            if best != best or abs(L - entry) < abs(best - entry):
                best = L
    if best != best:
        return tgt_price(d, entry, stop, fallbackR)
    return best


# ------------------------------------------------------------------------------------------------------- ORB
@njit(cache=True)
def g_orb(et, o, h, l, c, vwap, s0, s1, ok, datr, pclose, relvol, lo, hi, L, mode, stopm, tgtR, filt,
          open_min, entry_end, tick, slip, out):
    k = 0
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        orh = -1e18; orl = 1e18; cnt = 0; oo = np.nan; oc = np.nan; jend = -1
        for j in range(a0, a1):
            if et[j] >= open_min and et[j] < open_min + L and et[j] < 1080:
                if cnt == 0:
                    oo = o[j]
                orh = max(orh, h[j]); orl = min(orl, l[j]); oc = c[j]; cnt += 1; jend = j
        if cnt < max(1, int(0.6 * L)):
            continue
        da = datr[si]
        if filt == 2 and not (relvol[si] >= 1.5):
            continue
        if filt == 5 and not (orh - orl < 0.25 * da):
            continue
        ordir = 1 if oc > oo else (-1 if oc < oo else 0)
        gapdir = 0
        if pclose[si] == pclose[si]:
            gapdir = 1 if oo > pclose[si] else (-1 if oo < pclose[si] else 0)
        mid = 0.5 * (orh + orl)
        j = jend + 1
        if mode == 0:  # BREAK with a stop order at the edge
            while j <= fi and et[j] < entry_end and et[j] < 1080:
                up = h[j] >= orh + tick
                dn = l[j] <= orl - tick
                if up and dn:
                    break
                if up or dn:
                    d = 1 if up else -1
                    entry = max(o[j], orh + tick) if up else min(o[j], orl - tick)
                    if _filters_ok(filt, d, ordir, gapdir, entry, vwap[j - 1]):
                        stop = _orb_stop(stopm, d, entry, orh, orl, mid, da, tick)
                        record(out, k, si, j, True, d, entry, stop, tgt_price(d, entry, stop, tgtR), fi,
                               o, h, l, c, tick, slip)
                        if out[k, 1] == j and out[k, 0] == si:
                            k += 1
                    break
                j += 1
        elif mode == 1:  # RETEST: close beyond the edge, then limit back at the edge within 60 bars
            while j <= fi and et[j] < entry_end and et[j] < 1080:
                d = 1 if c[j] > orh else (-1 if c[j] < orl else 0)
                if d != 0:
                    edge = orh if d > 0 else orl
                    for m in range(j + 1, min(j + 61, fi + 1)):
                        if et[m] >= entry_end or et[m] >= 1080:
                            break
                        if (d > 0 and c[m] < orl) or (d < 0 and c[m] > orh):
                            break
                        if (d > 0 and l[m] <= edge - tick) or (d < 0 and h[m] >= edge + tick):
                            entry = min(o[m], edge) if d > 0 else max(o[m], edge)
                            if _filters_ok(filt, d, ordir, gapdir, entry, vwap[m - 1]):
                                stop = _orb_stop(stopm, d, entry, orh, orl, mid, da, tick)
                                record_lim(out, k, si, m, d, entry, stop, tgt_price(d, entry, stop, tgtR), fi,
                                           et, o, h, l, c, tick, slip, j, j + 60, edge)
                                if out[k, 1] == m and out[k, 0] == si:
                                    k += 1
                            break
                    break
                j += 1
        else:  # FADE: wick through an edge, close back inside within 30 bars -> trade the other way
            while j <= fi and et[j] < entry_end and et[j] < 1080:
                up = h[j] >= orh + tick
                dn = l[j] <= orl - tick
                if up and dn:
                    break
                if up or dn:
                    ext = h[j] if up else l[j]
                    for m in range(j, min(j + 31, fi)):
                        ext = max(ext, h[m]) if up else min(ext, l[m])
                        if (up and c[m] < orh) or (dn and c[m] > orl):
                            d = -1 if up else 1
                            n = m + 1
                            if et[n] >= entry_end or et[n] >= 1080:
                                break
                            entry = o[n]
                            if _filters_ok(filt, d, ordir, gapdir, entry, vwap[m]):
                                stop = ext + tick if d < 0 else ext - tick
                                record(out, k, si, n, False, d, entry, stop, tgt_price(d, entry, stop, tgtR), fi,
                                       o, h, l, c, tick, slip)
                                if out[k, 1] == n and out[k, 0] == si:
                                    k += 1
                            break
                    break
                j += 1
    return k


@njit(cache=True)
def _filters_ok(filt, d, ordir, gapdir, entry, vw):
    if filt == 1:
        return d == ordir
    if filt == 3:
        return d == gapdir
    if filt == 4:
        if vw != vw:
            return False
        return (entry - vw) * d > 0
    return True


@njit(cache=True)
def _orb_stop(stopm, d, entry, orh, orl, mid, da, tick):
    if stopm == 0:
        return orl - tick if d > 0 else orh + tick
    if stopm == 1:
        return mid
    f = 0.10 if stopm == 2 else 0.25
    return entry - d * f * da


# ------------------------------------------------------------------------------------------------------- ICT
@njit(cache=True)
def _levels(si, e, d, pdh, pdl, onh, onl, ash, asl, loh, lol, is24):
    """liquidity levels on the side that a d-direction setup sweeps (d=+1 -> sell-side lows)."""
    L = np.full(4, np.nan)
    if d > 0:
        L[0] = pdl[si]; L[1] = onl[si] if (e >= 570 or is24) else np.nan
        if is24:
            L[2] = asl[si] if e < 1080 else np.nan
            L[3] = lol[si] if (e >= 300 and e < 1080) else np.nan
    else:
        L[0] = pdh[si]; L[1] = onh[si] if (e >= 570 or is24) else np.nan
        if is24:
            L[2] = ash[si] if e < 1080 else np.nan
            L[3] = loh[si] if (e >= 300 and e < 1080) else np.nan
    return L


@njit(cache=True)
def g_sweep_mss(et, o, h, l, c, s0, s1, ok, pdh, pdl, onh, onl, ash, asl, loh, lol, refopen, is24, lo, hi, kz,
                emode, tmode, cflu, tick, slip, out):
    """cflu=1 is the rule-based 'discretionary' ICT confluence: also require the entry on the discount side of
    the reference open (NY 09:30 open for equities, midnight open for 24h), i.e. buy below / sell above the open."""
    k = 0
    w0, w1 = kzwin(kz, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        swept = np.zeros(8, np.bool_)
        lsh = np.nan; lsl = np.nan
        pend = 0; sw_i = -1; ext = 0.0; ref = 0.0
        nfree = a0; ntr = 0
        j = a0 + 2
        while j <= fi and ntr < 2:
            if j - 2 >= a0 + 2 and j <= a1 - 1:
                p = j - 2
                if h[p] > h[p - 1] and h[p] > h[p - 2] and h[p] > h[p + 1] and h[p] > h[p + 2]:
                    lsh = h[p]
                if l[p] < l[p - 1] and l[p] < l[p - 2] and l[p] < l[p + 1] and l[p] < l[p + 2]:
                    lsl = l[p]
            e = et[j]
            if j >= nfree and inwin(e, w0, w1):
                for d in (1, -1):
                    Ls = _levels(si, e, d, pdh, pdl, onh, onl, ash, asl, loh, lol, is24)
                    for q in range(4):
                        idx = q + (0 if d > 0 else 4)
                        Lv = Ls[q]
                        if Lv == Lv and not swept[idx]:
                            if (d > 0 and l[j] < Lv - tick) or (d < 0 and h[j] > Lv + tick):
                                swept[idx] = True
                                if pend == 0:
                                    r_ = lsh if d > 0 else lsl
                                    if r_ == r_:
                                        pend = d; sw_i = j; ext = l[j] if d > 0 else h[j]; ref = r_
            if pend != 0:
                d = pend
                ext = min(ext, l[j]) if d > 0 else max(ext, h[j])
                if j - sw_i > 30:
                    pend = 0
                elif (d > 0 and c[j] > ref) or (d < 0 and c[j] < ref):
                    pend = 0
                    stop = ext - tick if d > 0 else ext + tick
                    i0 = -1; entry = 0.0; intrab = False
                    if emode == 0:
                        if j + 1 <= fi and et[j + 1] < 930:
                            i0 = j + 1; entry = o[j + 1]
                    else:
                        fv = np.nan
                        for q in range(sw_i + 2, j + 1):
                            if d > 0 and l[q] > h[q - 2]:
                                fv = l[q]
                            if d < 0 and h[q] < l[q - 2]:
                                fv = h[q]
                        if fv == fv:
                            plc = j
                            for m in range(j + 1, min(j + 31, fi + 1)):
                                if et[m] >= 930:
                                    break
                                if (d > 0 and l[m] <= fv - tick) or (d < 0 and h[m] >= fv + tick):
                                    i0 = m; intrab = True
                                    entry = min(o[m], fv) if d > 0 else max(o[m], fv)
                                    break
                    if i0 > 0 and cflu == 1 and not (refopen[si] == refopen[si] and (entry - refopen[si]) * d < 0):
                        i0 = -1
                    if i0 > 0:
                        if tmode == 2:
                            if d > 0:
                                tg = liq_target(d, entry, stop, pdh[si], onh[si], ash[si] if is24 else np.nan,
                                                loh[si] if is24 else np.nan, 2.0)
                            else:
                                tg = liq_target(d, entry, stop, pdl[si], onl[si], asl[si] if is24 else np.nan,
                                                lol[si] if is24 else np.nan, 2.0)
                        else:
                            tg = tgt_price(d, entry, stop, 2.0 if tmode == 0 else 3.0)
                        if intrab:
                            xi = record_lim(out, k, si, i0, d, entry, stop, tg, fi, et, o, h, l, c, tick, slip,
                                            j, j + 30, fv)
                        else:
                            xi = record(out, k, si, i0, intrab, d, entry, stop, tg, fi, o, h, l, c, tick, slip)
                        if xi >= 0:
                            k += 1; ntr += 1; nfree = xi + 1
                            j = max(j, xi)
            j += 1
    return k


@njit(cache=True)
def g_silver_bullet(et, o, h, l, c, atr, s0, s1, ok, pdh, pdl, onh, onl, ash, asl, loh, lol, is24, lo, hi,
                    wins, req_sweep, tmode, tick, slip, out):
    k = 0
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        swept = np.zeros(8, np.bool_)
        bias = 0
        shi = -1e18; slo = 1e18
        nfree = a0
        done = np.zeros(3, np.bool_)
        for j in range(a0 + 2, fi + 1):
            e = et[j]
            for d in (1, -1):
                Ls = _levels(si, e, d, pdh, pdl, onh, onl, ash, asl, loh, lol, is24)
                for q in range(4):
                    idx = q + (0 if d > 0 else 4)
                    Lv = Ls[q]
                    if Lv == Lv and not swept[idx]:
                        if (d > 0 and l[j] < Lv - tick) or (d < 0 and h[j] > Lv + tick):
                            swept[idx] = True; bias = d
            if e < 1080 and e >= 570:
                shi = max(shi, h[j]); slo = min(slo, l[j])
            if j < nfree:
                continue
            for wi in range(3):
                if done[wi] or wins[wi] == 0:
                    continue
                w0, w1 = kzwin(4 + wi, is24)
                if wi == 2 and not is24:
                    continue
                if not inwin(e, w0, w1):
                    continue
                d = 0
                if l[j] > h[j - 2] + tick:
                    d = 1
                elif h[j] < l[j - 2] - tick:
                    d = -1
                if d == 0 or (req_sweep == 1 and bias != d):
                    continue
                done[wi] = True
                fv = l[j] if d > 0 else h[j]
                stop = l[j - 2] - tick if d > 0 else h[j - 2] + tick
                for m in range(j + 1, fi + 1):
                    if not inwin(et[m], w0, w1):
                        break
                    if (d > 0 and l[m] <= fv - tick) or (d < 0 and h[m] >= fv + tick):
                        entry = min(o[m], fv) if d > 0 else max(o[m], fv)
                        if tmode == 2:
                            if d > 0:
                                tg = liq_target(d, entry, stop, pdh[si], onh[si], shi, np.nan, 2.0)
                            else:
                                tg = liq_target(d, entry, stop, pdl[si], onl[si], slo, np.nan, 2.0)
                        else:
                            tg = tgt_price(d, entry, stop, 2.0)
                        xi = record_lim(out, k, si, m, d, entry, stop, tg, fi, et, o, h, l, c, tick, slip,
                                        j, j + (w1 - et[j]), fv)
                        if xi >= 0:
                            k += 1; nfree = xi + 1
                        break
                break
    return k


@njit(cache=True)
def g_ob(et, o, h, l, c, atr, s0, s1, ok, is24, lo, hi, kz, tmode, tick, slip, out):
    k = 0
    w0, w1 = kzwin(kz, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        lsh = np.nan; lsl = np.nan; ntr = 0
        j = a0 + 6
        while j <= fi and ntr < 2:
            p = j - 2
            if p >= a0 + 2:
                if h[p] > h[p - 1] and h[p] > h[p - 2] and h[p] > h[p + 1] and h[p] > h[p + 2]:
                    lsh = h[p]
                if l[p] < l[p - 1] and l[p] < l[p - 2] and l[p] < l[p + 1] and l[p] < l[p + 2]:
                    lsl = l[p]
            if inwin(et[j], w0, w1) and h[j] - l[j] >= 2 * atr[j - 1]:
                d = 0
                if c[j] > o[j] and lsh == lsh and c[j] > lsh:
                    d = 1
                elif c[j] < o[j] and lsl == lsl and c[j] < lsl:
                    d = -1
                if d != 0:
                    ob = -1
                    for q in range(j - 1, j - 6, -1):
                        if (d > 0 and c[q] < o[q]) or (d < 0 and c[q] > o[q]):
                            ob = q
                            break
                    if ob >= 0:
                        lim = h[ob] if d > 0 else l[ob]
                        stop = l[ob] - tick if d > 0 else h[ob] + tick
                        for m in range(j + 1, min(j + 61, fi + 1)):
                            if et[m] >= 930:
                                break
                            if (d > 0 and l[m] <= lim - tick) or (d < 0 and h[m] >= lim + tick):
                                entry = min(o[m], lim) if d > 0 else max(o[m], lim)
                                xi = record_lim(out, k, si, m, d, entry, stop,
                                                tgt_price(d, entry, stop, 2.0 if tmode == 0 else 3.0), fi,
                                                et, o, h, l, c, tick, slip, j, j + 60, lim)
                                if xi >= 0:
                                    k += 1; ntr += 1; j = xi
                                break
            j += 1
    return k


@njit(cache=True)
def g_fvg(et, o, h, l, c, atr, vwap, s0, s1, ok, is24, lo, hi, kz, tmode, vwapf, tick, slip, out):
    k = 0
    w0, w1 = kzwin(kz, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        ntr = 0
        j = a0 + 2
        while j <= fi and ntr < 3:
            if inwin(et[j], w0, w1):
                d = 0
                if l[j] - h[j - 2] >= 0.3 * atr[j - 1]:
                    d = 1
                elif l[j - 2] - h[j] >= 0.3 * atr[j - 1]:
                    d = -1
                if d != 0 and vwapf == 1 and not ((c[j] - vwap[j]) * d > 0):
                    d = 0
                if d != 0:
                    fv = l[j] if d > 0 else h[j]
                    stop = l[j - 2] - tick if d > 0 else h[j - 2] + tick
                    for m in range(j + 1, min(j + 31, fi + 1)):
                        if et[m] >= 930:
                            break
                        if (d > 0 and l[m] <= fv - tick) or (d < 0 and h[m] >= fv + tick):
                            entry = min(o[m], fv) if d > 0 else max(o[m], fv)
                            xi = record_lim(out, k, si, m, d, entry, stop,
                                            tgt_price(d, entry, stop, 2.0 if tmode == 0 else 3.0), fi,
                                            et, o, h, l, c, tick, slip, j, j + 30, fv)
                            if xi >= 0:
                                k += 1; ntr += 1; j = xi
                            break
            j += 1
    return k


@njit(cache=True)
def g_ote(et, o, h, l, c, s0, s1, ok, is24, lo, hi, kz, tmode, tick, slip, out):
    k = 0
    w0, w1 = kzwin(kz, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        lsh = np.nan; lsl = np.nan; ntr = 0
        j = a0 + 4
        while j <= fi and ntr < 2:
            p = j - 2
            if p >= a0 + 2:
                if h[p] > h[p - 1] and h[p] > h[p - 2] and h[p] > h[p + 1] and h[p] > h[p + 2]:
                    lsh = h[p]
                if l[p] < l[p - 1] and l[p] < l[p - 2] and l[p] < l[p + 1] and l[p] < l[p + 2]:
                    lsl = l[p]
            if inwin(et[j], w0, w1) and lsh == lsh and lsl == lsl and lsl < lsh:
                d = 0
                if c[j] > lsh and c[j - 1] <= lsh:
                    d = 1
                elif c[j] < lsl and c[j - 1] >= lsl:
                    d = -1
                if d != 0:
                    if d > 0:
                        lo_, hi_ = lsl, h[j]
                        lv0 = hi_ - 0.705 * (hi_ - lo_)
                    else:
                        lo_, hi_ = l[j], lsh
                        lv0 = lo_ + 0.705 * (hi_ - lo_)
                    for m in range(j + 1, min(j + 61, fi + 1)):
                        if et[m] >= 930:
                            break
                        rng = hi_ - lo_
                        if d > 0:
                            lvl = hi_ - 0.705 * rng
                            if l[m] < lo_:
                                break
                            if l[m] <= lvl - tick:
                                entry = min(o[m], lvl); stop = lo_ - tick
                                tg = hi_ + 0.27 * rng if tmode == 0 else tgt_price(1, entry, stop, 2.0)
                                xi = record_lim(out, k, si, m, 1, entry, stop, tg, fi, et, o, h, l, c, tick, slip,
                                                j, j + 60, lv0)
                                if xi >= 0:
                                    k += 1; ntr += 1; j = xi
                                break
                            hi_ = max(hi_, h[m])
                        else:
                            lvl = lo_ + 0.705 * rng
                            if h[m] > hi_:
                                break
                            if h[m] >= lvl + tick:
                                entry = max(o[m], lvl); stop = hi_ + tick
                                tg = lo_ - 0.27 * rng if tmode == 0 else tgt_price(-1, entry, stop, 2.0)
                                xi = record_lim(out, k, si, m, -1, entry, stop, tg, fi, et, o, h, l, c, tick, slip,
                                                j, j + 60, lv0)
                                if xi >= 0:
                                    k += 1; ntr += 1; j = xi
                                break
                            lo_ = min(lo_, l[m])
            j += 1
    return k


# ------------------------------------------------------------------------------------------------------- ICC
@njit(cache=True)
def g_icc(et, o, h, l, c, vwap, s0, s1, ok, is24, lo, hi, tf, vwapf, tmode, tick, slip, out):
    k = 0
    w0, w1 = kzwin(0, is24)
    TH = np.empty(1500); TL = np.empty(1500); TC = np.empty(1500); TE = np.empty(1500, np.int64)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        n = 0; key = -1
        lsh = np.nan; lsl = np.nan
        state = 0; dirn = 0; origin = 0.0; ext = 0.0; corr = np.nan
        ntr = 0; nfree = a0
        for j in range(a0, fi + 1):
            kk = et[j] // tf
            if kk != key:
                key = kk; TH[n] = h[j]; TL[n] = l[j]; TC[n] = c[j]; TE[n] = j; n += 1
            else:
                TH[n - 1] = max(TH[n - 1], h[j]); TL[n - 1] = min(TL[n - 1], l[j]); TC[n - 1] = c[j]; TE[n - 1] = j
            # a tf bar completes when the next 1-min bar starts a new key (or session end)
            last = (j == fi) or (et[j + 1] // tf != kk)
            if not last:
                continue
            b = n - 1
            if b >= 4:
                p = b - 2
                if TH[p] > TH[p - 1] and TH[p] > TH[p - 2] and TH[p] > TH[p + 1] and TH[p] > TH[p + 2]:
                    lsh = TH[p]
                if TL[p] < TL[p - 1] and TL[p] < TL[p - 2] and TL[p] < TL[p + 1] and TL[p] < TL[p + 2]:
                    lsl = TL[p]
            if state == 1:
                d = dirn
                fired = False
                if corr == corr:
                    retr = (ext - corr) / (ext - origin) if d > 0 else (corr - ext) / (origin - ext)
                    if retr >= 0.25 and retr <= 0.85 and ((d > 0 and TC[b] > ext) or (d < 0 and TC[b] < ext)):
                        fired = True
                        i0 = j + 1
                        if (i0 <= fi and inwin(et[i0], w0, w1) and i0 >= nfree and ntr < 3 and
                                (vwapf == 0 or (c[j] - vwap[j]) * d > 0)):
                            entry = o[i0]
                            stop = corr - tick if d > 0 else corr + tick
                            tg = tgt_price(d, entry, stop, 2.0 if tmode == 0 else (3.0 if tmode == 1 else 0.0))
                            xi = record(out, k, si, i0, False, d, entry, stop, tg, fi, o, h, l, c, tick, slip)
                            if xi >= 0:
                                k += 1; ntr += 1; nfree = xi + 1
                        state = 0
                if not fired:
                    if (d > 0 and TH[b] > ext) or (d < 0 and TL[b] < ext):
                        ext = TH[b] if d > 0 else TL[b]; corr = np.nan
                    else:
                        cl = TL[b] if d > 0 else TH[b]
                        if corr != corr:
                            corr = cl
                        else:
                            corr = min(corr, cl) if d > 0 else max(corr, cl)
                        if (d > 0 and corr <= origin) or (d < 0 and corr >= origin):
                            state = 0
                        else:
                            retr = (ext - corr) / (ext - origin) if d > 0 else (corr - ext) / (origin - ext)
                            if retr > 0.85:
                                state = 0
                continue
            if lsh == lsh and lsl == lsl and lsl < lsh:
                if TC[b] > lsh:
                    state = 1; dirn = 1; origin = lsl; ext = TH[b]; corr = np.nan
                elif TC[b] < lsl:
                    state = 1; dirn = -1; origin = lsh; ext = TL[b]; corr = np.nan
    return k


# ------------------------------------------------------------------------------------------------ order flow
@njit(cache=True)
def g_cvd_div(et, o, h, l, c, delta, atr, vwap, s0, s1, ok, is24, lo, hi, kz, tmode, tick, slip, out):
    k = 0
    w0, w1 = kzwin(kz, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        cvd = 0.0; started = False; st_j = 0
        hiv = -1e18; lov = 1e18; chi = 0.0; clo = 0.0; jh = -100; jl = -100
        ntr = 0; nfree = a0
        for j in range(a0, fi):
            if not started:
                if is24 or (et[j] >= 570 and et[j] < 1080):
                    started = True; st_j = j
                else:
                    continue
            cvd += delta[j]
            if h[j] > hiv:
                if (inwin(et[j], w0, w1) and j - st_j >= 30 and j - jh >= 10 and cvd < chi and j >= nfree
                        and ntr < 2 and et[j + 1] < 930):
                    entry = o[j + 1]; stop = h[j] + 0.5 * atr[j]
                    tg = tgt_price(-1, entry, stop, 2.0)
                    if tmode == 1 and vwap[j] == vwap[j] and vwap[j] < entry:
                        tg = vwap[j]
                    xi = record(out, k, si, j + 1, False, -1, entry, stop, tg, fi, o, h, l, c, tick, slip)
                    if xi >= 0:
                        k += 1; ntr += 1; nfree = xi + 1
                hiv = h[j]; chi = cvd; jh = j
            if l[j] < lov:
                if (inwin(et[j], w0, w1) and j - st_j >= 30 and j - jl >= 10 and cvd > clo and j >= nfree
                        and ntr < 2 and et[j + 1] < 930):
                    entry = o[j + 1]; stop = l[j] - 0.5 * atr[j]
                    tg = tgt_price(1, entry, stop, 2.0)
                    if tmode == 1 and vwap[j] == vwap[j] and vwap[j] > entry:
                        tg = vwap[j]
                    xi = record(out, k, si, j + 1, False, 1, entry, stop, tg, fi, o, h, l, c, tick, slip)
                    if xi >= 0:
                        k += 1; ntr += 1; nfree = xi + 1
                lov = l[j]; clo = cvd; jl = j
    return k


@njit(cache=True)
def g_delta_impulse(et, o, h, l, c, delta, dz, atr, s0, s1, ok, is24, lo, hi, tmode, tick, slip, out):
    k = 0
    w0, w1 = kzwin(0, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        ntr = 0; nfree = a0
        for j in range(a0 + 1, fi):
            if j < nfree or ntr >= 3 or not inwin(et[j + 1], w0, w1):
                continue
            if abs(dz[j]) >= 3 and h[j] - l[j] >= 1.5 * atr[j - 1]:
                d = 1 if delta[j] > 0 else -1
                if (c[j] - o[j]) * d <= 0:
                    continue
                entry = o[j + 1]; stop = l[j] - tick if d > 0 else h[j] + tick
                tg = tgt_price(d, entry, stop, 2.0 if tmode == 0 else 0.0)
                xi = record(out, k, si, j + 1, False, d, entry, stop, tg, fi, o, h, l, c, tick, slip)
                if xi >= 0:
                    k += 1; ntr += 1; nfree = xi + 1
    return k


@njit(cache=True)
def g_absorption(et, o, h, l, c, delta, vz, atr, s0, s1, ok, pdh, pdl, onh, onl, is24, lo, hi, tmode, tick,
                 slip, out):
    k = 0
    w0, w1 = kzwin(0, is24)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        ntr = 0; nfree = a0
        shi = -1e18; slo = 1e18
        for j in range(a0 + 1, fi):
            ok_ = j >= nfree and ntr < 2 and inwin(et[j + 1], w0, w1)
            if ok_ and vz[j] >= 3 and h[j] - l[j] <= 0.5 * atr[j - 1]:
                a = atr[j - 1]
                d = 0
                if delta[j] < 0:
                    for L in (pdl[si], onl[si], slo):
                        if L == L and L < 1e17 and abs(l[j] - L) <= 0.5 * a:
                            d = 1
                if d == 0 and delta[j] > 0:
                    for L in (pdh[si], onh[si], shi):
                        if L == L and L > -1e17 and abs(h[j] - L) <= 0.5 * a:
                            d = -1
                if d != 0:
                    entry = o[j + 1]
                    stop = l[j] - 0.5 * a if d > 0 else h[j] + 0.5 * a
                    tg = tgt_price(d, entry, stop, 2.0 if tmode == 0 else 0.0)
                    xi = record(out, k, si, j + 1, False, d, entry, stop, tg, fi, o, h, l, c, tick, slip)
                    if xi >= 0:
                        k += 1; ntr += 1; nfree = xi + 1
            if et[j] >= 570 and et[j] < 1080:
                shi = max(shi, h[j]); slo = min(slo, l[j])
    return k


@njit(cache=True)
def g_vwap_delta(et, o, h, l, c, delta, vwap, s0, s1, ok, is24, lo, hi, tmode, tick, slip, out):
    k = 0
    w0 = 120 if is24 else 600
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        ntr = 0; nfree = a0
        for j in range(a0 + 15, fi):
            if j < nfree or ntr >= 2 or not inwin(et[j + 1], w0, 930):
                continue
            if vwap[j] != vwap[j] or vwap[j - 1] != vwap[j - 1]:
                continue
            d = 0
            if c[j - 1] <= vwap[j - 1] and c[j] > vwap[j]:
                d = 1
            elif c[j - 1] >= vwap[j - 1] and c[j] < vwap[j]:
                d = -1
            if d == 0:
                continue
            sd = 0.0; ex = h[j] if d < 0 else l[j]
            for q in range(j - 14, j + 1):
                sd += delta[q]
                ex = min(ex, l[q]) if d > 0 else max(ex, h[q])
            if sd * d <= 0:
                continue
            entry = o[j + 1]; stop = ex - tick if d > 0 else ex + tick
            tg = tgt_price(d, entry, stop, 2.0 if tmode == 0 else 0.0)
            xi = record(out, k, si, j + 1, False, d, entry, stop, tg, fi, o, h, l, c, tick, slip)
            if xi >= 0:
                k += 1; ntr += 1; nfree = xi + 1
    return k


@njit(cache=True)
def g_va80(et, o, h, l, c, s0, s1, ok, vah, val, nyopen, is24, lo, hi, tick, slip, out):
    k = 0
    for si in range(lo, hi):
        if not ok[si] or vah[si] != vah[si] or nyopen[si] != nyopen[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        op = nyopen[si]
        d = -1 if op > vah[si] else (1 if op < val[si] else 0)
        if d == 0:
            continue
        ext = op; inside = 0; key = -1; lastc = 0.0
        for j in range(a0, fi):
            e = et[j]
            if e < 570 or e >= 1080:
                continue
            ext = max(ext, h[j]) if d < 0 else min(ext, l[j])
            kk = (e - 570) // 30
            lastc = c[j]
            if et[j + 1] // 1 >= 0 and ((et[j + 1] - 570) // 30 != kk):
                if val[si] < lastc < vah[si]:
                    inside += 1
                else:
                    inside = 0
                if inside >= 2:
                    if et[j + 1] >= 840:
                        break
                    entry = o[j + 1]
                    stop = ext + tick if d < 0 else ext - tick
                    tg = val[si] if d < 0 else vah[si]
                    record(out, k, si, j + 1, False, d, entry, stop, tg, fi, o, h, l, c, tick, slip)
                    if out[k, 0] == si and out[k, 1] == j + 1:
                        k += 1
                    break
    return k


# ------------------------------------------------------------------------------------------------------- SMC
@njit(cache=True)
def g_smc(et, o, h, l, c, s0, s1, ok, is24, lo, hi, tf, mode, tmode, tick, slip, out):
    """SMC on tf-minute structure, executed on 1-min bars.
    mode 0 CHoCH reversal: first break against the prevailing tf trend; limit at the last opposite tf candle (order
           block) only if it sits in the discount (long) / premium (short) half of the CHoCH leg; stop beyond the leg.
    mode 1 BOS continuation: after a with-trend break, wait for price to trade into the discount/premium half of the
           leg, then a 1-min shift (close beyond the prior 5 bars' extreme) -> market entry; stop beyond the pullback
           extreme; target = leg extreme (tmode 2) or fixed R."""
    k = 0
    w0, w1 = kzwin(0, is24)
    TH = np.empty(1500); TL = np.empty(1500); TO = np.empty(1500); TC = np.empty(1500)
    for si in range(lo, hi):
        if not ok[si]:
            continue
        a0 = s0[si]; a1 = s1[si]
        fi = flat_index(et, a0, a1)
        if fi < 0:
            continue
        n = 0; key = -1; lsh = np.nan; lsl = np.nan; trend = 0
        pend = 0; p_until = 0; lim = 0.0; pstop = 0.0; legx = 0.0; mid = 0.0; disc = False; pext = 0.0; plc = a0
        ntr = 0; nfree = a0
        for j in range(a0, fi + 1):
            # ---- manage a pending setup on 1-min bars
            if pend != 0 and j >= nfree:
                d = pend
                if j > p_until or not inwin(et[j], w0, w1):
                    pend = 0
                elif mode == 0:
                    if (d > 0 and l[j] <= lim - tick) or (d < 0 and h[j] >= lim + tick):
                        entry = min(o[j], lim) if d > 0 else max(o[j], lim)
                        tg = tgt_price(d, entry, pstop, 2.0 if tmode == 0 else 3.0)
                        xi = record_lim(out, k, si, j, d, entry, pstop, tg, fi, et, o, h, l, c, tick, slip,
                                        plc, p_until, lim)
                        if xi >= 0:
                            k += 1; ntr += 1; nfree = xi + 1
                        pend = 0
                else:
                    if (d > 0 and l[j] < pstop) or (d < 0 and h[j] > pstop):
                        pend = 0
                    else:
                        if (d > 0 and l[j] <= mid) or (d < 0 and h[j] >= mid):
                            if not disc:
                                disc = True; pext = l[j] if d > 0 else h[j]
                        if disc:
                            pext = min(pext, l[j]) if d > 0 else max(pext, h[j])
                            if j - 5 >= a0 and j + 1 <= fi and inwin(et[j + 1], w0, w1):
                                x = -1e18 if d > 0 else 1e18
                                for q in range(j - 5, j):
                                    x = max(x, h[q]) if d > 0 else min(x, l[q])
                                if (d > 0 and c[j] > x) or (d < 0 and c[j] < x):
                                    entry = o[j + 1]
                                    stop = pext - tick if d > 0 else pext + tick
                                    tg = legx if tmode == 2 else tgt_price(d, entry, stop, 2.0)
                                    xi = record(out, k, si, j + 1, False, d, entry, stop, tg, fi, o, h, l, c, tick,
                                                slip)
                                    if xi >= 0:
                                        k += 1; ntr += 1; nfree = xi + 1
                                    pend = 0
            # ---- tf aggregation
            kk = et[j] // tf
            if kk != key:
                key = kk; TH[n] = h[j]; TL[n] = l[j]; TO[n] = o[j]; TC[n] = c[j]; n += 1
            else:
                TH[n - 1] = max(TH[n - 1], h[j]); TL[n - 1] = min(TL[n - 1], l[j]); TC[n - 1] = c[j]
            if not ((j == fi) or (et[j + 1] // tf != kk)):
                continue
            b = n - 1
            if b >= 4:
                p = b - 2
                if TH[p] > TH[p - 1] and TH[p] > TH[p - 2] and TH[p] > TH[p + 1] and TH[p] > TH[p + 2]:
                    lsh = TH[p]
                if TL[p] < TL[p - 1] and TL[p] < TL[p - 2] and TL[p] < TL[p + 1] and TL[p] < TL[p + 2]:
                    lsl = TL[p]
            if lsh != lsh or lsl != lsl or lsl >= lsh:
                continue
            ev = 0
            if TC[b] > lsh:
                ev = 1
            elif TC[b] < lsl:
                ev = -1
            if ev == 0:
                continue
            choch = (trend == -ev)
            trend = ev
            if ntr >= 3 or pend != 0:
                continue
            if mode == 0 and choch:
                ob = -1
                for q in range(b - 1, max(-1, b - 6), -1):
                    if (ev > 0 and TC[q] < TO[q]) or (ev < 0 and TC[q] > TO[q]):
                        ob = q
                        break
                if ob >= 0:
                    if ev > 0:
                        lim = TH[ob]; pstop = lsl - tick; mid = lsl + 0.5 * (TH[b] - lsl)
                        okp = lim <= mid
                    else:
                        lim = TL[ob]; pstop = lsh + tick; mid = lsh - 0.5 * (lsh - TL[b])
                        okp = lim >= mid
                    if okp:
                        pend = ev; p_until = j + 12 * tf; plc = j
            elif mode == 1 and not choch and trend != 0:
                if ev > 0:
                    legx = TH[b]; pstop = lsl; mid = lsl + 0.5 * (TH[b] - lsl)
                else:
                    legx = TL[b]; pstop = lsh; mid = lsh - 0.5 * (lsh - TL[b])
                pend = ev; p_until = j + 12 * tf; disc = False
    return k
