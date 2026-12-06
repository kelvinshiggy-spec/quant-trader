# Topstep 50K vs 100K vs 150K (spec sections 9-10)

Simulation only. Nothing bought. Rules and prices verified on help.topstep.com on 2026-12-06 (`TOPSTEP_VALIDATION.md`).

**Method.** One attempt is started on every trading day from 2017-01-03 (about 2,400 starts per row), using the
backtest trade list (QQQ 1-minute proxy for MNQ, futures costs, $ at today's contract value). Each attempt runs the
Trading Combine (EOD-trailing Maximum Loss Limit locking at the start balance, real-time breach on intraday adverse
excursion, 55% consistency, 2 minimum days, monthly fee until passed), then the Express Funded Account (MLL, payout
windows of 5 winning days >= $150, 50% of profit up to the cap, 90/10 split, $149 activation, $14.50/month API for
every month traded). EV = payouts minus all fees per attempt. 2023-26 was examined before, so none of this is unseen.

Robustness for the best row of each size: 20-day block bootstrap of the trade history (60 resamples), 60 random-direction
runs with the same trade times and exits, the same test with dollars of the day (no price scaling), and with a daily
loss limit of half the MLL.

## Best sizing per size and strategy (ranked by EV and funded survival, not pass rate)

| Track | Size | Sizing | Pass | Pass 90% CI | Random pass (95th pct) | 120-day funded survival (90% CI) | EV per attempt (90% CI) | Dollars-of-day pass / EV |
|---|---|---|---|---|---|---|---|---|
| **A Noise** | **50K** | **1 MNQ** | **81.7%** | 55-83% | 22% (35%) | **72.8% (47-86%)** | **+$2,249 (+$453 to +$2,751)** | 61.7% / +$24 |
| A Noise | 100K | 2 MNQ | 68.7% | 46-69% | 17% (25%) | 54.9% (24-60%) | +$3,195 (+$555 to +$4,075) | 59.6% / +$662 |
| A Noise | 150K | 3 MNQ | 68.7% | 46-69% | 17% (25%) | 52.7% (20-59%) | +$4,911 (+$641 to +$5,871) | 59.6% / +$703 |
| C Combined | 50K | 1 MNQ | 76.3% | 54-78% | 21% | 37.4% (33-72%) | +$958 | 52.9% / +$139 |
| C Combined | 100K | 1 MNQ | 76.9% | 47-76% | 12% | 75.5% | +$1,718 (-$469 to +$2,234) | 19.8% / -$1,203 |
| C Combined | 150K | 2 MNQ | 78.5% | 51-79% | 15% | 46.0% | +$2,878 | 33.5% / -$1,375 |
| B ORB | 50K | 35% of remaining MLL | 42.5% | 26-47% | 21% | 100% | +$171 (-$625 to +$718) | 39.5% / -$8 |
| B ORB | 100K | 35% of remaining MLL | 34.6% | 22-46% | 17% | 100% | +$49 | 35.6% / +$17 |
| B ORB | 150K | 4 MNQ | 51.7% | 28-60% | 18% | 29.2% | +$2,656 (-$131 to +$3,687) | 33.4% / +$184 |

The champion beats random direction by a wide margin at every size (random p = 0 in 60 runs).

## Noise champion, all metrics per size (fixed contracts)

| | 50K, 1 MNQ | 100K, 2 MNQ | 150K, 2 MNQ | 150K, 3 MNQ |
|---|---|---|---|---|
| Pass rate | 81.7% | 68.7% | 81.9% | 68.7% |
| Mean trading days to pass | 96 | 89 | 129 | 89 |
| Attempts per pass | 1.22 | 1.46 | 1.22 | 1.46 |
| Fees per attempt (eval + activation + API) | $545 | $675 | $1,636 | $1,121 |
| Funded survival 30 / 60 / 90 / 120 / 180 days | 79 / 76 / 74 / 73 / 68% | 69 / 59 / 57 / 55 / 48% | 81 / 80 / 75 / 74 / 67% | 68 / 57 / 55 / 53 / 44% |
| P(first payout given funded) | 87% | 71% | 73% | 73% |
| P(2+ payouts given funded) | 64% | 51% | 59% | 51% |
| P(first payout per attempt) | 71% | 49% | 59% | 50% |
| Mean paid per funded account | $3,421 | $5,632 | $7,308 | $8,778 |
| EV per attempt after all fees | +$2,249 | +$3,195 | +$4,349 | +$4,911 |
| P(attempt nets money) | 60% | 44% | 53% | 44% |

**Year of start matters.** Pass rate of 50K / 1 MNQ attempts by start year: 2017 96%, 2018 88%, 2019 86%, 2020 83%,
2021 85%, 2022 83%, 2023 100%, 2024 96%, **2025 3%**, 2026 100% (few, censored). Attempts started in 2025 ran into the
champion's early-2026 drawdown and almost all failed. Every size shows the same 2025 hole.

## Recommendation

1. **Topstep 50K with 1 MNQ** is the most sustainable choice: highest pass rate, best funded survival, lowest cost
   ($49/month), smallest loss when it fails. 100K/150K pay more per success but survive funded far less often.
2. Run the **champion alone** on Topstep. The combined system and ORB alone are worse on survival.
3. **Gate status (Kelvin's Dec 1 deployment gate): still NO-GO for buying.** Point estimates meet every criterion
   (pass > 50%, beats random, survival > 60%, EV > 0), but the 90% CI of 120-day funded survival reaches down to 47%,
   dollars-of-the-day EV is only +$24, and the 2025 start-year hole shows a whole year in which the plan would have
   failed. All of this is on data examined before; only the forward test from 2026-12-07 is unseen.

Files: `data/mb/topstep_grid.csv` (216 rows: 3 tracks x 3 sizes x 24 sizings), `data/mb/tracks.json`
(`topstep_best_robustness`).
