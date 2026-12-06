# Global trading session backtest (spec section 22)

Research only. Code `qt/masterbot/sessions.py`. Predefined windows only (no hourly search), DST handled with
`zoneinfo` for every session's own time zone:

| Session | Local window | | Session | Local window |
|---|---|---|---|---|
| sydney | 07:00-16:00 Australia/Sydney | | london_ny_overlap | 08:00-11:30 New York |
| tokyo | 09:00-15:00 Asia/Tokyo | | ny_premarket | 04:00-09:30 New York |
| asian_utc | 00:00-09:00 UTC | | ny_open_hour | 09:30-10:30 |
| hong_kong | 09:30-16:00 Asia/Hong_Kong | | ny_morning | 09:30-12:00 |
| frankfurt_preopen | 08:00-09:00 Europe/Berlin | | ny_midday | 12:00-14:00 |
| london_open | 08:00-09:00 Europe/London | | ny_afternoon | 14:00-16:00 |
| london | 08:00-16:30 Europe/London | | ny_close_hour | 15:00-16:00 |
| asia_london_overlap | 07:00-09:00 Europe/London | | ny_rth_full | 09:30-16:00 (frozen champion's session) |
| cme_overnight | 18:00-09:30 New York | | cme_full_topstep | 18:00-16:10 New York (Topstep hours) |

Strategies per session: (a) the champion's Noise rules anchored at the session open (band from the prior 14 sessions
of the same window; the frozen NY champion is untouched and is the `ny_rth_full` QQQ row), and (b) ORB 5/10/15/20/30/
45/60 minutes from the session open, break or retest, filter none / gap direction / VWAP, stop range opposite, target
1R / 2R / session end. For 24-hour markets the "gap" is the move since the same session's prior close (a
session-to-session move, not an exchange gap); only US cash ETFs have real exchange gaps.

Same rules as the rest of the study: 2016-22 selects (BH over all cells), 2023-26 (examined before) only reports.

## Data (labels)

| Run | Instruments | Data | Cells |
|---|---|---|---|
| Cloud | QQQ, SPY (NY sub-sessions); BTC, ETH, SOL (all sessions, 2021+) | Alpaca 1-minute (ETF proxy / crypto spot) | 8,348 |
| Mac (Remote Control, data cannot be copied to the cloud) | NSXUSD (Nasdaq-100 CFD), SPXUSD, XAUUSD, WTIUSD, EURUSD, GBPUSD, USDJPY (HistData 2016/17-2026, 5-minute); BTC, ETH, SOL (Binance 5-minute) | CFD / spot FX / crypto spot | 22,140 |

No CME futures intraday data was available for free; Topstep can only trade the futures equivalents.

## Results

**Passed 2016-22 (BH q < 0.05, 2x costs, neighbours): 20 cells, all Nasdaq-100 CFD ORB. 0 in the cloud run.**

| Nasdaq-100 CFD ORB cell | 2016-22 mean R (t) | 2023-26 mean R (t) |
|---|---|---|
| ny_rth_full, 60-min break, no filter, to close | +0.243 (4.90) | +0.142 (2.55) |
| ny_morning, 60-min break, to close | +0.205 (5.33) | +0.076 (1.79) |
| ny_rth_full, 60-min break, 2R | +0.155 (4.79) | +0.087 (2.17) |
| ny_morning, 60-min break, 1R | +0.103 (4.55) | +0.069 (2.42) |
| hong_kong, 60-min break in gap direction, 2R | +0.141 (4.14) | +0.114 (2.73) |
| tokyo, 60-min gap break, 1R / close / 2R | +0.123 / +0.185 / +0.147 (4.2-4.5) | +0.036 / +0.024 / +0.039 (0.5-1.1) |
| tokyo, 20-min gap break, 2R / close | +0.168 / +0.242 | -0.012 / +0.015 |
| ny_close_hour, 5-min gap break, close | +0.200 (4.03) | +0.006 (0.12) |

19 of 20 stay positive on 2023-26, but only the New York 60-minute cells and one Hong Kong cell stay clearly positive.

Everything else:
- **Noise rules outside New York lose** on every instrument and session (e.g. Sydney/Tokyo/Hong Kong on FX -0.2 to
  -0.3R per trade; crypto -0.1 to -0.6R). On QQQ only `ny_rth_full` (the champion) is significant; the NY sub-windows
  are weaker pieces of it (morning +0.033R t 1.6, open hour +0.038R).
- **ORB median per session is negative everywhere** (Mac: best ny_morning -0.105R, worst Sydney -0.324R); only 1.5-12%
  of cells per session are positive on 2016-22.
- ETH, SOL, EURUSD, GBPUSD: essentially no positive cell in any session. Gold, oil, S&P CFD, USDJPY, BTC: some positive
  cells, none significant (best t < 2.9).

## Interpretation

The only edge across 24 hours is the **Nasdaq-100 trending after its first hour** (60-minute ORB), strongest in the New
York session, where it overlaps the champion (same direction 94% of the time on QQQ). Asian-session Nasdaq ORB cells
pass 2016-22 but fade on 2023-26 (Tokyo) or rest on one cell (Hong Kong). **New York is the most profitable session;
this was tested, not assumed.**

Heatmaps: `charts/heat_noise_sessions_cloud_dev.png`, `_conf.png`, `charts/heat_orb_best_sessions_cloud_dev.png`,
`_conf.png`, `charts/heat_orb_nsx_mac.png`. Data: `data/mb/sessions_cloud.csv`, `sessions_cloud_digest.json`,
`sessions_mac_passers.csv`, `sessions_mac_orb_best.csv`, `sessions_mac_notes.md` (full Mac digest stays on the Mac).
