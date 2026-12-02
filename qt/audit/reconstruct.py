"""Hand-reconstruction sheets: 30 random trades per strategy taken from the BOT's own code (qt/daytrade/crt_orb.py).
Every rule is re-derived from the RAW timestamped bars (pandas resample in ET, a third code path independent of the
minute arrays both engines use) and printed with its numbers and a check mark, so a person can verify each trade by eye.
Usage: python qt/audit/reconstruct.py <dir with SYM.parquet (t,o,h,l,c)> SYM ... > sheet.md"""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade import crt_orb as B
from qt.audit.diff_impl import bot_rows
from qt.audit.run import run_day
from qt.audit.execution import BotModel

ET = 'America/New_York'


def ok(b):
    return 'OK ' if b else 'XX '


def rs(x, k, origin):
    return x.resample(f'{k}min', origin=origin, label='left', closed='left').agg(
        {'o': 'first', 'h': 'max', 'l': 'min', 'c': 'last'}).dropna()


def hm(t):
    return t.strftime('%H:%M')


def orb_sheet(x, t0, tr, info, atr):
    v = tr['variant']
    N = int(v.split('or=')[1].split('m')[0]); stop_rule = v.split('stop=')[1].split('|')[0]; tgt = v.split('tgt=')[1]
    d = tr['side']
    orx = x[x.index < t0 + pd.Timedelta(minutes=N)]
    hi, lo = orx['h'].max(), orx['l'].min()
    f5 = rs(x[x.index >= t0 + pd.Timedelta(minutes=N)], 5, t0)
    lvl = hi if d == 1 else lo
    brk = f5[(f5['c'] > hi) | (f5['c'] < lo)].head(1)
    ent = t0 + pd.Timedelta(minutes=int(tr['entry_m']))
    rt = f5[f5.index == ent - pd.Timedelta(minutes=5)].iloc[0]
    between = f5[(f5.index > brk.index[0]) & (f5.index < rt.name)]
    tol = 0.05 * atr
    L = [f"- Opening range {N}m: high {hi:.2f}, low {lo:.2f}, mid {(hi + lo) / 2:.2f}; ATR {atr:.2f} (tol 0.05 ATR = {tol:.3f})",
         f"- {ok(len(brk) and np.sign(brk['c'].iloc[0] - lvl) == d and brk.index[0] + pd.Timedelta(minutes=5) <= t0 + pd.Timedelta(minutes=120))}"
         f"first 5m close outside the range: {hm(brk.index[0])} bar close {brk['c'].iloc[0]:.2f} ({'above high' if d == 1 else 'below low'}), before 11:30",
         f"- {ok(all((r.c > hi) if d == 1 else (r.c < lo) for _, r in between.iterrows()) and all(not ((r.l <= hi + tol) if d == 1 else (r.h >= lo - tol)) for _, r in between.iterrows()))}"
         f"{len(between)} bar(s) between breakout and retest: none closed back inside, none came near the level",
         f"- {ok(((rt.l <= hi + tol) if d == 1 else (rt.h >= lo - tol)) and ((rt.c > hi) if d == 1 else (rt.c < lo)) and len(between) < 12)}"
         f"retest bar {hm(rt.name)}: {'low' if d == 1 else 'high'} {(rt.l if d == 1 else rt.h):.2f} within {tol:.3f} of {lvl:.2f}, close {rt.c:.2f} on breakout side",
         ]
    e = x[x.index >= ent].iloc[0]
    raw_stop = (rt.l - 0.02 * atr if d == 1 else rt.h + 0.02 * atr) if stop_rule == 'retest' else (hi + lo) / 2
    stop = raw_stop if d * (e.o - raw_stop) >= 0.1 * atr else e.o - d * 0.1 * atr
    L.append(f"- {ok(np.isclose(e.o, tr['entry']))}entry next minute {hm(ent)} open {e.o:.2f} (bot {tr['entry']:.2f})")
    L.append(f"- {ok(np.isclose(stop, tr['stop']))}stop: rule '{stop_rule}' -> {raw_stop:.3f}" +
             (f", widened to min 0.1 ATR -> {stop:.3f}" if stop != raw_stop else '') + f" (bot {tr['stop']:.3f})")
    t = e.o + d * 2 * abs(e.o - stop) if tgt == '2R' else None
    L.append(f"- target: {'2R = %.3f' % t if t else 'none, exit 15:55'}")
    return L, stop, t


def crt_sheet(x, t0, tr, info, atr):
    v = tr['variant']
    H, Lm = [int(s.rstrip('m')) for s in v.split('|')[1].split('/')]
    tgt_rule = v.split('tgt=')[1]
    d = tr['side']
    hx = rs(x, H, t0)
    a0 = t0 + pd.Timedelta(minutes=info['A'][0]); b0 = t0 + pd.Timedelta(minutes=info['B'][0])
    A, Bc = hx.loc[a0], hx.loc[b0]
    lx = rs(x, Lm, t0)
    X = lx.loc[t0 + pd.Timedelta(minutes=info['fvg_x'] * Lm)]; Z = lx.loc[t0 + pd.Timedelta(minutes=info['fvg_z'] * Lm)]
    b_close = b0 + pd.Timedelta(minutes=H)
    z_close = Z.name + pd.Timedelta(minutes=Lm)
    sweep = (Bc.h > A.h) if d == -1 else (Bc.l < A.l and not Bc.h > A.h)
    L = [f"- A {hm(a0)} {H}m: high {A.h:.2f} low {A.l:.2f};  B {hm(b0)}: high {Bc.h:.2f} low {Bc.l:.2f} close {Bc.c:.2f}",
         f"- {ok(sweep and A.l < Bc.c < A.h and b_close <= t0 + pd.Timedelta(minutes=330))}B swept A's {'high' if d == -1 else 'low'} and closed back inside A, by 15:00",
         f"- {ok((X.l > Z.h) if d == -1 else (X.h < Z.l))}{'bearish' if d == -1 else 'bullish'} FVG on {Lm}m: bar x {hm(X.name)} "
         f"{'low %.2f > bar z %s high %.2f' % (X.l, hm(Z.name), Z.h) if d == -1 else 'high %.2f < bar z %s low %.2f' % (X.h, hm(Z.name), Z.l)}",
         f"- {ok(X.name >= b0 and b_close < z_close <= b_close + pd.Timedelta(minutes=H))}x starts after B opened ({hm(X.name)}), z completes after B closed, within {H}m ({hm(z_close)})"]
    lim = Z.h if d == -1 else Z.l
    stop = Bc.h if d == -1 else Bc.l
    t = (A.l if d == -1 else A.h) if tgt_rule == 'range' else lim + d * 2 * abs(lim - stop)
    L.append(f"- limit {'sell' if d == -1 else 'buy'} at {lim:.2f}, stop (B extreme) {stop:.2f}, target ({tgt_rule}) {t:.3f}, "
             f"reward/risk {abs(t - lim) / abs(lim - stop):.2f} {ok(abs(t - lim) / abs(lim - stop) >= 1 - 1e-9)}")
    ent = t0 + pd.Timedelta(minutes=int(tr['entry_m']))
    w = x[(x.index >= z_close) & (x.index <= ent)]
    prior = w.iloc[:-1]
    e = w.iloc[-1]
    untouched = (prior['h'] <= lim).all() if d == -1 else (prior['l'] >= lim).all()
    no_tgt = (w['l'] > t).all() if d == -1 else (w['h'] < t).all()
    through = e.h > lim if d == -1 else e.l < lim
    px = max(lim, e.o) if d == -1 else min(lim, e.o)
    L.append(f"- {ok(untouched and no_tgt and through and np.isclose(px, tr['entry']) and ent <= b_close + pd.Timedelta(minutes=2 * H))}"
             f"first trade-through of the limit at {hm(ent)} (bar o{e.o:.2f} h{e.h:.2f} l{e.l:.2f}) -> fill {px:.2f} (bot {tr['entry']:.2f}); target not hit before; within 2H of B close")
    return L, stop, t


def exit_check(x, ent, tr, stop, t):
    d = tr['side']
    p = x[x.index >= ent]
    for i, (ts, r) in enumerate(p.iterrows()):
        if ts > ent.normalize() + pd.Timedelta(hours=15, minutes=55):
            break
        if (d == 1 and r.l <= stop) or (d == -1 and r.h >= stop):
            ex = stop if i == 0 else (min(stop, r.o) if d == 1 else max(stop, r.o)); why = 'stop'; break
        if t is not None and i > 0 and ((d == 1 and r.h >= t) or (d == -1 and r.l <= t)):
            ex = max(t, r.o) if d == 1 else min(t, r.o); why = 'target'; break
        last = (ts, r)
    else:
        ts = None
    if ts is None or ts > ent.normalize() + pd.Timedelta(hours=15, minutes=55):
        ts, r = last; ex = r.c; why = 'EOD 15:55 close'
    return f"- {ok(np.isclose(ex, tr['exit']))}exit: {why} at {hm(ts)} @ {ex:.2f} (bot {tr['exit']:.2f}); " \
           f"result {d * (tr['exit'] - tr['entry']) / abs(tr['entry'] - stop):+.2f}R before costs"


def main(root, syms, n=30, seed=20261201):
    B.ROOT = Path(root).parent
    rows, cache = [], {}
    for s in syms:
        for d, A, atr in B.load_days(s):
            cache[(s, d)] = (A, atr)
            for r in bot_rows(s, d, A, atr):
                rows.append(r)
    T = pd.DataFrame(rows)
    rng = np.random.default_rng(seed)
    out, tally = [], []
    for strat in ('orb', 'crt'):
        g = T[T['variant'].str.startswith(strat)]
        pick = g.iloc[np.sort(rng.choice(len(g), n, replace=False))]
        out.append(f"\n## {'ORB + retest' if strat == 'orb' else 'CRT + FVG'}: {n} random trades of {len(g):,}\n")
        for i, (_, tr) in enumerate(pick.iterrows(), 1):
            A, atr = cache[(tr['sym'], tr['date'])]
            mine = [m for m in run_day(dict(sym=tr['sym'], date=tr['date'], o=A[:, 0], h=A[:, 1], l=A[:, 2], c=A[:, 3], atr=atr), BotModel())
                    if m['variant'] == tr['variant'] and m['entry_m'] == tr['entry_m']][0]
            tr = tr.copy(); tr['stop'] = mine['stop']
            df = pd.read_parquet(Path(root) / f"{tr['sym']}.parquet")
            df['et'] = df['t'].dt.tz_convert(ET)
            x = df[df['et'].dt.date == tr['date']].set_index('et')[['o', 'h', 'l', 'c']]
            t0 = pd.Timestamp(f"{tr['date']} 09:30", tz=ET)
            x = x[x.index >= t0]
            fn = orb_sheet if strat == 'orb' else crt_sheet
            L, stop, t = fn(x, t0, tr, mine['info'], atr)
            L.append(exit_check(x, t0 + pd.Timedelta(minutes=int(tr['entry_m'])), tr, stop, t))
            head = f"### {strat.upper()} #{i}: {tr['sym']} {tr['date']} {'LONG' if tr['side'] == 1 else 'SHORT'}  `{tr['variant']}`"
            out.append(head + '\n' + '\n'.join(L))
            tally.append((strat, sum(l.count('XX ') for l in L)))
    tl = pd.DataFrame(tally, columns=['s', 'x']).groupby('s')['x'].agg(lambda v: f"{(v == 0).sum()}/{len(v)} fully consistent")
    return f"# Hand-reconstruction sheet ({', '.join(syms)})\n\nSummary: {tl.to_dict()}\n" + '\n\n'.join(out)


if __name__ == '__main__':
    print(main(sys.argv[1], sys.argv[2:]))
