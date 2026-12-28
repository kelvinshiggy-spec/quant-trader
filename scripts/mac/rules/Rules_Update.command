#!/bin/bash
# START HERE (Dec 28 update). Installs 1) the re-verified Topstep rules, so the bot keeps trading after Jan 1, and
# 2) one repair in qt/core/runner.py: a daily setup cut off by a missing connection is retried (on Dec 28 the Mac woke
# before the internet was back and the bot could not trade until it was fixed by hand), plus the test for it.
# Strategy, 1 MNQ size, risk settings and history are not changed. Everything is checked BEFORE the bot is stopped;
# if a check fails, the old files are put back and the running bot is left alone. Then the bot restarts by itself
# (Topstep_Start: the usual safety self-test on Practice, then the Combine).
HERE="$(cd "$(dirname "$0")" && pwd)"; NEW="$HERE/files/topstep_rules.json"
TS="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
PY="$HOME/quant-trader/.venv/bin/python"
OUT="$HOME/Downloads/rules_update_results.txt"
CUR="$TS/qt/topstep/config/topstep_rules.json"
RUN="$TS/qt/core/runner.py"; TST="$TS/tests/test_topstep_runner.py"
OLD_RUN=1c1051931655e6a89dbdaf41311bb8b7a901a6ab29ab2793f8f1280af88ea161   # the runner installed Dec 18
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
printf "\n\033[1m  Updating the Topstep bot (about 1 minute). Please do not close this window.\033[0m\n" >&3

[ -f "$NEW" ] && [ -f "$HERE/files/runner.py" ] && [ -f "$HERE/files/test_topstep_runner.py" ] || fail "update file missing. Unzip the download first."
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

say "2 of 3  Installing and checking the update"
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
sha() { "$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"; }
h=$(sha "$RUN"); echo "installed runner $h"
[ "$h" = "$OLD_RUN" ] || [ "$h" = "$(sha "$HERE/files/runner.py")" ] || fail "the installed bot is not the version this update was made for"
BK="$HOME/Downloads/topstep_before_update_$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BK" && cp "$CUR" "$RUN" "$TST" "$TS/VERSION" "$BK/" || fail "backup"
undo() { cp "$BK/topstep_rules.json" "$CUR"; cp "$BK/runner.py" "$RUN"; cp "$BK/test_topstep_runner.py" "$TST"; fail "$1 (old files put back)"; }
put() { cp "$1" "$2.new" && mv -f "$2.new" "$2" && { xattr -d com.apple.quarantine "$2" 2>/dev/null; true; }; }
put "$NEW" "$CUR" && put "$HERE/files/runner.py" "$RUN" && put "$HERE/files/test_topstep_runner.py" "$TST" || undo "copy"
"$PY" - <<'P' || undo "the bot could not load the update"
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
  big "Update installed. The bot was switched off on purpose, so it stays off."; bye 0
fi
# New Year's closure (Thu Dec 31 1:08 PM to Sun Jan 3 3 PM Pacific): a restart on Thursday evening or Friday morning
# would fail its self-test because Topstep is closed. Leave the old bot idling until Friday 1:10 PM; from then on
# Topstep_Start itself waits for Sunday. Any start in between already uses the new rules.
while :; do
  day=$(pt %Y%m%d); hm=$(pt %H%M)
  { [ "$day" = 20261231 ] && [ "$hm" -ge 1308 ]; } || { [ "$day" = 20270101 ] && [ "$hm" -lt 1310 ]; } || break
  printf "\r  Update installed. Topstep is closed for New Year: leave this window open, the bot restarts by itself.   " >&3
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
  big "Update installed, but the old bot did not stop. Tell Claude."; pbcopy < "$OUT"; bye 1
fi
ok
big "UPDATED. The bot starts again in this window now. Leave it open."
exec 1>&3 2>&3
exec /bin/bash "$HOME/Downloads/Topstep_Start.command"
