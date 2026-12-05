# Chart intelligence validation: REJECTED

Generated 2026-12-05T07:11:42+00:00 from real Alpaca SIP bars (2019-01-01..2026-12-04); protocol `qt/chartintel/PROTOCOL.md` (written and committed before the first run). Out of sample: 2021-01-01..2026-12-04 (walk-forward, expanding window).

* Confirmation layer: **FAIL**
* AI-only strategy (AI_chart): **FAIL**
* Probabilities: **uncalibrated (OOS Brier does not beat base rate)**
* Mode the system keeps: **shadow**

## Systems, out of sample, 1x costs ($10,000 per trade, one position per symbol)

| System | Trades | Net $ | $/trade | Mean R | t | PF | Sharpe | Max DD $ | Win rate | Trades/day |
|---|---|---|---|---|---|---|---|---|---|---|
| Original 16 strategies | 76,442 | -317,249 | -4.15 | -0.156 | -41.77 | 0.86 | -1.98 | -315,699 | 0.366 | 49.45 |
| 16 + AI confirmation | 32,035 | -117,904 | -3.68 | -0.161 | -25.38 | 0.88 | -1.26 | -115,127 | 0.353 | 20.72 |
| AI only (AI_chart) | 21,370 | -105,227 | -4.92 | -0.229 | -28.23 | 0.81 | -2.37 | -106,478 | 0.359 | 13.82 |
| 16 + AI_chart | 79,783 | -335,946 | -4.21 | -0.165 | -44.01 | 0.86 | -2.05 | -334,910 | 0.363 | 51.61 |
| AI-confirmed 16 + AI_chart | 39,431 | -160,070 | -4.06 | -0.187 | -31.68 | 0.87 | -1.63 | -156,653 | 0.350 | 25.50 |

## Systems, out of sample, 2x costs ($10,000 per trade, one position per symbol)

| System | Trades | Net $ | $/trade | Mean R | t | PF | Sharpe | Max DD $ | Win rate | Trades/day |
|---|---|---|---|---|---|---|---|---|---|---|
| Original 16 strategies | 75,940 | -800,913 | -10.55 | -0.278 | -77.84 | 0.70 | -4.83 | -781,444 | 0.328 | 49.12 |
| 16 + AI confirmation | 31,900 | -325,725 | -10.21 | -0.290 | -48.18 | 0.72 | -3.45 | -312,881 | 0.318 | 20.63 |
| AI only (AI_chart) | 21,138 | -216,425 | -10.24 | -0.373 | -46.55 | 0.66 | -4.77 | -216,425 | 0.325 | 13.67 |
| 16 + AI_chart | 79,064 | -834,137 | -10.55 | -0.289 | -80.08 | 0.70 | -4.93 | -814,669 | 0.326 | 51.14 |
| AI-confirmed 16 + AI_chart | 39,052 | -403,372 | -10.33 | -0.321 | -56.65 | 0.71 | -4.04 | -390,030 | 0.316 | 25.26 |

## Acceptance criteria

Confirmation layer vs original 16:

* a_mean_r_and_sharpe_higher: False
* b_beats_matched_random_p_lt_0.05: False
* c_improves_in_4_of_6_years: False
* years_improved: 3
* d_higher_mean_r_at_2x_costs: False

AI-only strategy:

* mean_r_positive_t_gt_2: False
* profit_factor_gt_1.1: False
* positive_in_4_of_6_years: False
* years_positive: 0
* positive_at_2x_costs: False

Matched-random filter (same acceptance per strategy and year, 2000 draws): observed mean R -0.1609 vs random -0.1531 (95th pct -0.1472), one-sided p = 0.979.

## Mean R by year

| Year | Original 16 strategies | 16 + AI confirmation | AI only (AI_chart) |
|---|---|---|---|
| 2021 | -0.189 | -0.196 | -0.242 |
| 2022 | -0.127 | -0.159 | -0.162 |
| 2023 | -0.159 | -0.154 | -0.188 |
| 2024 | -0.161 | -0.148 | -0.275 |
| 2025 | -0.152 | -0.161 | -0.262 |
| 2026 | -0.155 | -0.148 | -0.220 |

## Walk-forward folds (threshold picked on earlier years only)

| Test year | Threshold | Train trades | Train mean R | Calibrator ready |
|---|---|---|---|---|
| 2021 | 0 | 59401 | -0.181 | True |
| 2022 | 0 | 90191 | -0.1775 | True |
| 2023 | 0 | 119894 | -0.1596 | True |
| 2024 | 0 | 151340 | -0.1569 | True |
| 2025 | 0 | 182078 | -0.158 | True |
| 2026 | 0 | 213367 | -0.1575 | True |

## Per strategy, out of sample (1x costs, after the one-position-per-symbol rule)

| Strategy | Trades | Mean R | Net $ | Trades with AI | Mean R with AI | Net $ with AI |
|---|---|---|---|---|---|---|
| A_momentum | 10090 | -0.166 | -50,128 | 8765 | -0.191 | -52,090 |
| B_orb | 4847 | -0.081 | -9,733 | 2627 | -0.038 | -151 |
| C1_vwap_reclaim | 15917 | -0.096 | -82,567 | 4010 | -0.112 | -18,393 |
| C2_vwap_reversion | 133 | -0.207 | -791 | 73 | -0.346 | -772 |
| D_mean_reversion | 15624 | -0.238 | -102,655 | 4966 | -0.243 | -32,381 |
| E_trend_following | 513 | 0.484 | 130,972 | 429 | 0.375 | 82,233 |
| F_relative_strength | 4837 | -0.116 | -36,461 | 3706 | -0.111 | -25,350 |
| G_volume_breakout | 542 | -0.265 | -1,405 | 288 | -0.234 | -3,409 |
| H_pullback | 6320 | -0.140 | -30,480 | 1525 | -0.174 | -8,982 |
| I_intraday_reversal | 2552 | -0.181 | -14,301 | 1778 | -0.181 | -8,960 |
| J_vol_expansion | 2528 | -0.209 | -15,502 | 1344 | -0.210 | -8,017 |
| K_sector_rotation | 134 | 0.091 | 6,071 | 20 | 0.231 | 2,898 |
| L2_crypto_reversion | 244 | -0.471 | -30,167 | 12 | -0.319 | -1,118 |
| L_crypto_trend | 926 | -0.226 | -66,545 | 480 | -0.202 | -35,392 |
| M_swing_rsi2 | 1620 | 0.065 | 49,524 | 193 | 0.017 | 5,089 |
| N_intraday_momentum | 9615 | -0.211 | -63,081 | 1819 | -0.229 | -13,110 |

## Confidence calibration (out of sample)

The score is a setup-quality index, not a probability. Isotonic calibration fitted on earlier years: OOS Brier 0.23206 vs base-rate Brier 0.23203 (lower is better).

| Predicted bin | Trades | Predicted | Observed |
|---|---|---|---|
| 0.00-0.30 | 411 | 0.271 | 0.3504 |
| 0.30-0.40 | 181878 | 0.362 | 0.3659 |
| 0.40-0.45 | 8 | 0.4211 | 0.0 |

## Frozen MNQ champion (Improved Noise Area) with AI confirmation, 2018-2026

2551 of 2554 logged trades matched to QQQ 1-minute bars; multi-timeframe 1m/5m/15m/1h/daily features.

| Set | Trades | Mean R | Net $ (1 MNQ eq.) | PF | Sharpe | Max DD $ | Win rate |
|---|---|---|---|---|---|---|---|
| As is | 2099 | 0.0738 | 33,952 | 1.333 | 1.415 | -3,198 | 0.4226 |
| With AI confirmation | 574 | 0.1069 | 15,445 | 1.546 | 1.063 | -1,746 | 0.4303 |

Years improved: 4/9. Matched random: {'observed_mean_r': 0.1069, 'random_mean_r': 0.0741, 'random_p95': 0.1109, 'p_value': 0.0725, 'draws': 2000}.

trade-level filter on the frozen log: a skipped trade is not replaced by a later entry the same day (the champion holds one position at a time), so this slightly understates what a live filter could do in either direction. The champion's config is untouched.

## Limitations

* Universe fixed in 2026 (survivorship bias); spreads estimated from liquidity tiers; bar-level stop fills.
* The 16 strategies run with production defaults in signal-level mode; capital constraints and the live guardian are not simulated here (the same rule set applies to every system compared).
* The confirm-mode reruns mask signals before the backtest, so freed symbols can take later signals, as live.
* Chart screenshots (vision) were not part of the validation: it is optional, local-only and has zero weight.
* Long-only stock book: the SELL side of the evaluator is exercised only in the MNQ champion test.
