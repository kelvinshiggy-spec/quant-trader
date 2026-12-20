#!/bin/bash
# Topstep bot: one-click start (double-click in Finder).
# 1) checks the code is the Dec 14 update (START HERE / Tuesday_Update.command installs it), 2) replays your real MNQ trades, 3) waits for the market (3 PM PT),
# 4) runs the safety self-test on PRACTICE (always Practice, never the Combine), 5) if it passes: asks you to type YES
# to switch on your 50K Combine (asked once), opens the status page and starts the bot on that ONE account.
# Live Funded / real money accounts: impossible from here (the code refuses them).

PY="$HOME/quant-trader/.venv/bin/python"
DIR="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
OUT="$HOME/Downloads/topstep_results.txt"

say() { printf "\n\033[1m%s\033[0m\n" "$*"; }
big() { printf "\n\033[1;7m  %s  \033[0m\n\n" "$*"; }

cd "$DIR" 2>/dev/null || { big "FAIL: folder not found: $DIR"; read -r -p "Press Enter to close"; exit 1; }
[ -x "$PY" ] || { big "FAIL: Python not found at $PY"; read -r -p "Press Enter to close"; exit 1; }

# --- only ONE bot: if it is already running (or another window is still starting it), do nothing
LP="data-local/topstep/launcher.pid"
other=$(cat "$LP" 2>/dev/null)
if pgrep -f -- "-m qt.topstep run" >/dev/null \
   || { [ -n "$other" ] && [ "$other" != "$$" ] && ps -p "$other" -o command= 2>/dev/null | grep -q "Topstep_"; }; then
  big "The bot is ALREADY RUNNING. Nothing to do: this window closes by itself."
  sleep 8; exit 0
fi
mkdir -p data-local/topstep
echo $$ > "$LP"
trap 'rm -f "$LP"' EXIT
# a double-click means "I want it running": undo Stop_Topstep_Bot (the automatic start keeps the owner's choice)
[ -z "$QT_AUTOSTART" ] && rm -f data-local/topstep/AUTOSTART_OFF
# watchdog: battery / bot-down / trade alerts to this Mac and the phone; keeps running if this window is closed
[ -f qt/topstep/watchdog.py ] && nohup "$PY" -m qt.topstep.watchdog > /dev/null 2>&1 &
: > "$OUT"

say "Step 1 of 4: checking the installed code"
echo "code version: $(cat VERSION 2>/dev/null || echo 'unknown (run Monday_Update.command first)')"
grep -q "_book_from_balance" qt/topstep/runner.py || { big "OLD CODE: run the START HERE update first."; rm -f "$LP"; read -r -p "Press Enter to close"; exit 1; }

say "Step 2 of 4: replaying your real MNQ trades through the 50K Combine rules"
"$PY" -m qt.topstep replay >> "$OUT" 2>&1 && echo "done" || echo "skipped (not needed to trade)"

if [ -f data-local/topstep/KILL ]; then
  big "STOPPED: the kill switch is ON. Tell Claude before doing anything else."
  rm -f "$LP"; read -r -p "Press Enter to close"; exit 1
fi

# --- wait for Topstep trading hours: Sun 3 PM PT to Fri 1:08 PM PT; closed 1:08-3:00 PM PT each day
#     (Topstep flattens from 3:08 PM CT and refuses orders until 5 PM CT; checked 2026-12-18)
while true; do
  dow=$(TZ=America/Los_Angeles date +%u); hm=$(TZ=America/Los_Angeles date +%H%M)
  open=1
  [ "$dow" = 6 ] && open=0
  [ "$dow" = 7 ] && [ "$hm" -lt 1502 ] && open=0
  [ "$dow" = 5 ] && [ "$hm" -ge 1308 ] && open=0
  [ "$dow" -lt 5 ] && [ "$hm" -ge 1308 ] && [ "$hm" -lt 1502 ] && open=0
  [ "$open" = 1 ] && break
  if [ "$dow" = 6 ] || [ "$dow" = 7 ] || { [ "$dow" = 5 ] && [ "$hm" -ge 1308 ]; }; then
    printf "\rWeekend: the bot starts here by itself on Sunday at 3:00 PM Pacific. Leave this window open (now %s PT).   " "$(TZ=America/Los_Angeles date '+%a %H:%M')"
  else
    printf "\rTopstep reopens at 3:00 PM Pacific. Waiting... (now %s PT). Leave this window open.   " "$(TZ=America/Los_Angeles date +%H:%M)"
  fi
  caffeinate -i sleep 60
done

say "Step 3 of 4: safety self-test on the PRACTICE account (one 1-MNQ practice trade, about 2 minutes)"
sleep 60   # let the first minute bars arrive after the open
PRACT=$("$PY" -m qt.topstep practice-id 2>/dev/null)
TOPSTEPX_ACCOUNT="$PRACT" TOPSTEPX_KIND=practice "$PY" -m qt.topstep selftest >> "$OUT" 2>&1
if "$PY" -c "import json,sys; sys.exit(0 if json.load(open('data-local/topstep/selftest_report.json')).get('all_critical_passed') else 1)" 2>/dev/null \
   && [ "$(find data-local/topstep/selftest_report.json -mmin -10 2>/dev/null)" ]; then
  big "SELF-TEST: PASS"
  echo "SELF-TEST: PASS" >> "$OUT"
else
  big "SELF-TEST: FAIL. The bot was NOT started."
  echo "SELF-TEST: FAIL" >> "$OUT"
  pbcopy < "$OUT"
  echo "Nothing else was started. Send a message to Claude and press Cmd+V to paste the details."
  rm -f "$LP"; read -r -p "Press Enter to close"; exit 1
fi

say "Step 4 of 4: switching on your Topstep 50K Combine"
WHERE="Practice"
if "$PY" -m qt.topstep go-combine; then WHERE="your 50K COMBINE"; fi
echo "account: $WHERE" >> "$OUT"
"$PY" -m qt.topstep dashboard > /dev/null 2>&1 &
DASH=$!
trap 'kill $DASH 2>/dev/null; rm -f "$LP"' EXIT
sleep 3
open "http://127.0.0.1:8765"
pbcopy < "$OUT"
big "ALL DONE: the bot is RUNNING on $WHERE. Leave this window open, the Mac plugged in and the lid open."
echo "It only trades New York hours (first check 7:00 AM Pacific), 1 MNQ per trade. Alerts pop up on this Mac and your phone."
echo "If it stops, it starts again by itself. To stop it for good: double-click Stop_Topstep_Bot in Downloads."
caffeinate -dimsu env TOPSTEP_ORDERS=true "$PY" -m qt.topstep run >> "$OUT" 2>&1
rm -f "$LP"   # stopped: let the watchdog start it again
big "The bot stopped. Send a message to Claude and press Cmd+V to paste the details."
pbcopy < "$OUT"
rm -f "$LP"; read -r -p "Press Enter to close"
