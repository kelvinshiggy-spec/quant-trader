# Stop-loss optimisation (spec section 21)

All stops are set before entry and never widened after entry (the engine has no stop-widening path; the risk manager
rejects any order change that increases risk). Same data, costs and selection rule as `RISK_REWARD_OPTIMIZATION.md`.

## Noise champion

| Stop method | Trades | Mean R | PF | Net $ | Max DD | 2016-22 net | 2023-26 net | 2016-22 diff t vs champion |
|---|---|---|---|---|---|---|---|---|
| 1.0 band | 2,696 | +0.108 | 1.34 | $73,281 | -$4,443 | $46,761 | $26,733 | +0.32 |
| 1.5 bands | 2,586 | +0.076 | 1.33 | $71,806 | -$4,966 | $45,429 | $26,731 | -0.16 |
| **2.0 bands (champion)** | **2,562** | **+0.060** | **1.32** | **$71,459** | **-$5,058** | **$45,693** | **$26,037** | |
| 2.5 bands | 2,555 | +0.050 | 1.33 | $73,342 | -$5,440 | $46,265 | $27,347 | +0.39 |
| 3.0 bands | 2,549 | +0.040 | 1.32 | $71,650 | -$5,821 | $44,813 | $27,107 | -0.49 |
| 0.25 ATR (volatility-adjusted) | 2,694 | +0.121 | 1.35 | $75,990 | -$4,615 | $47,902 | $28,468 | +0.73 |
| 0.5 ATR | 2,566 | +0.060 | 1.32 | $70,564 | -$5,588 | $44,623 | $26,212 | -0.68 |
| fixed 0.25% of price | 2,974 | +0.184 | 1.36 | $74,112 | -$3,755 | $45,887 | $28,424 | +0.03 |
| fixed 0.50% of price | 2,639 | +0.107 | 1.35 | $76,214 | -$4,046 | $48,675 | $27,742 | +0.72 |
| no stop (band exit and close only) | 2,546 | | 1.33 | $72,163 | -$5,857 | $45,123 | $27,311 | -0.30 |
| break-even after +0.5R | 2,753 | +0.052 | 1.31 | $65,248 | -$5,746 | $45,222 | $20,297 | -0.21 |
| break-even after +1R | 2,586 | +0.061 | 1.34 | $73,151 | -$5,091 | $47,138 | $26,284 | +1.95 |
| trail 1R / 1.5R / 2R | 2,677 / 2,578 / 2,564 | +0.055 / +0.060 / +0.060 | 1.32 / 1.33 / 1.32 | $70,099 / $71,953 / $70,969 | | | | +0.63 / +0.67 / -0.44 |

Findings:
- **The stop barely matters for profit:** 95% of champion trades exit on the band signal, the target or the close;
  only 4.8% hit the stop. Every stop variant lands within -9% to +7% of the champion's profit; none is significant
  (all Holm p = 1).
- Tighter stops (1 band, 0.25 ATR, 0.25%) raise "mean R" only because R becomes smaller; dollars barely change.
- Break-even at +1R is the closest call (t 1.95 before correction) but fails Holm correction and is flat on 2023-26.
- Tighter fixed-percentage stops lower the maximum drawdown (-$3,755 for 0.25%) without hurting profit on these data.
  Not promoted (not significant), but it is the first candidate for a forward shadow comparison if Kelvin wants one.

**Approved: unchanged champion stop (2 bands).** Stop methods for ORB (range opposite, range middle, 0.25/0.5 ATR)
are in `ORB_RETEST.md`; the validated ORB uses 0.25 ATR.
