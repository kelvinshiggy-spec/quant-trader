"""Two things share the name qt.audit: the live engine's integrity checks (engine_checks.py, formerly qt/audit.py,
imported by qt/engine.py as `from .audit import run_audit`) and the 2026-12-01 research audit modules in this folder.
The package shadowed the module, which broke `from .audit import run_audit`; re-export keeps the engine import working."""
from .engine_checks import *  # noqa: F401,F403
from .engine_checks import run_audit, check_duplicates, check_ledger, check_stops, check_fills, check_data, check_limits  # noqa: F401
