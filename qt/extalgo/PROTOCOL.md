# External futures algorithms vs Noise (Topstep 50K): pre-registered protocol

Written 2026-12-19 (Kelvin's request, thread "Test external futures algorithms vs Noise"), committed before any
result. Research only, isolated in `qt/extalgo/` (nothing here is imported by the Topstep bot; production code,
settings and execution are untouched). Topstep only: Lucid and the scalping projects are not part of this study.

## Sources read (2026-12-19) and what could be reproduced
* Kevin Davey / KJ Trading Systems: kjtradingsystems.com, its TradeStation page (the link given as
  `daveywww.kjtradingsystems.com` does not resolve; `kjtradingsystems.com/tradestation.html` was read), the five
  "Backtest Series" articles (ep01-ep05), Active Trader articles `Act/davey0310.pdf` (30-minute ADX stop-and-reverse)
  and `Act/davey0810.pdf` (entries with random exits), and the stored description of YouTube bgUkp6rBL0w (crude, gold,
  mini S&P entries; the code itself is only shown in the video).
* Robot Wealth: channel page and robotwealth.com strategy index. Only one index-futures item (intraday vs overnight
  equity seasonality); everything else is ETFs, FX, VIX, crypto or single stocks.
* MatFinOg (YouTube -2-vE-EbqBI, "order flow can be automated", NQ, volume-delta "dislocation"): description only.
* NOT readable from here: YouTube D_P_XqB5nHs, kBW7-p2DMVU, 4-6UlIOhnsw, 4FBUZNGCf1E (YouTube blocks automated
  access; the in-app browser and Chrome were not available). Nothing is inferred about their content.
* Davey's paid material (Strategy Factory, newsletter-only code, free "mini S&P algo" behind a sign-up) is not used.

## Data and money
* Alpaca SIP QQQ 1-minute 2016-01..2026-12-18 (free), regular session 09:30-16:00 ET. MNQ P&L = return x today's MNQ
  notional (QQQ x 41 x $2), the convention of every earlier study. Real-MNQ checks (Dec 19) found the proxy overstates
  by about $15/trade (not significant), so results are also shown with a $10/trade haircut.
* Costs: $1.22 Topstep round-turn commission per MNQ; every order here is a market order at the next bar's open (or
  the session close for the end-of-day exit) with 1 tick slippage each side.
* Topstep 50K rules re-verified 2026-12-19 (help.topstep.com "Trading Combine parameters" + payout policy): $3,000
  target, $2,000 end-of-day trailing MLL breached intraday, optional $1,000 DLL (Kelvin's account has it), 55%
  consistency, 2 days min, 50 micros, flat by 3:10 PM CT (16:10 ET). XFA Standard payout: 5 days >= $150, 50% of
  balance, cap $2,000 ($4,000 with the DLL offer), 90% split, MLL to $0 after a payout. No overnight holds, so every
  Topstep-compatible version here is flat at the 16:00 ET close.

## Bars and common mechanics
* Bar sizes 5/15/30/60 minutes, buckets aligned to 09:30 (the 15:30 60-minute bar is 30 minutes). Indicators run
  continuously over regular-session bars (a session-only chart). Signals use a bar only after it closes; fills at the
  next bar's open of the same day; no entry from the last bar of the day.
* ATR15 = 15-bar mean true range of that bar size. ATR trailing stop m x ATR15 (Davey's exit): exit signal when the
  close falls below the highest close since entry minus m x ATR15 (shorts mirrored), filled at the next open.
* An opposite entry signal reverses the position. Everything is flat at the last bar's close. One position per config.
* MAE (worst open P&L) is measured from bar highs/lows while in the trade, for the Combine's intraday MLL test.

## Pre-registered strategy families and grids (1,229 configs)
Kevin Davey (Topstep-compatible intraday versions of the published rules):
* K1 Moving-average cross, long only (Backtest ep01 "golden cross"): SMA fast f in {5,10,20,40}, slow = f x {2.5,5};
  trail m in {3,6,9}. 24 x 4 bar sizes = 96.
* K2 RSI (ep02): RSI(n) n in {5,10,15,20}; long when RSI crosses above T, short when it crosses below 100-T,
  T in {15,25,35,45}; trail m in {3,6,9}. 48 x 4 = 192.
* K3 MACD (ep03): fast {6,10,14,18}, slow {20,28,36,44}, signal EMA 9; long/short on MACD/signal crosses; trail
  {3,6,9}. 192.
* K4 Bollinger re-entry (ep04): SMA n {10,20,30,40} +/- k {1.5,2,2.5,3} SD; long when the close crosses back above the
  lower band, short when it crosses back below the upper band; trail {3,6,9}. 192.
* K5 Reverse RSI (ep05): K2 with the entries swapped (short on the cross above T, long on the cross below 100-T). 192.
* K6 Davey 30-minute ADX stop-and-reverse (Active Trader 2010, crude oil): close = highest close of x bars -> long if
  ADX(11) >= ADX(11) y bars ago (trend) ; close = lowest close of x bars -> long if ADX < its value y bars ago
  (counter-trend); shorts mirrored; after an exit, ignore entries for d bars. x {14,24,34,44}, y {5,10,15}, d {0,8},
  bars {15,30}; entries from bars closing 10:00-15:00 ET (the published 5.5-hour window moved to the equity session).
  48. Published setting (x34, y10, d8, 30 min) is also reported on its own.
* K7 Highest/lowest close reversal (TradeStation tutorial): long when the close is the highest close of n bars, short
  when it is the lowest close of round(1.2n) bars; n {5,10,20,40}; trail {none,3,6}. 12 x 4 = 48.
* K8 Go With The Flow (Entry and Exit Confessions): long when close > prior close, short when close < prior close,
  taken only when flat or when the open loss exceeds L, L {$50,$100,$200,$400} per MNQ. 4 x 4 = 16.
* K9 Reversed Bollinger with time exit (Active Trader Aug 2010, the variant that held up best out of sample there):
  short when the prior bar's high was above the upper band and this bar's high is back below it; long mirrored on
  the lower band; n {20,30,40}, k {1,2,3} SD, hold h {1,5,10,20} bars. 36 x 4 = 144.
Robot Wealth (intraday seasonality of US equity index futures; the overnight leg cannot be held on Topstep):
* W1 Intraday momentum: direction = sign of the return over a signal window {prior close->10:00, 09:30->10:00,
  09:30->12:00, 09:30->14:00}; enter at {14:00, 15:00, 15:30} (after the window ends); exit at the close. 11 valid.
* W2 Time-of-day seasonality: long or short in one fixed 30-minute window every day (13 windows x 2). 26.
* W3 Open-to-close long every day (the intraday leg). 1. The close-to-open (overnight) leg is shown for information.
* End-of-month / turn-of-month flows were tested on Dec 13 (REJECT); not retested.
MatFinOg (order-flow "delta dislocation", NQ):
* F1 Proxy only (no free bid/ask volume): bar delta = volume x (2 x (close-low)/(high-low) - 1). Over the last n bars,
  when price change and summed delta disagree in sign and |delta sum| >= z x its trailing 100-bar SD, trade in the
  direction of delta ("dislocation resolves toward delta") or of price (the opposite reading). n {6,12,24},
  z {1,2}, hold {3,6,12 bars, to the close}, bars {5,15}, direction {delta, price}. 72 (2 x 3 x 2 x 4 x 2 = 96; with
  the close-exit counted once per n/z/dir/bar: 72 distinct). Result is about the proxy, not true order flow.

## Splits, selection, controls (holdout untouched until selection.json is written)
* IS 2016-03-01..2020-12-31 selection; OOS 2021-01-01..2022-12-31 confirmation; HOLDOUT 2023-01-01..2026-12-18.
* IS rule: >= 150 trades, mean net $/trade > 0, PF >= 1.10, day-clustered t >= 2.0, Benjamini-Hochberg q 0.10 over
  all IS p-values. OOS: mean > 0 and PF >= 1.05. Freeze the best qualifier per family by IS t (max 10). If none
  qualifies, the 5 best by IS t (max one per family) go forward as "not qualified", information only.
* HOLDOUT pass: mean > 0 with Holm-adjusted one-sided p < 0.05 over the frozen list, PF >= 1.10, beats matched random
  entries (p < 0.05), still positive with a $10/trade haircut.
* Matched random: same days, entry-time window, count per day, hold length and direction mix; 500 draws.
* Walk-forward: each year 2019-2026 re-pick the best IS-rule config (per family and over all families) on all prior
  years, trade the next year; pooled out-of-sample result reported.

## Complementarity (reported for every frozen and walk-forward stream; never used as a filter)
Daily P&L correlation with 1 MNQ Noise (all sessions, zeros included); mean P&L on Noise losing days, on days with no
Noise trade, and in Noise's worst-tercile months; drawdown overlap. Filters such as "trade only when Noise is flat"
use information not known in advance and are not allowed.

## Topstep simulations
* Combine: qt/complement/phase3 simulator (rules above), every start date, 250-session horizon, from a fresh $50K and
  from today's state ($50,018.02, MLL $48,018.02, 4 days, best day $829.76); DEV 2017-2022, CONF 2023-01..2026-11.
  Streams at 1 MNQ: Noise; each frozen candidate; Noise + candidate; Noise + matched random (zero-edge add); Noise at
  2 MNQ (equal-risk yardstick). Haircut $0 and $10/trade. Metrics: pass, fail, stall, pass within 10/20/40/60,
  median days, trades/week, max drawdown, fees.
* Funded XFA: qt/dual/sim.funded_all (1 MNQ, $1,000 firm DLL, $2,500 cushion, $4,000 cap, 120 sessions): alive at
  120, payout probability, mean paid.

## Verdicts
REJECT (fails IS or holdout), INVESTIGATE (passes IS+OOS, not holdout), SHADOW (passes holdout, no Combine gain),
ELIGIBLE FOR APPROVAL only if: holdout pass AND Noise + candidate vs Noise alone (fresh state) has pass >= +3 points,
fail <= +2 points and a paired block-bootstrap 90% lower bound of the pass gain > 0 in both DEV and CONF, AND beats
Noise + zero-edge random by >= 3 points in both, AND funded alive-at-120 not more than 3 points worse. Kelvin decides
any production change.

## Appendix (information only, not Topstep-compatible)
Davey's five Backtest-Series systems in their published swing form (overnight holds, daily bars) on QQQ with the same
grids and yearly walk-forward. Holding overnight breaks Topstep's flat-by-3:10-PM-CT rule and Kelvin's day-trading
rule, so nothing in the appendix can be recommended.
