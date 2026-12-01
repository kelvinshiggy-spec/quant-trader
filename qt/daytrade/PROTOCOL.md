# Day-trading track: validation protocol (written 2026-12-01 ~15:15 UTC, before the 2024-2026 history was analysed)

Goal (Kelvin): Phase 1 = average $100/day and $500/week net realized profit, day trading/scalping, paper only.

## Data and universe
* Causal 09:35 ET "stocks in play" scanner over all tradable US stocks/ETFs (qt/daytrade/scan_fetch.py, picks.py):
  prior-close price > $5, 14-day avg volume >= 1M shares, ATR14 >= $0.50, no leveraged/inverse funds; top 20 by
  relative volume of the first 5-minute bar (vs prior 14 sessions, >= 1x) plus top 10 gaps (|gap| >= 2%) by gap/ATR.
* 1-minute SIP bars, split-adjusted. Symbols = currently listed assets (survivorship limitation, stated).

## Periods
* DEV = first scanner day (2024-01) .. 2026-06-24.
* TEST = 2026-06-25 .. 2026-11-30. NOTE: ORB 5/15/30, SPY/QQQ noise-area and the five setups at their default
  parameters were already run on TEST on 2026-12-01 (preliminary verdict), so TEST is "seen" for those defaults.
  No parameter is chosen on TEST. Any selection uses DEV only.
* FORWARD = 2026-12-01 onward, frozen rules, scored daily after the close (truly unseen).

## Variants (fixed now; first = textbook default)
* orb5 (Zarattini et al. 2024): stop 0.10 / 0.25 / 0.50 x ATR14, EOD exit, long+short.
* orb15_or: target 2R / EOD. hod_cont: move 0.5 / 1.0 ATR. gap_fade: gap 3% / 5%. vwap_pb: default.
  washout: 1.5 / 2.0 ATR. noise-area: SPY, QQQ.
  14 stock variants + 2 index = 16 tests (Holm family size 16).

## Execution realism
Next-minute-open market entries (setups) or stop entries at the level with gap-through (ORB); stop before target;
stop fills at the worse of stop and the bar open; EOD exit 15:59. Costs per side = half tiered spread + 2 bps,
SEC/TAF. ORB entry-bar ambiguity: worst case (stop hit if touched) is the primary; tick tape sample (85 trades,
2026-12-01) showed 68% of ambiguous bars really did hit the stop after entry. Spread model checked against a sample
of real NBBO quotes at entry times; if real spreads are wider, the measured spreads replace the model.

## Pass rules
DEV: >= 200 trades; mean net return per trade > 0 at 1x and 2x costs; trade PF >= 1.10; positive in >= 60% of DEV
quarters; Holm-adjusted bootstrap p (on daily mean returns) <= 0.05.
TEST: mean net > 0 and PF >= 1.10, and the 30- and 90-day windows not both negative.
FORWARD (for real paper orders and any later real-money discussion): >= 20 trading days and >= 100 trades with mean
net > 0, and live fills/slippage within the cost model.
A strategy that fails is reported as failed. Rules are not loosened after seeing results.

## Account sizes
$5k, $10k (cash account: long only, 1x), $25k, $50k, $100k (margin: 4x intraday, shorts if easy-to-borrow);
0.5% risk per trade, max 10 open positions, per-position participation <= 0.2% of ADV, daily stop -2%.

## Addendum 2026-12-01 ~14:40 UTC (before any DEV result was seen)
TEST-window breakdown showed a liquidity gradient (mean net per trade: ADV$ < $50M -48 bps, $50-200M -19 bps,
$200M-1B 0 bps, > $1B +7 bps). Hypothesis H1: restricting the scanner picks to ADV$ >= $1B (and, separately,
>= $200M) makes the setups profitable. Because H1 was found on TEST, it is judged on DEV only (Holm family grows to
16 x 3 liquidity filters = 48 tests); TEST numbers for H1 are not evidence. Scanner for H1: same rules, liquidity
filter applied before ranking (top 20 relvol + top 10 gaps among liquid names).

## Addendum 2 2026-12-01 ~14:45 UTC (before any DEV or TEST run of these)
Two more strategies, published/standard rules, no tuning: `sweep` (liquidity sweep of the prior-day low/high by
>= 0.1 ATR between 09:45 and 12:00, reclaimed within 15 minutes -> fade, stop beyond the sweep extreme, 2R target)
and `last30` (Gao et al. 2018 last-half-hour momentum on 14 index/sector ETFs). Holm family size now 18 x 3 liquidity
filters for stock setups + 14 ETFs. For these two, TEST is genuinely unseen.
