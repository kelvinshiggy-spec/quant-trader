# Master bot retest: protocol (written 2026-12-06 ~04:30 UTC, before any result of this study)

Kelvin's spec of 2026-12-06 (sections 1-22). Paper/research only. Nothing here enables live trading, buys data or a
Topstep product, or touches the frozen champion or the IBKR paper bot running on Kelvin's Mac.

## 1. What is and is not unseen

| Period | Status | Use |
|---|---|---|
| 2016-01 .. 2022-12 | examined before (DEV of every earlier study) | selection of any new challenger / ORB / R:R / session config |
| 2023-01 .. 2026-11 | **examined before** (holdout of Dec 2 master run, Dec 5 weekend run, Dec 6 ICT/ORB lab) | confirmation only. Passing it is reported as "consistent on previously examined data", never as unseen validation |
| 2026-12-01 .. 2026-12-04 | 4 sessions after the last earlier data cut | reported, far too short to mean anything |
| from 2026-12-07 | **genuinely unseen** | forward paper / shadow test of configurations frozen in this study |

Consequence fixed now: no new configuration can be promoted to production by this study. The best possible status is
"frozen challenger, forward shadow". The frozen champion stays the only strategy that trades IBKR paper.

## 2. Data (labels used in every report)

* **Alpaca data**: SIP 1-minute bars, split-adjusted, US ETFs/stocks 2016-01 .. 2026-12-04 (pre-market from 04:00 ET),
  Alpaca crypto 1-minute 2021+.
* **ETF proxy**: QQQ for NQ/MNQ (41 NQ points per QQQ $), SPY for ES/MES (10), DIA for YM/MYM (100), IWM for RTY/M2K (10),
  GLD for GC/MGC (~10.9), SLV for SI/SIL (~1.09). USO is not used as a CL proxy (2020 reverse split, roll losses).
* **CFD/FX data (HistData, free)**: 1-minute bid prices resampled to 5 minutes on Kelvin's Mac: NSXUSD (Nasdaq-100
  CFD), SPXUSD (S&P 500 CFD), XAUUSD, WTIUSD, EURUSD, GBPUSD, USDJPY, 2017-01 .. 2026-11. 24-hour sessions.
* **Yahoo futures data**: actual CME futures bars (unofficial source): 1-hour ~2 years, 5-minute ~60 days,
  1-minute ~30 days.
* **IBKR data**: none (paper login has no market-data subscription; history requests time out; nothing bought).

## 3. Costs (per side unless stated)

Futures view: half a tick + 1 extra tick on stop fills; commission per round turn IBKR $1.24 (micro, what-if shows
$0.61/side) or Topstep $1.22 (MNQ/MES/MYM/M2K), $1.92 MGC, $1.72 MCL, $2.82 MBT; minis $3.78 (Topstep) / $4.48 (IBKR).
ETF/stock view: measured half-spreads SPY 0.9c, QQQ 1.8c, GLD 2.6c, other ETFs 3c, stocks 2 bps. Alpaca crypto
0.27% (fee + spread). FX/CFD: half a futures tick of the matching CME contract. Stress: 2x and 3x costs, and a one-bar
execution delay.

## 4. Tests fixed before results

**Track A, Noise Champion (frozen, never modified).** Exact rules of qt/master/champion.py, reproduced by the new
engine qt/masterbot/engine.py trade-for-trade (2,562 legs, identical daily P&L). Retest on every instrument above,
by year, last 12/6 months, last 90/30/10/5 trading days, long vs short, gap bucket, volatility tercile, trend vs range,
entry hour, weekday, regime (section 7). Statistics: mean net R and $, t-stat, bootstrap 90% CI, random-direction
benchmark (same entry times, coin-flip side, 200 runs), 2x/3x costs, 1-bar delay.

**Noise challengers (sections 3 and 21).** Each is ONE change to the champion, run on QQQ: price-action confirmation,
market structure, relative volume > 1, stop 1.0/1.5/2.5/3.0 band widths, ATR stop 0.25/0.5 x daily ATR, fixed 0.5%
stop, no stop; target = R:R 0.5, 0.75, 1, 1.25, 1.5 (= champion), 1.75, 2, 2.5, 3, 3.5, 4, 5 x the 2-band stop, no target;
break-even at 1R; trailing 1R / 1.5R; 50% partial at 1R then break-even; time exit 14:00 / 15:00; morning-only /
afternoon-only checks; skip FOMC / CPI-NFP days; trend-aligned only. Promotion test: paired daily P&L difference vs
champion on DEV, Holm-corrected over the whole list, p < 0.05, AND difference > 0 on 2023-26, AND max drawdown not
worse, AND both neighbours of a numeric setting also better. Passing makes a configuration a frozen challenger for
forward shadow, nothing more.

**Track B, ORB.** Primary hypotheses fixed from earlier work (ictlab diagnostic): SPY 30-minute and QQQ 15/60-minute
opening-range breaks in the gap direction (first break only, stop at 0.25 x ATR or range middle, target 2R/3R/close).
Grid (coarse, on DEV only): range 5/10/15/20/30/45/60 min x entry {stop break, close confirm, close + retest, false-break
fade} x filter {none, gap, first candle, narrow range, relative volume, prior-day high/low, overnight high/low, VWAP side,
trend, gap+VWAP} x stop {range opposite, range middle, 0.25 ATR, 0.5 ATR} x target {1R, 1.5R, 2R, 3R, close} on QQQ,
SPY, IWM, DIA, GLD, SLV (futures costs) and 10 stocks (stock costs). DEV pass: >= 300 trades, BH-adjusted p < 0.05 over
all grid cells, mean net R > 0 at 2x costs, and the median of its neighbours (one step in range or target) positive.
Passers then reported on 2023-26 (previously examined). Most robust, not highest-return, config is chosen.

**Track C, combined.** Champion priority on the same instrument; ORB only when flat and within risk; confluence logged,
no extra size. Compared with A alone on the same Topstep and personal-account tests.

**Sessions (section 22).** Predefined windows only (no hourly search): Sydney 07:00-16:00 Australia/Sydney, Tokyo
09:00-15:00 Asia/Tokyo, Asian 00:00-09:00 UTC, Hong Kong 09:30-16:00 Asia/Hong_Kong, Frankfurt pre-open 08:00-09:00
Europe/Berlin, London open 08:00-09:00 and London 08:00-16:30 Europe/London, Asia-London overlap 07:00-09:00
Europe/London, London-NY overlap 08:00-11:30 America/New_York, NY pre-market 04:00-09:30, NY open 09:30-10:30, NY morning
09:30-12:00, midday 12:00-14:00, afternoon 14:00-16:00, close 15:00-16:00, CME overnight 18:00-09:30, full CME day
18:00-16:10 ET (Topstep flat 15:10 CT). Time zones via zoneinfo (DST-aware). Noise is anchored to each session's open
(band from the prior 14 sessions; "gap" = session-to-session move for 24-hour markets). ORB ranges 5/10/15/20/30/45/60
min anchored at each session open, break / retest, filter none / gap direction / VWAP, stop range opposite, target 1R / 2R
/ session end. Same DEV-select, BH, 2023-26 confirm rules. Weekday and hour tables are descriptive only.

**Regimes (section 7).** Labels from information available before the decision: trend (prior close vs SMA20/50,
20-day efficiency ratio), volatility tercile (20-day realised vol percentile), gap size, opening momentum (first 30
minutes), prior-day inside / reversal / range expansion (consolidation, reversal, breakout), abnormal day (|gap| > 2%
or prior range > 2.5x average), FOMC / CPI / NFP days. A regime gate is adopted only if it passes the same challenger
test as above.

**Topstep (sections 9-10, 21-22).** Rules from qt/core/config/firms/topstep.json (official help centre, read 2026-12-06),
50K / 100K / 150K Trading Combine (Standard path) + Express Funded (Standard payouts), every start day 2017+, fees
included, MNQ/MES/MYM/M2K/MGC at today's contract value (historical % moves applied to today's price; the
dollars-of-the-day variant is shown as a sensitivity). Sizing grid: fixed 1-5 micros; $25..$300 risk per trade;
risk = 10-25% of the remaining loss allowance. Pass/fail, days, attempts, fees, survival 30/60/90/120/180 days, payout
probabilities, EV, 20-day block bootstrap CI, random-direction benchmark. Ranking by EV after fees and funded survival,
not pass rate.

**Personal IBKR.** $1k, $2.5k, $5k, $10k, $25k, $50k; IBKR what-if margins from the paper account (Dec 6); integer
contracts; daily/weekly/monthly P&L, drawdown, risk of ruin (bootstrap probability of losing 50%), minimum capital.

---

## Addendum 2026-12-06 05:45 UTC: funded-account research version (Kelvin's 05:32 UTC message)

Written before any walk-forward number exists. The frozen champion (`qt/master/champion.py`,
FINAL_BOT_CONFIG.json) stays the benchmark and is not changed. All research runs in a separate research version,
`qt/masterbot/noise_research.py` + `config/noise_research.json`, which calls the shared engine with explicit parameters.

**1. 2025 diagnosis (descriptive, no selection).** `qt/masterbot/diag2025.py`: per-year trade statistics, Topstep 50K
attempts by start month, failure dates, regime mix and R by regime, hour, exit type, risk per trade vs the MLL.

**2. Walk-forward (anchored, yearly).** For every test year Y = 2019 ... 2026 the choice uses only sessions before
1 January of Y; Y itself is then traded with that choice. The chained out-of-sample years are the result.
- Strategy menu (fixed now): the champion, the 42 challengers in `challengers.grid` (stops, R:R 1:0.5-1:5, targets,
  trailing, break-even, partials, time exits, confirmations, event/abnormal/gap/trend skips), plus regime skips added
  symmetrically now: skip each volatility tercile (low/mid/high) and each trend state (bull/bear/sideways). 49 items.
- Strategy objective (primary, fixed now): highest daily Sharpe of $ per MNQ on prior years. Secondary (reported, not
  used): highest prior Topstep 50K EV.
- Risk/plan menu: Topstep 50K / 100K / 150K x sizing {fixed 1, 2, 3 MNQ; 15%, 25%, 35% of the remaining loss
  allowance} x {no daily loss limit, DLL = half the MLL}. Objective: highest prior EV per attempt (after all fees)
  among combinations whose prior 120-day funded survival is >= 60%; if none qualifies, highest survival.
- Costs: as in the engine (half spread + 1 tick stop slippage + $1.22 round turn per MNQ); 2x costs reported.
- Sessions: Noise outside the New York cash session already failed the 2016-22 screen on every instrument (section 22
  reports); it is not part of the walk-forward menu.
- Final holdout: there is no untouched historical data (2016-2026 has been examined). The final holdout is the forward
  test from Monday 2026-12-07. Nothing in this addendum may be tuned on forward data.
- Honest limit: the menu itself was written after seeing 2016-2026 results, so even walk-forward results are
  optimistic at the menu level.

**3. Firms.** Topstep and Tradeify plans replayed with the same trade log and the same contract-value scaling
(`qt/core/propsim`, rules as data, official pages read 2026-12-06); Vest Markets is excluded on its verified rules
(no API on any account, USDC perpetuals, not CME). Ranking by funded survival and payouts, then EV.

**4. GO / NO-GO.** Kelvin's Dec 1 gate unchanged: challenge pass > 50% with a bootstrap 90% lower bound > 50% and
beating random; 120-day funded survival > 60% (lower bound reported); positive payout EV after all fees. Applied to the
walk-forward system (not the in-sample best). Any GO still needs forward evidence and Kelvin's approval before money.

## Addendum 2026-12-06 06:00 UTC: evaluation speed, funded settings, five accounts (Kelvin's 05:38 UTC message)

Written before any number below exists. Champion untouched; all changes are research settings tested against the
baseline (Topstep 50K, 1 MNQ, champion: pass 81.7% on starts 2017+).
- **Speed grid** (`qt/masterbot/fastpass.py`): strategy = champion or one R:R variant from the existing challenger menu
  (1:0.5 ... 1:5, no target); Topstep 50K / 100K / 150K; evaluation contracts fixed 1-6 MNQ. Funded account traded at the
  plan's baseline size (50K 1, 100K 2, 150K 2 MNQ). Metrics: pass rate, P(pass within 3 / 5 / 10 / 15 / 20 trading
  sessions), median sessions to pass, funded survival, EV per attempt after all fees.
- **Choice rule**: on start days 2017-2022 only, pick the setting with the highest P(pass within 20 sessions) among
  settings whose 2017-22 pass rate is at least the baseline's 2017-22 pass rate. Report it on 2023-2026 starts.
- **Funded settings** (chosen plan): funded contracts 1-4 x payout cushion kept above the loss floor {0, $500, $1,000,
  MLL, 1.5 x MLL}; same 2017-22 choose / 2023-26 report split; objective = mean paid in the first 250 funded sessions with
  120-day survival >= 60%.
- **Five accounts**: Topstep allows 5 Express Funded Accounts at once and trade copying across one's own accounts (help
  centre, read 2026-12-06); the same bot gives identical trades on every account (correlation 1). Policies from every
  start day 2017-2024: (a) five Combines at once, failed ones restarted next session; (b) one at a time, next started
  when the previous passes; (c) staggered, one new Combine every 5 sessions up to five. Metrics: sessions to five
  funded, fees spent, P(five funded within 60 / 120 / 250 sessions), payouts in the first 250 sessions, worst one-day
  loss across all accounts, share of runs where all funded accounts fail on the same day.
