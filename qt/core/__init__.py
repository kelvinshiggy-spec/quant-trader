"""Broker-independent core (owner requirement 2026-12-02): strategy logic, risk/account rules and execution adapters
are separate layers. Strategies see only bars and return target positions; risk turns a target into a size under the
account's rules (prop firm or personal, from qt/core/config/accounts.json); an execution adapter maps the instrument to a
platform and places orders. Adding a broker or prop firm = a new adapter or a new config entry, not a strategy change."""
