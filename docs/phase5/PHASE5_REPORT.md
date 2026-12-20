# Topstep 50K Phase 5: independent validation of Noise

Research only, Dec 20 2026. Every $ figure is per 1 MNQ at today's contract value unless stated. Scenarios: **optimistic** = modelled spread and commission only; **baseline** = +1 tick slippage and -$6 per trade (half the measured real-MNQ gap); **conservative** = +2 ticks, +2 ticks on stops and -$15 per trade (the measured gap plus slippage).

## 1. Executive summary

* **Real-futures history could not be tested.** QuantConnect, the only free source of long NQ/MNQ history, would not run in your browser, so this phase is built on the QQQ proxy (2016-2026), 39 trades on real TopstepX MNQ bars (Oct 27-Dec 18) and 5 live Combine trades. Sections 2-3 say exactly what that leaves unproven.

* **Noise still has an edge on the proxy after realistic costs:** $30.19 per trade optimistic, $23.69 baseline, $14.14 conservative (2016-26, 2570 trades). It beats random direction in 10 of 10 runs and all 18 nearby settings are profitable.

* **On real MNQ bars the last two months were strongly positive** (39 trades, $3,547, $91/trade, 90% range $10 to $174), and live Combine fills matched the real-bar replay ($691 live vs $635 replay per MNQ over 5 trades). Two months is far too short to prove an edge.

* **Combine (fresh, 1 MNQ):** pass 74% / 61% / 46% (optimistic / baseline / conservative), fail 21% / 34% / 51%, median 90-99 sessions; passing within 10 sessions is under 1%.

* **Five copied funded accounts:** median net $1,275 / $688 / -$71 per month over two years; $5,000/month in 0% of histories. The whole income case depends on the real-vs-proxy gap, which is still unmeasured.

* **Recommendation: continue Noise unchanged at 1 MNQ; no production change.** Judge at 20, 40 and 100 live trades with the thresholds in section 10. **Production was not modified** (section 11).

## 2. Actual MNQ futures validation

Real TopstepX MNQ 1-minute bars exist only from about Oct 20 2026 (TopstepX keeps ~2 months). On 2026-10-27 to 2026-12-18: 39 trades, net $3,547, $91/trade, win 49%, PF 1.712. Bootstrap 90% range of the mean $10 to $174; chance the true mean is <= 0 about 3%. This is a hot stretch for Nasdaq trends; the proxy on the same sessions was also far above its long-run average, so this sample says the code and data agree, not that the long-run edge is proven.

**What is still missing:** multi-year MNQ (2019+) and NQ (2009+) futures results, real roll behaviour over many quarters, and futures-specific VWAP/volume effects across regimes. Free routes tried: QuantConnect (browser failure, not pursued further), TopstepX (2 months only), Yahoo (60 days of 5-minute bars), IBKR paper (expired contracts need a data subscription: not bought), Dukascopy CFDs (blocked from the cloud; also not futures).

## 3. Historical NQ validation

Not done: no free source of NQ minute history could be run. The algorithm is written and tested (qt/phase5/qc_noise.py: real contracts, raw prices, same-contract bands, volume-based roll, matches our engine trade-for-trade on QQQ) and can be run later on any machine where QuantConnect works. Until then, every pre-2026 number in this report is the QQQ proxy.

## 4. QQQ proxy versus actual futures

Matched comparison, Oct 27-Dec 18 (39 real vs 39 proxy trades, 36 same signal):

| Cause | $ over 39 trades | Per trade | Kind |
|---|---|---|---|
| Contract valuation (proxy at today's value) | -$282 | -$7.22 | accounting, not real |
| Same trade, same exit, different price path (QQQ vs MNQ, VWAP/band) | $82 | $3.03 (27 trades) | proxy |
| Different exit minute (band/VWAP crossing differs) | -$19 | -$2.15 (9 trades) | proxy |
| Signal in one feed only (missed / extra trades) | -$416 | - | proxy |
| Total | -$636 | -$16.30 |  |

Execution (live vs real-bar replay, 5 Combine trades): live $691 vs replay $635 per MNQ. Entries matched the signal minute; Thursday's entry was 13 points better than the signal price. Monday's second trade differs because Topstep's $1,000 daily-loss liquidation closed it (3 MNQ at the time). So: **the gap is a proxy-data effect, not an execution effect.** Commissions are the same in both ($1.22 MNQ round turn, TopstepX). Filling one minute late costs about $2 per trade over 2016-26 and about $8 per trade in 2024-26 on the proxy (Phase 4), so fill speed matters more than commission.

Over many trades the signal differences should average out, but that cannot be shown without long futures history; hence the baseline and conservative haircuts.

## 5. Existing Combine forward testing

| Date | Size | Live (booked) | Live per MNQ | Real-bar replay per MNQ | Note |
|---|---|---|---|---|---|
| 2026-12-14 | 3 | -$618.72 | -$206.24 | -$202.74 | trade 1 (3 MNQ) |
| 2026-12-14 | 3 | -$390.60 | -$130.20 | -$78.74 | trade 2 (3 MNQ), closed by Topstep $1,000 daily-loss liquidation |
| 2026-12-16 | 1 | -$105.74 | -$105.74 | -$239.24 | entry 15:30 ET |
| 2026-12-17 | 1 | $829.76 | $829.76 | $815.76 | entry 10:00 ET |
| 2026-12-18 | 1 | $303.26 | $303.26 | $339.76 | entry 11:30 ET |

Balance $50,018.02 after Dec 18 (4 trading days, best day $829.76, MLL $48,018.02 trailing). 5 trades so far: the 20-trade review is preliminary by design. Reconcile each Friday with `python -m qt.phase4.forward_log` and the thresholds in section 10.

## 6. Updated Combine pass probabilities (fresh $50K, 1 MNQ, every start date 2016-2025, 250-session limit)

| Scenario | Starts | Pass | Fail | Median | Mean | <=10 | <=20 | <=30 | <=60 | <=90 | Fees per pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| optimistic | all | 74% | 21% | 90 | 96 | 1% | 3% | 7% | 21% | 37% | $725 |
|  | 2016-2018 | 70% | 26% | 84 | 92 | 2% | 8% | 14% | 22% | 38% | $749 |
|  | 2019-2022 | 82% | 15% | 96 | 101 | 0% | 2% | 8% | 22% | 38% | $631 |
|  | 2023-2025 | 66% | 24% | 87 | 92 | 0% | 0% | 0% | 19% | 35% | $858 |
| baseline | all | 61% | 34% | 95 | 100 | 1% | 3% | 6% | 17% | 29% | $924 |
|  | 2016-2018 | 60% | 31% | 81 | 97 | 2% | 7% | 13% | 21% | 32% | $893 |
|  | 2019-2022 | 60% | 39% | 94 | 97 | 0% | 2% | 6% | 18% | 29% | $923 |
|  | 2023-2025 | 64% | 30% | 100 | 108 | 0% | 0% | 0% | 12% | 26% | $956 |
| conservative | all | 46% | 51% | 99 | 111 | 1% | 3% | 6% | 12% | 21% | $1,211 |
|  | 2016-2018 | 58% | 36% | 86 | 99 | 2% | 7% | 12% | 21% | 31% | $881 |
|  | 2019-2022 | 40% | 58% | 100 | 104 | 0% | 2% | 6% | 13% | 18% | $1,300 |
|  | 2023-2025 | 41% | 58% | 129 | 136 | 0% | 0% | 0% | 1% | 14% | $1,557 |

Fees: $85 + $14.50 API per month, $95 per reset (your path). Max loss limit: every failure in the table is a breach of the $2,000 trailing MLL (the $1,000 daily limit only ends the day). Consistency: the simulator raises the target to best day / 0.55 when one day is too large, as Topstep does, so it delays a pass but never fails one.

## 7. Funded survival and payouts (one XFA, $2,000 cap scenario, after API fee)

| Scenario | Payout policy | 3 months alive / median net | 6 months | 12 months | 24 months |
|---|---|---|---|---|---|
| optimistic | withdraw immediately | 48% / $378 | 24% / $595 | 11% / $512 | 5% / $548 |
| optimistic | keep $2,500 first | 85% / -$44 | 69% / $1,156 | 46% / $2,569 | 21% / $3,937 |
| baseline | withdraw immediately | 44% / $274 | 15% / $338 | 5% / $253 | 3% / $135 |
| baseline | keep $2,500 first | 80% / -$44 | 57% / $1,060 | 34% / $2,168 | 12% / $2,610 |
| conservative | withdraw immediately | 34% / $166 | 8% / $156 | 1% / $71 | 0% / -$46 |
| conservative | keep $2,500 first | 70% / -$44 | 40% / -$87 | 13% / $953 | 0% / $823 |

After the first payout the MLL is $0, so whatever is withdrawn is no longer a cushion. Withdrawing immediately pays sooner but the account rarely lives past six months; keeping $2,500 first earns more over 12-24 months in every scenario. Payout caps ($2,000 / $4,000 / $5,000 on different Topstep pages) do not bind at 1 MNQ.

## 8. One to five account income (two years, accounts copy the same trades, keep $2,500 policy)

| Scenario | Accounts | Fees 2 yr | Net 2 yr median | $/month median | p5 / p95 | P(loss) | >= $1k/mo | >= $2.5k/mo | >= $5k/mo | Days with 2+ breaches |
|---|---|---|---|---|---|---|---|---|---|---|
| optimistic | 1 | $1,277 | $5,843 | $243 | $1,016 / $16,473 | 2% | 0% | 0% | 0% | 0.0 |
|  | 2 | $2,207 | $12,034 | $501 | $2,381 / $33,294 | 1% | 16% | 0% | 0% | 1.7 |
|  | 3 | $3,136 | $18,225 | $759 | $3,745 / $50,114 | 1% | 35% | 0% | 0% | 1.7 |
|  | 4 | $4,065 | $24,416 | $1,017 | $5,109 / $66,935 | 0% | 50% | 12% | 0% | 1.7 |
|  | 5 | $4,994 | $30,607 | $1,275 | $6,474 / $83,756 | 0% | 62% | 16% | 0% | 1.7 |
| baseline | 1 | $1,573 | $3,023 | $126 | -$984 / $14,047 | 12% | 0% | 0% | 0% | 0.0 |
|  | 2 | $2,798 | $6,393 | $266 | -$1,621 / $28,442 | 11% | 11% | 0% | 0% | 2.1 |
|  | 3 | $4,022 | $9,764 | $407 | -$2,257 / $42,837 | 11% | 19% | 0% | 0% | 2.1 |
|  | 4 | $5,247 | $13,134 | $547 | -$2,894 / $57,231 | 11% | 28% | 0% | 0% | 2.1 |
|  | 5 | $6,472 | $16,505 | $688 | -$3,530 / $71,626 | 11% | 33% | 11% | 0% | 2.1 |
| conservative | 1 | $1,898 | -$618 | -$26 | -$2,598 / $8,541 | 54% | 0% | 0% | 0% | 0.0 |
|  | 2 | $3,448 | -$888 | -$37 | -$4,848 / $17,430 | 52% | 0% | 0% | 0% | 3.1 |
|  | 3 | $4,998 | -$1,158 | -$48 | -$7,098 / $26,319 | 51% | 9% | 0% | 0% | 3.1 |
|  | 4 | $6,548 | -$1,429 | -$60 | -$9,348 / $35,208 | 51% | 11% | 0% | 0% | 3.1 |
|  | 5 | $8,098 | -$1,699 | -$71 | -$11,598 / $44,097 | 51% | 16% | 0% | 0% | 3.1 |

Copied accounts are one bet repeated: they pass together and break together, so more accounts scale both the income and the loss. With immediate withdrawals (baseline) the 5-account median falls to $488/month with a 25% chance of a two-year loss. Pre-tax; Back2Funded not used; a Live Funded call-up would end the bot (no API on Live) and is not modelled.

## 9. Remaining weaknesses and uncertainties

* No multi-year real futures test (sections 2-3). The proxy-vs-futures gap over years is the largest unknown.

* Statistical strength is moderate: proxy day t 3.97 baseline; deflated Sharpe ~0.92 counting ~50 Noise variants, much lower if every project-wide test is counted (Phase 4).

* Weak years exist: proxy 2016 -$8, 2019 $4, 2025 $9 per trade (baseline). Low-volatility periods earn little ($7 vs $44 in high volatility).

* Midday checks (12:00, 13:00, 14:00) lose on the proxy, but removing them failed Phase 4's validation.

* One-minute execution lateness matters; the bot must keep filling within the minute.

* Early live results are noisy: even with the baseline edge, a 20-trade stretch ends negative 35% of the time, 40 trades 29%, 100 trades 18%.

* Topstep rule pages conflict on payout caps and reserve unlocks; LFA call-up timing is Topstep's choice.

## 10. Recommended next steps and decision criteria

| Decision | Objective trigger (1 MNQ, live trades) |
|---|---|
| Continue unchanged | No reconciliation fault and the running total stays above the baseline 10th percentile (-$849 at 20 trades, -$1,039 at 40, -$847 at 100). |
| Investigate | Any SIDE / MISSED / EXTRA flag, live minus replay worse than -$25/trade on average over 10 trades, total below the baseline 5th percentile (-$1,194 / -$1,541 / -$1,523), or drawdown above its 95th percentile ($1,951 / $2,847 / $4,588). |
| Recommend a pause (you decide) | Execution fault (unprotected or duplicate position, wrong contract), a Topstep rule/API change, drawdown above the 99th percentile ($4,861 at 40 trades), 16+ losses in a row, or a 100-trade total below the conservative 5th percentile (-$2,476). The automatic $48,400 checkpoint stays as it is. |
| Production improvement | Only a change that passes the Phase 4 promotion rule AND 20+ forward shadow trades, then your explicit approval. |
| Add funded accounts | Combine passed; 40+ live trades with live-vs-replay gap no worse than -$5/trade; the first XFA has paid out once with $2,500 kept; add one copy at a time. |

Next: keep the bot as it is; Friday reconciliation each week; if QuantConnect works later on another browser or computer, run qt/phase5/qc_noise.py once and this report re-runs on real futures (`python -m qt.phase5.analyze RESULTS.json`).

## 11. Production confirmation

The Topstep bot, its Noise configuration (frozen 2026-12-02), 1 MNQ size, execution logic, risk controls, account connection and the Combine were **not modified, stopped or restarted**, and nothing on your Mac was accessed in Phase 5. All work ran in the cloud research environment (branch claude/project-thread-1u7ac0, qt/phase5/). Nothing was purchased.