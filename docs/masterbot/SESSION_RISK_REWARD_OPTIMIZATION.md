# Session risk-to-reward optimisation (spec section 22)

Targets tested per session for ORB: 1R, 2R, session end (stop = range opposite side). Median mean net R over the ORB
cells of each session, 2016-22 / 2023-26.

## QQQ (MNQ proxy), cloud run

| Session | 1R | 2R | Session end |
|---|---|---|---|
| ny_open_hour | -0.023 / -0.006 | -0.022 / -0.008 | -0.024 / -0.001 |
| ny_morning | -0.003 / +0.027 | +0.007 / +0.038 | +0.008 / +0.041 |
| ny_midday | -0.038 / -0.023 | -0.040 / -0.027 | -0.031 / -0.015 |
| ny_afternoon | -0.026 / -0.019 | -0.045 / -0.016 | -0.011 / -0.014 |
| ny_close_hour | -0.049 / -0.032 | -0.043 / -0.023 | -0.023 / -0.016 |
| ny_rth_full | -0.013 / +0.026 | +0.011 / +0.040 | +0.015 / +0.049 |
| ny_premarket | -0.190 / -0.234 | -0.248 / -0.371 | -0.561 / -0.681 |

SPY is negative or zero in every session and target.

## Nasdaq-100 CFD (Mac run, passing cells)

In the New York 60-minute cells, holding to the session end beats 2R, which beats 1R on 2016-22 (+0.243 / +0.155 /
+0.099R); on 2023-26 the ranking holds (+0.142 / +0.087 / +0.077). In Tokyo the 1R target holds up best on 2023-26.

## Conclusion

- Where an ORB edge exists it is a trend effect: **wider targets or the session close** work best; 1R is worst.
- The champion's own R:R is already on its plateau (`RISK_REWARD_OPTIMIZATION.md`); no session-specific R:R was
  validated, so the master bot uses one R:R per strategy, not per session.
- Premarket ORB loses heavily at every target (thin pre-market liquidity, wide ranges).
