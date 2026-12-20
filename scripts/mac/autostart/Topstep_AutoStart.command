#!/bin/bash
# Opened automatically (at Mac login, or by the watchdog if the bot stopped). Same as double-clicking
# Topstep_Start, except it respects Stop_Topstep_Bot (the owner's "keep it off").
DIR="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
if [ -f "$DIR/data-local/topstep/AUTOSTART_OFF" ]; then
  echo "The Topstep bot was stopped with Stop_Topstep_Bot, so it is not started automatically."
  echo "To start it: double-click Topstep_Start in Downloads."
  sleep 10; exit 0
fi
export QT_AUTOSTART=1
exec /bin/bash "$HOME/Downloads/Topstep_Start.command"
