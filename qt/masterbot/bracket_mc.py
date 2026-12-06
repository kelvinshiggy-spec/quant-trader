"""Zero-edge 'rapid evaluation' bracket model (Dec 6 2026). One trade a day, stop S, target R*S, win prob p
(zero edge: p = 1/(1+R) before costs). Costs: $1.24 round turn + 1 tick ($0.50) slippage per MNQ on the stop.
Topstep 50K Combine rules: target $3,000, EOD trailing MLL $2,000 (locks at start balance), min 2 days, 55% consistency.
Lucid Flex 50K: target $3,000, MLL $2,000, 40% consistency.  Tradeify Growth 50K: 1 day, no consistency.
python -m qt.masterbot.bracket_mc"""
import json
import numpy as np

RULES = {'topstep_50k': (3000, 2000, 0.55, 2), 'lucid_flex_50k': (3000, 2000, 0.40, 1), 'tradeify_growth_50k': (3000, 2000, 0.0, 1)}


def sim(rule, S, R, edge=0.0, n=200_000, hz=60, seed=1):
    tgt, mll, cons, mind = rule
    rng = np.random.default_rng(seed)
    mnq = S / 100.0                                  # $100 stop per MNQ (50 MNQ points) -> contracts
    cost = mnq * 1.74
    p = 1 / (1 + R) + edge
    W = rng.random((n, hz)) < p
    P = np.where(W, R * S, -S) - cost
    bal = np.zeros(n); peak = np.zeros(n); best = np.zeros(n); done = np.full(n, -1); res = np.zeros(n, int)
    for k in range(hz):
        live = done < 0
        floor = np.minimum(peak - mll, 0.0)
        b = bal + P[:, k]
        fail = live & (b <= floor)
        res[fail] = 0; done[fail] = k + 1
        live &= ~fail
        bal = np.where(live, b, bal); peak = np.maximum(peak, bal); best = np.where(live, np.maximum(best, P[:, k]), best)
        need = np.maximum(tgt, best / cons) if cons > 0 else tgt
        ok = live & (bal >= need) & (k + 1 >= mind)
        res[ok] = 1; done[ok] = k + 1
    out = {'S': S, 'R': R, 'edge': edge, 'mnq': mnq, 'pass': round(float((res == 1).mean()), 3)}
    for d in (1, 2, 5, 10, 20):
        out[f'in_{d}'] = round(float(((res == 1) & (done <= d) & (done > 0)).mean()), 3)
    return out


def main():
    rows = []
    for name, rule in RULES.items():
        for S in (500, 750, 1000, 1500, 1900):
            for R in (1.0, 1.5, 2.0, 3.0):
                for edge in (0.0, 0.03):
                    if R * S > 0 and S * 1.0 < 2000:
                        rows.append({'rule': name, **sim(rule, S, R, edge)})
    json.dump(rows, open('data/mb/rapid/bracket_mc.json', 'w'), indent=1)
    import pandas as pd
    D = pd.DataFrame(rows)
    pd.set_option('display.width', 200)
    for name in RULES:
        X = D[(D.rule == name) & (D.edge == 0)]
        print(name); print(X.sort_values('in_5', ascending=False).head(5).to_string(index=False))
        print(X.sort_values('in_2', ascending=False).head(3).to_string(index=False))


if __name__ == '__main__':
    main()
