# Opening Range Breakout retest (spec section 4, Track B)

Research only. Protocol fixed before results (`qt/masterbot/PROTOCOL.md`). Same engine, costs and data labels as the
champion retest (QQQ/SPY/IWM/DIA/GLD/SLV 1-minute as futures proxies with futures costs; 10 stocks with 2 bp costs).

## Grid (2016-22 selects, 2023-26 only reports)

- Range 5, 10, 15, 20, 30, 45, 60 minutes from 9:30 ET.
- Entry: stop-order break, close confirmation, close + retest, false-break fade.
- Filter: none, gap direction, first-candle direction, narrow range, relative volume, prior-day high/low, overnight
  high/low, VWAP side, 20-day trend, gap + VWAP.
- Stop: range opposite side, range middle, 0.25 ATR, 0.5 ATR. Target: 1R, 1.5R, 2R, 3R, session close. Entries until 12:00.
- 16 instruments x 4,900 cells = **78,400 configurations**.

DEV pass rule: >= 300 trades, Benjamini-Hochberg q < 0.05 over all 78,400 cells, mean net R > 0 at double costs,
positive median of the neighbouring cells, and better than 100 random-direction runs.

## Results

| | Count |
|---|---|
| Cells positive on 2016-22 | stage-1 BH passers 2,957 of 78,400 |
| By instrument (stage 1) | TSLA 1,283, AMD 1,255, AMZN 180, NVDA 147, NFLX 47, **QQQ 30**, AAPL 9, AVGO 5, META 1; SPY, IWM, DIA, GLD, SLV, MSFT, GOOGL 0 |
| Full DEV pass (stocks, top 60 checked) | 60, all TSLA/AMD; their 2023-26 median about 0R (e.g. TSLA 45-min break +0.007R, AMD 60-min gap -0.035R) |
| Full DEV pass, futures-proxy (all 30 QQQ checked) | 28 |

Medians over the whole grid on 2016-22: by entry break +0.016R, close -0.006R, retest -0.035R, fade -0.146R; by filter
every filter's median is negative (best rvol -0.005R, gap+vwap -0.005R). **ORB in general does not work**; only
Nasdaq-100 60/45-minute breaks in the gap direction stand out.

Stocks are not tradable on Topstep and their 2023-26 results collapse, so they are research only.

## The ORB configuration carried forward (chosen on 2016-22 only)

Rule (written before looking at 2023-26): the entry family with the most DEV passers (break: 18 of 28), then the best
neighbour median. Result: **QQQ (MNQ) 60-minute opening range, stop-order break in the gap direction with price on the
VWAP side, stop 0.25 ATR beyond the entry, target 3R, else exit at the close; entries until 12:00 ET.**

| Period | Trades | Win rate | Mean net R | t | PF | Net $ (1 MNQ) | Max DD |
|---|---|---|---|---|---|---|---|
| 2016-22 | 766 | 47.4% | +0.171 | 3.51 | 1.47 | $38,165 | -$3,361 |
| 2023-26 (previously examined) | 429 | 43.6% | +0.082 | 1.31 | 1.16 | $7,369 | -$3,572 |
| Full | 1,196 | 46.1% | +0.139 | 3.63 | 1.36 | $45,801 | -$3,572 |

- Double costs on 2016-22: +0.140R. BH q 0.012. Neighbour median +0.146R.
- Per year: 2016 $1,059, 2017 $4,162, 2018 $5,166, 2019 $2,999, 2020 $8,249, 2021 $2,708, 2022 $13,822, 2023 $590,
  2024 $3,951, **2025 -$294**, 2026 $3,390. The edge roughly halved after 2022.
- 1-year bootstrap: median +$4,054, 5th pct -$750, P(losing year) 8.4%. Monte Carlo max DD 95th pct -$7,233.
- Average hold 205 min; 47% of trades stop out.
- The random-direction benchmark is not informative for stop-order breaks (flipping the side turns a breakout into
  buying the top), so it is reported but not relied on.

**Overlap with the champion:** on the 875 days both trade, the first ORB trade has the **same direction as the
champion 94% of the time**, and daily P&L correlation is 0.53 (0.38 over all days). It is largely the same Nasdaq
morning-trend effect, entered earlier.

## Pre-registered primary hypotheses (from the Dec 6 ORB lab)

| Hypothesis | 2016-22 R (t) | 2023-26 R (t) |
|---|---|---|
| SPY 30-min, range-mid stop, close | +0.070 (1.00) | +0.118 (1.23) |
| SPY 30-min, 0.25 ATR, 2R | +0.062 (1.40) | +0.044 (0.75) |
| QQQ 15-min, 0.25 ATR, 3R | +0.131 (2.59) | +0.091 (1.38) |
| QQQ 60-min, 0.25 ATR, 2R | +0.133 (3.21) | +0.058 (1.07) |
| QQQ 60-min, 0.25 ATR, 3R | +0.158 (3.46) | +0.064 (1.11) |

Positive everywhere, significant nowhere on 2023-26.

## Verdict

ORB **passes the 2016-22 gate on QQQ only** and is consistent but **not significant** on 2023-26, and it duplicates the
champion's direction 94% of the time. Status: **frozen challenger, forward shadow only** (virtual book, no orders).
It may be activated only if the forward record from 2026-12-07 shows it adds to the champion, and Kelvin approves.

Files: `data/mb/orb_grid.parquet`, `orb_dev_passers.csv`, `orb_dev_passers_index.csv`, `orb_primary.csv`,
`orb_summary.json`, `trades_B_orb.csv`.
