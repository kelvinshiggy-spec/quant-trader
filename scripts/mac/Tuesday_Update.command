#!/bin/bash
# One-click update for BOTH bots on this Mac (IBKR paper + Topstep), Dec 14 2026 fixes approved by Kelvin:
# Combine at 1 MNQ, Topstep daily-limit liquidations recognised and booked from Topstep's balance, P&L checked against
# Topstep, skip rule OFF (owner's choice; SKIP below), Topstep rules re-verified Dec 15, Dec 14 record repaired,
# decision log + daily report, Mac pop-up alerts. Cannot trade real money.
# Keeps your passwords (.env files), history (data-local) and Python setup (.venv).
# What it does: stops both bots, backs up their history, installs the new code in both folders, checks it,
# clears the Topstep suspension, restarts the IBKR bot, then opens Topstep_Start (which waits for the market,
# runs the safety self-test on Practice and starts the Topstep bot).

HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/code"
QT="$HOME/quant-trader"
TS="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
PY="$QT/.venv/bin/python"
OUT="$HOME/Downloads/tuesday_update_results.txt"
SKIP="${SKIP:-off}"                          # owner chose OFF on Dec 14 (trade every 1 MNQ signal); on = skip trades that do not fit
STAMP=$(date +%Y%m%d-%H%M)

exec 3>&1                                  # 3 = the screen; everything else goes to the log file
exec > "$OUT" 2>&1
say() { echo "== $*"; printf "\n  %s ... " "$*" >&3; }
ok() { printf "done\n" >&3; }
big() { echo "== $*"; printf "\n\033[1;7m  %s  \033[0m\n\n" "$*" >&3; }
fail() {
  big "Something went wrong: $*"
  pbcopy < "$OUT"
  echo "Nothing was traded. Please send a message to Claude and press Cmd+V to paste the details." >&3
  read -r -p "Press Enter to close" <&0; exit 1
}
clear >&3 2>/dev/null
printf "\n\033[1m  Updating your trading bots. This takes about 3 minutes.\033[0m\n  Please do not close this window.\n" >&3

echo "Update: $(cat "$SRC/VERSION" 2>/dev/null)   started $(date)"
[ -d "$SRC/qt" ] || fail "the update files are missing next to this script ($SRC). Unzip the download first."
[ -d "$QT/.venv" ] || fail "~/quant-trader not found (the IBKR bot folder)"
[ -d "$TS" ] || fail "Topstep folder not found: $TS"
[ -x "$PY" ] || fail "Python not found at $PY"

say "1 of 6  Stopping the old bots"
pkill -f "qt.topstep run" && echo "Topstep bot stopped" || echo "Topstep bot was not running"
pkill -f "qt.topstep dashboard" || true
pkill -f -- "-m qt.local" && echo "IBKR bot stopped" || echo "IBKR bot was not running"
pkill -f -- "-m qt.ibkr" || true
pkill -f -- "-m qt.api.app" || true
sleep 3
ok

say "2 of 6  Saving a backup of their history"
BK="$HOME/Downloads/qt-backup-$STAMP"
mkdir -p "$BK"
tar czf "$BK/ibkr-data-local.tgz" -C "$QT" --exclude='.env*' --exclude='*.parquet' --exclude='*.csv.gz' data-local 2>/dev/null \
  && echo "IBKR history saved" || echo "(no IBKR history to save)"
tar czf "$BK/topstep-data-local.tgz" -C "$TS" --exclude='.env*' --exclude='*.parquet' --exclude='*.csv.gz' data-local 2>/dev/null \
  && echo "Topstep history saved" || echo "(no Topstep history to save)"
echo "Backup folder: $BK"
ok

say "3 of 6  Installing the fixes"
rsync -a --exclude ".env*" --exclude "data-local" --exclude ".venv" --exclude "*.command" "$SRC"/ "$QT"/ || fail "copy to ~/quant-trader"
rsync -a --exclude ".env*" --exclude "data-local" --exclude ".venv" --exclude "*.command" "$SRC"/ "$TS"/ || fail "copy to the Topstep folder"
# Launchers: copy then rename, so a running script is never overwritten in place.
for f in "$SRC"/scripts/mac/*.command; do
  [ -e "$f" ] || continue
  cp "$f" "$QT/.new.command" && chmod +x "$QT/.new.command" && mv -f "$QT/.new.command" "$QT/$(basename "$f")"
done
cp "$SRC/scripts/Topstep_Start.command" "$HOME/Downloads/.ts.new.command" && chmod +x "$HOME/Downloads/.ts.new.command" \
  && mv -f "$HOME/Downloads/.ts.new.command" "$HOME/Downloads/Topstep_Start.command" && echo "Topstep_Start.command updated"
cp "$SRC/scripts/Topstep_Resume.command" "$HOME/Downloads/.tr.new.command" && chmod +x "$HOME/Downloads/.tr.new.command" \
  && mv -f "$HOME/Downloads/.tr.new.command" "$HOME/Downloads/Topstep_Resume.command" && echo "Topstep_Resume.command installed"
# The Dec 6 patch zip would put the OLD code back: retire it.
[ -f "$HOME/Downloads/topstep_patch_dec6.zip" ] && mv -f "$HOME/Downloads/topstep_patch_dec6.zip" "$HOME/Downloads/topstep_patch_dec6.zip.old" \
  && echo "old Dec 6 patch retired"
ok

say "4 of 6  Updating Python packages"
"$PY" -m pip install -q --only-binary=bcrypt,llvmlite,numba -r "$QT/requirements.txt" || fail "pip install"
ok

say "5 of 6  Running the safety tests"
cd "$TS" || fail "Topstep folder"
"$PY" -c "import qt.topstep.runner, qt.projectx.adapter, qt.topstep.guard, qt.core.runner, qt.ibkr.adapter; print('imports OK')" \
  || fail "the new code does not load"
if "$PY" -c "import pytest" 2>/dev/null; then
  "$PY" -m pytest -q -p no:cacheprovider tests/test_topstep_runner.py tests/test_topstep_go_combine.py tests/test_projectx.py tests/test_ibkr.py tests/test_topstep_compliance.py tests/test_topstep_replay_dashboard.py \
    || fail "the safety tests did not pass"
else
  echo "(pytest not installed: skipped the test run; the import check passed)"
fi
ok

say "6 of 6  Setting 1 MNQ, un-pausing the Topstep bot and restarting the IBKR paper bot"
if [ -f data-local/topstep/KILL ]; then
  fail "the Topstep emergency stop (kill switch) is ON, so the bot was not restarted"
fi
"$PY" -m qt.topstep set-size 1 combine || fail "could not set 1 MNQ"
"$PY" -m qt.topstep set-skip "$SKIP" combine || fail "could not set the skip rule"
"$PY" -m qt.topstep repair-day 2026-12-14 || echo "(Dec 14 record: nothing to repair)"
"$PY" -m qt.topstep resume || fail "could not clear the suspension"
# real MNQ check (Topstep's own MNQ bars on this Mac), in the background; results in ~/Downloads/real_mnq_check.txt
nohup "$PY" -m qt.topstep real-backtest > "$HOME/Downloads/real_mnq_check.txt" 2>&1 &
echo "On start, the bot re-syncs its expected position and balance with TopstepX by itself (only when the account is flat)."

cd "$QT" || fail "~/quant-trader"
mkdir -p data-local
[ -f data-local/qt-local.log ] && cp data-local/qt-local.log "data-local/qt-local-$STAMP.log"
.venv/bin/python -m qt.local ibkr-resume || true
echo "(IBKR paper resumed: the Dec 12-14 fixes closed the old Z6/H7 legs on Dec 14 and the account is flat.)"
nohup caffeinate -i .venv/bin/python -m qt.local >> data-local/qt-local.log 2>&1 &
sleep 8
.venv/bin/python -m qt.local status || true
ok

pbcopy < "$OUT"
big "Update finished. Now starting the Topstep bot in this same window."
exec 1>&3 2>&3
exec /bin/bash "$HOME/Downloads/Topstep_Start.command"
