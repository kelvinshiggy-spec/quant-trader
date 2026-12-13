#!/bin/bash
# Topstep Practice: one-click start (double-click in Finder).
# 1) checks the code is the Dec 13 update (Monday_Update.command installs it), 2) replays your real MNQ trades, 3) waits for the market (3 PM PT),
# 4) runs the safety self-test on PRACTICE, 5) if it passes: opens the status page and starts the bot on PRACTICE.
# The paid Combine is never traded by this script. Real money: impossible from here.

PY="$HOME/quant-trader/.venv/bin/python"
DIR="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
OUT="$HOME/Downloads/topstep_results.txt"

say() { printf "\n\033[1m%s\033[0m\n" "$*"; }
big() { printf "\n\033[1;7m  %s  \033[0m\n\n" "$*"; }

cd "$DIR" 2>/dev/null || { big "FAIL: folder not found: $DIR"; read -r -p "Press Enter to close"; exit 1; }
[ -x "$PY" ] || { big "FAIL: Python not found at $PY"; read -r -p "Press Enter to close"; exit 1; }
: > "$OUT"

say "Step 1 of 4: checking the installed code"
echo "code version: $(cat VERSION 2>/dev/null || echo 'unknown (run Monday_Update.command first)')"
grep -q "_resync" qt/topstep/runner.py || { big "OLD CODE: run Monday_Update.command first."; read -r -p "Press Enter to close"; exit 1; }

say "Step 2 of 4: replaying your real MNQ trades through the 50K Combine rules"
"$PY" -m qt.topstep replay 2>&1 | tee -a "$OUT"

if [ -f data-local/topstep/KILL ]; then
  big "STOPPED: the kill switch is ON. Tell Claude before doing anything else."
  read -r -p "Press Enter to close"; exit 1
fi

# --- wait for CME: Sun 3 PM PT to Fri 2:10 PM PT, closed 2:10-3:00 PM PT each day
while true; do
  dow=$(TZ=America/Los_Angeles date +%u); hm=$(TZ=America/Los_Angeles date +%H%M)
  open=1
  [ "$dow" = 6 ] && open=0
  [ "$dow" = 7 ] && [ "$hm" -lt 1502 ] && open=0
  [ "$dow" = 5 ] && [ "$hm" -ge 1410 ] && open=0
  [ "$dow" -lt 5 ] && [ "$hm" -ge 1410 ] && [ "$hm" -lt 1502 ] && open=0
  [ "$open" = 1 ] && break
  if [ "$dow" = 6 ] || { [ "$dow" = 5 ] && [ "$hm" -ge 1410 ]; }; then
    big "Market closed for the weekend. Double-click this file again on Sunday after 3 PM Pacific."
    read -r -p "Press Enter to close"; exit 0
  fi
  printf "\rMarket opens at 3:00 PM Pacific. Waiting... (now %s PT). Leave this window open.   " "$(TZ=America/Los_Angeles date +%H:%M)"
  caffeinate -i sleep 60
done

say "Step 3 of 4: safety self-test on the PRACTICE account (one 1-MNQ practice trade, about 2 minutes)"
sleep 60   # let the first minute bars arrive after the open
"$PY" -m qt.topstep selftest 2>&1 | tee -a "$OUT"
if "$PY" -c "import json,sys; sys.exit(0 if json.load(open('data-local/topstep/selftest_report.json')).get('all_critical_passed') else 1)" 2>/dev/null \
   && [ "$(find data-local/topstep/selftest_report.json -mmin -10 2>/dev/null)" ]; then
  big "SELF-TEST: PASS"
  echo "SELF-TEST: PASS" >> "$OUT"
else
  big "SELF-TEST: FAIL. The bot was NOT started."
  echo "SELF-TEST: FAIL" >> "$OUT"
  pbcopy < "$OUT"
  echo "The results are copied. Paste them to Claude (Cmd+V). They are also saved in Downloads/topstep_results.txt."
  read -r -p "Press Enter to close"; exit 1
fi

say "Step 4 of 4: starting the status page and the bot on PRACTICE"
"$PY" -m qt.topstep dashboard > /dev/null 2>&1 &
DASH=$!
trap 'kill $DASH 2>/dev/null' EXIT
sleep 3
open "http://127.0.0.1:8765"
pbcopy < "$OUT"
echo "Results so far are copied: paste them to Claude (Cmd+V)."
big "RUNNING on Practice. Keep this window open, the Mac plugged in and the lid open. To stop: close this window."
echo "Note: the strategy only trades New York hours. First possible trade: Monday after 7 AM Pacific."
caffeinate -dimsu env TOPSTEP_ORDERS=true "$PY" -m qt.topstep run
big "The bot stopped. Paste the last lines above to Claude."
read -r -p "Press Enter to close"
