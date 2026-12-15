#!/bin/bash
# Resume the Topstep bot after it paused itself (for example at the agreed $48,400 balance checkpoint).
# Only double-click this after you have decided, with Claude, to keep trading. It clears the pause; the running bot
# picks it up within a minute. It does not place any trade by itself.
PY="$HOME/quant-trader/.venv/bin/python"
cd "$HOME/Downloads/quant-trader-topstep/quant-trader-topstep" || { echo "Topstep folder not found"; read -r -p "Press Enter"; exit 1; }
"$PY" -m qt.topstep resume
printf "\n\033[1;7m  Done: the Topstep bot may trade again.  \033[0m\n\n"
read -r -p "Press Enter to close"
