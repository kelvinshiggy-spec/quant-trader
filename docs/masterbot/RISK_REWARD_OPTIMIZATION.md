# Risk-to-reward optimisation (spec section 21)

Champion stop unchanged (2 noise bands); only the target moved. QQQ 1-minute proxy for MNQ, futures costs, 1 MNQ.
Selection rule: paired daily P&L difference vs the champion on 2016-22, Holm-corrected over all 42 challengers, plus
better on 2023-26, not worse drawdown, and both neighbours better. 2023-26 was examined before.

| Reward:risk | Trades | Win rate | Mean R | PF | Net $ | Max DD | 2016-22 net | 2023-26 net | 2016-22 diff t |
|---|---|---|---|---|---|---|---|---|---|
| 1:0.5 | 3,501 | 51.2% | +0.031 | 1.20 | $56,294 | -$5,886 | $36,058 | $20,507 | -2.12 |
| 1:0.75 | 3,070 | 46.2% | +0.045 | 1.27 | $70,296 | -$5,351 | $46,441 | $24,126 | +0.21 |
| 1:1 | 2,809 | 43.8% | +0.051 | 1.27 | $66,481 | -$5,392 | $43,122 | $23,630 | -0.85 |
| 1:1.25 | 2,671 | 42.2% | +0.057 | 1.30 | $68,751 | -$5,300 | $43,861 | $25,161 | -0.86 |
| **1:1.5 (champion)** | **2,562** | 41.7% | **+0.060** | **1.32** | **$71,459** | **-$5,058** | **$45,693** | **$26,037** | |
| 1:1.75 | 2,497 | 41.3% | +0.062 | 1.33 | $71,577 | -$5,096 | $46,726 | $25,122 | +0.50 |
| 1:2 | 2,463 | 41.1% | +0.063 | 1.34 | $71,053 | -$4,989 | $44,643 | $26,681 | -0.47 |
| 1:2.5 | 2,412 | 40.9% | +0.060 | 1.33 | $67,542 | -$4,844 | $40,936 | $26,877 | -2.17 |
| 1:3 | 2,390 | 40.7% | +0.063 | 1.34 | $68,793 | -$4,735 | $41,842 | $27,222 | -1.81 |
| 1:3.5 | 2,372 | 40.7% | +0.064 | 1.35 | $68,796 | -$4,697 | $42,077 | $26,990 | -1.83 |
| 1:4 | 2,360 | 40.7% | +0.064 | 1.35 | $68,621 | -$4,697 | $41,758 | $27,134 | -2.14 |
| 1:5 | 2,347 | 40.7% | +0.064 | 1.36 | $69,353 | -$4,726 | $42,657 | $26,966 | -1.57 |
| no target | 2,340 | 40.7% | +0.062 | 1.35 | $67,869 | -$4,697 | $41,694 | $26,447 | -2.05 |

Findings:
- From 1:1.25 to 1:5 the results form a **flat plateau**: net profit within 6% of the champion, no variant
  significantly better (all Holm p = 1). Targets beyond 1:2 are rarely reached; most trades exit on the band signal or
  at the close, which is why the curve is flat.
- 1:0.5 is clearly worse (takes winners too early). 1:0.75-1:1 lose 7-10% of profit.
- **Walk-forward R:R** (each year uses the R:R that was best on all prior years): picks 1.5-1.75 in most years, 0.75 in
  2025; result $67,540 vs champion $70,327 over the same years. Re-optimising R:R does not help.
- **Adaptive R:R** (changing R:R by regime) was not adopted: no regime gate passed, and regime-specific R:R would add
  parameters without validated evidence.

**Approved configuration: unchanged champion (1:1.5 equivalent).** ORB's validated config uses 3R with a 0.25 ATR
stop (chosen on 2016-22 together with its stop; 2R and 1.5R neighbours also pass).

Chart: `charts/noise_rr_curve.png`.
