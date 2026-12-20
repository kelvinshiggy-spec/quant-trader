#!/bin/bash
# START HERE (after the 1 PM Pacific close). Makes the bots start by themselves and adds phone alerts.
# It does NOT stop or change the running Topstep bot, its strategy or its risk settings.
#  1) installs the watchdog (battery / bot stopped / trade alerts; restarts the bot if it stops)
#  2) Topstep bot starts by itself when you log in to the Mac; IBKR bot too, once you log in to IB Gateway
#  3) phone alerts (free "ntfy" app)
#  4) Mac power: wake at 5:50 AM on weekdays, restart after a power cut (asks for your Mac password)
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HOME/quant-trader/.venv/bin/python"
DIR="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
OUT="$HOME/Downloads/autostart_results.txt"
LA="$HOME/Library/LaunchAgents"
big() { printf "\n\033[1;7m  %s  \033[0m\n\n" "$*"; }
say() { printf "\n\033[1m%s\033[0m\n" "$*"; echo "$*" >> "$OUT"; }
put() { cp "$1" "$2.new" && chmod +x "$2.new" && mv -f "$2.new" "$2"; }   # replace safely, even if running
echo "Install_AutoStart $(cat "$HERE/VERSION" 2>/dev/null) at $(date)" > "$OUT"

[ -d "$DIR" ] && [ -x "$PY" ] || { big "FAIL: Topstep folder or Python not found. Tell Claude."; read -r -p "Press Enter to close"; exit 1; }

say "Step 1 of 4: installing the watchdog"
mkdir -p "$DIR/tests"
put "$HERE/files/watchdog.py" "$DIR/qt/topstep/watchdog.py"
put "$HERE/files/test_topstep_watchdog.py" "$DIR/tests/test_topstep_watchdog.py"
put "$HERE/files/Topstep_Start.command" "$HOME/Downloads/Topstep_Start.command"
put "$HERE/files/Topstep_AutoStart.command" "$DIR/Topstep_AutoStart.command"
put "$HERE/files/Stop_Topstep_Bot.command" "$HOME/Downloads/Stop_Topstep_Bot.command"
[ -d "$HOME/quant-trader" ] && put "$HERE/files/ibkr_autostart.sh" "$HOME/quant-trader/ibkr_autostart.sh"
cd "$DIR" || exit 1
if "$PY" -m pytest -q tests/test_topstep_watchdog.py >> "$OUT" 2>&1; then echo "watchdog tests: PASS"; echo "watchdog tests: PASS" >> "$OUT"
else big "Watchdog tests FAILED: nothing else changed. Tell Claude."; pbcopy < "$OUT"; read -r -p "Press Enter to close"; exit 1; fi

say "Step 2 of 4: start by themselves when you log in to the Mac"
mkdir -p "$LA"
cat > "$LA/com.quanttrader.topstep.autostart.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.quanttrader.topstep.autostart</string>
  <key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-a</string><string>Terminal</string><string>$DIR/Topstep_AutoStart.command</string></array>
  <key>RunAtLoad</key><true/>
</dict></plist>
PL
cat > "$LA/com.quanttrader.ibkr.autostart.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.quanttrader.ibkr.autostart</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$HOME/quant-trader/ibkr_autostart.sh</string></array>
  <key>RunAtLoad</key><true/>
  <key>AbandonProcessGroup</key><true/>
</dict></plist>
PL
plutil -lint "$LA"/com.quanttrader.*.plist >> "$OUT" 2>&1 && echo "OK: both start at your next Mac login (macOS may show 'Background Items Added': that is this)." \
  || echo "WARNING: login start files did not check out (details in autostart_results.txt)"

say "Step 3 of 4: phone alerts"
PJ="$DIR/data-local/topstep/phone.json"
if [ -f "$PJ" ]; then TOPIC=$("$PY" -c "import json;print(json.load(open('$PJ'))['ntfy_topic'])")
else TOPIC="qt-alerts-$(LC_ALL=C tr -dc 'a-z0-9' < /dev/urandom | head -c 10)"; echo "{\"ntfy_topic\": \"$TOPIC\"}" > "$PJ"; fi
echo "$TOPIC" > "$HOME/Downloads/phone_alerts_name.txt"
printf "%s" "$TOPIC" | pbcopy
echo "On your iPhone:"
echo "  1. Install the free app  ntfy  from the App Store and open it (allow notifications)."
echo "  2. Tap  +  and type this name (it is also on your clipboard), then tap Subscribe:"
big "$TOPIC"
read -r -p "Press Enter when done (a test alert will be sent to your phone), or Enter to skip for now: "
"$PY" -m qt.topstep.watchdog --test-phone && echo "Test alert sent. If it did not arrive, check the name in the app." \
  || echo "Could not send the test alert (no internet?). Alerts still show on this Mac."
echo "phone topic saved in ~/Downloads/phone_alerts_name.txt" >> "$OUT"

say "Step 4 of 4: Mac power settings (type your Mac password in the box that appears)"
if osascript -e 'do shell script "pmset -c sleep 0 2>/dev/null; pmset -a autorestart 1 2>/dev/null; pmset repeat wakeorpoweron MTWRF 05:50:00; true" with administrator privileges' >> "$OUT" 2>&1; then
  echo "OK: wakes at 5:50 AM on weekdays, never sleeps on the charger, restarts after a power cut where this Mac allows it."
  pmset -g sched >> "$OUT" 2>&1
else echo "Skipped (no password given). Everything else still works."; fi

# start the watchdog now (only one ever runs); the running bot is not touched
nohup "$PY" -m qt.topstep.watchdog > /dev/null 2>&1 &
sleep 4
if pgrep -f "qt.topstep.watchdog" > /dev/null; then echo "watchdog: RUNNING" | tee -a "$OUT"; else echo "watchdog: NOT running" | tee -a "$OUT"; fi
pgrep -f -- "-m qt.topstep run" > /dev/null && echo "Topstep bot: still RUNNING (not touched)" | tee -a "$OUT"
pbcopy < "$OUT"
big "ALL DONE. Keep the Mac plugged in with the lid open. You can close this window."
read -r -p "Press Enter to close"
