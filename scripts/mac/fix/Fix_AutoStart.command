#!/bin/bash
# One-click fix (Dec 18): lets the automatic restart start the Topstep bot without macOS blocking it, and uses
# Topstep's real closing time (1:10 PM Pacific). Does not change trading. Ends by opening the bot's start window the
# same way the automatic restart does: it should say it will start by itself on Sunday at 3 PM. Leave it open.
HERE="$(cd "$(dirname "$0")" && pwd)"; F="$HERE/files"
TS="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
PY="$HOME/quant-trader/.venv/bin/python"
OUT="$HOME/Downloads/fix_autostart_results.txt"
big() { printf "\n\033[1;7m  %s  \033[0m\n\n" "$*"; }
put() { cp "$1" "$2.new" && chmod +x "$2.new" && mv -f "$2.new" "$2"; }
exec > >(tee "$OUT") 2>&1
echo "Fix_AutoStart $(cat "$HERE/VERSION" 2>/dev/null) at $(date)"
[ -d "$TS" ] && [ -x "$PY" ] || { big "Topstep folder or Python not found. Tell Claude."; read -r -p "Press Enter to close"; exit 1; }
if pgrep -f -- "-m qt.topstep run" >/dev/null; then big "The bot is already running: nothing to fix now."; read -r -p "Press Enter to close"; exit 0; fi

echo "1 of 3  Installing the fix"
put "$F/watchdog.py" "$TS/qt/topstep/watchdog.py"
put "$F/Topstep_Start.command" "$HOME/Downloads/Topstep_Start.command"
put "$F/Topstep_AutoStart.command" "$TS/Topstep_AutoStart.command"
"$PY" -c "import sys; sys.path.insert(0,'$TS'); import qt.topstep.watchdog" || { big "The fix does not load. Tell Claude."; read -r -p "Press Enter to close"; exit 1; }

echo "2 of 3  Letting the bot's own start files run without a download warning"
for f in "$HOME/Downloads/Topstep_Start.command" "$HOME/Downloads/Topstep_Resume.command" "$HOME/Downloads/Stop_Topstep_Bot.command" \
         "$TS/Topstep_AutoStart.command" "$HOME/quant-trader/ibkr_autostart.sh" "$HOME/Library/LaunchAgents/com.quanttrader.topstep.autostart.plist" \
         "$HOME/Library/LaunchAgents/com.quanttrader.ibkr.autostart.plist"; do
  [ -e "$f" ] && xattr -d com.apple.quarantine "$f" 2>/dev/null
  [ -e "$f" ] && echo "  $(basename "$f"): $(xattr -p com.apple.quarantine "$f" >/dev/null 2>&1 && echo 'still flagged' || echo ok)"
done
xattr -dr com.apple.quarantine "$TS/qt" "$TS/scripts" 2>/dev/null

echo "3 of 3  Restarting the watchdog and testing the automatic start"
pkill -f "qt.topstep.watchdog"; sleep 2
(cd "$TS" && nohup "$PY" -m qt.topstep.watchdog > /dev/null 2>&1 &)
sleep 3
pgrep -f "qt.topstep.watchdog" >/dev/null && echo "  watchdog: RUNNING" || echo "  watchdog: NOT running"
if open -a Terminal "$TS/Topstep_AutoStart.command"; then
  big "FIXED. A new window opened: it starts the bot by itself on Sunday at 3 PM. Leave THAT window open; you can close this one."
else
  big "The automatic start was still blocked. Tell Claude (details are copied: press Cmd+V in your message)."
  pbcopy < "$OUT"
fi
read -r -p "Press Enter to close"
