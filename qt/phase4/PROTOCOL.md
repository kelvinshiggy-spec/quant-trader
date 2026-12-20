# Phase 4: validation, complementary edge, time to pass (pre-registered)

Written 2026-12-20 for Kelvin's Phase 4 plan (thread "Validate Noise and find a true complement"), committed before
any Phase 4 result. Research only, in `qt/phase4/`; nothing here is imported by the Topstep bot. Production (Noise,
1 MNQ, frozen config `master-2026-12-02/FINAL_BOT_CONFIG.json`) is untouched. Topstep only; Lucid, personal
scalping and Kalshi are out of scope. $0 data: nothing is bought; any paid or sign-up source is listed, not used.

## 0. Data splits for NEW hypotheses (fixes the reused-2023-26 problem)
Every year 2016-2026 has been looked at by some earlier study, so no historical period is truly unseen. Rules:
* New hypotheses (complements, time-to-pass rules) are developed on **DEV 2016-03..2021-12** only.
* **VAL 2022-01..2023-12** is used once to confirm; failures stop there.
* **TEST 2024-01..2026-12-18** is opened once, after `selection.json` is committed, for survivors only. It is labelled
  "previously seen by other studies (batch-contaminated)", never "unseen".
* The only clean holdout is **forward data from 2026-12-21** (live Combine fills, shadow logs, weekly read-only real
  MNQ pulls). Promotion requires it (rule 9).
* Multiple testing: Benjamini-Hochberg q 0.10 across all DEV tests of this phase; Holm across survivors; and a
  project-wide trial ledger (all studies since Nov 27) feeds a deflated Sharpe ratio for Noise and any survivor.

## 1. Rules (verified 2026-12-20 on help.topstep.com / topstep.com) and simulator audit
Combine, Express Funded (XFA) and Live Funded (LFA) rules are stored in `qt/phase4/topstep_rules.json` with sources
and conflicts between pages. The simulator is checked against them (target, MLL trailing/lock, DLL, consistency,
2 days, flat 3:10 PM CT, Tier-1 news windows, 50-micro cap, XFA scaling, payout paths/caps, MLL to $0 after payout,
LFA: no API, XFAs closed on call-up). Fees use Kelvin's actual path (No Activation Fee + DLL, $85/month, $95 reset,
$14.50/month API) and the Standard path for comparison.

## 2. Data audit (no new purchases)
* Inventory of free MNQ sources and their limits (TopstepX history, IBKR, Yahoo, Dukascopy CFD bid/ask, HistData,
  QuantConnect/AlgoSeek in-cloud data). Anything needing Kelvin's sign-up or a purchase is listed with its cost.
* The ~$15/trade real-vs-proxy gap is decomposed per matched trade (Oct 27-Dec 18 real TopstepX bars vs QQQ):
  same-trade price-path difference, exit-timing differences, contract roll, and cost assumptions.
* Noise is recomputed with an explicit MNQ cost model (commission $1.24 RT TopstepX, 1 tick entry, 1 tick exit,
  2 ticks on stops, latency = next-minute fill) and haircut scenarios $0 / $5 / $10 / $15 / $20 per trade.
* Forward fills (Combine Dec 14-18 and later) are compared with the simulated trades.

## 3. Independent Noise audit (no parameter changes)
Rules from code; mechanism; code-level checks for look-ahead (sigma, VWAP, band, fills), a one-minute fill-delay
stress, survivorship/selection; rolling walk-forward of the only tuned parts (stop 2.0 / target 3.0 band widths, VWAP
filter) re-picked each year from a 3x3 grid + VWAP on/off; stationary block bootstrap (blocks 5/10/20 days); results
by year, month, check time, direction, exit reason, volatility tercile, trend/range day type (prior-day efficiency
ratio), gap size, FOMC/CPI/NFP days; deflated Sharpe with the project trial ledger.

## 4. Complementary hypotheses (new, non-directional or conditional; 1 MNQ / 1 MES each)
Repeats of rejected work are not re-run (VWAP z reversion Dec 2, range fade / gap fade / NR4-7 / calendar Dec 13,
liquidity sweeps Dec 19, ORB Dec 13, external trend families Dec 19). New families, each on QQQ->MNQ and SPY->MES:
* C1 Failed noise-band breakout: price closes outside the band at a check, then closes back inside within k
  minutes -> fade toward VWAP. k {10,20,30}; exit VWAP touch / opposite band / close; stop 1 or 2 band widths.
* C2 Quiet-morning afternoon reversion: no band break by 12:00 (Noise idle); from 12:30 fade a 0.5/0.75 sigma move
  away from VWAP back to VWAP; stop 1 sigma; flat 15:55.
* C3 Index divergence catch-up: at 10:30-15:00 checks, when the MNQ-MES intraday return spread (since the open) is
  beyond z {1.5,2,2.5} of its 20-day distribution, trade the laggard toward the leader's direction (single leg,
  no hedge, so Topstep's hedging rule is not touched); hold 30/60 min or to the close.
* C4 Value-area re-entry ("80% rule", auction market theory): prior-day value area = 70% of volume from the 1-minute
  volume profile; open outside it, two consecutive 30-minute closes back inside -> target the far edge; stop beyond
  the day's extreme; flat by close.
* C5 Opening-drive failure: first 15/30 minutes move > {0.5,1.0} sigma one way and the next 30 minutes retrace more
  than {50,75}% -> trade the retrace direction to the close (a direct hedge for Noise's false morning signals).
* Order flow with genuine bid/ask volume: not available free; reported as untestable, not proxied again.
* Other micros: MES via SPY (above); MYM/M2K/MGC were rejected Dec 13 and are not re-run.
Each family: DEV grid -> BH q 0.10 + >=100 trades + PF >= 1.10 + day-clustered t >= 2 -> VAL mean > 0, PF >= 1.05 ->
freeze best per family (selection.json) -> TEST once. Complement criteria (reported for all, decisive for survivors):
daily correlation with Noise, mean P&L on Noise losing days and in Noise's worst-tercile months, portfolio drawdown.

## 5. External-source follow-up
Retry the four unread YouTube videos via legitimate transcript/metadata routes; record what was found. Original vs
adapted rules for Davey K6 are documented; K6 is re-assessed on the new split (DEV/VAL/TEST, walk-forward) as an
exploratory candidate only. No missing rules are invented.

## 6. Time to pass (simulation only; Noise signals unchanged)
Pre-registered alternatives vs 1 MNQ baseline: (a) 2 MNQ; (b) cushion-based 2 MNQ (balance >= start + $1,000/1,500);
(c) daily profit stop +$600 per MNQ; (d) skip check times with negative DEV expectancy (chosen on DEV only);
(e) vol filter: skip days with prior-20-day realized vol in the top DEV decile; (f) Noise + any complement survivor.
Reported: pass / fail within 5, 10, 20, 30, 60, 90 sessions, final pass/fail/stall, median days, fees on Kelvin's path.
Increasing size alone cannot be recommended unless failure does not rise (rule 9).

## 7. Combine vs funded, five accounts
Separate objectives: Combine (pass, fail, time, expected subscription + reset cost per pass) and XFA (survival 120/250
sessions, payout frequency, net payouts, max drawdown, P(loss)). Five-account model: rolling Combines until 5 XFAs,
all accounts copy the same trades (perfectly correlated), breach replacement, Back2Funded not used by default,
payouts on the Standard path with page conflicts as scenarios ($2,000 / $4,000 / $5,000 caps), LFA call-up ends the
bot (no API on Live) and is shown as a scenario. Outputs: time to 5, total costs, monthly/annual net payouts
(5th/50th/95th percentiles), probability that several accounts fail the same day.

## 8. Promotion rule (Kelvin's rule 9)
A change is recommended only if it passes DEV + VAL + TEST as above, survives Holm and the deflated-Sharpe check,
holds across regimes, improves the Combine OR funded result without hurting the other beyond 2 points, beats a
zero-edge matched add-on, and is then confirmed forward (>= 20 forward trades of its own). Otherwise Noise stays.
