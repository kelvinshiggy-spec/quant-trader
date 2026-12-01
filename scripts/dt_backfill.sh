#!/bin/bash
# full-history backfill for the day-trading scanner (2024-01 onward)
set -e
cd "$(dirname "$0")/.."
python scripts/dt_fetch_daily.py 2023-11-01T00:00:00Z
python qt/daytrade/scan_fetch.py 740
python qt/daytrade/picks.py
echo BACKFILL_DONE
