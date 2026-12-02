# Fast-lane test of published intraday effects (pre-registered 2026-12-02 04:05 UTC, before any result was seen)

Goal: find out today whether any published, evidence-backed intraday effect on SPY/QQQ survives realistic costs over
10 years and a prop-firm challenge. No parameter search: each rule is used exactly as published.

## Data and costs
* Alpaca SIP 1-minute bars, all-adjusted, RTH only, SPY and QQQ, 2016-01-04 .. 2026-12-01 (audited source).
* Orders: market orders filled at the open of the next 1-minute bar; exits at the 15:59 bar close (MOC-like).
* Costs per side = measured half spread from `qt/audit/etf_costs.json` (SPY $0.0091, QQQ $0.018), floored at half a
  micro-futures tick (MES 0.0125 SPY$, MNQ 0.0030 QQQ$). Stress test: 2x costs. Prop sim adds $1.24 per micro round trip.
* No overnight positions.

## Strategies (6 tests = 3 rules x 2 symbols; Holm correction over 6)
* **S1 MIM-Gao** (Gao, Han, Li & Zhou 2018, JFE): r1 = 09:59 close / prior 15:59 close - 1. At 15:30 go long if
  r1 > 0, short if r1 < 0; exit 15:59 close.
* **S2 MIM-Baltussen** (Baltussen, Da, Lammers & Martens 2021, JFE): r = 15:29 close / prior 15:59 close - 1. Same
  trade as S1 (15:30 -> 15:59).
* **S3 Noise area** (Zarattini, Aziz & Barbon 2024, "Beat the Market"): sigma(t) = mean over the prior 14 sessions of
  |close(t)/open - 1|; UB = max(open, prior close)(1 + sigma), LB = min(open, prior close)(1 - sigma). Checks only at
  HH:00 / HH:30 from 10:00 to 15:30: long if close > UB, short if close < LB; exit at a check when price is back below
  max(UB, VWAP) (long) / above min(LB, VWAP) (short); flat at 15:59. Fills at the next bar's open.

## Periods
* Frozen validation: 2017-01-03 .. 2023-12-29 (judged).
* Recent: 2024-01-02 .. 2026-12-01 (must also be positive).

## PASS requires all of
1. 2017-23 net mean return per trade > 0 with Holm-adjusted one-sided p <= 0.05 (6 tests, t-test on daily P&L).
2. 2017-23 profit factor >= 1.10, and >= 5 of 7 years positive.
3. 2024-26 net mean > 0.
4. Still positive in both periods at 2x costs.
5. Prop replay (Topstep 50K rules from `qt/daytrade/prop_sim.py`: $3,000 target, $2,000 EOD trailing drawdown, $1,000
   daily loss, 55% consistency, 60-day give-up; a challenge started on every trading day, real day order; size so that
   one trailing-20-day daily sigma of the trade = 10% of the max drawdown): pass rate beats the random-direction
   baseline by >= 10 points in 2017-23 and is above it in 2024-26.
Anything else is FAIL (or INCONCLUSIVE if 1 fails narrowly but 2-5 hold). No rescue variants after seeing results.
* Reported too (per Kelvin, 2026-12-02 03:58 UTC: 'till 2026'): full 2017-2026 stats and every year through 2026.
