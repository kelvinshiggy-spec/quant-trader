# Fast-lane result (2026-12-02, ~04:15 UTC)

Protocol: `PROTOCOL.md` (written before results). SPY/QQQ 1-minute SIP 2016-2026, measured costs, next-bar fills, flat at close.
Net = after costs, per traded day, 1x notional. Holm over 6 tests.

| Strategy | 2017-23 net bps/day (t) | PF | yrs + | 2024-26 net bps (t) | 2017-26 yrs + | 2x costs (17-23 / 24-26) | Verdict |
|---|---|---|---|---|---|---|---|
| Noise area, QQQ | **+6.8 (3.0), Holm p 0.009** | 1.33 | 5/7 | **+7.1 (1.9)** | **8/10** | +4.1 / +6.0 | **INCONCLUSIVE** (only the prop check failed, see below) |
| Noise area, SPY | +4.7 (2.6), Holm p 0.02 | 1.29 | 4/7 | +1.4 (0.6) | 7/10 | +3.3 / +0.7 | FAIL (years, recent weak) |
| Late-day momentum (Baltussen), QQQ | +0.6 (0.6) | 1.05 | 4/7 | -3.1 (-3.1) | | | FAIL |
| Late-day momentum (Baltussen), SPY | +0.8 (0.9) | 1.08 | 3/7 | -2.6 (-3.3) | | | FAIL |
| Intraday momentum (Gao), QQQ | -1.7 | 0.86 | 2/7 | -0.9 | | | FAIL |
| Intraday momentum (Gao), SPY | -1.2 | 0.89 | 2/7 | -0.8 | | | FAIL |

QQQ noise area by year (sum of daily net bps at 1x, i.e. % x100): 2017 -76, 2018 +2848, 2019 -104, 2020 +563, 2021 +680,
2022 +1661, 2023 +1519, 2024 +1017, 2025 +1033, 2026 (to Dec 1) +898. About +10%/yr unlevered in each of the last 3 years.
1.6 trades per traded day, trades on ~60% of days, win rate 44% (winners larger than losers).

## Prop replay (MNQ micros, $1.24/RT added, intraday unrealised drawdown counted; challenge started on every day)
Pre-registered sizing (1 daily sigma = 10% of the $2,000 drawdown) is too small to reach $3,000 in 60 days: pass 6% / 0%
(mostly timeouts), so check 5 fails as written. Sizing sensitivity, added after seeing that (strategy rules unchanged):
| QQQ noise, 50K | 2017-23 pass | random baseline | 2024-26 pass | random baseline |
|---|---|---|---|---|
| Topstep-style ($1k daily loss, 50% consistency), 20% sizing | 29% | 18% | 29% | 11% |
| Topstep-style, 30% sizing | 30% | 22% | 26% | 14% |
| No daily loss limit, 20% sizing | 35% | 22% | 49% | 21% |
| No daily loss limit, 30% sizing | 40% | 23% | 46% | 25% |
Beats random by 8-28 points in both periods, but most attempts still fail: expect roughly 1 pass in 3 attempts.
Rule sets are from secondary sources; verify on each firm's site before buying anything.
