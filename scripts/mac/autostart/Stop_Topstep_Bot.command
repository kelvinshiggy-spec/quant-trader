#!/bin/bash
# Stops the Topstep bot and keeps it off (no automatic restart) until you double-click Topstep_Start again.
# Use it only when you WANT the bot off. Open trades keep their stop and target at Topstep.
DIR="$HOME/Downloads/quant-trader-topstep/quant-trader-topstep"
mkdir -p "$DIR/data-local/topstep"
date -u +%FT%TZ > "$DIR/data-local/topstep/AUTOSTART_OFF"
pkill -f -- "-m qt.topstep run" && echo "Topstep bot stopped." || echo "The Topstep bot was not running."
echo "It will NOT start again by itself. To start it: double-click Topstep_Start in Downloads."
read -r -p "Press Enter to close"
