# Optimization results (2026-12-02)
Order of work: (1) consolidate reports, (2) reproduce champion (exact, 0.0 difference), (3) failure Pareto
(FAILURE_ANALYSIS.md), (4) fix the biggest drivers: risk relative to max loss, deadline, funded cushion, (5) signal and
exits via nested walk-forward, (6) challenge and funded modes chosen separately on 2017–22, (7) instruments and account
sizes, (8) stress and bootstrap, (9) paper forward test running (the only unseen data).

## Signal / exit switches (Sharpe at 1 MNQ, net; 2017–22 / 2023–26)
Champion 1.31 / 1.44. FOMC skip 1.41 / 1.37; CPI+payroll skip 1.19 / 1.09; quiet-regime skip 1.18 / 0.98;
extreme-regime skip 1.14 / 1.48; gap > 1% skip 0.97 / 1.18; 20-day trend alignment 1.18 / 1.74 (half the days);
Nasdaq-vs-S&P strength 1.26 / 1.51; breakout strength 1.25 / 1.25; no entries before 10:30 1.23 / 1.25;
none after 14:00 1.01 / 1.27; long only 1.04 / 0.91; short only 0.85 / 1.09; break-even stop 1.31 / 1.22; trailing stop
1.39 / 1.31; 15:00 time exit 0.99 / 1.25; 2-width target 1.27 / 1.34; 1.5-width stop 1.31 / 1.47.
Walk-forward picks: FOMC skip in 2019–22, nothing in 2023–25, trend alignment in 2026. Out of sample 2019–26:
Sharpe 1.44 vs 1.36, net $29.4k vs $29.5k. Not a credible improvement.

## Risk layer (chosen on 2017–22, scale-free f = daily sigma / max loss)
Pass rate rises as f falls, but time to pass and fees rise too. DEV choice: 150K, f 0.15 (= 1 MNQ today), funded
cushion = 1x max loss. Funded cushion is the biggest single fix: 120-day survival 16% with no cushion, 77% with it (DEV).
Smaller f after funding lowers payouts more than it raises survival.
Rejected: 50K (1 MNQ = 0.32 f today), adaptive sizing (earlier run), DLL (no effect), MES/MGC.
