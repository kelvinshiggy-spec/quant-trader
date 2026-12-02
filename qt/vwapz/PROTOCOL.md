# VWAP + Z-score mean reversion on MNQ / MES / MGC (pre-registered 2026-12-02 ~04:30 UTC, before any result)

## Already tested? (checked first)
Related but not this combination: C2_vwap_reversion (5-min stocks, long-only, ATR stretch + RSI; failed),
k_vwaprev in the Dec 1 sweep (in-play stocks, ATR stretch from VWAP, 1 trade/day; PF 0.33, failed), atobot VWAP scalp
(0.0 bps gross), T09 z-score (daily), Bollinger+RSI intraday on GLD/SPY/QQQ in the Dec 1 multi-market study (0 passed).
Never tested: session-VWAP standard-deviation bands (volume-weighted) with z entries/exits on index and gold futures
proxies with a trend/range regime filter. So this is run once, compactly.

## Data / costs (same honest limits as qt/propsys)
QQQ -> MNQ ($82 per 1.00 QQQ), SPY -> MES ($50 per 1.00 SPY), GLD -> MGC ($109 per 1.00 GLD), 1-min SIP 2016-2026,
RTH only. Half a futures tick per side (MNQ 0.00305 QQQ$, MES 0.0125 SPY$, MGC 0.0046 GLD$), stops +1 tick, $1.24
commission per micro round trip. Flat by 15:55 ET. One position at a time, max 3 entries/day, never add to a position.

## Rules
VWAP_t = session cum(tp*v)/cum(v); sigma_t = sqrt(cum(v*(tp-VWAP)^2)/cum(v)) (standard VWAP bands); Z = (close-VWAP)/sigma.
Decisions on 5-minute closes 10:00..15:30, fills at the next minute's open.
Entry long Z <= -z_in, short Z >= z_in. Exit when Z crosses back to -z_out / +z_out (toward VWAP), or stop at
entry -/+ k_stop x sigma_entry (checked every minute, bar high/low), or 15:55.
Grid (DEV only): z_in {2.0, 2.5, 3.0}; z_out {0.0, 0.5}; k_stop {1.0, 2.0};
regime {none, range-only: price inside the noise area (Zarattini bands, same as Noise Area)};
time {10:00-15:30, 10:30-14:30}; volatility {none, 14-day noise level below its trailing-252-day median};
volume {none, skip if the signal 5-min volume > 2x the session's average 5-min volume}. 192 per instrument.
Day-of-week: diagnostic only; used only if a weekday is negative on DEV with t < -2.

## Selection and validation
DEV 2017-2022: per instrument rank by daily Sharpe at 1 micro (>= 300 trades); top 3 + a plain version
(z 2 / exit 0 / stop 2 / no filters) go to HOLDOUT 2023-2026, run once.
Integration test (HOLDOUT): portfolio = Noise Area improved (1 MNQ) + the DEV-best MR (1 micro each instrument that
passed DEV with Sharpe > 0.5). Integrate only if HOLDOUT portfolio Sharpe AND Topstep/Tradeify pass rates beat
Noise Area alone, with funded survival not worse.
