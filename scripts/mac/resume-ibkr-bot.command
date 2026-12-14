#!/bin/bash
# Lets the IBKR paper bot take new trades again after it paused itself. Only run this once IBKR Mobile shows
# NO open MNQ positions on the paper account.
cd ~/quant-trader && .venv/bin/python -m qt.local ibkr-resume
echo; echo "Done. You can close this window."
