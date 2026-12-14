# Prop firm comparison (2026-12-02)

Research only: compares Topstep, Lucid and FundedNext Futures at 50K/100K/150K for the FROZEN Improved Noise Area
champion. No signals recomputed, no orders, no network.

- `daily.py`  rebuilds per-day P&L (1 MNQ, worst/best intraday path) from the saved champion trade log and rescales it
  to today's volatility (same normalisation as `qt/master/validate.py`).
- `firms.py`  plan rules as data, each tagged official / third-party / assumption (pages read 2026-12-02).
- `engine.py` generic challenge + funded replay (numba).
- `run.py`    all plans, 2017-26 starts, 2023-26 subset, random-direction baseline, 2x costs, block bootstrap.
  Writes `data/propcmp/results.json|csv` (copied to /mnt/project-files/quant-trader/propcmp-2026-12-02/).

Run: `PYTHONPATH=. python qt/propcmp/run.py` (needs the trade log in the project files folder).
Reproduction check: Topstep 150K gives 65% pass / 106 median days vs 60% / 107 in the master run (minute data).
