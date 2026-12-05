# Chart Intelligence validation protocol (pre-registered 2026-12-05, before any result was seen)

Question: does the deterministic "AI chart intelligence" layer add a measurable, repeatable edge to the
existing system? Everything below was fixed before the first validation run. The score weights, vetoes and
the AI-only entry rule are NOT fitted to data. The only things learned from data are (a) the isotonic
calibration map score -> P(win) and (b) one confirmation threshold picked from a fixed list, both fitted
on data strictly BEFORE each test year (expanding walk-forward).

## Systems compared
1. STRATEGY-ONLY: the original 16 strategies (A_momentum, B_orb, C1_vwap_reclaim, C2_vwap_reversion,
   D_mean_reversion, E_trend_following, F_relative_strength, G_volume_breakout, H_pullback,
   I_intraday_reversal, J_vol_expansion, K_sector_rotation, L_crypto_trend, L2_crypto_reversion,
   M_swing_rsi2, N_intraday_momentum) with their production default parameters (no re-tuning).
2. CONFIRM: the same 16, each entry signal kept only if the AI layer says BUY (score >= fold threshold
   and no veto). The signals are masked BEFORE the backtest, so a rejected trade can free the symbol
   for a later signal, exactly like live.
3. AI-ONLY: the AI research strategy `AI_chart` (fixed rule below), long-only on the intraday stock universe.
4. COMBINED: strategy-only + AI-only through the master coordinator (one position per symbol, no
   opposite-direction positions, first signal wins, ties broken by strategy priority).
5. COMBINED-CONFIRM: confirm + AI-only through the master coordinator.
All five systems pass through the SAME coordinator dedupe so the comparison is like for like.

## Data (real, free, no paid feeds)
Alpaca SIP (split/dividend adjusted) 5-minute RTH bars 2019-01-02 .. 2026-12-04 for the 40-symbol intraday
universe (qt/universe.INTRADAY_UNIVERSE); daily bars 2016+ for the 54-symbol daily universe; crypto 1-hour bars
2021+ (BTC, ETH, SOL). Higher timeframes (15m, 1h, daily) are resampled from the base bars. A higher-timeframe
bar is only visible to a base bar once it has CLOSED (alignment on bar end times).

Secondary test (frozen champion, NOT modified): the 2,554 Improved Noise Area trades in
champion_trade_log_2016_2026.csv, evaluated with QQQ 1-minute SIP bars and 1m/5m/15m/1h/daily features. Entry
times come from the log; the snapshot uses only bars that closed at or before the signal minute.

## Costs
Existing qt/costs.CostModel (half spread by liquidity tier + slippage, SEC/TAF fees, crypto 25 bps taker) for
every fill, next-bar-open entries, stop-first when a bar touches stop and target. Stress run at 2x costs.
The champion log is already net of its own cost model (qt/master).

## Walk-forward
Test years 2021, 2022, 2023, 2024, 2025, 2026 (to Dec 4). For each test year Y the calibrator and the
threshold are fitted on all baseline trades with entry before Jan 1 of Y (2019 .. Y-1).
Champion test: test years 2018 .. 2026, training from 2016.
Threshold list: {45, 50, 55, 60}; pick the one with the highest mean net R on the training trades, subject
to keeping >= 30% of training trades; if none beats "no filter" on training, threshold = 0 (vetoes only).

## Fixed score (0-100, 50 = neutral); weights sum to 100
htf_trend 20, structure 15, location 15, vwap 10, momentum 10, patterns 10, volume 10, regime_fit 10.
Each component is in [-1, +1] for the trade side. score = 50 + 50 * sum(w*c)/100.
Vetoes (NO-TRADE regardless of score): low-liquidity regime; stop on the wrong side of entry; room to the
nearest opposing level < 0.5 R; another candidate on the same symbol and bar in the opposite direction;
fewer than the warm-up bars.

## AI_chart entry rule (long-only, 5-minute bars, flat before close)
Trigger on the signal bar: bullish BOS or bullish CHoCH or bullish liquidity sweep or (bullish engulfing /
hammer while price is in a demand zone or within 0.5 ATR of support). Requires score >= 65 for a long with a
structural stop (last confirmed swing low or zone low minus 0.25 ATR, clamped to 0.5..3 ATR), regime not
low-liquidity, 1h trend not down, entry before 15:00 ET. Target 2R; exits as the backtester (stop first,
EOD flatten).

## Acceptance criteria (all must hold out of sample 2021-2026), else the AI layer is REJECTED
CONFIRM vs STRATEGY-ONLY:
  a. higher mean net R per trade AND higher daily Sharpe;
  b. beats a matched-random filter (same per-strategy-year acceptance rate, 2,000 draws) with one-sided p < 0.05;
  c. mean R improvement positive in >= 4 of the 6 test years;
  d. still higher mean R at 2x costs.
AI-ONLY as an independent strategy:
  mean net R > 0 with t > 2, profit factor > 1.1, positive in >= 4 of 6 years, positive at 2x costs.
Calibration: OOS Brier score must beat the base-rate (climatology) Brier score; otherwise probabilities are
reported as "uncalibrated" and never shown as win probabilities.
If rejected the layer stays in SHADOW mode (logs recommendations, never changes an order). No re-runs with
different weights are allowed in this validation; any change starts a new, separately labelled protocol.
