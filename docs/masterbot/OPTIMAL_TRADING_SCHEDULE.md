# Optimal trading schedule (spec section 22)

Machine-readable version: `qt/masterbot/config/schedule.json` (the orchestrator refuses any strategy, instrument or
session that is not listed as validated and `active`).

| Time (ET) | What the master bot does | Mode |
|---|---|---|
| 18:00-09:30 (CME overnight, Asia, London) | monitor and log only; no validated strategy | off |
| 09:30-10:00 | build the noise band and opening range; log regime labels | no trades |
| 10:00, 10:30, ... 15:30 | Noise champion checks (Nasdaq-100 signal from QQQ 1-minute, MNQ orders) | **active (paper)** |
| 10:30-12:00 | ORB 60-min gap+VWAP breakout signals | shadow (virtual book only) |
| 15:59 | flatten everything (IBKR); Topstep profiles have no entries after 15:55 and are flat by 16:10 | active |
| after 16:20 | forward books update, daily report | |

In Pacific time (Kelvin): checks 7:00 AM-12:30 PM PT, flat 12:59 PM PT, daily update ~1:20 PM PT.

Monitored but inactive sessions (labels and shadow data only): NY premarket, open hour, morning, midday, afternoon,
close hour, London, Tokyo, CME overnight.

Promotion of anything else to `active` needs (1) a pass on genuinely unseen forward data from 2026-12-07 and
(2) Kelvin's approval. Live trading is disabled everywhere (`"live_trading": false`).
