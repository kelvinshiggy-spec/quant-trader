#!/bin/bash
# One-click update for BOTH paper bots on this Mac (IBKR paper + Topstep PRACTICE), Dec 13 2026 fixes.
# Paper / Practice only. It never touches the paid Combine and cannot trade real money.
# Keeps your passwords (.env files), history (data-local) and Python setup (.venv).
# What it does: stops both bots, backs up their history, installs the new code in both folders, checks it,
# clears the Topstep suspension, restarts the IBKR bot, then opens Topstep_Start (which waits for the market,
# runs the safety self-test on Practice and starts the Topstep bot).

HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/code"
QT="$HOME/quant-trader"
TS="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
PY="$QT/.venv/bin/python"
OUT="$HOME/Downloads/monday_update_results.txt"
STAMP=$(date +%Y%m%d-%H%M)

say() { printf "\n\033[1m%s\033[0m\n" "$*"; }
big() { printf "\n\033[1;7m  %s  \033[0m\n\n" "$*"; }
exec > >(tee "$OUT") 2>&1
fail() {
  big "FAIL: $*"
  sleep 1; pbcopy < "$OUT"
  echo "Nothing else was changed after this point. The results are copied: paste them to Claude (Cmd+V)."
  read -r -p "Press Enter to close"; exit 1
}

echo "Update: $(cat "$SRC/VERSION" 2>/dev/null)   started $(date)"
[ -d "$SRC/qt" ] || fail "the update files are missing next to this script ($SRC). Unzip the download first."
[ -d "$QT/.venv" ] || fail "~/quant-trader not found (the IBKR bot folder)"
[ -d "$TS" ] || fail "Topstep folder not found: $TS"
[ -x "$PY" ] || fail "Python not found at $PY"

say "Step 1 of 7: stopping both bots"
pkill -f "qt.topstep run" && echo "Topstep bot stopped" || echo "Topstep bot was not running"
pkill -f "qt.topstep dashboard" || true
pkill -f "python -m qt.local" && echo "IBKR bot stopped" || echo "IBKR bot was not running"
pkill -f "python -m qt.ibkr" || true
pkill -f "python -m qt.api.app" || true
sleep 3

say "Step 2 of 7: backing up both bots' history (passwords are not copied)"
BK="$HOME/Downloads/qt-backup-$STAMP"
mkdir -p "$BK"
tar czf "$BK/ibkr-data-local.tgz" -C "$QT" --exclude='.env*' --exclude='*.parquet' --exclude='*.csv.gz' data-local 2>/dev/null \
  && echo "IBKR history saved" || echo "(no IBKR history to save)"
tar czf "$BK/topstep-data-local.tgz" -C "$TS" --exclude='.env*' --exclude='*.parquet' --exclude='*.csv.gz' data-local 2>/dev/null \
  && echo "Topstep history saved" || echo "(no Topstep history to save)"
echo "Backup folder: $BK"

say "Step 3 of 7: installing the new code in both folders"
rsync -a --exclude ".env*" --exclude "data-local" --exclude ".venv" --exclude "*.command" "$SRC"/ "$QT"/ || fail "copy to ~/quant-trader"
rsync -a --exclude ".env*" --exclude "data-local" --exclude ".venv" --exclude "*.command" "$SRC"/ "$TS"/ || fail "copy to the Topstep folder"
# Launchers: copy then rename, so a running script is never overwritten in place.
for f in "$SRC"/scripts/mac/*.command; do
  [ -e "$f" ] || continue
  cp "$f" "$QT/.new.command" && chmod +x "$QT/.new.command" && mv -f "$QT/.new.command" "$QT/$(basename "$f")"
done
cp "$SRC/scripts/Topstep_Start.command" "$HOME/Downloads/.ts.new.command" && chmod +x "$HOME/Downloads/.ts.new.command" \
  && mv -f "$HOME/Downloads/.ts.new.command" "$HOME/Downloads/Topstep_Start.command" && echo "Topstep_Start.command updated"
# The Dec 6 patch zip would put the OLD code back: retire it.
[ -f "$HOME/Downloads/topstep_patch_dec6.zip" ] && mv -f "$HOME/Downloads/topstep_patch_dec6.zip" "$HOME/Downloads/topstep_patch_dec6.zip.old" \
  && echo "old Dec 6 patch retired"

say "Step 4 of 7: updating Python packages"
"$PY" -m pip install -q --only-binary=bcrypt,llvmlite,numba -r "$QT/requirements.txt" || fail "pip install"

say "Step 5 of 7: checking the new code"
cd "$TS" || fail "Topstep folder"
"$PY" -c "import qt.topstep.runner, qt.projectx.adapter, qt.topstep.guard, qt.core.runner, qt.ibkr.adapter; print('imports OK')" \
  || fail "the new code does not load"
if "$PY" -c "import pytest" 2>/dev/null; then
  "$PY" -m pytest -q -p no:cacheprovider tests/test_topstep_runner.py tests/test_projectx.py tests/test_ibkr.py tests/test_topstep_compliance.py \
    || fail "the safety tests did not pass"
else
  echo "(pytest not installed: skipped the test run; the import check passed)"
fi

say "Step 6 of 7: clearing the Topstep Practice suspension from Dec 10"
if [ -f data-local/topstep/KILL ]; then
  big "The Topstep kill switch is ON. Left it ON. Tell Claude before starting the Topstep bot."
fi
"$PY" -m qt.topstep resume || fail "could not clear the suspension"
echo "On start, the bot re-syncs its expected position and balance with TopstepX by itself (only when the account is flat)."

say "Step 7 of 7: restarting the IBKR paper bot"
cd "$QT" || fail "~/quant-trader"
mkdir -p data-local
[ -f data-local/qt-local.log ] && cp data-local/qt-local.log "data-local/qt-local-$STAMP.log"
.venv/bin/python -m qt.local ibkr-resume || true
echo "(If MNQ positions the bot did not open are still at IBKR, it pauses itself again at the open and closes them at 12:59 PM Pacific.)"
nohup caffeinate -i .venv/bin/python -m qt.local >> data-local/qt-local.log 2>&1 &
sleep 8
.venv/bin/python -m qt.local status || true

big "UPDATE DONE. Opening Topstep_Start in a new window now."
echo "Keep the Mac plugged in, lid open. IB Gateway must be logged in (Paper) before 6:30 AM Pacific."
open -a Terminal "$HOME/Downloads/Topstep_Start.command"
sleep 1; pbcopy < "$OUT"
echo "Results are copied: paste them to Claude (Cmd+V). Also saved in Downloads/monday_update_results.txt"
read -r -p "Press Enter to close this window (the bots keep running)"
