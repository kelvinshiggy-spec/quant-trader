#!/bin/bash
# One double-click: starts the IBKR paper bot if it is not already running. Never resumes a pause by itself
# (a pause means the bot stopped for a reason; resume-ibkr-bot.command does that, after checking with Claude).
cd ~/quant-trader || { echo "quant-trader folder not found"; read -n1; exit 1; }
if ! nc -z 127.0.0.1 4002 2>/dev/null; then
  echo "IB Gateway is not running. Open IB Gateway, log in to Paper, then double-click this again."
  read -n1 -p "Press any key to close."; exit 1
fi
# macOS lists the process as "Python": match case-insensitively, and only the real bot command line.
if pgrep -if 'python -m qt\.local$' >/dev/null; then echo "Bot was already running."; else
  mkdir -p data-local
  [ -f data-local/qt-local.log ] && cp data-local/qt-local.log "data-local/qt-local-$(date +%Y%m%d-%H%M).log"
  nohup caffeinate -i .venv/bin/python -m qt.local >> data-local/qt-local.log 2>&1 &
  echo "Starting the bot..."; sleep 20
fi
.venv/bin/python -m qt.local status || true
echo; echo "Done. You can close this window."
