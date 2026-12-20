"""Owner alerts on the Mac (free, local): every risk alert, execution discrepancy, liquidation, suspension or connection
failure becomes a macOS notification with a sound, and a line in data-local/topstep/alerts.log. Trade closes are
logged and shown without a sound. Elsewhere (tests, Linux) only the log line is written."""
from __future__ import annotations

import datetime as dt
import platform
import subprocess
from pathlib import Path

LOUD = {"risk_alert", "blocked", "critical", "error", "disconnect"}


def _osa(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')[:220]


def make_notify(root, title="Topstep bot", run=subprocess.run, system=platform.system):
    root = Path(root)

    def notify(kind: str, text: str) -> None:
        try:
            with open(root / "alerts.log", "a") as f:
                f.write(f"{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} {kind} {text}\n")
        except OSError:
            pass
        if system() != "Darwin":
            return
        snd = ' sound name "Basso"' if kind in LOUD else ""
        try:
            run(["osascript", "-e", f'display notification "{_osa(text)}" with title "{_osa(title)}"{snd}'],
                timeout=5, check=False, capture_output=True)
        except Exception:  # noqa: BLE001 - an alert must never stop the bot
            pass
    return notify
