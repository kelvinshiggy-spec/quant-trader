# Combined system: Noise champion + ORB (Track C, spec sections 8 and 14)

## Rules (as the master bot's orchestrator applies them, `qt/masterbot/orchestrator.py`)

1. Data integrity check (stale data, gaps, spread) -> no trade if it fails.
2. Regime label (logged; no regime gate passed validation, so none blocks trades).
3. Noise scan, then ORB scan.
4. Central risk manager validates every order (`qt/masterbot/risk_manager.py`).
5. Noise has priority on the same instrument group. ORB may enter only while Noise is flat. If Noise enters while an
   ORB trade is open, the ORB trade is closed at that bar's open (costs paid).
6. When both agree (confluence), the event is logged; **no extra size**.
7. One position per instrument group; no opposite positions; no duplicates.
8. No signal -> no trade. ORB stays in shadow mode (virtual) until it is validated forward and Kelvin approves.

## Backtest (QQQ proxy for MNQ, 1 MNQ, futures costs, 2016-01-04 to 2026-12-04)

| | A: Noise alone | C: combined | B: ORB alone |
|---|---|---|---|
| Trades | 2,562 | 3,303 (ORB kept 741 of 1,196; 329 cut short by a Noise entry) | 1,196 |
| Win rate | 41.7% | 44.5% | 46.1% |
| Mean net R | +0.060 (t 4.81) | +0.050 (t 4.05) | +0.139 (t 3.63) |
| PF | 1.32 | 1.26 | 1.36 |
| Net $ | $71,459 | $74,816 | $45,801 |
| Max DD | -$5,058 | -$6,554 | -$3,572 |
| 2016-22 net / max DD | $45,693 / -$5,058 | $52,150 / -$6,554 | $38,165 / -$3,361 |
| 2023-26 net / max DD | $26,037 / -$3,795 | $22,670 / -$5,323 | $7,369 / -$3,572 |
| Daily Sharpe | 1.45 | 1.39 | 1.24 |
| 1-year bootstrap median / 5th pct | $6,313 / $474 | $6,622 / $325 | $4,054 / -$750 |
| Monte Carlo max DD 95th pct | -$9,069 | -$9,955 | -$7,233 |

Adding ORB raises total profit by 5% over 11 years but **lowers profit and raises drawdown on 2023-26**, lowers the
Sharpe ratio and raises the worst drawdown by 30%. On Topstep the combined system passes about as often but survives
funded much less (50K: 37% vs 73% at 120 days).

## Verdict

The combined system is **not better** than the champion alone. The master bot runs the champion as the only active
strategy; ORB runs in shadow and both are tracked in separate virtual books from 2026-12-07 (forward test) so the
question can be answered on genuinely unseen data. Files: `data/mb/tracks.json`, `trades_C_combined.csv`.
