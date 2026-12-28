#!/bin/bash
# START HERE (rules update). Installs ONE file: the re-verified Topstep rules, so the bot keeps trading after Jan 1.
# Strategy, 1 MNQ size, risk settings and history are not changed. Everything is checked BEFORE the bot is stopped;
# if a check fails, the old rules file is put back and the running bot is left alone. Then the bot restarts by itself
# (Topstep_Start: the usual safety self-test on Practice, then the Combine).
HERE="$(cd "$(dirname "$0")" && pwd)"; NEW="$HERE/files/topstep_rules.json"
TS="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
PY="$HOME/quant-trader/.venv/bin/python"
OUT="$HOME/Downloads/rules_update_results.txt"
CUR="$TS/qt/topstep/config/topstep_rules.json"
D="$TS/data-local/topstep"
exec 3>&1; exec > "$OUT" 2>&1
say() { echo "== $*"; printf "\n  %s ... " "$*" >&3; }
ok() { printf "done\n" >&3; }
big() { echo "== $*"; printf "\n\033[1;7m  %s  \033[0m\n\n" "$*" >&3; }
bye() { read -r -p "Press Enter to close" <&0; exit "$1"; }
fail() { big "Not installed: $*"; pbcopy < "$OUT"
  echo "The bot was not touched. Send a message to Claude and press Cmd+V to paste the details." >&3; bye 1; }
pt() { TZ=America/Los_Angeles date "+$1"; }
echo "Rules update $(cat "$HERE/VERSION" 2>/dev/null) at $(date)"
printf "\n\033[1m  Updating the Topstep rules (about 1 minute). Please do not close this window.\033[0m\n" >&3

[ -f "$NEW" ] || fail "update file missing. Unzip the download first."
[ -f "$CUR" ] && [ -x "$PY" ] || fail "Topstep folder or Python not found"
cd "$TS" || fail "Topstep folder"

say "1 of 3  Checking it is a safe time"
day=$(pt %Y%m%d); dow=$(pt %u); hm=$(pt %H%M)
if [ "$dow" -le 5 ] && [ "$day" != 20270101 ] && [ "$hm" -ge 0545 ] && [ "$hm" -lt 1310 ]; then
  big "It is trading time. Run this again after 1:10 PM Pacific."
  echo "Nothing was changed and the bot keeps running." >&3; bye 0
fi
"$PY" - "$D" <<'P' || fail "the bot has an open trade, or its status could not be read"
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
aid = json.loads((d / "bot_local.json").read_text())["active_account"]
s = json.loads((d / f"status_{aid}.json").read_text())
n = json.loads((d / "kv_topstep_noise_state.json").read_text())
print("account", aid, "position", s.get("position"), "bot trade", n.get("pos"))
sys.exit(0 if int(s.get("position") or 0) == 0 and not n.get("pos") else 1)
P
ok

say "2 of 3  Installing and checking the new rules"
"$PY" - "$CUR" "$NEW" <<'P' || fail "the installed rules are not the version this update was made for"
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
print("installed verified_on", a["verified_on"], "-> new", b["verified_on"])
if a["verified_on"] > b["verified_on"]:
    sys.exit("a newer rules file is already installed")
for x in (a, b):
    x.pop("verified_on"); x.pop("_reverified", None)
sys.exit(0 if a == b else "a rule value differs")
P
BK="$HOME/Downloads/topstep_rules_before_$(date +%Y%m%d-%H%M%S).json"
cp "$CUR" "$BK" || fail "backup"
undo() { cp "$BK" "$CUR"; fail "$1 (old rules put back)"; }
cp "$NEW" "$CUR.new" && mv -f "$CUR.new" "$CUR" || undo "copy"
xattr -d com.apple.quarantine "$CUR" 2>/dev/null
"$PY" - <<'P' || undo "the bot could not load the new rules"
from qt.topstep.__main__ import bot_config
from qt.topstep.compliance import ComplianceEngine
e = ComplianceEngine(bot=bot_config())
print("rules", e.rules["verified_on"], "| Combine size", e.bot["contracts"]["combine"], "MNQ")
P
"$PY" -m pytest -q -p no:cacheprovider tests/test_topstep_compliance.py tests/test_topstep_runner.py tests/test_topstep_go_combine.py \
  || undo "the safety tests did not pass"
cp "$HERE/VERSION" "$TS/VERSION"
ok

say "3 of 3  Restarting the bot"
if [ -f "$D/KILL" ] || [ -f "$D/AUTOSTART_OFF" ]; then
  big "Rules installed. The bot was switched off on purpose, so it stays off."; bye 0
fi
# New Year's closure (Thu Dec 31 1:08 PM to Sun Jan 3 3 PM Pacific): a restart on Thursday evening or Friday morning
# would fail its self-test because Topstep is closed. Leave the old bot idling until Friday 1:10 PM; from then on
# Topstep_Start itself waits for Sunday. Any start in between already uses the new rules.
while :; do
  day=$(pt %Y%m%d); hm=$(pt %H%M)
  { [ "$day" = 20261231 ] && [ "$hm" -ge 1308 ]; } || { [ "$day" = 20270101 ] && [ "$hm" -lt 1310 ]; } || break
  printf "\r  Rules installed. Topstep is closed for New Year: leave this window open, the bot restarts by itself.   " >&3
  caffeinate -i sleep 60
done
# old start windows: each removes launcher.pid when it closes, which could hide the new one from the watchdog
pkill -f "Topstep_(Auto)?Start\.command"
pkill -f -- "-m qt.topstep run" && echo "bot stopped" || echo "bot was not running"
pkill -f -- "-m qt.topstep dashboard"
for _ in 1 2 3 4 5 6 7 8 9 10; do
  pgrep -f -- "-m qt.topstep run" >/dev/null || pgrep -f "Topstep_(Auto)?Start\.command" >/dev/null || break
  sleep 1
done
if pgrep -f -- "-m qt.topstep run" >/dev/null; then
  big "Rules installed, but the old bot did not stop. Tell Claude."; pbcopy < "$OUT"; bye 1
fi
ok
big "RULES UPDATED. The bot starts again in this window now. Leave it open."
exec 1>&3 2>&3
exec /bin/bash "$HOME/Downloads/Topstep_Start.command"
