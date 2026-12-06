# Weekend execution report (run Saturday 2026-12-05)

Paper only. Live trading stays disabled. The frozen Noise Champion was not changed. Nothing in this study places orders,
and the running IBKR paper bot was not touched (separate read-only IBKR client id 41; bot heartbeat checked OK after).
$0 spent. Protocol written before results: `qt/weekend/PROTOCOL.md`. Code: `qt/weekend/` (branch below).

## 1. Bottom line

* **No new strategy qualified.** 21 frozen variants (Noise Champion, ORB-retest x8, CRT+FVG x4, classic ORB x4,
  prior-day high/low sweep x2, gap fade x2) were replayed minute by minute on 49 instruments, about 990,000 simulated
  trades with costs. Of the 483 variant x instrument pairs with enough history, **0 passed the development stage**
  (best Holm-corrected p = 0.85), so none could reach the holdout test. Every family loses money pooled, in both
  2016-2022 and 2023-2026, at 1x and 2x costs.
* **No 70% win-rate strategy exists here.** The highest holdout win rate of any pair with 30+ trades was 57.8%
  (gap fade on XLE, still not validated). No rule was changed to chase a win rate.
* **Adaptive selection fails.** Picking each month the best recent variant per instrument (or per trend/range
  regime) lost money out of sample: -3.5 and -4.1 bp per trade, profit factor 0.92 and 0.90 in 2023-2026.
* **The frozen Noise Champion is still the only strategy with an edge, on MNQ costs only.** On QQQ in MNQ terms
  (1 contract, Dec 2 cost model) it made +$34,511 over 2,557 trades 2016-2026 (PF 1.31, worst drawdown -$3,254) and
  +$7,488 in the last year. It does NOT survive ETF/stock costs: on QQQ shares at 1.5 bp per side it makes +2.6 bp
  per trade but turns negative at 2x costs, and pooled over all 23 long-history instruments it loses -8.6 bp per
  trade. Its edge is too thin for anything but cheap futures.
* **Lucid:** the champion passes the LucidFlex 150K evaluation in 61% of historical start days (beats a random
  baseline of 17%), but the 90% bootstrap interval is 36% to 69%, so it stays **NO-GO** under your >50% gate.
  Lucid has no API and no free practice account, so the Lucid profile stays simulation only.
* **Monday:** ready to keep paper trading the frozen champion on IBKR (already running). Nothing else is added:
  the three extra strategy slots stay empty because nothing validated.

## 2. Data actually used

| Source | Instruments | Span | Notes |
|---|---|---|---|
| IBKR paper (IB Gateway 10.53) | MNQ, NQ, ES, MES, MGC, MCL, M6E, ZN, QQQ, SPY, EURUSD, USDJPY, XAUUSD, BTC, SPX, NDX probed | none returned | Every historical request timed out on Saturday, including IDEALPRO FX, which is normally free. Contract lookups worked. Likely the weekend data-farm outage; not a permissions error message. Retry script ready (section 8). |
| Alpaca SIP, free plan | QQQ SPY IWM DIA GLD SLV TLT USO XLK XLF XLE SMH NVDA TSLA AAPL MSFT AMZN META GOOGL AMD | 1-minute, 2016-01-04 to 2026-12-04 | 889,404 simulated trades |
| Alpaca crypto | BTC/USD ETH/USD SOL/USD | 1-minute, 2021-01-01 to 2026-12-04 | 96,404 simulated trades |
| Yahoo (unofficial, free) | MNQ NQ MES ES RTY YM GC MGC SI CL MCL NG 6E 6J 6B ZN ZB futures, EURUSD GBPUSD USDJPY AUDUSD USDCAD, BTC ETH SOL, NDX SPX | 1-minute, 2026-11-09 to 2026-12-04 (about 19 sessions) | 3,886 simulated trades. Too short to validate anything: "current conditions" only. 1-hour bars back to mid-2024 and 5-minute bars for 60 days are cached too. |

Free multi-year intraday futures or FX history is not reachable for $0 today: IBKR did not answer, Yahoo keeps only
~30 days of 1-minute bars. So futures and FX results are 4-week snapshots, not validation.

## 3. How it was tested

* Candle by candle on 1-minute bars inside a 390-minute session per instrument class. Decisions use completed bars
  only, market entries fill at the next minute's open, stops are checked before targets and fill at the worse of
  stop and bar open, limit entries need a trade-through, everything is flat 5 minutes before the window ends.
* Costs per side: index ETFs 1.5 bp, other ETFs 3 bp, stocks 3.5 bp, index micro futures 0.6 bp, other futures 1.5
  bp, FX 0.6 bp, crypto 15 bp, plus one extra side on stop exits. Every result is also shown at 2x costs.
* Development = start to 2022-12-31, holdout = 2023-01-01 to 2026-12-04. A pair needs, in development: 100+ trades,
  positive at 1x and 2x, profit factor 1.10+, Holm-corrected p <= 0.05; then in the holdout: positive at 1x and 2x,
  PF 1.10+, p < 0.05, 3 of 4 years positive. The holdout years had already been seen for the champion, ORB-retest,
  CRT and the 16 original strategies in earlier studies, so only the three new families could have qualified as new.
* This is a historical replay, not IBKR paper execution. No paper orders were placed.

## 4. Results by strategy (all long-history instruments pooled, $10,000 per trade)

| Strategy family | Variants | Holdout trades | Holdout win rate | Holdout mean (bp/trade) | Holdout PF | Holdout net |
|---|---|---|---|---|---|---|
| Noise Champion (ETF/stock costs) | 1 | 21,287 | 32% | -8.6 | 0.73 | -$182,896 |
| ORB + retest (Dec 1 rules) | 8 | 13,320-13,874 each | 21-38% | -8.3 to -9.6 | 0.66-0.80 | -$110k to -$133k each |
| CRT + FVG (Dec 1 rules) | 4 | 8,093-56,475 | 28-37% | -9.7 to -10.5 | 0.46-0.64 | -$85k to -$580k |
| Classic ORB breakout | 4 | 20,327-21,831 | 39-48% | -8.0 to -10.7 | 0.75-0.83 | -$162k to -$235k |
| Prior-day high/low sweep | 2 | 13,247 | 38-47% | -8.9 to -9.0 | 0.71-0.75 | -$118k to -$120k |
| Gap fade | 2 | 10,660-14,549 | 47% | -11.3 to -12.3 | 0.76-0.78 | -$132k to -$164k |

Development (2016-2022) was negative for every family too. Full per-variant and per-instrument numbers, including
dev/holdout, 2x costs and drawdowns: `tables.md` and `validation.csv` in this folder.

**Best combinations per instrument** (picked after looking at the holdout, so NOT validated; shown because you asked):
XLE gap fade 0.6% (+8.3 bp, PF 1.26, 372 trades, 58% wins), NVDA prior-day sweep 2R (+6.2 bp, PF 1.14), QQQ Noise
Champion (+2.6 bp, PF 1.15 at ETF costs). All three fail at 2x costs or in development. Crypto loses with every
variant (fees of ~15 bp per side swamp intraday moves).

**Recent conditions (last 30 days, futures/FX 1-minute):** classic 15-minute ORB held to the close made money on the
equity-index futures (MNQ/NQ/MES 17-18 trades each, +27 to +29 bp per trade) and gold; the same rule lost on the
ETFs over 10 years. 17 trades is noise, so this is a reason to watch it in shadow mode, not to trade it.

## 5. Reporting windows (ending Friday Dec 4)

Frozen Noise Champion, QQQ in MNQ terms, 1 contract, Dec 2 cost model:

| Window | Trades | Win rate | Net | Profit factor | Max drawdown |
|---|---|---|---|---|---|
| 1 week | 3 | 33% | -$275 | 0.22 | -$7 |
| 2 weeks | 4 | 25% | -$282 | 0.21 | -$345 |
| 1 month | 22 | 50% | +$2,946 | 2.09 | -$1,083 |
| 3 months | 63 | 51% | +$5,147 | 1.97 | -$1,083 |
| 6 months | 113 | 46% | +$6,491 | 1.55 | -$1,816 |
| 1 year | 232 | 43% | +$7,488 | 1.35 | -$1,875 |
| 2 years | 463 | 41% | +$11,287 | 1.29 | -$3,254 |
| 5 years | 1,179 | 44% | +$24,798 | 1.33 | -$3,254 |
| 2016-2026 | 2,557 | 41% | +$34,511 | 1.31 | -$3,254 |

Daily: mean +$22, 45% of trading days positive, worst -$710. Weekly: mean +$62, 54% positive, worst -$1,026.
Monthly: mean +$262, 64% positive, worst -$1,626. (Per 1 MNQ; the bot sizes 1-2 contracts by volatility.)
This replay reproduces the Dec 2 validation (2,557 legs here vs 2,554 then).

Every other family was negative over 3 months, 6 months, 1 year and 5 years (pooled); a few were positive over the
last month only (`tables.md`, section D).

## 6. Adaptive system

| System | Period | Trades | Win rate | Mean bp | PF | Net | Max DD |
|---|---|---|---|---|---|---|---|
| Best recent variant per instrument, monthly | 2018-2022 | 5,971 | 40% | -0.2 | 0.99 | -$1,307 | -$25,990 |
| same | 2023-2026 | 4,257 | 38% | -3.5 | 0.92 | -$14,847 | -$18,773 |
| Regime-aware (trend vs range) | 2018-2022 | 5,832 | 40% | -1.3 | 0.97 | -$7,308 | -$23,440 |
| same | 2023-2026 | 4,855 | 38% | -4.1 | 0.90 | -$19,850 | -$21,644 |

Selecting among losing strategies does not create an edge. Adaptive selection stays in research.

## 7. Lucid

From the Lucid thread (rules verified Dec 5, `LUCID_FINDINGS.md`): LucidFlex 150K, $9,000 target, $4,500
end-of-day trailing loss, 40% consistency, flat by 4:45 PM ET; bots allowed, no API, no free practice account.
Simulator run on the champion's 2016-2026 trade log at the frozen sizing (sigma $646/day):

| Pass rate | 90% bootstrap interval | Random-direction baseline | Funded survival 120 days | EV per attempt | Gate |
|---|---|---|---|---|---|
| 61.1% | 35.5% - 68.6% | 17.4% (p < 0.01) | 68.4% | +$2,467 | NO-GO: lower bound below 50% |

Lucid execution profile: simulation / shadow only (no automated route for $0 from the Mac).

## 8. Monday (Dec 7) deployment readiness

| Requirement | Status |
|---|---|
| Frozen Noise Champion on IBKR paper | Running on the MacBook since Dec 5, heartbeat OK, 0 trades yet. Sunday 3:15 PM PT 1-MNQ test order is handled in the "Connect the bot to IBKR paper" thread. |
| Up to 3 additional validated strategies | None qualified. Slots stay empty (unvalidated strategies would only be shadow). |
| Adaptive regime detection, automatic instrument selection | Tested, failed out of sample. Not deployed. |
| Centralized risk, stop losses, emergency shutdown | Existing: max 2 contracts, $1,000 daily loss stop, stop + target + 3:59 PM exit as one OCA group at IBKR, pause command (`python -m qt.local ibkr-pause`). |
| Position reconciliation | Existing runner compares IBKR's position with its own every cycle and pauses on mismatch. |
| Separate IBKR and Lucid profiles | IBKR: paper execution. Lucid: simulator only. |
| Daily performance reporting | `python -m qt.local status` and `data-local/ibkr/trades.csv`. The automatic daily report lives in the cloud forward tracker; I did not add a new one for the local runner. |
| Real money | Disabled, unchanged. |

**What you need to do (nothing new for Monday):**
1. Keep IB Gateway logged in to the paper account (it asks for a weekly re-login, usually Sunday).
2. Keep the Mac awake and the bot running 6:30 AM to 1:05 PM Pacific.
3. Optional, Sunday evening or Monday after the close, to get IBKR's own history once its data farm answers: open
   Terminal and run `cd ~/quant-trader && .venv/bin/python -m qt.weekend.ibkr_fetch`. It is read-only, uses its own
   client id, waits 11 seconds between requests and resumes where it stopped.

## 9. Outstanding blockers

1. IBKR historical data did not answer on Saturday (every asset class timed out). Until it does, nothing here is
   on IBKR's own bars; futures and FX have only ~19 sessions of free 1-minute history.
2. Multi-year intraday futures data costs money (Databento, CME DataMine); declined under the $0 budget.
3. The champion's Lucid/prop gate is still NO-GO (lower bound 36% < 50%), and it needs ~100 forward trades
   (~5 months) before any live discussion.
4. IBKR paper fills vs real fills are still unmeasured; the first weeks of paper trades will show it.

## Files

`tables.md` (all tables), `validation.csv` (483 variant x instrument rows), `pooled.csv`, `windows_by_variant.csv`,
`recent_futures_fx_by_instrument.csv`, `coverage.csv`, `champion_qqq_mnq_trades.csv`, `summary.json`,
`lucid_champion.json`, `PROTOCOL.md`.
