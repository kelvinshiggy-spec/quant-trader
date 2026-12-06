# MASTER STATUS (2026-12-06)

| Item | State |
|---|---|
| Live trading | **OFF** everywhere (`schedule.json: live_trading false`) |
| Purchases | none (no data, no subscription, no Topstep product) |
| Primary strategy | Noise Area champion, frozen 2026-12-02, unchanged; paper on IBKR (MNQ, Mac) and Alpaca (QQQ, cloud) |
| Secondary strategy | ORB 60-min gap+VWAP breakout on QQQ/MNQ, frozen 2026-12-06; **shadow only** (passed 2016-22, not significant on 2023-26) |
| Personal broker / data | IBKR paper DUR417331 via IB Gateway on Kelvin's Mac; signal data Alpaca QQQ 1-minute (free); CME data not subscribed |
| Prop firm | Topstep only (Lucid and all others dropped). Best plan: 50K, 1 MNQ. Gate: **NO-GO** until forward evidence |
| Genuinely unseen data | from Monday 2026-12-07 (forward books) |
| Branch / PR | `claude/project-thread-uhzyqw` (builds on PR #6 Topstep and PR #7 ICT/ORB lab) |

## What was built (code in `qt/masterbot/`)

| Module | Purpose |
|---|---|
| `engine.py`, `research.py`, `data.py` | one numba engine for Noise and ORB (reproduces the champion exactly), costs, statistics, session matrices |
| `PROTOCOL.md` | pre-registered tests and promotion rules (written before results) |
| `track_a.py`, `challengers.py` | champion retest, 42 challengers, MFE/MAE |
| `orb_study.py`, `orb_stage2.py` | 78,400-cell ORB grid, BH, neighbours, 2x costs, random benchmark |
| `sessions.py`, `mac_export.py` | global sessions (cloud + Kelvin's Mac) |
| `regime.py` | regime labels (no look-ahead; live version `label_now`) |
| `topstep_sim.py`, `topstep_study.py` | Combine + XFA simulator, sizing grid, bootstrap, random benchmark |
| `tracks.py` | Tracks A/B/C, Monte Carlo, block bootstrap, personal accounts, income goals |
| `risk_manager.py`, `config/risk.json` | central risk manager (all section-13 protections) |
| `orchestrator.py`, `config/schedule.json` | execution hierarchy, validated combos only, ORB shadow |
| `forward.py` | forward virtual books (Noise, ORB shadow, combined, Topstep 50K/100K/150K, personal $50k) |
| `ibkr_verify.py` | IBKR paper verification (Mac) |
| `charts.py` | equity/drawdown, heatmaps, hour/weekday, R:R charts |
| dashboard | new **Master bot** tab + `/api/masterbot`; `LOCAL_BOTS=...,master` starts the forward books locally |
| tests | `tests/test_masterbot.py` 23 tests pass |

## Reports (`docs/masterbot/`, copy in project files `quant-trader/masterbot-2026-12-06/`)

Section 19: MASTER_STATUS, NOISE_CHAMPION_RETEST, ORB_RETEST, STRATEGY_COMPARISON, COMBINED_SYSTEM_REPORT,
IBKR_DATA_VALIDATION, TOPSTEP_VALIDATION, TOPSTEP_ACCOUNT_COMPARISON, TOPSTEP_AUTOMATION_INTEGRATION,
PERSONAL_ACCOUNT_ANALYSIS, RISK_MANAGEMENT_REPORT, PAPER_TRADING_REPORT, MARKET_REGIME_ANALYSIS, **FINAL_RECOMMENDATION**.
Section 21: RISK_REWARD_OPTIMIZATION, STOP_LOSS_OPTIMIZATION, TAKE_PROFIT_OPTIMIZATION, POSITION_SIZING_ANALYSIS,
TOPSTEP_RISK_OPTIMIZATION, MFE_MAE_ANALYSIS. Section 22: GLOBAL_SESSION_BACKTEST, SESSION_STRATEGY_COMPARISON,
HOURLY_PERFORMANCE_ANALYSIS, SESSION_RISK_REWARD_OPTIMIZATION, MULTI_SESSION_PORTFOLIO, TOPSTEP_SESSION_OPTIMIZATION,
OPTIMAL_TRADING_SCHEDULE. Charts in `charts/`. Data (CSV/JSON/trade logs) in `data/` of the project-files copy.

## Backup of the frozen champion

`quant-trader/masterbot-2026-12-06/frozen_champion_backup/` in project files: `champion.py`, `runner.py`,
`FINAL_BOT_CONFIG.json`, `forward_baseline.json`, the 2016-2026 trade log, `SHA256SUMS.txt`, source commit.
`champion.py` sha256 `24b597a9...68bdc9d4` (unchanged by this work).

## Archive of other strategies

Research-only / archived (not part of the master bot): all Alpaca swing, day-trading, crypto, options and
scalping sleeves; ICT/ICC/SMC/order-flow (PR #7: 0 pass), astrology (PR #4), chart-intelligence layer (shadow), CRT/FVG,
multi-market FX/gold/crypto scanners, Lucid simulations (PR #5). Their code stays in the repo for reference.

Still running on the cloud VM (Alpaca paper only, no real money) until a redeploy, which this session cannot do (no
Google Cloud credentials): the strategies in `OVERRIDE_STRATEGIES`, the options paper book and the day-trading BG5/IBS
sleeves. To leave only the NOISE sleeve running, redeploy (from a branch that merges the latest deployed release) with
`OVERRIDE_STRATEGIES= OPTIONS_PAPER_ORDERS=false DAYTRADE_BG5=false DAYTRADE_IBS=false`, keeping
`DAYTRADE_ORDERS=true DAYTRADE_NOISE=true` for the NOISE sleeve. Kelvin's go-ahead and cloud credentials are needed.

## Next dates

- Sun Dec 6 after 3 PM PT: IBKR paper order place/cancel test on the Mac.
- Mon Dec 7: first genuinely unseen session; forward books start.
- 25 / 50 / 100 forward trades: pre-registered reviews; Topstep decision only after that.
