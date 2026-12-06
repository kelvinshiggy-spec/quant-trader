# Rapid evaluation optimisation (2026-12-06)

Research only; the frozen champion is untouched. Every setting below is an "evaluation mode" setting tested
against the baseline (Topstep 50K Combine, 1 MNQ, champion: **81.7% pass**, median 91 sessions). Same trade log,
costs (half spread + 1 tick stop slippage + $1.22 round turn per MNQ) and simulator as before; starts 2017-2026.
Pre-registered in `qt/masterbot/PROTOCOL.md` (addenda 05:45 and 06:00 UTC). Code: `qt/masterbot/fastpass.py`,
`fastpass2.py`, `speed12.py`.

## What was tested

| Lever | Settings | Result |
|---|---|---|
| Account size | Topstep 50K / 100K / 150K; Tradeify Select, Growth 50-150K | 50K is fastest and cheapest per funded account at every contract count |
| Contracts | 1-6 MNQ (grid), 1-40 MNQ (1-2 day study) | more contracts = faster passes but far lower pass rate (table below) |
| Risk-to-reward | 1:0.5 ... 1:5, no target (existing challenger menu) | no R:R beats the champion on speed **and** pass rate; best (1:0.75) adds 1 point on 2023-26, not credible |
| Stop distance | stop width 1.0-3.0 bands, ATR, fixed % (challenger menu, walk-forward) | walk-forward picks changed every 1-2 years; no credible improvement |
| Dynamic sizing | risk = 10-35% of the remaining loss allowance; fixed $25-$1,000 per trade | pass 34-45%: worse than fixed contracts (Dec 6 TOPSTEP_RISK_OPTIMIZATION.md) |
| **Daily profit stop** | stop new entries once the day is up $150 / 300 / 450 / 600 per MNQ | **$450/MNQ chosen on 2017-22**: pass 88.7% (2023-26: 83.3% vs 73.5% baseline) |
| Sizing near the target | covered by the daily stop + 55% consistency check in the account manager | |
| Sessions | Asia / London / NY windows (Dec 6 global session study) | Noise loses money outside the New York cash session; not usable |
| Noise vs ORB vs combined | Tracks A / B / C | ORB 50K pass ~43%; combined lowers funded survival (37% vs 73%); Noise alone stays |

## Contracts vs speed (Topstep 50K, champion, no daily stop)

| Eval MNQ | Pass | Fail | Median sessions | Pass in 5 | Pass in 10 | Pass in 20 | Funded 120d alive | EV per attempt |
|---|---|---|---|---|---|---|---|---|
| **1** | **81.7%** | 13.5% | 91 | 0.1% | 0.7% | 3.5% | 72.8% | +$2,249 |
| 2 | 52.6% | 47.3% | 39 | 0.6% | 3.6% | 12.9% | 81.5% | +$1,754 |
| 3 | 39.1% | 60.9% | 21 | 1.4% | 7.2% | 19.2% | 80.5% | +$1,280 |
| 4 | 32.6% | 67.4% | 17 | 1.8% | 8.2% | 20.0% | 80.1% | +$1,083 |
| 6 | 25.7% | 74.3% | 13 | 2.7% | 9.5% | 19.0% | 80.7% | +$867 |

## Evaluation daily profit stop (chosen on 2017-22 starts, reported on 2023-26 starts)

| Stop per MNQ | 1 MNQ pass 2017-22 / 2023-26 | 2 MNQ | 3 MNQ |
|---|---|---|---|
| none (baseline) | 86.8% / 73.5% | 56.8% / 46.1% | 39.1% / 39.1% |
| $150 | 88.3% / 82.7% | 63.1% / 48.5% | 45.8% / 43.0% |
| $300 | 91.7% / 83.0% | 61.5% / 49.6% | 43.6% / 42.4% |
| **$450** | **92.1% / 83.3%** | 64.2% / 49.0% | 43.2% / 41.3% |
| $600 | 87.9% / 80.5% | 60.5% / 47.4% | 39.5% / 39.7% |

At 1 MNQ with the $450 stop: pass **88.7%** (20-session block bootstrap 90% band 57-85%), random-direction 24.6%,
funded survival 68.5% (band 46-86%), EV +$2,181. It works because it stops one huge day from breaking the 55%
consistency rule: attempts started in 2025 pass 36% instead of 3%. It only stops new entries; entries and exits of
the champion are unchanged, and it is used in evaluation mode only.

## Time and cost to one funded account, restarting after each failure (Topstep, $450 stop)

| Plan / eval MNQ | Median sessions to funded | Funded within 20 / 60 sessions | Attempts | Cost to funded (mean / 90th pct) |
|---|---|---|---|---|
| 50K / 1 | 91 | 3% / 26% | 1.12 | $409 / $590 |
| **50K / 2** | **47** | 19% / 64% | 1.84 | **$334 / $443** |
| **50K / 3** | **31** | 31% / 81% | 2.09 | **$295 / $394** |
| 50K / 4 | 28 | 36% / 84% | 2.63 | $311 / $443 |
| 100K / 4 | 46 | 19% / 67% | 2.28 | $539 / $842 |
| 150K / 6 | 46 | 19% / 67% | 2.28 | $933 / $1,542 |

**Fastest sustainable evaluation setting: Topstep 50K, 2-3 MNQ, $450-per-MNQ daily stop, restart on failure.** It
gets funded about twice as fast as 1 MNQ (31-47 vs 91 sessions) and costs less per funded account, because a failed
$49/month Combine is cheap and fails quickly, while the funded account always trades the safe 1 MNQ setting. It is
not "fast" in Kelvin's sense: median 6-10 weeks, not 1-2 days (see ONE_TWO_DAY_PASS_SIMULATION.md).

Walk-forward (yearly, choices on prior data only): the best strategy variant changed every 1-2 years (skip small
gaps, skip FOMC, fixed stops, skip breakout days); 2019-2026 +$51.7k vs champion +$51.2k, Topstep pass 81.6% (band
41-88%) vs 79.0% (53-84%). No credible improvement, so **the champion stays unchanged**.
