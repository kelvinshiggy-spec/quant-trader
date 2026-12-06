"""Test of the TikTok idea Kelvin shared (Dec 6 2026, @deltatrendtrading "Quant approach to prop firm funded account
challenge strategy"). Read from stills of the uploaded video's burned-in captions only (no audio transcript).

What it says (paraphrased): a coded strategy passes prop-firm challenges with "93% success" and passed a real Topstep
50K Combine first try in the minimum number of days. Because the only money at risk is the challenge fee, losses are
"always capped", so you can "engineer strategies that would never be useful in the real world", "take big swings and
completely disregard risk". No entry/exit rules are given in the video.

So the testable claim is about SIZING/VARIANCE, not a signal: can a high-variance, zero-edge strategy pass at ~93%?
Optional stopping says no: for any zero-edge strategy (a martingale), P(reach +target before -drawdown) <=
drawdown / (target + drawdown) when the account can only lose the drawdown; trailing drawdowns, consistency rules
and costs make it lower. Topstep 50K: 2,000 / (3,000 + 2,000) = 40% at most.

This module measures it on real market paths: every session 2017-2026 one MNQ position on QQQ-proxy prices
(1 QQQ point ~ 41 NQ points, $2/point), coin-flip direction, entered 09:31 ET, either held to 15:55 ET or bracketed
(stop $S / target R x $S), at many sizes; replayed through the firm rule engine for every start day.
    python -m qt.ictlab.tiktok  -> data/ict/results/tiktok.json
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from qt.core.propsim import load_plan, replay

from .panel import load
from .run import OUT

USD_PER_QQQ_PT = 41 * 2.0          # 1 MNQ
COST_RT = 2.0                      # $ per MNQ round trip (commission ~$1 + 1 tick slippage)


def topstep_50k():
    p = load_plan('lucid', 'flex_50k')
    p = json.loads(json.dumps(p))
    p.update(firm='Topstep', plan='Trading Combine (illustrative)', key='topstep_50k', price_usd=49 + 149)
    p['eval'].update(target=3000, mdd=2000, lock=0, consistency=0.5, min_days=2)
    p['funded'].update(mdd=2000, lock=0, win_days=5, win_usd=150, pct=0.5, caps=[5000], min_payout=125,
                       post_payout_floor=0, max_payouts=99)
    return p


def day_paths():
    P = load('QQQ')
    a, S = P.a, P.s
    rows = []
    for si in range(len(S['s0'])):
        a0, a1 = S['s0'][si], S['s1'][si]
        e = a['et'][a0:a1]
        m = np.where((e >= 571) & (e < 955))[0]
        if len(m) < 300:
            continue
        idx = m + a0
        rows.append((S['date'][si], a['o'][idx[0]], a['h'][idx], a['l'][idx], a['c'][idx[-1]]))
    return rows


def simulate(rows, k, stop_usd, R, rng):
    """k MNQ, coin-flip direction; stop_usd=0 -> hold to close. Returns daily frame date,P,W."""
    out = []
    for date, o, h, l, c in rows:
        d = 1 if rng.random() < 0.5 else -1
        per = USD_PER_QQQ_PT * k
        if stop_usd > 0:
            sp = stop_usd / per; tp = R * stop_usd / per
            pnl = None; w = 0.0
            for hi, lo in zip(h, l):
                adv = (o - lo) if d > 0 else (hi - o)
                fav = (hi - o) if d > 0 else (o - lo)
                if adv >= sp:
                    pnl = -stop_usd; w = -stop_usd; break
                if fav >= tp:
                    pnl = R * stop_usd; break
                w = min(w, -adv * per)
            if pnl is None:
                pnl = d * (c - o) * per
        else:
            pnl = d * (c - o) * per
            w = min(0.0, -(max(h) - o if d < 0 else o - min(l)) * per)
        cost = COST_RT * k
        out.append((date, pnl - cost, min(w, pnl) - cost))
    return pd.DataFrame(out, columns=['date', 'P', 'W']).assign(date=lambda x: pd.to_datetime(x['date']).dt.date)


def main():
    rows = day_paths()
    plans = {'Topstep 50K (illustrative rules)': topstep_50k(), 'Lucid Flex 50K': load_plan('lucid', 'flex_50k'),
             'Lucid Flex 150K': load_plan('lucid', 'flex_150k')}
    res = []
    variants = [(k, 0, 0) for k in (1, 2, 4, 8, 15, 30)]
    variants += [(k, s, r) for k in (5, 20) for s, r in ((500, 1), (500, 2), (1000, 1), (1000, 3), (1900, 1))]
    for name, plan in plans.items():
        bound = plan['eval']['mdd'] / (plan['eval']['target'] + plan['eval']['mdd'])
        for k, s, r in variants:
            if k > (plan['eval'].get('max_micros') or 50):
                continue
            passes = []; evs = []; surv = []
            for seed in range(5):
                S = simulate(rows, k, s, r, np.random.default_rng(seed))
                o = replay(S, plan, step=3)
                passes.append(o['pass_rate']); evs.append(o['ev_per_attempt_usd']); surv.append(o['funded_survival_120d'])
            res.append(dict(plan=name, micros=k, stop_usd=s, target_R=r, pass_rate=float(np.mean(passes)),
                            pass_min=float(np.min(passes)), pass_max=float(np.max(passes)),
                            ev_per_attempt_usd=float(np.mean(evs)), funded_survival_120d=float(np.nanmean(
                                [x for x in surv if x is not None])) if any(x is not None for x in surv) else None,
                            zero_edge_bound=round(bound, 3)))
            print(res[-1], flush=True)
    (OUT / 'tiktok.json').write_text(json.dumps(res, indent=1, default=float))


if __name__ == '__main__':
    main()
