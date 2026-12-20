# Permanent research log (Topstep / Noise programme)

Every hypothesis tested, its data split and verdict. Do not repeat a REJECT without new data or a materially different
hypothesis (Kelvin, Dec 20). Approximate configuration counts feed the deflated-Sharpe ledger in qt/phase4/noise_audit.py.

| Date | Study (code) | Configs | Verdict |
|---|---|---|---|
| Dec 1 | 40-strategy stock/ETF day-trading sprint | ~40 | REJECT except Noise precursor |
| Dec 1 | Gold / FX / crypto multimarket | ~120 | REJECT |
| Dec 1 | CRT+FVG, ORB+retest | ~60 | REJECT |
| Dec 2 | Noise Area on QQQ (qt/core) | ~200 | ADOPTED (frozen champion) |
| Dec 5 | Chart-intelligence layer | ~50 | shadow only |
| Dec 5 | Astrology / astronomy | ~5,000 | REJECT |
| Dec 6 | ICT/ICC/SMC/ORB/order-flow, 50 instruments (qt/ictlab) | ~30,000 | REJECT |
| Dec 6 | Master bot ORB secondary | ~500 | REJECT (shadow) |
| Dec 13 | Noise optimisation 5-way (qt/noiseopt) | ~400 | nothing validated; size is the pass-rate dial |
| Dec 13-18 | Complement + multi-market, phases 2-3 (qt/complement) | ~250 | REJECT; turn-of-month shadow info only |
| Dec 19 | ICT liquidity sweep / FVG / CISD (qt/ictsweep) | 4,410 | REJECT |
| Dec 19 | Davey / Robot Wealth / MatFinOg (qt/extalgo) | 1,255 | REJECT; K6 exploratory |
| Dec 20 | Phase 4 Noise audit (qt/phase4/noise_audit) | 18 WF cells | Noise CONFIRMED, unchanged |
| Dec 20 | Phase 4 complements C1-C5, MNQ + MES (qt/phase4/complements) | 67 | REJECT at DEV (VAL/TEST unopened) |
| Dec 20 | Davey K6 on new split, Davey 5 entries E1/E3/E5 (qt/phase4/external) | 48 + 25 | REJECT |
| Dec 20 | Time-to-pass (a)-(e) (qt/phase4/timetopass) | 6 | REJECT (inconsistent across periods) |
| Dec 20 | XFA payout policies, five accounts (qt/phase4/funded) | 6 + 5 | research finding: keep $2,500 before payouts |

Data notes: QQQ x41 proxy for MNQ (real-bar gap -$12 to -$19/trade, CI includes 0); HistData NSXUSD clock bug
(NY local 2017-18, London-5h from 2019); TopstepX keeps ~2 months of bars; no free bid/ask volume.
