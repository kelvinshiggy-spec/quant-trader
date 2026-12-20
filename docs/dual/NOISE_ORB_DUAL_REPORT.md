# Noise + ORB dual-strategy study (Dec 13 2026)

**Verdict: NO-GO for adding ORB to Monday's active paper deployment.** ORB stays in shadow mode, and every session's
ORB opportunity is now recorded (traded or not). Noise stays the only active strategy. Nothing here touches live
trading, and the frozen Noise config was not changed.

Test plan and pass/fail gate were written and committed **before** any result (`qt/dual/PROTOCOL.md`, commit 1078e47).
Data: QQQ 1-minute bars (Alpaca SIP) as the MNQ proxy, 2016-01-04 to 2026-12-11, with futures costs. $ = per 1 MNQ at
today's contract value. "DEV" = 2016-22 (used for every choice), "CONF" = 2023 to Nov 2026 (judged once, but looked at
before on Dec 6, so not truly unseen), "forward" = Dec 7-11 2026.

## 1. Gate results

| Gate | Needed | Result | |
|---|---|---|---|
| G1 ORB edge survives multiple-testing on 2016-22 | 1 of 49,000 variants | **0 of 49,000** | FAIL |
| G2 Frozen ORB on 2023-26 | t >= 2, beats matched random | t 1.31, random p 0.12 | FAIL |
| G3 Walk-forward re-selection 2019-26 | t >= 2 | no pick survives; without the correction t 1.80 | FAIL |
| G4 Combined beats Noise alone on 2023-26 | higher Sharpe, DD <= 1.2x | Sharpe 1.16 vs 1.60, DD -$5,964 vs -$3,717 | FAIL |
| G5 Topstep: faster pass without more failures | +3 pts pass in 10 days, fails up < half that | pick from 2016-22: pass-in-10 -5.4 pts; any Noise 3 + ORB mix: at most +3.4 pts, with fails +15 pts | FAIL |
| G6 Execution validation | | not reached | |

## 2. Why ORB failed its earlier validation

1. **The edge shrank by half after 2022.** Mean +0.171R (t 3.5) on 2016-22 vs +0.082R (t 1.31) on 2023-26. 2025 was
   negative (-0.07R). In 2023-26 shorts lost (-0.02R); only longs still worked (+0.14R), so ORB was mostly riding
   the bull market.
2. **That shrinkage is what picking the best of many variants does.** The 100 best-looking variants on 2016-22 averaged
   +0.131R there and +0.060R on 2023-26. Only 12 of those 100 reached t >= 2 later. The Dec 6 pick behaved exactly like
   a typical "best of the grid".
3. **It does not survive multiple-testing correction.** Of 49,000 QQQ/SPY ORB variants (7 range lengths x 4 entry
   confirmations x 10 filters x 4 stops x 5 targets x 5 exit styles), none passes once you correct for testing that many.
   (Dec 6's pass relied on a grid that included TSLA/AMD, whose many strong results loosened the correction.)
4. **Picking a fresh ORB each year does not help.** Re-choosing the best variant every year using only earlier years:
   +0.062R, t 1.80, about $1,160 per MNQ per year, and the pick changed 4 times in 8 years.
5. **Random entries with the same bracket do almost as well on 2023-26.** Same day, same minute, same stop and 3R target
   but coin-flip direction: ORB +0.082R vs random +0.016R, p = 0.12 (was p = 0.001 on 2016-22).
6. **It is mostly Noise's trade, entered earlier.** On days both trade, they go the same direction 94% of the time.
   Costs are not the problem (gross and net differ by only 0.01-0.02R).

## 3. Does ORB catch trades Noise misses?

ORB trades on 2023-26, by what Noise was doing at ORB's entry minute:

| Noise at ORB entry | Trades | Mean R | Net $ |
|---|---|---|---|
| already in a position (duplicate) | 180 | +0.18 | +$8,964 |
| flat (the "Noise has no signal" case) | 249 | +0.01 | **-$1,765** |

When Noise has no position, ORB **lost** money in 2023-26. (Splitting "flat" by whether Noise trades later that day
looks great, +0.48R, but that uses the future and cannot be traded.)

## 4. Regimes

Tested 6 regime labels known before the trade (volatility, trend, gap size, prior-day range, opening-range width,
FOMC/CPI/NFP days), 16 buckets. **No bucket where ORB beats Noise survives the correction** (best: event days, +$27/session
in ORB's favour, t 1.19). Noise is better on wide-opening-range days (t -2.27, not significant after correction). No
regime switch adopted.

## 5. Combined systems (one position at a time, no opposite or stacked positions)

| 2023 - Nov 2026, 1 MNQ each | Trades | Net $ | Sharpe | Max DD |
|---|---|---|---|---|
| Noise alone | 898 | $25,450 | **1.60** | **-$3,717** |
| ORB alone | 429 | $7,198 | 0.61 | -$3,497 |
| Noise priority (ORB only while Noise flat; same-direction hand-over) | 1,147 | $22,343 | 1.29 | -$5,183 |
| First-come (whoever is in keeps it) | 1,019 | $20,567 | 1.18 | -$5,704 |
| ORB priority (chosen on 2016-22) | 1,092 | $20,218 | 1.16 | -$5,964 |

Every combination earned less, with a bigger drawdown, than Noise alone in 2023-26. On 2016-22 they looked better
(ORB priority Sharpe 1.76 vs 1.40), which is the same decay as section 2.

**Shared risk budget used in all tests:** one Nasdaq position at a time; Topstep firm daily loss limit $1,000;
$2,000 trailing max loss; no new entries after +$1,350 on the day; no entries within $150 of the max-loss line;
1 MNQ after 2 losing days; 1 MNQ within $1,000 of the target.

## 6. Topstep 50K: pass within 2, 5 and 10 trading days (starts 2023 - Nov 2026)

| Setup | Pass <=2 | Pass <=5 | Pass <=10 | Fail <=10 | Pass eventually | Median days |
|---|---|---|---|---|---|---|
| **Noise 3 MNQ (current plan)** | 0.1% | 1.2% | 5.5% | 13.0% | **51.7%** | 27 |
| Noise 3 + ORB 1 (Noise priority) | 0.1% | 1.5% | 5.9% | 13.8% | 44.8% | 26.5 |
| Noise 3 + ORB 2 (Noise priority) | 0.1% | 1.5% | 6.0% | 17.1% | 44.4% | 26 |
| Noise 3 + ORB 3 (first-come) | 0.1% | 1.1% | 6.5% | 21.7% | 35.4% | 20 |
| Noise 4 alone | 0.3% | 2.8% | 8.2% | 23.0% | 44.4% | 20 |
| ORB 3 alone | 0% | 0.2% | 2.6% | 6.3% | 29.5% | 28 |
| Pick from 2016-22 (Noise 1 + ORB 2, first-come) | 0% | 0% | 0.1% | 1.1% | 48.7% | 47 |
| Noise alone at the same risk as that pick (~1.5 MNQ) | 0% | 0% | 0.1% | 1.0% | **70.8%** | 74 |
| Coin-flip control (same trades, random direction) | 0% | 0.1% | 0.8% | 7.1% | 27.3% | |

* Adding ORB to the current 3 MNQ Noise plan does **not** make passing faster in a useful way: across all 15 mixes
  (ORB 1-5 MNQ, 3 priority rules) pass-in-10 changes by -2.7 to +3.4 points, fail-in-10 by -0.4 to +23 points, and the
  eventual pass rate always drops (4 to 21 points). Simply trading Noise bigger (4 MNQ) is faster still,
  with the same trade-off: **speed here is just more risk, not more edge** (as on Dec 6).
* At equal risk, Noise alone passes far more often than Noise + ORB (70.8% vs 48.7%).
* Passing in 2 days is structurally near-impossible on Topstep (2 trading-day minimum + 55% consistency rule).
* Funded (XFA, 1 MNQ, $2,500 cushion), still alive after 120 sessions: Noise 98.2% vs Noise + ORB 94.1%.
* Contract sizing: per-strategy contracts 1-5 x 1-5 under every rule above; risk-equalised sizing (ORB's stop is about
  half as wide, $201 vs $459 per MNQ, so ORB at 2x Noise's contracts) is in the grid as 1+2 and 2+4. None beat the
  current plan once failures are counted. Full grid: `data/dual/topstep_grid.csv`.

## 7. Last week (Dec 7-11) in context

ORB's +$1,092 came from 2 trades (Dec 10 short, Dec 11 long). Noise was in the **same trade direction both days**. In
one account (one position at a time) the week would have made $794 (Noise priority) to $988 (ORB priority), not
$620 + $1,092 = $1,712, because the two signals were mostly the same bet. Two wins in two trades happen about 1 time in
5 at ORB's 2023-26 win rate (44%), so it is not evidence either way.

## 8. What runs from Monday

* **Active (paper): Noise only**, unchanged.
* **ORB: shadow.** New `qt/dual/shadow.py` records every session: opening range, gap direction, first break, status
  (TRADE / NO_BREAK / AGAINST_GAP / VWAP_BLOCKED / NO_GAP), and for a trade the entry, stop, target, exit, $ per MNQ,
  Noise's position at that minute, and what each combination rule would have done. It runs with the forward books
  (`python -m qt.masterbot.forward`, also writes kv `dual_orb_shadow`) or on its own (`python -m qt.dual.shadow`).
  Dec 1-11 so far: 3 ORB trades (all wins, +$1,350 per MNQ), 4 no-break days, 2 breaks against the gap.
* The labelled TEST sleeve (ORB in QQQM/VOO on Alpaca paper) is separate and unchanged.
* **When ORB could be reconsidered:** after enough forward shadow trades to test it on genuinely unseen data. At ~2 ORB
  trades a week and a +0.08R edge, telling that apart from zero needs several hundred trades, so realistically not in
  weeks. A new idea needs a new pre-registration; no tuning on forward results.

## 9. Limits

* No free long history of real MNQ exists. The QQQ proxy matched real MNQ closely for Noise (r 0.977; 31/31 TopstepX
  trades). A real-MNQ ORB check on the ~40 sessions of TopstepX bars on your Mac was not possible today (the desktop
  app's sign-in had expired, which blocks file copies) and would only be informational at that length.
* The combination model assumes a pre-empted engine waits for its own next signal (slightly conservative for
  combinations).
* 2023-26 had already been looked at on Dec 6; the walk-forward test is the cleaner out-of-sample number.

Code: `qt/dual/` (PROTOCOL, grid, select, bench, combine, sim, study, shadow), tests `tests/test_dual.py`.
Data: `data/dual/` (selection.json, study.json, topstep_grid.csv, regimes.csv, trades_*.csv, shadow/).
