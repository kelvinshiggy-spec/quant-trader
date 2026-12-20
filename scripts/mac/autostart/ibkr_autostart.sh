#!/bin/bash
# Run by macOS at login (LaunchAgent com.quanttrader.ibkr.autostart). Opens IB Gateway, waits until you have
# logged in to Paper (port 4002 answers), then starts the IBKR paper bot if it is not already running.
# Never resumes a pause (only the owner does that), appends to the log, never overwrites it.
cd "$HOME/quant-trader" || exit 0
LOG="$HOME/quant-trader/data-local/ibkr_autostart.log"
mkdir -p data-local
note() { echo "$(date '+%F %T') $*" >> "$LOG"; }
APP=$(find "$HOME/Applications" /Applications -maxdepth 3 -name "IB Gateway*.app" 2>/dev/null | sort | tail -1)
if ! nc -z 127.0.0.1 4002 2>/dev/null; then
  if [ -n "$APP" ]; then open "$APP" && note "opened $APP"; else note "IB Gateway app not found"; fi
fi
for i in $(seq 1 960); do              # wait up to 8 hours for the Paper login
  nc -z 127.0.0.1 4002 2>/dev/null && break
  sleep 30
done
nc -z 127.0.0.1 4002 2>/dev/null || { note "Gateway never logged in; bot not started"; exit 0; }
if pgrep -if 'python -m qt\.local$' >/dev/null; then note "IBKR bot already running"; exit 0; fi
nohup caffeinate -i .venv/bin/python -m qt.local >> data-local/qt-local.log 2>&1 &
note "IBKR bot started (pid $!)"
