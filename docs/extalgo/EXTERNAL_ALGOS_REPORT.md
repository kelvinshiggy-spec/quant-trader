# External futures algorithms vs Noise (Topstep 50K)
Research only, Dec 19 2026. Production bot, settings and execution untouched. Topstep only (Lucid and scalping kept separate). Free data, $0 spent.
## Bottom line
* **No change recommended. Keep Noise alone at 1 MNQ.** Nothing passed the pre-registered tests, and nothing improved the Combine or the funded account.
* Reproduced 1,255 versions of 13 strategy families from Kevin Davey (9), Robot Wealth (3) and MatFinOg (1, order-flow proxy) on MNQ (QQQ 1-minute proxy, 2016-2026, Topstep costs, flat by the close).
* 52 versions passed 2016-20 and 2021-22; the best of each family (5) was frozen. **All 5 failed on 2023-26**: they made -$12 to $8 per trade, versus $31 for Noise.
* Adding any of them to Noise **lowers** the 2023-26 Combine pass rate from 66% to 23%-54% and raises the failure rate.
* None of them does well when Noise struggles. Their daily results move with Noise (correlation 0.27 to 0.55) and they lose money on Noise's losing days. They are the same kind of bet (Nasdaq intraday trend), just weaker.
* Closest call: Davey's 30-minute ADX stop-and-reverse (K6), re-optimised every year, made $23 per trade in 2023-26 (t 1.89). It failed the in-sample test, is not significant after counting the 14 walk-forward tries, and Noise + K6 passes the Combine less often (46% vs 66%).
## Topstep 50K Combine and funded account (1 MNQ each, fresh $50K)
Pass / fail = share of every historical start date that hit +$3,000 or the $2,000 trailing loss limit within 250 sessions. Funded = Express Funded Account, 120 sessions, current payout rules. DEV 2017-22, CONF 2023-26. Today's state ($50,018) gives the same numbers within 1 point.
| System | Pass DEV | Fail DEV | Pass CONF | Fail CONF | Pass in 60 CONF | Median days CONF | Pass CONF -$10/trade | Funded alive 120 CONF | Payout CONF | Paid/120 CONF |
|---|---|---|---|---|---|---|---|---|---|---|
| **Noise alone (current)** | 87% | 11% | 66% | 34% | 19% | 87 | 59% | 90% | 63% | $776 |
| Noise at 2 MNQ (same extra risk) | 61% | 39% | 46% | 54% | 42% | 36 | 43% | 44% | 46% | $1,707 |
| Noise + K3 Davey MACD cross: tf=30 f=18 s=20 m=9 | 54% | 46% | 34% | 66% | 30% | 36 | 26% | 48% | 34% | $679 |
| Noise + K1 Davey MA cross (long only, ATR trail): tf=5 f=40 s=100 m=3 | 84% | 16% | 54% | 46% | 13% | 85 | 30% | 69% | 56% | $706 |
| Noise + K9 Davey reversed Bollinger, time exit: tf=30 n=30 k=1 h=20 | 52% | 48% | 38% | 62% | 30% | 40 | 23% | 43% | 37% | $667 |
| Noise + K8 Davey Go With The Flow: tf=60 L=400 | 40% | 60% | 23% | 77% | 23% | 19 | 18% | 33% | 28% | $516 |
| Noise + K7 Davey highest/lowest close reversal: tf=60 n=5 m=3 | 38% | 62% | 26% | 74% | 25% | 22 | 15% | 39% | 31% | $764 |
| K3 Davey MACD cross: tf=30 f=18 s=20 m=9 alone | 54% | 45% | 16% | 84% | 14% | 43 | 13% | 42% | 20% | $323 |
| K1 Davey MA cross (long only, ATR trail): tf=5 f=40 s=100 m=3 alone | 53% | 33% | 9% | 87% | 3% | 107 | 6% | 72% | 11% | $96 |
| K9 Davey reversed Bollinger, time exit: tf=30 n=30 k=1 h=20 alone | 47% | 53% | 14% | 86% | 9% | 33 | 12% | 12% | 16% | $400 |
| K8 Davey Go With The Flow: tf=60 L=400 alone | 38% | 62% | 9% | 91% | 8% | 21 | 6% | 34% | 12% | $149 |
| K7 Davey highest/lowest close reversal: tf=60 n=5 m=3 alone | 39% | 61% | 18% | 82% | 14% | 45 | 10% | 28% | 21% | $345 |
| Noise + yearly re-picked best external | 67% | 33% | 20% | 80% | 15% | 39 | 10% | 49% | 35% | $436 |
| Noise + random coin-flip trades (zero edge) | 45% | 54% | 30% | 70% | 26% | 41 | - | 35% | 30% | $493 |
Pass within 10 / 20 sessions is about 0-1% for Noise at 1 MNQ; no external combination gets a meaningful fast pass without a large rise in failures.
## Out-of-sample test of the frozen picks (2023-01 to 2026-12-18, $ per MNQ trade after costs)
| Candidate | 2016-20 | 2021-22 | 2023-26 | Trades | PF | t | Random-direction entries, same days | Pass |
|---|---|---|---|---|---|---|---|---|
| K3 Davey MACD cross: tf=30 f=18 s=20 m=9 | $40 | $27 | $0 | 800 | 1.00 | -0.00 | -$3 | no |
| K1 Davey MA cross (long only, ATR trail): tf=5 f=40 s=100 m=3 | $51 | $22 | $8 | 388 | 1.08 | 0.53 | n/a (long only) | no |
| K9 Davey reversed Bollinger, time exit: tf=30 n=30 k=1 h=20 | $48 | $61 | -$12 | 677 | 0.92 | -0.70 | -$3 | no |
| K8 Davey Go With The Flow: tf=60 L=400 | $30 | $27 | $2 | 1186 | 1.02 | 0.20 | -$2 | no |
| K7 Davey highest/lowest close reversal: tf=60 n=5 m=3 | $25 | $26 | $4 | 1356 | 1.03 | 0.34 | -$1 | no |
| Noise (reference) | $27 | $36 | $31 | 909 | 1.36 | 3.31 | - | - |
The 52 versions that passed 2016-22 averaged $2.3 per trade in 2023-26 (median); none reached t 2. The MACD family's strong in-sample plateau (45 of 48 30-minute versions) disappeared after 2022.
## Do they help when Noise struggles? (2023-26, daily $)
| Candidate | Correlation with Noise | $ on Noise losing days | $ on Noise winning days | $ on days Noise is flat | $/month in Noise's worst months | Noise+cand max drawdown (Noise alone $3,904) |
|---|---|---|---|---|---|---|
| K3 Davey MACD cross: tf=30 f=18 s=20 m=9 | 0.48 | -$63 | $142 | -$50 | -$589 | $13,830 |
| K1 Davey MA cross (long only, ATR trail): tf=5 f=40 s=100 m=3 | 0.27 | -$17 | $54 | -$17 | $17 | $5,571 |
| K9 Davey reversed Bollinger, time exit: tf=30 n=30 k=1 h=20 | 0.37 | -$68 | $103 | -$40 | -$437 | $13,047 |
| K8 Davey Go With The Flow: tf=60 L=400 | 0.55 | -$125 | $287 | -$96 | -$708 | $9,725 |
| K7 Davey highest/lowest close reversal: tf=60 n=5 m=3 | 0.53 | -$123 | $281 | -$90 | -$213 | $13,375 |
| Walk-forward pick (all families) | 0.34 | -$36 | $70 | -$24 | -$215 | $6,503 |
| K6 Davey 30-min ADX stop-and-reverse: yearly re-picked (exploratory) | 0.37 | -$27 | $108 | -$5 | -$58 | $6,503 |
A useful complement would earn money on Noise's losing days and in its worst months. Every candidate does the opposite.
## All families (median $/trade over every version)
| Family | Source | Versions | 2016-20 | 2021-22 | 2023-26 | Share positive 2023-26 | Passed 2016-20 test |
|---|---|---|---|---|---|---|---|
| F1 MatFinOg delta dislocation (proxy) | MatFinOg | 96 | -$2.2 | -$2.2 | -$2.2 | 47% | 0 |
| K1 Davey MA cross (long only, ATR trail) | Kevin Davey | 96 | $12.6 | $11.2 | -$4.0 | 44% | 1 |
| K2 Davey RSI cross | Kevin Davey | 192 | -$1.3 | -$4.5 | -$4.4 | 30% | 0 |
| K3 Davey MACD cross | Kevin Davey | 192 | $17.6 | $14.7 | -$3.4 | 21% | 48 |
| K4 Davey Bollinger re-entry | Kevin Davey | 192 | -$9.2 | -$14.2 | -$8.7 | 19% | 0 |
| K5 Davey reverse RSI | Kevin Davey | 192 | -$0.5 | $5.0 | $0.7 | 52% | 0 |
| K6 Davey 30-min ADX stop-and-reverse | Kevin Davey | 48 | $3.4 | $16.9 | $11.4 | 85% | 0 |
| K7 Davey highest/lowest close reversal | Kevin Davey | 48 | $7.1 | $13.9 | $3.9 | 67% | 3 |
| K8 Davey Go With The Flow | Kevin Davey | 16 | $8.9 | $15.2 | $0.6 | 50% | 1 |
| K9 Davey reversed Bollinger, time exit | Kevin Davey | 144 | -$3.0 | -$2.4 | -$3.0 | 30% | 2 |
| W1 Robot Wealth intraday momentum (late-day) | Robot Wealth | 12 | -$0.2 | $1.3 | $3.0 | 67% | 0 |
| W2 Robot Wealth time-of-day seasonality | Robot Wealth | 26 | -$2.2 | -$2.2 | -$2.2 | 38% | 0 |
| W3 Robot Wealth open-to-close long | Robot Wealth | 1 | $19.7 | -$4.1 | $16.3 | 100% | 0 |
Families that trade both directions symmetrically sit at -$2.22 (the round-trip cost) when they have no edge. Robot Wealth's open-to-close long (W3) is just the Nasdaq uptrend; it failed the significance test.
## What could not be reproduced
* Four of the YouTube links (D_P_XqB5nHs, kBW7-p2DMVU, 4-6UlIOhnsw, 4FBUZNGCf1E) could not be opened: YouTube blocks automated access, and no browser on your Mac was available to this session. Nothing was assumed about them. If they show specific rules, a screenshot or the rules typed out is enough to add them.
* Davey's code shown only inside videos, his newsletter-only strategies and his paid Strategy Factory systems were not used. His published Backtest Series rules (golden cross, RSI, MACD, Bollinger, reverse RSI) and two Active Trader articles were reproduced.
* MatFinOg's order-flow idea needs bid/ask volume, which is not free. A price/volume proxy was tested and failed; true order flow is untested.
* Robot Wealth's strongest equity-index effect is the overnight return, which Topstep does not allow (flat by 3:10 PM CT). Its other strategies are ETFs, FX, VIX or crypto, not MNQ.
* Davey's systems in their published swing form (overnight holds, daily bars) mostly ride the 2016-26 Nasdaq bull market; they cannot be traded on Topstep and break your day-trading rule, so they are not candidates (appendix numbers in results.json).
## Method (pre-registered before any result)
Protocol committed first (qt/extalgo/PROTOCOL.md), then the 2016-22 grid, then the frozen list (selection.json), then 2023-26. Rules: at least 150 trades, profit factor 1.10, t 2.0 and a false-discovery control over all 1,255 versions in 2016-20; positive in 2021-22; in 2023-26 a Holm-corrected p < 0.05, PF 1.10, beating random entries and still positive with a $10/trade haircut (real MNQ fills were ~$15/trade worse than the QQQ proxy). Walk-forward re-picks every year 2019-26. Combine: the same simulator as earlier studies with rules re-checked today on help.topstep.com ($3,000 target, $2,000 end-of-day trailing loss limit, $1,000 daily limit, 55% consistency, 2 days, flat by 3:10 PM CT; payouts: 5 days of $150+, 50% up to $4,000 with the DLL offer, 90% split). Any production change needs your approval.
