# Weekend study 2026-12-05: protocol (written before any result of this run was computed)

Research only. Nothing in `qt/weekend/` places orders or changes the running IBKR paper bot, the frozen Noise Area
champion, or the live lock. $0 budget. Kelvin asked for everything to be tested today (Sat Dec 5).

## Data (free only)

| Source | What | Span |
|---|---|---|
| IBKR paper (IB Gateway 10.53, read-only clientId 41) | probe of futures, stocks, FX, gold, crypto, indices | every historical request timed out on Sat Dec 5 (incl. free IDEALPRO FX); downloader stays resumable for a retry |
| Alpaca SIP (free plan) | 1-minute bars: QQQ SPY IWM DIA GLD SLV TLT USO XLK XLF XLE SMH NVDA TSLA AAPL MSFT AMZN META GOOGL AMD | 2016-01-01 .. 2026-12-04 |
| Alpaca crypto | 1-minute BTC/USD ETH/USD SOL/USD | 2021-01-01 .. 2026-12-04 |
| Yahoo chart API (unofficial) | 1-minute futures (MNQ NQ MES ES RTY YM GC MGC SI CL MCL NG 6E 6J 6B ZN ZB), FX majors, crypto, NDX/SPX | last ~30 days (1m), 60 days (5m), 730 days (1h) |

## Strategies (frozen, 21 variants, no parameter chosen on this data)

1. `noise_champion`: the frozen Improved Noise Area champion (`qt/core/noise_area.py` CHAMPION), unchanged.
2. `orb_retest` (8 variants) and `crt_fvg` (4 variants): exact Dec 1 definitions and grids (`qt/daytrade/crt_orb.py`).
3. `orb_breakout` (4): first 1-min close beyond the 15/30-minute opening range before 12:00, stop at the opposite
   side of the range, target end of day or 1R.
4. `pdhl_sweep` (2): price-action liquidity sweep of the prior session's high/low (5-minute bar trades beyond and
   closes back inside), fade at the next open, stop beyond the sweep extreme + 0.02 ATR, target 1R or 2R.
5. `gap_fade` (2): opening gap of at least 0.3% / 0.6% faded at minute 5 toward the prior close, stop one gap
   beyond the open, end-of-day exit.

Replay: candle by candle on 1-minute bars inside a 390-minute session per instrument class (US 09:30-16:00 ET,
metals 08:20, energy 09:00, FX 08:00, crypto 09:30), entries at the next minute's open, stop before target,
stops fill at the worse of stop and open, flat at minute 385. Costs per side: index ETFs 1.5 bp, other ETFs 3 bp,
stocks 3.5 bp, index micro futures 0.6 bp, other futures 1.5 bp, FX 0.6 bp, crypto 15 bp; a stop exit pays one
extra side of cost. Stress test at 2x. Trade size: $10,000 notional (signal-level), plus MNQ-equivalent dollars for
the champion as in the Dec 2 validation.

## Validation (long-history instruments only)

* DEVELOPMENT = first bar .. 2022-12-31. HOLDOUT = 2023-01-01 .. 2026-12-04, evaluated once.
* Honesty note: the holdout years were already seen by earlier studies for the champion (Dec 2), ORB-retest and
  CRT (Dec 1, 2024-2026) and the 16 original strategies (Dec 5). Those rows are labelled REPLICATION. Only
  `orb_breakout`, `pdhl_sweep` and `gap_fade` at these exact definitions are new here, and only they can qualify as
  new strategies.
* Stage 1 (development), per variant x instrument: >= 100 trades, mean net > 0 at 1x and 2x costs, profit factor
  >= 1.10, Holm-corrected one-sided p <= 0.05 over every variant x instrument tested.
* Stage 2 (holdout, once): mean net > 0 at 1x and 2x, profit factor >= 1.10, one-sided p < 0.05, >= 3 of the 4
  holdout years (2023, 2024, 2025, 2026) positive.
* Short-history data (Yahoo futures/FX 1-minute, ~30 days) cannot validate anything: reported as "current
  conditions" only.
* Win rate is reported for every row. A 70% win rate is not a pass criterion and no rule is changed to reach it.

## Adaptive selection (walk-forward, no look-ahead)

Monthly: for each instrument pick the variant with the best trailing-12-month mean net return (>= 20 trades and
positive at 2x costs), or stay in cash; trade it the next month. A regime-aware version picks per regime (prior day:
20-day efficiency ratio >= 0.3 = trend, else range) from the trailing 24 months. Reported 2018-2026, with the
holdout years shown separately.

## Reporting windows (ending 2026-12-04)

1 week, 2 weeks, 1 month, 3 months, 6 months, 1 year, 2 years, 5 years, full history: trades, win rate, net,
profit factor, max drawdown; daily, weekly and monthly P&L for the champion and any qualifier.

## Amendment 1 (Dec 5, 3:30 PM PT, before running it): futures-cost re-scoring of the ETF proxies

The failure analysis showed most families have a small positive GROSS edge that ETF/stock costs (3-7 bp per round
trip) wipe out. Hypothesis: on the matching micro futures the cost is ~0.3-0.5 bp, so the same rules might clear
costs. Test, fixed now: re-score the existing trades of QQQ (MNQ), SPY (MES), IWM (M2K), DIA (MYM), GLD (MGC),
SLV (SIL), USO (MCL) and TLT (ZB proxy) at 0.6 bp per side + one extra side on stop exits (the replay's futures
cost, which is above the champion's MNQ model), 2x = 1.2 bp per side. Same validation as above (development <= 2022
with Holm over every variant x instrument here, then holdout 2023-2026 once). These are PROXY results (ETF prices,
futures costs), not futures data; anything that passes needs confirmation on real futures bars.

## Amendment 2 (Dec 5, ~3:25 PM PT, before any result on these instruments): expanded universe

Kelvin asked to go beyond the first 49 instruments. Added with the same free 1-minute sources, same 21 frozen
variants, same costs by class and the same development/holdout rules: currency ETFs (UUP, FXE, FXY: FX proxies,
since 1-minute spot FX history is not free), commodity ETFs (UNG, DBA, GDX), international (EEM, EFA, FXI, EWJ, EWZ),
sectors (XLV, XLY, XLP, XLU, XLI, KRE, XBI), and 9 more Alpaca crypto pairs (AVAX, LINK, DOGE, LTC, BCH, XRP, DOT,
UNI, AAVE). Holm correction is recomputed over ALL variant x instrument pairs (old + new), which makes passing harder.
