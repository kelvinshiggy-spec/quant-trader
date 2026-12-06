# Follow-up: IBKR data diagnosis and re-validation (Saturday 2026-12-05, evening)

Answers Kelvin's 12 points (3:10 PM PT). Paper only; live trading disabled; the frozen Noise Champion and the running
IBKR paper bot were not touched (diagnosis used read-only client ids 41-43; the bot is 17; its heartbeat was OK
afterwards). $0 spent. Labels used everywhere below:

| Label | Meaning |
|---|---|
| **IBKR data** | bars returned by IBKR's API. **None so far** (see 1). |
| **Alpaca data** | real 1-minute SIP bars of US ETFs/stocks (2016-2026) and Alpaca crypto (2021-2026) |
| **Yahoo futures data** | real 1-minute CME futures bars (MNQ, NQ, ES, GC, CL, 6E, ...), unofficial source, last ~18 sessions only |
| **Proxy** | one instrument's prices standing in for another (QQQ for MNQ, ETFs for futures) |
| **Simulation** | a historical replay or a challenge simulation; never an IBKR paper execution |

## 1-2. IBKR historical data timeouts: diagnosis

What was checked, smallest requests first (logs: `ibkr_diag_2026-12-05.log`):

| Check | Result |
|---|---|
| Connection / API settings | OK: connects on 4002, paper account (DU...), orders and positions work for the bot, server clock in sync |
| Contract definitions | OK: QQQ (conId 320227571), MNQ Dec-26 MNQZ6 (815824267), Mar-27 MNQH7, EUR.USD all resolve |
| Request format | One real bug found: the `20261204 16:00:00 US/Eastern` end time was rejected for futures (error 10314). Fixed to the UTC form `20261204-21:00:00`; the requests still time out |
| Client-side timeout | `ib_async` cancels after 60 s by default; raised to 240 s. Still nothing |
| Pacing | Not the cause: one request at a time, 15 s apart, a handful in total (IBKR allows 60 per 10 minutes) |
| Smallest request | 30 minutes of 1-minute QQQ bars; 30 minutes of MNQZ6 bars; a head-timestamp lookup: all "Historical Market Data Service error: Request Timed Out" |
| Market data permissions | Delayed snapshot works (QQQ 647.61, MNQZ6 26,921.5) but IBKR says **"Requested market data is not subscribed. Displaying delayed market data"** (10167) for QQQ and MNQ, and **"Requested market data requires additional subscription for API"** (10089) for EUR.USD |

**Conclusion (most likely cause): the paper login has no market data subscriptions, and IBKR's API serves historical
bars only with the same subscription as live top-of-book data.** IBKR's documentation (search summaries; the pages
block automated reading) says the paper user has no subscriptions of its own and must share the live user's, that
sharing takes up to 24 hours, and that API historical data needs the same subscription as streaming data. Delayed
quotes are free; delayed historical bars through the API are not. The data farm answering with "timed out" instead
of a clear "no permission" message is unusual, so this is not proven yet: an automatic re-test runs **Sunday
3:20 PM PT**, after CME futures reopen (`qt/weekend/sunday_check.sh`; if bars come back it starts the resumable
MNQ + QQQ download immediately). It changes nothing in the bot.

**How to fix it (your decision, it is not $0):** in IBKR Client Portal on the LIVE login: Settings > Market Data
Subscriptions > add CME Level 1 non-professional (our Dec 4 notes: USD 1.55/month, needs a funded account of at
least USD 500), optionally US stock data for QQQ; then Settings > Paper Trading Account > share market data with the
paper user; wait up to 24 hours; restart IB Gateway. After that, `.venv/bin/python -m qt.weekend.ibkr_fetch MNQ QQQ`
downloads about two years of MNQ minute bars (IBKR keeps expired futures for about two years) and the whole
validation below can be re-run on IBKR data in one command each.

## 3. Noise Champion on actual QQQ signals + actual MNQ prices

Exactly how the IBKR bot trades: decisions from QQQ 1-minute bars (Alpaca), fills at the next minute's MNQ open, stop
and target as the same band percentages on the MNQ fill, watched on MNQ highs/lows, flat at 15:59. MNQ prices:
**Yahoo futures data** (IBKR not available), 18 sessions, Nov 9 - Dec 4 2026. Rules unchanged.

| | QQQ proxy (converted to MNQ $) | Actual MNQ prices |
|---|---|---|
| Sessions / trades | 18 / 17 | 18 / 17 |
| Same entries (time and side) | | 18 of 18 days |
| Net (1 MNQ, costs included) | +$1,851 | **+$1,607** |
| Win rate | | 59% |
| Daily P&L correlation | | 0.994 |

The proxy conversion tracks real MNQ closely on these 18 days (the gap is mostly one day where QQQ reached its target
and MNQ did not). 17 trades say nothing about the edge itself; they say the QQQ-to-MNQ translation is sound.

## 4. How MNQ performance "since 2016" was simulated

MNQ launched in May 2019, and we have **no MNQ data before Nov 2026** at all. Every champion result from 2016 to
2026 (Dec 2 validation and this report) is a **proxy simulation**: QQQ 1-minute bars, with P&L converted at $82 per
QQQ point per MNQ (NQ is about 41 x QQQ, MNQ pays $2 per NQ point) and MNQ costs (half a tick per side, one extra
tick on stops, $1.24 commission). Pre-2019 rows are therefore hypothetical "as if MNQ had existed". Separated:

| Data | Span | Trades | Net (1 MNQ) |
|---|---|---|---|
| Proxy (QQQ -> MNQ $), before MNQ existed | 2016-01-27 .. 2019-05-03 | 768 | +$4,665 |
| Proxy (QQQ -> MNQ $), MNQ era | 2019-05-06 .. 2026-12-04 | 1,789 | +$29,846 |
| Actual MNQ prices (Yahoo) | 2026-11-09 .. 2026-12-04 | 17 | +$1,607 |
| Actual MNQ prices (IBKR) | none yet | 0 | n/a |

## 5-6. Retest of the 21 versions, expanded to 76 instruments

IBKR data is unavailable (1), so the retest ran on Alpaca data. Universe expanded from 49 to **76 instruments**:
added currency ETFs (UUP, FXE, FXY, as FX proxies: free 1-minute spot FX does not exist), commodity ETFs (UNG, DBA,
GDX), international (EEM, EFA, FXI, EWJ, EWZ), sectors (XLV, XLY, XLP, XLU, XLI, KRE, XBI) and 9 more crypto pairs
(AVAX, LINK, DOGE, LTC, BCH, XRP, DOT, UNI, AAVE). Rules and tests fixed before results (PROTOCOL.md amendment 2).

Result: **1,836,493 simulated trades; 909 variant x instrument pairs with 100+ development trades; 0 passed
development** (best Holm-adjusted p = 1.0); 0 reached the holdout. Highest holdout win rate of any pair: 58.8%.
Adaptive selection got worse with more choices: -4.4 bp/trade (PF 0.90) and -5.8 bp (PF 0.86) in 2023-2026.

## 7. Why the rejected strategies failed

Gross edge (before costs) vs cost per trade, holdout 2023-2026, by instrument class (`why_decomposition.csv`):

| Class | Gross edge (bp/trade) | Cost (bp/trade) | Net |
|---|---|---|---|
| Index ETFs (QQQ, SPY, IWM, DIA) | +1.1 | 3.3 | -2.2 |
| Mega-cap stocks | +2.2 | 7.6 | -5.4 |
| Sector/commodity/international ETFs | +0.3 | 6.6 | -6.3 |
| Crypto | -3.4 | 33.4 | -36.8 |

By family, development 2016-2022 (gross bp/trade): Noise Champion +2.8, ORB breakout +1.8, ORB-retest +1.3, prior-day
sweep +1.3, gap fade -1.1, CRT+FVG -0.8. In 2023-2026 all are between -1.1 and +0.2 gross on the wide universe.

Verdict by cause:

| Cause | Finding |
|---|---|
| Execution costs | **Main cause** for ORB, ORB-retest, sweep and the champion off futures: a real but tiny gross edge (1-3 bp) that 3-8 bp of ETF/stock costs erase. Crypto is hopeless at ~30 bp round trip. |
| Strategy logic | **CRT+FVG and gap fade have no edge even before costs** (negative gross in development); they are genuinely negative-expectancy as defined. |
| Instrument selection | Re-scored at micro-futures costs (amendment 1, ETF prices as proxy for MNQ/MES/M2K/MYM/MGC/SIL/MCL/ZB): still 0 of 168 pairs pass. Only the champion on QQQ is positive in the holdout (+4.4 bp, PF 1.27, p = 0.007, 4 of 4 years); on SPY, DIA, IWM it is flat to negative. So the edge is Nasdaq-specific, which is a weakness. |
| Timeframe | No help: CRT 15m/1m and 60m/5m both negative; ORB 5/15/30-minute ranges all negative net. |
| Data limitations | Real but not decisive: 1-minute OHLC cannot order stop vs target inside a bar (stop assumed first, conservative); spreads are modelled, not quoted; no multi-year futures data. None of these is large enough to turn a -6 bp net into a positive one. |
| Edge decay | ORB, ORB-retest and sweep gross edge fell from +1.3 to +1.8 bp in 2016-2022 to about zero (-0.1 to -0.3) in 2023-2026 on the 76-instrument universe. |

## 8. Price action by market regime (not one rule everywhere)

Regimes from prior-day information only: trend vs range (20-day efficiency ratio >= 0.30) x high vs low volatility
(ATR% vs its 1-year median), per instrument class. Rule fixed before running: a family may trade a regime only if in
2016-2022 it made money there at 2x costs with t >= 2 and 200+ trades. **No regime cell qualified** (the best,
Noise Champion on index ETFs in range/high-vol, was +1.5 bp at 1x and -1.6 at 2x). So there was nothing to test in
the holdout, and regime switching is not deployed.

## 9. Noise Champion statistics (proxy simulation: QQQ -> 1 MNQ, Dec 2 cost model, frozen rules)

| Year | Trades | Trades/week | Days with a trade | Win rate | Net | PF | Avg win / loss | Realised reward:risk | Avg R | Max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| 2016 | 232 | 4.6 | 56% | 33% | -$418 | 0.87 | $38 / -$21 | 1.79 | -0.05 | -$831 |
| 2017 | 223 | 4.5 | 58% | 37% | +$249 | 1.10 | $34 / -$18 | 1.85 | +0.03 | -$253 |
| 2018 | 248 | 5.0 | 58% | 44% | +$4,602 | 1.86 | $92 / -$38 | 2.41 | +0.14 | -$565 |
| 2019 | 218 | 4.4 | 55% | 35% | +$367 | 1.08 | $64 / -$31 | 2.02 | +0.02 | -$525 |
| 2020 | 231 | 4.6 | 58% | 40% | +$2,465 | 1.24 | $139 / -$74 | 1.87 | +0.06 | -$1,518 |
| 2021 | 240 | 4.8 | 60% | 43% | +$3,460 | 1.36 | $126 / -$70 | 1.81 | +0.09 | -$912 |
| 2022 | 265 | 5.3 | 66% | 42% | +$4,835 | 1.31 | $186 / -$102 | 1.81 | +0.04 | -$1,099 |
| 2023 | 224 | 4.5 | 59% | 48% | +$3,757 | 1.43 | $117 / -$75 | 1.56 | +0.06 | -$895 |
| 2024 | 236 | 4.7 | 59% | 46% | +$5,221 | 1.42 | $162 / -$96 | 1.69 | +0.12 | -$1,095 |
| 2025 | 219 | 4.4 | 54% | 39% | +$2,073 | 1.12 | $225 / -$130 | 1.73 | +0.01 | -$2,485 |
| 2026 (to Dec 4) | 221 | 4.7 | 59% | 43% | +$7,900 | 1.38 | $301 / -$164 | 1.83 | +0.07 | -$1,816 |
| **All** | **2,557** | **4.7** | **58%** | **41%** | **+$34,511** | **1.31** | **$139 / -$73** | **1.90** | **+0.05** | **-$3,254** |

Planned reward:risk per trade is 1.5 (target 3 band widths vs stop 2), but most exits are signal exits, so the
realised average win is 1.9x the average loss. Monthly: 132 months, 64% positive, median +$134, best +$2,681, worst
-$1,626. Weekly: 570 weeks, 53% positive, mean +$61, best +$1,940, worst -$1,026. Last 12 months by month:
Jan -$1,626, Feb +$531, Mar +$1,682, Apr +$55, May -$314, Jun +$2,043, Jul -$495, Aug +$685, Sep +$929, Oct +$2,004,
Nov +$2,681, Dec (4 days) -$275. Dollar sizes grow over time because QQQ's price grew about 6x ($101 to $655); full monthly and weekly
tables: `champion_monthly.csv`, `champion_weekly.csv`.

## 10. Lucid simulation, independently re-implemented

New code (`qt/weekend/lucid_check.py`) written from the published rules, not from the Lucid thread's simulator:
LucidFlex 150K, $9,000 target, $4,500 end-of-day trailing loss breached in real time (open losses included), lock at
+$100, best day <= 40% of profit, funded payouts after 5 days of $250+, 50% of profit up to $3,000, 90% split, $379
fee. Same champion proxy trade log, every start day 2017-2026.

The answer depends almost entirely on one modelling assumption: how 2016-2022 P&L (QQQ at $100-350) is scaled to
today's MNQ (QQQ ~$650).

| Scaling | Pass | 90% range (block bootstrap) | Random-direction pass | Funded alive 120 days | EV per attempt |
|---|---|---|---|---|---|
| Lucid thread's simulator (vol-scaled to $646/day) | 61-64% | 36-68% | 13-17% | 69% | +$2,467 to +$2,537 |
| **Independent, same scaling** (std over trade days) | **66%** | **35-70%** | 13% | 68% | **+$2,777** |
| Independent, std over all days (scales harder) | 51% | 26-53% | 13% | 53% | +$2,197 |
| Independent, 1 MNQ at today's price level | 31% | 7-41% | 5% | 100% (few passes) | +$296 |
| Independent, 1 MNQ in the dollars of the day | 2% | 0-6% | 0% | n/a | -$379 |

Verified: with the same scaling the independent code reproduces the Lucid thread within about 3 points (66% vs
64%, +$2.8k vs +$2.5k). But the "61-64% / $2,500" numbers assume the bot is sized so a day's P&L swings about $646
at every point in history. At today's prices 1 MNQ is about that size, so the assumption is reasonable going
forward; it is the reason the 2016-2019 period helps the pass rate. Starts from 2023 onward pass 50%. Every version
has a 90% range reaching below 50%, so the gate stays **NO-GO**. Item 11 (official Lucid API / practice
environment) is with the Lucid thread.

## 12. Monday readiness

Unchanged from the first report: the frozen champion trades IBKR paper from the Mac (heartbeat OK at 3:47 PM PT,
0 trades so far), with the existing stop/target/3:59 PM OCA orders, $1,000 daily loss stop, 2-contract cap,
position reconciliation and pause command. No other strategy qualified, so none is added; adaptive and regime
selection stay in research. Real-money trading stays disabled. Note the bot decides on Alpaca QQQ bars and executes
on IBKR MNQ, which item 3 supports. It does not need IBKR historical data to run.

## Blockers

1. IBKR historical data: needs a market data subscription shared to the paper login (costs money; your call), unless
   Sunday's re-test shows otherwise.
2. Real multi-year MNQ history: only via (1) or paid vendors.
3. Lucid: no API, no free practice account, gate NO-GO.

Files: `FOLLOWUP_REPORT.md` (this), `ibkr_diag_2026-12-05.log`, `hybrid_yahoo_vs_proxy.csv`, `why_decomposition.csv`,
`why_regime_cells.csv`, `futcost_validation.csv`, `champion_yearly.csv`, `champion_monthly.csv`,
`champion_weekly.csv`, `lucid_check.json`, `validation.csv` (1,050 rows), `tables.md`, `PROTOCOL.md` (with
amendments 1-2).
