# Market regime analysis (spec section 7)

Regime engine: `qt/masterbot/regime.py`. Every label is computed from data known before the session opens (prior
closes, prior ranges, overnight and pre-market prints, a fixed economic calendar for FOMC/CPI/NFP), so it can be used
live without look-ahead. It labels; it never changes strategy rules by itself (no self-modification).

| Label | Definition (exact rules in the module docstring) |
|---|---|
| Trend | bull: prior close > SMA20 > SMA50; bear: prior close < SMA20 < SMA50; sideways otherwise |
| Structure | trending if the 20-day efficiency ratio >= 0.30, ranging below |
| Volatility | low / mid / high tercile of 20-day realised volatility within its past year |
| Gap | abs(open / prior close - 1): small < 0.25%, medium < 1%, large >= 1% |
| Opening momentum | strong if the first-30-minute move exceeds the noise band at 10:00 (known at the champion's first check) |
| Consolidation | prior day inside day or range < 0.7x its 20-day average |
| Breakout day | prior day range > 1.5x average |
| Reversal day | prior day made a new high and closed in its bottom third, or a new low and closed in its top third |
| Abnormal | gap >= 2% or prior range > 2.5x average |
| Event | FOMC, CPI, NFP dates (`qt/core/config/econ_calendar.json`) |

## Which strategy each regime favours (mean net R per trade; 2016-22 / 2023-26)

| Regime | Noise | ORB |
|---|---|---|
| Bull | +0.039 / +0.059 | +0.083 / +0.108 |
| Bear | +0.038 / +0.109 | +0.221 / -0.007 |
| Sideways | +0.087 / +0.052 | +0.266 / +0.086 |
| Trending structure | +0.036 / +0.059 | +0.142 / +0.174 |
| Ranging structure | +0.069 / +0.069 | +0.181 / +0.039 |
| High vol | +0.080 / +0.068 | +0.262 / +0.057 |
| Mid vol | +0.061 / +0.019 | +0.174 / -0.007 |
| Low vol | +0.052 / +0.086 | +0.106 / +0.138 |
| Large gap | +0.117 / +0.091 | +0.281 / +0.109 |
| Medium gap | +0.089 / +0.078 | +0.251 / +0.213 |
| Small gap | -0.004 / +0.043 | +0.014 / -0.105 |
| Breakout day | +0.040 / -0.060 | +0.229 / -0.100 |
| Abnormal day | +0.004 / +0.009 | +0.254 / +0.377 (62 trades) |
| Event day | +0.047 / +0.171 | +0.473 / +0.060 |
| Strong opening momentum | +0.068 / +0.083 | +0.159 / +0.146 |

What is consistent in both periods:
- Both strategies make most of their money on **medium and large gap days** and little or nothing on small-gap days.
- The champion is positive in every trend and volatility regime in both periods: there is no regime where it should
  be switched off. ORB's sign flips in several regimes between the periods (bear, mid vol, breakout days).
- No regime is a reliable reason to switch from Noise to ORB.

## Regime gates tested as champion challengers (all failed)

Skip FOMC, skip CPI/NFP, skip abnormal days, skip breakout days, skip small-gap days, trend-aligned only: none passed
the Holm-corrected paired test on 2016-22; skipping small-gap days and CPI/NFP days lost money on 2023-26.

## Stand-aside logic in the master bot

The bot stands aside when: data integrity fails; outside the validated session (NY cash 10:00-15:59 ET for the
champion); the risk manager blocks (daily/weekly loss, loss streak, volatility percentile, spread/slippage); or no
signal qualifies. On scheduled event minutes it caps size at 50% of the firm's maximum (Topstep bans max size into
scheduled news). Regime labels are logged with every decision for forward review.
