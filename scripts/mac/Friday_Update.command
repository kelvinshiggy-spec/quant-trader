#!/bin/bash
# START HERE (Topstep Combine only; the IBKR bot and its folder are not touched). Run when the market is closed or
# the bot is flat (it refuses while a Topstep trade is open). It:
#  1) stops the Topstep bot, backs up its history, installs the new code and runs its safety tests
#  2) sets the pre-trade safety check you chose (GUARD below) and keeps 1 MNQ; the Noise strategy is unchanged
#  3) adds the watchdog + automatic start at login + phone alerts + Mac wake-up (Install_AutoStart steps)
#  4) starts the bot again (Topstep_Start: safety self-test on Practice, then your Combine)
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/code"
TS="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
PY="$HOME/quant-trader/.venv/bin/python"
OUT="$HOME/Downloads/friday_update_results.txt"
GUARD="$(cat "$HERE/GUARD" 2>/dev/null || echo off)"
STAMP=$(date +%Y%m%d-%H%M)
exec 3>&1; exec > "$OUT" 2>&1
say() { echo "== $*"; printf "\n  %s ... " "$*" >&3; }
ok() { printf "done\n" >&3; }
big() { echo "== $*"; printf "\n\033[1;7m  %s  \033[0m\n\n" "$*" >&3; }
fail() { big "Something went wrong: $*"; pbcopy < "$OUT"
  echo "Nothing was traded. Send a message to Claude and press Cmd+V to paste the details." >&3
  read -r -p "Press Enter to close" <&0; exit 1; }
clear >&3 2>/dev/null
printf "\n\033[1m  Updating the Topstep bot (about 2 minutes). Please do not close this window.\033[0m\n" >&3
echo "Friday update $(cat "$SRC/VERSION" 2>/dev/null), guard=$GUARD, started $(date)"
[ -d "$SRC/qt" ] || fail "update files missing next to this script. Unzip the download first."
[ -d "$TS" ] && [ -x "$PY" ] || fail "Topstep folder or Python not found"
cd "$TS" || fail "Topstep folder"

say "1 of 5  Checking the bot has no open trade"
AID=$("$PY" -c "import json;print(json.load(open('data-local/topstep/bot_local.json')).get('active_account',''))" 2>/dev/null)
POS=$("$PY" -c "import json;print(int(json.load(open('data-local/topstep/status_$AID.json')).get('position') or 0))" 2>/dev/null || echo 0)
[ "$POS" = "0" ] || fail "the bot is in a trade right now (position $POS). Run this again after it closes."
pkill -f -- "-m qt.topstep run" && echo "Topstep bot stopped" || echo "Topstep bot was not running"
pkill -f "qt.topstep dashboard" || true
pkill -f "qt.topstep.watchdog" || true
sleep 3; ok

say "2 of 5  Backing up and installing the new code"
BK="$HOME/Downloads/qt-backup-$STAMP"; mkdir -p "$BK"
tar czf "$BK/topstep-data-local.tgz" --exclude='.env*' --exclude='*.parquet' --exclude='*.csv.gz' data-local && echo "backup $BK"
rsync -a --exclude ".env*" --exclude "data-local" --exclude ".venv" --exclude "*.command" "$SRC"/ "$TS"/ || fail "copy"
put() { cp "$1" "$2.new" && chmod +x "$2.new" && mv -f "$2.new" "$2"; }
put "$SRC/scripts/Topstep_Start.command" "$HOME/Downloads/Topstep_Start.command"
put "$SRC/scripts/Topstep_Resume.command" "$HOME/Downloads/Topstep_Resume.command"
put "$SRC/scripts/mac/autostart/Topstep_AutoStart.command" "$TS/Topstep_AutoStart.command"
put "$SRC/scripts/mac/autostart/Stop_Topstep_Bot.command" "$HOME/Downloads/Stop_Topstep_Bot.command"
[ -d "$HOME/quant-trader" ] && put "$SRC/scripts/mac/autostart/ibkr_autostart.sh" "$HOME/quant-trader/ibkr_autostart.sh"
ok

say "3 of 5  Running the safety tests"
"$PY" -c "import qt.topstep.runner, qt.topstep.watchdog, qt.projectx.adapter, qt.topstep.guard; print('imports OK')" || fail "the new code does not load"
"$PY" -m pytest -q -p no:cacheprovider tests/test_topstep_runner.py tests/test_topstep_go_combine.py tests/test_topstep_watchdog.py \
  tests/test_projectx.py tests/test_topstep_compliance.py tests/test_topstep_replay_dashboard.py || fail "the safety tests did not pass"
ok

say "4 of 5  Settings: 1 MNQ, safety check = $GUARD"
[ -f data-local/topstep/KILL ] && fail "the emergency stop (kill switch) is ON"
"$PY" -m qt.topstep set-size 1 combine || fail "could not set 1 MNQ"
"$PY" -m qt.topstep set-guard "$GUARD" combine || fail "could not set the safety check"
ok

say "5 of 5  Automatic start, phone alerts and Mac wake-up"
LA="$HOME/Library/LaunchAgents"; mkdir -p "$LA"
cat > "$LA/com.quanttrader.topstep.autostart.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.quanttrader.topstep.autostart</string>
  <key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-a</string><string>Terminal</string><string>$TS/Topstep_AutoStart.command</string></array>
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
plutil -lint "$LA"/com.quanttrader.*.plist || echo "WARNING: login start files did not check out"
PJ="data-local/topstep/phone.json"
if [ -f "$PJ" ]; then TOPIC=$("$PY" -c "import json;print(json.load(open('$PJ'))['ntfy_topic'])")
else TOPIC="qt-alerts-$(LC_ALL=C tr -dc 'a-z0-9' < /dev/urandom | head -c 10)"; echo "{\"ntfy_topic\": \"$TOPIC\"}" > "$PJ"; fi
echo "$TOPIC" > "$HOME/Downloads/phone_alerts_name.txt"; printf "%s" "$TOPIC" | pbcopy
ok
{ echo; echo "  PHONE ALERTS (one time): on your iPhone install the free app  ntfy , tap  +  and type this name, then Subscribe:"
  printf "\n\033[1;7m  %s  \033[0m\n\n" "$TOPIC"; } >&3
read -r -p "  Press Enter when done (a test alert is sent), or Enter to skip: " <&0
"$PY" -m qt.topstep.watchdog --test-phone && echo "  Test alert sent." >&3 || echo "  Test alert not delivered (you can subscribe later)." >&3
echo "  Next: a box asks for your Mac password (for the 5:50 AM weekday wake-up)." >&3
osascript -e 'do shell script "pmset -c sleep 0 2>/dev/null; pmset -a autorestart 1 2>/dev/null; pmset repeat wakeorpoweron MTWRF 05:50:00; true" with administrator privileges' \
  && pmset -g sched || echo "(power settings skipped)"

pbcopy < "$OUT"
big "Update finished (safety check: $GUARD). Starting the Topstep bot in this window now."
exec 1>&3 2>&3
exec /bin/bash "$HOME/Downloads/Topstep_Start.command"
