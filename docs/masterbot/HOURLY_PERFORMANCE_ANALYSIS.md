# Hourly and day-of-week performance (spec section 22; descriptive only, no hour was selected from these tables)

Frozen champion, QQQ 1-minute proxy for MNQ, 2016-01-04 to 2026-12-04, mean net R per trade by entry hour (ET).

| Entry hour (ET) | 10:00 | 11:00 | 12:00 | 13:00 | 14:00 | 15:00 |
|---|---|---|---|---|---|---|
| Trades | 984 | 477 | 336 | 260 | 264 | 241 |
| Mean net R | +0.094 | +0.069 | +0.026 | +0.018 | -0.006 | +0.066 |
| t | 3.69 | 2.48 | | | | |

| Weekday | Mon | Tue | Wed | Thu | Fri |
|---|---|---|---|---|---|
| Trades | 464 | 516 | 517 | 545 | 520 |
| Mean net R | +0.038 | +0.072 | +0.053 | +0.043 | +0.092 |

- Trades entered at the first check (10:00) earn half of all profit (+$35,855 of $71,459), consistent with the morning-trend finding in
  the session study. 14:00 entries are flat.
- Every weekday is positive; Friday best, Monday weakest. Differences are within noise (no weekday t-test survives
  correction), so no weekday filter.
- Restricting the champion to morning checks only or afternoon checks only was tested as a challenger: both lost on
  2016-22 and 2023-26 (morning-only -$10.35/day vs champion on 2023-26). The afternoon checks catch late trends that
  pay for themselves.

ORB by range length (median over all grid cells, 2016-22): 5 min worst, 45-60 min best, for QQQ and SPY alike (see
`ORB_RETEST.md`).

Charts: `charts/champion_by_entry_hour.png`, `charts/champion_by_weekday.png`.
