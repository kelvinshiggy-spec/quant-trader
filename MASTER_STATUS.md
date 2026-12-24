# MASTER STATUS (updated 2026-12-05)

Paper trading is the default and live trading stays locked: nothing in this update changes `qt/config.py` paper/live
isolation, the Capital Guardian, the prop-rule configs, the IBKR paper-only checks, or the frozen Noise Area champion
(`qt/master/FINAL_BOT_CONFIG.json`). No paid data or AI service is used or required.

## 1. What the system actually contains (inspected 2026-12-05)

| Item | Reality in the repository |
|---|---|
| "16 strategies" | The original set A-N in `qt/strategies/library.py`: A_momentum, B_orb, C1_vwap_reclaim, C2_vwap_reversion, D_mean_reversion, E_trend_following, F_relative_strength, G_volume_breakout, H_pullback, I_intraday_reversal, J_vol_expansion, K_sector_rotation, L_crypto_trend, L2_crypto_reversion, M_swing_rsi2, N_intraday_momentum. |
| Other strategies | The registry has grown to 25 (O_tsmom, P_dual_momentum, Q_turn_of_month, R_ibs_reversion, S_52w_high, L3, L4, T15 and now AI_chart) plus 40 research-only variants in `qt/strategies/eighteen.py`. Most are paused or book-only after the Dec 1 sprint. |
| Live strategy that matters | The frozen Improved Noise Area champion (QQQ proxy for MNQ), NOISE sleeve on Alpaca paper. |
| IBKR | `qt/ibkr/adapter.py` (PR #2): paper-only MNQ adapter for the Noise Area runner. It does not run the 16 strategies. Not yet connected (waiting on IB Gateway setup). |
| "tradesys" | No component of that name exists; this file uses the repository's names. |
| MASTER_STATUS.md | Did not exist before; `docs/STATUS.md` keeps the older component list. |

## 2. New: chart intelligence layer (`qt/chartintel/`)

| File | What it does |
|---|---|
| `features.py` | Per-timeframe deterministic features, all causal: ATR/EMA/RSI/MACD/ADX, efficiency ratio, VWAP distance, relative volume and volume z-score; confirmed swing pivots, HH/HL structure, BOS, CHoCH, liquidity sweeps, fair value gaps (with fills), supply/demand zones, support/resistance with touch counts; candlesticks (engulfing, hammer, shooting star, doji, inside, morning/evening star); chart patterns (double top/bottom, contracting triangle, bull/bear flag); regime (trending, ranging, volatile, low liquidity). |
| `mtf.py` | 1m / 5m / 15m / 1h resampled inside each session from the base bars, daily = previous completed session. A higher-timeframe bar is visible only after it has closed. |
| `evaluator.py` | Fixed, pre-registered setup-quality score (0-100) from 8 components, vetoes (low liquidity, bad stop, < 0.5R room to the next level, conflicting signals, warm-up), BUY / SELL / NO_TRADE with entry, stop, target, R:R, invalidation and a short explanation. |
| `calibration.py` | Isotonic score-to-probability map fitted only on earlier trades. A probability is shown only when out-of-sample calibration beat the base rate; otherwise "uncalibrated". |
| `guard.py` | Hallucination guard: prices must lie in the traded range, stop/target on the right side, every cited fact must equal the recomputed value, regime must match. Failures become NO_TRADE. |
| `vision.py` | Optional chart-screenshot reading with a local open-source model (Ollama). Off by default, fixed vocabulary, numbers discarded, labels that contradict the bars dropped, zero weight in the score. |
| `master.py` | Deterministic coordinator: modes off / shadow / confirm / independent / both; one position per symbol; duplicate and opposite-direction protection; max positions and symbol restrictions; the hard risk check (guardian or prop rules via `prop_risk_check`) always runs last. The AI can only veto or shrink size, never add size or skip a limit. |
| `strategy.py` | `AI_chart`: the engine as an independent research strategy (long-only, 5-minute). |
| `live.py` + `qt/engine.py` | Engine hook. Analysis runs only on bars where a strategy fires, with a cache per symbol and bar. In confirm mode it can turn EXECUTE into REJECT, never the reverse. AI_chart trades only in independent mode AND if the owner lists it in EXPERIMENTAL or OVERRIDE_STRATEGIES. |
| `data.py`, `__main__.py` | Bar sources: in-memory, Alpaca (free), IBKR raw OHLCV through the paper-only adapter. CLI: `python -m qt.chartintel analyze|evaluate|validate|report`. |
| `validate.py`, `report.py`, `PROTOCOL.md` | Walk-forward validation, matched-random test, report. Protocol committed before the first run (commit db92dc5). |
| Dashboard | New "Chart AI" tab and `/api/chartintel`: mode, verdict, system comparison, yearly results, calibration table, champion test, live recommendations (accepted / rejected with reasons), daily activity, per-symbol regime and patterns. |

Config: `qt/core/config/chartintel.json` (`mode: shadow`, threshold 0 = vetoes only, which is what the walk-forward chose).
Env overrides: `CHARTINTEL_MODE`, `CHARTINTEL_THRESHOLD`.

## 3. Validation result: REJECTED

Full report: `qt/chartintel/results/REPORT.md` (phone version `report.html`, raw numbers `validation.json`).
Data: Alpaca SIP, 40 symbols at 5 minutes 2019-01 to 2026-12-04, 54 daily symbols from 2016, BTC/ETH/SOL hourly
from 2021, QQQ 1-minute 2016-2026. Out of sample 2021-01-01 to 2026-12-04, expanding walk-forward by year,
costs included, $10,000 per trade, one position per symbol for every system.

| System (1x costs) | Trades | Net $ | Mean R | PF | Sharpe | Max DD $ | Win rate | Trades/day |
|---|---|---|---|---|---|---|---|---|
| Original 16 strategies | 76,442 | -317,249 | -0.156 | 0.86 | -1.98 | -315,699 | 36.6% | 49.5 |
| 16 + AI confirmation | 32,035 | -117,904 | -0.161 | 0.88 | -1.26 | -115,127 | 35.3% | 20.7 |
| AI only (AI_chart) | 21,370 | -105,227 | -0.229 | 0.81 | -2.37 | -106,478 | 35.9% | 13.8 |
| 16 + AI_chart | 79,783 | -335,946 | -0.165 | 0.86 | -2.05 | -334,910 | 36.3% | 51.6 |
| AI-confirmed 16 + AI_chart | 39,431 | -160,070 | -0.187 | 0.87 | -1.63 | -156,653 | 35.0% | 25.5 |

* Confirmation layer: FAIL on every criterion. Mean R per trade got slightly worse (-0.156 to -0.161), it lost less
  money only because it took 58% fewer trades, and a random filter with the same acceptance rate did better
  (p = 0.98). Better in 3 of 6 years, not 4. Worse at 2x costs.
* AI_chart as its own strategy: FAIL (negative in all 6 years, PF 0.81).
* Probabilities: uncalibrated. Out-of-sample Brier 0.23206 vs 0.23203 for the base rate, so the live system shows
  "uncalibrated" and never a win probability.
* Frozen MNQ champion as a filter test (2,551 trades, 1m/5m/15m/1h/daily features, 2018-2026): mean R 0.074 to 0.107
  on 574 kept trades, but Sharpe fell 1.42 to 1.06, net halved, 4 of 9 years better, matched-random p = 0.07. Not an
  edge; the champion stays exactly as frozen.

Decision under the pre-registered rule: the AI layer adds no measurable, repeatable edge. It stays in SHADOW (logs
recommendations, changes nothing). Re-tuning the weights on these results would be curve fitting; any new idea needs
a new protocol and fresh forward data.

Side finding (not new, but confirmed on 2021-2026 data): the original 16 strategies lose money as a group out of
sample. Only E_trend_following (+0.48R), M_swing_rsi2 (+0.07R) and K_sector_rotation (+0.09R) were positive; every
intraday member was negative. This matches the Nov 27 and Dec 1 research verdicts.

## 4. How to use it (step by step)

1. Nothing to do for the default: the engine runs chart intelligence in shadow mode; see the Chart AI tab.
2. Turn it off completely: set `CHARTINTEL_MODE=off` in the engine's environment and redeploy.
3. Analyse a symbol with free Alpaca data from your computer:
   `PYTHONPATH=. python -m qt.chartintel analyze SPY` (needs `ALPACA_PAPER_API_KEY` / `ALPACA_PAPER_API_SECRET`).
4. Analyse raw IBKR bars (after IB Gateway paper is running, see `docs/IBKR_SETUP.md`):
   `IBKR_PORT=4002 PYTHONPATH=. python -m qt.chartintel analyze MNQ --source ibkr`. Live ports are refused.
5. Evaluate a trade idea: `PYTHONPATH=. python -m qt.chartintel evaluate SPY --side buy --stop 590.5`.
6. Optional screenshot reading (free, local): install Ollama, run `ollama pull llava`, set `"vision": {"backend": "ollama"}`
   in `qt/core/config/chartintel.json`, then `python -m qt.chartintel analyze SPY --image chart.png`.
7. Re-run the validation: download bars into a cache folder, then
   `PYTHONPATH=. python -m qt.chartintel validate --cache data/cache` and `python -m qt.chartintel report`.

Confirm or independent mode should only be switched on if a NEW pre-registered validation passes.

## 5. Tests

`python -m pytest -q`: 186 passed (161 existing, 25 new in `tests/test_chartintel.py`: causality of every feature
and of the timeframe alignment, BOS/CHoCH/FVG/candle detection, score symmetry and vetoes, calibration, hallucination
guard, coordinator invariants (AI cannot add size or bypass risk, duplicates, conflicts, max positions, prop rules),
vision sanitising, analyzer cache, IBKR bars and live-port refusal, live hook modes, dashboard API).

## 6. Not verified / limitations

* IBKR historical bars: code path tested with fakes only; needs a running IB Gateway (and IBKR data permissions).
* The live hook has not run during market hours yet (this branch is not deployed).
* Live gating covers the 5-minute stock path; daily and crypto signals are analysed in validation but not gated live.
* Vision is not validated and has no influence on decisions.
* Survivorship-biased fixed universe, estimated spreads, bar-level stop fills, signal-level (not capital-constrained)
  simulation for all systems alike.
