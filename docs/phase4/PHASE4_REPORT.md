# Topstep 50K Phase 4: Noise validated again, no complement found

Research only, Dec 20 2026. Production (Noise, 1 MNQ, frozen config) was not touched. $ are per 1 MNQ, net of modelled costs, unless stated. Topstep only (no Lucid, scalping or Kalshi).

## 1. Executive summary

* **Keep Noise unchanged at 1 MNQ.** Nothing tested in Phase 4 met the pre-registered promotion rule: 0 of 67 new complement rules, 0 of 48 Davey K6 cells, 0 of 25 Davey 'five entries' cells and 0 of 6 time-to-pass changes.

* **Noise itself holds up.** It has no look-ahead (two perturbation tests), beats a coin-flip-direction version of itself in 300 of 300 runs, survives tripled costs ($27/trade), and every one of the 18 nearby stop/target/VWAP settings is profitable overall and in 2024-26. Bootstrap 90% range for 2024-26: $12 to $44 per day.

* **The biggest open risk is the real-vs-simulated gap, not the strategy.** Live/real-bar results run about $12-19 per trade below the QQQ simulation (not statistically significant yet). At a $12 haircut the Combine pass rate drops from 80% to 54% (2016-21 starts) and from 49% to 38% (2024-25 starts).

* **Five accounts copy the same trades, so they pass and fail together.** Median net income over two years (after all fees) is $1,281/month on 2016-24 history, $863/month for starts since 2022, and $234/month with the $12 haircut (chance of a net loss 44%). $5,000/month was reached in 0% of histories.

* **Next action:** no production change. Keep 1 MNQ, keep logging every live fill, and judge at 20 and then 40 live trades whether the real-vs-sim gap is closer to $0 or to $15 per trade. That number decides whether the funded plan pays.

## 2. Data quality and execution audit

**Free data available (nothing bought):**

| Source | What | Limit / cost |
|---|---|---|
| QQQ / SPY 1-min (Alpaca SIP) | 2016-2026, all tests | proxy, not futures; used x41 for MNQ |
| TopstepX MNQ 1-min (bot login) | real MNQ bars | only ~2 months kept (Oct 20 on); weekly pull grows it |
| Yahoo MNQ/MES/NQ/ES | 5-min 60 days, 60-min 2 yr | on the Mac; continuous contract |
| IBKR paper (TWS API) | expired futures up to 2 yr | may need a data subscription (not bought) |
| QuantConnect free tier (AlgoSeek) | NQ/MNQ tick-minute from 2009 | needs your free sign-up; runs in their cloud |
| Dukascopy CFD | USA100 bid/ask | cloud blocked (HTTP 429); Mac fetch slow |
| HistData NSXUSD | 24h index CFD | clock bug: NY time 2017-18, London-5h from 2019 |
| Bid/ask volume (order flow) | - | not available free: order-flow ideas untestable |

**Real MNQ vs simulation (Oct 27-Dec 18, 39 real-bar trades vs 39 simulated, 36 same signal):** real $3,547 vs simulated $4,182, gap -$636. Split: the simulation values every trade at today's contract value (-$282); same trade, same exit, price path ($82, median -$0.83 per trade); different exit minute (-$19); signals that fired in one feed but not the other (-$416). So fills and slippage are not the problem; QQQ and MNQ sometimes cross the band threshold on different sides, which is noise that averages out over many trades but is large over 39.

Live Combine fills (Dec 14-18) matched the simulated entries; Thursday real $829.76 vs simulated $846. A one-minute execution delay costs $8/trade in 2024-26 ($22 vs $30), so the bot must keep filling within the minute.

| Cost scenario | 2016-26 $/trade | 2024-26 $/trade | 2024-26 t |
|---|---|---|---|
| Modelled costs | $30.53 | $30.05 | 2.52 |
| Costs x2 | $28.78 | $28.23 | 2.37 |
| Costs x3 | $26.91 | $26.28 | 2.21 |
| Fill 1 min late | $28.70 | $22.27 | 1.88 |
| Fill 2 min late | $26.93 | $21.27 | 1.84 |
| Haircut $5/trade | $25.53 | $25.05 | 2.1 |
| Haircut $10/trade | $20.53 | $20.05 | 1.68 |
| Haircut $15/trade | $15.53 | $15.05 | 1.26 |
| Haircut $20/trade | $10.53 | $10.05 | 0.84 |

## 3. Updated Noise performance (independent audit)

Rules (from code): 14-day average move by minute = band width; bands from the higher/lower of open and prior close; checks every 30 min 10:00-15:30 ET; enter on a close outside the band on the VWAP side, fill next minute; stop 2 band widths, target 3, exit when price is back inside the band or across VWAP at a check, flat at the close. Mechanism: after a move bigger than the normal intraday noise, index futures tend to keep going into the close (published intraday-momentum effect), so it earns on trend days and pays small losses on range days.

| Period | Trades | $/trade | Win | PF | Day t |
|---|---|---|---|---|---|
| ALL | 2571 | $30.53 | 42% | 1.346 | 5.07 |
| DEV | 1396 | $28.07 | 40% | 1.342 | 3.55 |
| VAL | 491 | $38.20 | 45% | 1.368 | 2.54 |
| TEST | 684 | $30.05 | 43% | 1.336 | 2.58 |

* Look-ahead: prices after Jan 1 2021 scrambled -> all 1156 earlier trades identical; bars after 11:30 replaced by noise -> all 1250 earlier entries identical. **No look-ahead.**

* Random direction (same times, stops, targets; 300 runs): real $30.53 vs random mean $8.91, best 5% $14.23 -> p < 0.003 (2024-26: $30.05 vs $9.18).

* Walk-forward (stop/target/VWAP re-picked each year from 18 settings, 2018-26): $32.23/trade vs frozen champion $36.06. The yearly pick never chose the champion, yet all 18 settings are profitable, so the edge is a broad plateau, not a tuned point.

* Deflated Sharpe (annual Sharpe 1.54): probability the edge is real after N tries = 0.92 at N=50, 0.37 at N=1,000, 0.02 at N=60,000 (conservative spread). Counting every one of the ~42,303 configurations tested project-wide on all instruments is the harshest view; most were unrelated strategies, and Noise was picked in early December from a few dozen variants, so N~50 is the fair figure.

**By year ($/trade):** 2016 -$1, 2017 $12, 2018 $82, 2019 $11, 2020 $29, 2021 $30, 2022 $40, 2023 $36, 2024 $32, 2025 $16, 2026 $41. Weak years: 2016, 2019, 2025.

**By check time:** 10:00 $46, 10:30 $23, 11:00 $14, 11:30 $46, 12:00 -$15, 12:30 $55, 13:00 -$12, 13:30 $46, 14:00 -$26, 14:30 $24, 15:00 $84, 15:30 $38. 10:00 and 15:00 carry the most; 12:00/13:00/14:00 are negative overall, but skipping them failed the pre-registered test (section 6).

**Direction:** long $30, short $31. **Volatility (prior 20 days):** low $9, mid $26, high $46. **Prior-day range type:** trendy $24, choppy $45. **Same-day (hindsight):** trend days $143, range days -$125. **News:** NFP $95, CPI $37, FOMC -$29 (none significant). **Gap size:** small $18, large $48.

What makes Noise lose is the range day, which cannot be known in the morning; no pre-trade filter tested here removes those days without also removing trend days.

## 4. External strategy findings

The four videos that could not be read on Dec 19 were identified (YouTube title lookup): D_P_XqB5nHs "My 5 Favorite Algo Trading Strategy Entries", kBW7-p2DMVU "7 Ways To Algo Trade The Mini S&P", 4-6UlIOhnsw "Algo Crude Oil Strategy", 4FBUZNGCf1E "Algo Trading - Walkforward Testing" (all Kevin Davey). The videos themselves stay unreadable from here (YouTube blocks automated access). For the first, a written summary of the same five entries exists (prorealcode forum); rules were taken from it, not invented. The crude-oil video is outside MNQ (MCL was rejected Dec 13); the walk-forward video is a method, already used here; the "7 ways" rules are unknown.

* Davey 'five entries': entry 4 = highest-close breakout and entry 2 = fixed-time range breakout were already rejected (K7, ORB). Entries 1 (momentum + big range), 3 (low-volume reversal) and 5 (dueling momentum): 0 of 25 pass on 2016-21; best fam=E5 tf=30 sl=5 slx=20 t 1.51, then -$21/trade in 2022-23. Low-volume reversal loses in every setting.

* Davey K6 (30-min ADX stop-and-reverse), re-run on the new split: 0 of 48 pass (best 2016-21 t 2.68 misses the multiple-testing bar); that cell made $31/trade in 2022-23 and $14 in 2024-26 (t 1.35). Stays exploratory: worth watching, not trading.

* Robot Wealth and MatFinOg: no change from Dec 19 (no free bid/ask volume for MatFinOg; Robot Wealth seasonality rejected).

## 5. Complementary strategy results

Five new families built to make money when Noise does not (failed breakouts, quiet-day reversion to VWAP, MNQ-MES divergence, value-area 80% rule, failed opening drive), each on MNQ and MES: 67 settings, developed on 2016-21 only. Gate: multiple-testing pass, 100+ trades, PF 1.10+, t 2+.

| Family | Settings | Profitable | Best t | Result |
|---|---|---|---|---|
| Failed band breakout | 36 | 7 | 0.74 | REJECT |
| Quiet-morning VWAP reversion | 4 | 0 | -0.70 | REJECT |
| MNQ-MES divergence | 9 | 4 | 0.88 | REJECT |
| Value-area 80% rule | 2 | 0 | -0.56 | REJECT |
| Failed opening drive | 16 | 2 | 0.50 | REJECT |

No setting passed, so 2022-23 and 2024-26 were never opened for these rules (they stay unused for future ideas). Fading Noise's own failed breakouts loses: when the move fails, Noise already exits at the next check.

## 6. Combine pass probability and timing

Fresh $50K Combine, 1 MNQ, every historical start date, 250-session limit; fees on your path ($85 + $14.50 API per month, $95 reset).

| Starts | Pass | Fail | Median days | <=10 | <=20 | <=30 | <=60 | <=90 | Fees per pass | Pass/fail at -$12 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2016-21 | 80% | 17% | 96.0 | 1% | 5% | 10% | 20% | 36% | $686 | 54% / 43% |
| 2022-23 | 86% | 14% | 66.0 | 0% | 3% | 7% | 38% | 54% | $485 | 69% / 20% |
| 2024-25 | 49% | 51% | 93.0 | 0% | 0% | 0% | 9% | 23% | $1,006 | 38% / 62% |

Passing within 5 sessions: 0% in every period; within 10: about 1%. A fast pass is not something Noise at 1 MNQ does. The 2024-25 row is lower than the 65-67% quoted before because each start now needs a full 250-session future (so starts end in Dec 2025) and 2025 was a weak Noise year; earlier figures also used the cheaper $49 fee path.

| Change (vs 1 MNQ) | 2016-21 pass/fail/median | 2022-23 | 2024-25 | Adopt |
|---|---|---|---|---|
| (a) 2 MNQ | 54%/46%/44.0 | 59%/41%/33.0 | 35%/65%/36.0 | no |
| (b1) 2 MNQ once +$1,000 | 65%/34%/82.0 | 58%/42%/49.5 | 43%/57%/63.5 | no |
| (b2) 2 MNQ once +$1,500 | 64%/35%/77.0 | 73%/27%/66.5 | 45%/55%/82.0 | no |
| (c) daily profit stop +$600/MNQ | 80%/10%/92.0 | 78%/22%/73.0 | 49%/51%/93.0 | no |
| (d) skip DEV-negative check times | 80%/10%/88.0 | 76%/24%/84.5 | 77%/22%/97.0 | no |
| (e) skip top-decile volatility days | 82%/14%/100.0 | 97%/3%/86.0 | 49%/51%/94.0 | no |

2 MNQ halves the time but raises failure in every period (rule 9 forbids sizing up just to pass faster). Skipping the midday checks helped 2024-25 but hurt 2022-23; the volatility filter helped 2022-23 only. Inconsistent across periods = not adopted. Your current Combine (balance $50,018, 4 trading days) behaves the same as a fresh one.

## 7. Funded survival and payouts (one XFA, 250 sessions)

Rules: MLL $2,000 trailing, locks at $0; after the first payout the MLL is $0, so whatever is withdrawn is gone from the cushion. Payout caps conflict between Topstep pages ($2,000 / $4,000 / $5,000); at 1 MNQ the 50% limit binds first, so the cap does not matter.

| Policy | 2016-21 alive / paid / median net | 2022-23 | 2024-25 |
|---|---|---|---|
| 1 MNQ standard cap $2,000 | 19% / 92% / $755 | 2% / 90% / $585 | 1% / 78% / $377 |
| 1 MNQ standard cap $4,000 | 19% / 92% / $755 | 2% / 90% / $585 | 1% / 78% / $377 |
| 1 MNQ standard cap $5,000 | 19% / 92% / $755 | 2% / 90% / $585 | 1% / 78% / $377 |
| 1 MNQ standard cap $2,000, keep $2,500 | 46% / 83% / $2,658 | 53% / 87% / $4,810 | 7% / 50% / $0 |
| 1 MNQ consistency cap $3,000 | 57% / 82% / $1,665 | 66% / 87% / $4,116 | 19% / 47% / $0 |
| 2 MNQ standard cap $2,000 | 13% / 69% / $561 | 2% / 71% / $977 | 0% / 53% / $198 |

Withdrawing as soon as allowed empties the cushion and the account dies soon after; keeping $2,500 in the account before asking (or the consistency path) roughly doubles median payouts in 2016-23. 2024-25 starts are poor for every policy (2025 was Noise's weakest recent year). 2 MNQ in the XFA is worse on every line.

## 8. Five-account projections (2-year runs, all accounts copy the same trades)

| Plan | Reach target | Median sessions | Fees 2 yr | Net 2 yr p5/p50/p95 | $/mo (all) | $/mo since 2022 | since 2022 at -$12 | P(loss) at -$12 |
|---|---|---|---|---|---|---|---|---|
| 5 parallel, keep $2,500, cap $2,000 | 100% | 97.0 | $5,447 | $1,869 / $30,741 / $85,893 | $1,281 | $863 | $234 | 44% |
| 5 parallel, keep $2,500, cap $4,000 | 100% | 97.0 | $5,496 | $1,869 / $31,271 / $86,670 | $1,303 | $863 | $234 | 44% |
| 5 parallel, pay ASAP, cap $2,000 | 100% | 97.0 | $7,281 | -$882 / $21,092 / $87,157 | $879 | $585 | -$158 | 56% |
| 5 serial (one Combine at a time) | 12% | 406.5 | $2,634 | -$419 / $8,634 / $47,443 | $360 | $191 | -$5 | 53% |
| 1 account only | 100% | 97.0 | $1,368 | $95 / $5,870 / $16,900 | $245 | $161 | $35 | 44% |

Reach target = 5 live XFAs at once (1 for the single-account row). Fees include every Combine month, reset and the API fee for the whole two years.

Copied accounts pass on the same day and fail on the same day: on average 2.1 days per two years where two or more accounts break together. Five accounts are one bet five times over, not five sources of income: they multiply the result, good or bad. Serial (one Combine at a time) reaches five accounts in only 12% of histories within two years. Live Funded call-up would end the bot (no API on Live) and close all XFAs; its timing is Topstep's choice, so it is not modelled: treat any call-up as the end of this plan. Pre-tax; Back2Funded not used.

## 9. Previous vs updated system

|  | Before Phase 4 | After Phase 4 |
|---|---|---|
| Strategy | Noise 1 MNQ | Noise 1 MNQ (unchanged) |
| Complement | none (ORB, ICT, external all rejected) | none (C1-C5, Davey E/K6 rejected) |
| Combine pass (2016-21 / 2024-25 starts) | CONF 65-67% (2023-26, fee $63.50/mo) | 80% / 49%; 54% / 38% at -$12 |
| Fees per pass | understated ($49 path) | $686-$1,006 ($85+$14.50, $95 reset) |
| Real vs sim gap | "$10-19 overstated" | explained: contract-value convention + threshold noise; real fills fine |
| Funded policy | payout when eligible | keep $2,500 before withdrawing (research finding, not a bot change) |

## 10. Recommended next action

1. **No production change.** Noise stays the only strategy at 1 MNQ. Nothing here needs your approval.

2. **Measure the gap forward.** Each Friday, reconcile live fills against the simulation (`python -m qt.phase4.forward_log`, flags missed/extra/late/side/P&L > 25%) and log it in docs/phase4/FORWARD_LOG.md. The decision point is 40 live trades: a gap near $0 keeps the funded plan; near -$15 means the funded plan likely loses money after fees.

3. **Optional free data step (needs you):** a free QuantConnect account would give real NQ/MNQ minute data back to 2009 to re-run this audit on futures instead of QQQ. Nothing is bought.

4. When funded: keep at least $2,500 in the XFA before requesting payouts, stay at 1 MNQ, and do not add copied accounts until live results confirm the edge.

Rejected this phase (logged, not to be repeated without new data): C1-C5 complements, Davey E1/E3/E5, K6 on the new split, 2 MNQ, cushion step-up, daily profit stop, skipping midday checks, volatility filter. Code and raw results: qt/phase4/, docs/phase4/.