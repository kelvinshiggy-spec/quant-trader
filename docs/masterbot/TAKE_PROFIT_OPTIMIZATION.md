# Take-profit optimisation (spec section 21)

Same data, costs and selection rule as `RISK_REWARD_OPTIMIZATION.md`. Targets are set before entry.

| Exit method | Trades | Mean R | PF | Net $ | Max DD | 2016-22 net | 2023-26 net | 2016-22 diff t |
|---|---|---|---|---|---|---|---|---|
| **Champion: 3 bands (1.5R) + band signal exit + close** | 2,562 | +0.060 | 1.32 | $71,459 | -$5,058 | $45,693 | $26,037 | |
| Fixed R:R 1:0.5 ... 1:5 | see `RISK_REWARD_OPTIMIZATION.md` | | | | | | | best +0.50 (1:1.75) |
| No target (signal/close only) | 2,340 | +0.062 | 1.35 | $67,869 | -$4,697 | $41,694 | $26,447 | -2.05 |
| 50% partial at 1R, rest to break-even | 2,586 | +0.057 | 1.31 | $67,994 | -$5,400 | $43,131 | $25,134 | -1.09 |
| Trailing 1R / 1.5R / 2R | 2,677 / 2,578 / 2,564 | +0.055 / +0.060 / +0.060 | | $70,099 / $71,953 / $70,969 | | | | +0.63 / +0.67 / -0.44 |
| Break-even after 0.5R / 1R | 2,753 / 2,586 | +0.052 / +0.061 | | $65,248 / $73,151 | | | | -0.21 / +1.95 |
| Time exit 14:00 ET | 2,057 | +0.059 | 1.28 | $46,640 | -$4,650 | $29,510 | $17,401 | -2.08 |
| Time exit 15:00 ET | 2,321 | +0.055 | 1.25 | $48,808 | -$4,148 | $30,482 | $18,598 | -2.51 |
| End of session (15:59) | champion | | | | | | | |

Where the money comes from (champion exit mix, 2016-26): target 245 trades, +1.49R average, +$132,885; close 784
trades +0.28R, +$122,935; band signal exits 1,410 trades -0.22R, -$139,201; stops 123 trades -1.01R, -$45,159.
**Letting winners run to the close is essential**: time exits at 14:00/15:00 cut a third of the profit.

Approved: **unchanged champion exits.** No partials, no trailing, no time exit.
