#!/bin/bash
# Updates the IBKR paper bot on this Mac from the newest quant-trader ZIP in ~/Downloads, then restarts it.
# Keeps your settings (.env.local), history (data-local) and Python setup (.venv). Does NOT resume trading:
# if the bot paused itself, it stays paused until you run resume-ibkr-bot.command.
set -e
cd ~/quant-trader
ZIP=$(ls -t ~/Downloads/quant-trader-claude-project-thread-lhypan*.zip 2>/dev/null | head -1)
if [ -z "$ZIP" ]; then echo "No quant-trader ZIP found in Downloads. Download it first."; exit 1; fi
echo "Updating from: $ZIP"
TMP=$(mktemp -d)
unzip -q "$ZIP" -d "$TMP"
SRC=$(find "$TMP" -maxdepth 1 -mindepth 1 -type d | head -1)
echo "Stopping the bot..."
pkill -if "python -m qt.local" || true
pkill -if "python -m qt.ibkr" || true
pkill -if "python -m qt.api.app" || true
sleep 3
rsync -a --exclude ".env.local" --exclude "data-local" --exclude ".venv" --exclude "*.command" "$SRC"/ ~/quant-trader/
# Replace launchers via a temp copy + mv so this running script is never overwritten in place.
for f in "$SRC"/scripts/mac/*.command; do
  [ -e "$f" ] || continue
  cp "$f" ~/quant-trader/.new.command && chmod +x ~/quant-trader/.new.command && mv -f ~/quant-trader/.new.command ~/quant-trader/"$(basename "$f")"
done
rm -rf "$TMP"
.venv/bin/pip install -q --only-binary=bcrypt,llvmlite,numba -r requirements.txt
# Keep the old log: save a dated copy, then append (never wipe it).
mkdir -p data-local
[ -f data-local/qt-local.log ] && cp data-local/qt-local.log "data-local/qt-local-$(date +%Y%m%d-%H%M).log"
echo "Starting the bot..."
nohup caffeinate -i .venv/bin/python -m qt.local >> data-local/qt-local.log 2>&1 &
sleep 8
.venv/bin/python -m qt.local status || true
echo; echo "Done. You can close this window."
