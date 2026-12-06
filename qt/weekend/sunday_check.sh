#!/bin/bash
# Waits until the CME reopens (Sunday 2026-12-06 15:20 PT), then re-runs the IBKR historical diagnosis and, if bars
# come back, a small read-only MNQ + QQQ download (clientId 41/43; the live bot keeps clientId 17). Then exits.
cd ~/quant-trader
target=$(date -j -f "%Y-%m-%d %H:%M" "2026-12-06 15:20" +%s)
while [ "$(date +%s)" -lt "$target" ]; do sleep 60; done
.venv/bin/python -m qt.weekend.diag 240 > data-local/weekend/logs/diag_sunday.log 2>&1
if grep -qE "bars .* -> [1-9]" data-local/weekend/logs/diag_sunday.log; then
  .venv/bin/python -m qt.weekend.ibkr_fetch MNQ QQQ > data-local/weekend/logs/ibkr_fetch_sunday.log 2>&1
fi
grep -E " (bars|head|snapshot) |ERR [0-9]+ (162|10089|10167|354|10197)" data-local/weekend/logs/diag_sunday.log | head -40
