#!/bin/bash
# Every 5 minutes on the server: write a plain-text health report to the private bucket (so the owner, or
# Claude with the deploy key, can check the bot without SSH) and apply a new release if one was published.
# The report holds container states, health endpoints, resources and recent log lines; never .env contents.
set -uo pipefail
APP=/opt/quant-trader
BUCKET="gs://$(cat /etc/qt-bucket 2>/dev/null)"
cd "$APP/repo" || exit 0
DOMAIN=$(grep -E '^DASHBOARD_DOMAIN=' "$APP/.env" | cut -d= -f2-)
OUT=$(mktemp)
# dashboard self-test: signs in like a browser and loads every tab's data; a failure means a blank/broken tab.
# On failure the api container is restarted once and the test repeated; failures are logged as events.
# right after a deploy the api is still starting: give it up to 2 minutes before testing (no false alarm)
for _ in $(seq 1 24); do curl -s -m 5 -o /dev/null http://127.0.0.1:8080/api/health && break; sleep 5; done
# restart any service that exited and was not brought back (e.g. autoheal exited 2026-11-29 and stayed down)
if docker compose ps -a --format '{{.Name}} {{.State}}' | grep -q ' exited'; then
  docker compose up -d --no-build --no-recreate >/dev/null 2>&1 || true
fi
SELFTEST=$(docker compose exec -T api python -m qt.api.selftest --record 2>&1)
if ! echo "$SELFTEST" | grep -q "dashboard_selftest: OK"; then
  # recreate rather than restart: after a forced reboot "exec" into the old api container failed with a missing
  # overlayfs path (2026-11-30), and a plain restart kept that broken container
  docker compose up -d --no-build --no-deps --force-recreate api >/dev/null 2>&1 || true
  for _ in $(seq 1 12); do sleep 10; curl -s -m 5 -o /dev/null http://127.0.0.1:8080/api/health && break; done
  SELFTEST="$SELFTEST
after restarting api:
$(docker compose exec -T api python -m qt.api.selftest --record 2>&1)"
fi
{
  echo "time_utc: $(date -u +%FT%TZ)"
  echo "release: $(cat "$APP/release.txt" 2>/dev/null)"
  echo "uptime: $(uptime -p)"
  echo "dashboard: https://$DOMAIN"
  echo "$SELFTEST" | grep "dashboard_selftest:" | tail -1
  echo "--- containers"
  docker compose ps -a --format '{{.Name}} {{.State}} {{.Health}} {{.Status}}'
  echo "--- api /api/health (local)"
  curl -s -m 10 http://127.0.0.1:8080/api/health; echo
  echo "--- dashboard over public HTTPS"
  curl -s -m 15 -o /dev/null -w 'http=%{http_code} tls_verify=%{ssl_verify_result}\n' "https://$DOMAIN/api/health"
  echo "--- dashboard self-test (details)"
  echo "$SELFTEST"
  echo "--- heartbeats and recent events (database)"
  docker compose exec -T api python - <<'PY' 2>&1 | head -150
import sqlite3
c = sqlite3.connect("file:/app/data/qt.db?mode=ro", uri=True, timeout=5)
for r in c.execute("SELECT component, ts, status, substr(COALESCE(detail, ''), 1, 300) FROM heartbeats"):
    print("hb", *r)
for r in c.execute("SELECT ts, level, kind, substr(replace(message, char(10), ' | '), 1, 200) FROM events "
                   "ORDER BY rowid DESC LIMIT 20"):
    print("ev", *r)
import json as _jj
r = c.execute("SELECT v FROM kv WHERE k='daytrade_state'").fetchone()
if r:
    d = _jj.loads(r[0])
    for sym, p in (d.get("pos") or {}).items():
        print("dtpos", sym, p.get("sleeve"), p.get("side"), p.get("qty"), p.get("status"), p.get("day"),
              "exit_cid=" + str(p.get("exit_cid")), "stop=" + str(p.get("stop_px")))
    print("dtday", d.get("day"), "halted", d.get("halted"), "noise_halt", d.get("noise_halt"), "done", d.get("done"))
for k in ("noise_ctl", "noise_guard", "mnq_check"):
    r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    if r:
        v = _jj.loads(r[0]); v.pop("days", None); v.pop("history", None)
        print("kv", k, str(v)[:400])
for r in c.execute("SELECT ts, kind, substr(message, 1, 300) FROM events WHERE kind IN ('dashboard_client', "
                   "'dashboard_selftest') AND ts >= strftime('%Y-%m-%dT%H:%M:%S', 'now', '-2 hours') ORDER BY rowid DESC LIMIT 5"):
    print("dashboard_problem", *r)
for k in ("daily_cycle_done", "universe_date", "risk_limits", "upcoming_done", "optbook_last"):
    r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    print("kv", k, r[0] if r else None)
import json as _j
r = c.execute("SELECT v FROM kv WHERE k='guardian_status'").fetchone()
if r:
    g = _j.loads(r[0])
    print("guardian", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in g.items()
                       if k in ("can_open_new", "blocking_reasons", "equity", "risk_capacity_per_trade",
                                "daily_budget_left", "weekly_budget_left", "drawdown_budget_left")})
r = c.execute("SELECT v FROM kv WHERE k='audit'").fetchone()
if r:
    a = _j.loads(r[0])
    for ch in a.get("checks", []):
        print("audit", a.get("at", "")[:16], ch["status"], ch["name"], ch["detail"][:200])
r = c.execute("SELECT v FROM kv WHERE k='crypto_scan'").fetchone()
if r:
    import json as _j
    cs = _j.loads(r[0])
    print("crypto_scan", cs.get("at"), "pairs", cs.get("pairs"), "scanned", cs.get("scanned"), "evaluated",
          cs.get("evaluated"), "signals", len(cs.get("signals", [])))
try:
    for r in c.execute("SELECT strategy, engine, status, COUNT(*), round(SUM(COALESCE(pnl, 0)), 2) FROM book_trades "
                       "GROUP BY strategy, engine, status ORDER BY 4 DESC LIMIT 20"):
        print("book", *r)
    for r in c.execute("SELECT contract, status, entry_premium, last_bid, pnl, exit_reason FROM options_trades "
                       "ORDER BY entry_time DESC LIMIT 5"):
        print("option", *r)
except sqlite3.OperationalError:
    pass
for r in c.execute("SELECT strategy, status, COUNT(*) FROM opportunities WHERE ts >= date('now') "
                   "GROUP BY strategy, status ORDER BY 3 DESC LIMIT 15"):
    print("opp", *r)
for r in c.execute("SELECT ts, symbol, strategy, status, round(score,1), substr(reason, 1, 160) FROM opportunities "
                   "WHERE ts >= date('now') AND status != 'REJECT' ORDER BY score DESC LIMIT 8"):
    print("top", *r)
for r in c.execute("SELECT symbol, strategy, status, notional, entry_price, stop_price, exit_price, "
                   "round(COALESCE(pnl, 0), 2), exit_reason, entry_time, exit_time FROM trades "
                   "WHERE status IN ('open', 'pending') OR session >= date('now')"):
    print("trade", *r)
PY
  echo "--- daytrade log (last 25 lines)"
  docker compose logs --no-color --tail 25 daytrade 2>&1 | cut -c1-300
  echo "--- container resources"
  docker stats --no-stream --format '{{.Name}} cpu={{.CPUPerc}} mem={{.MemUsage}}'
  echo "--- resources"
  free -m | head -3; df -h / | tail -1
  echo "--- clock"
  timedatectl show -p NTPSynchronized --value | sed 's/^/ntp_synchronized=/'
  echo "--- engine log (last 60 lines)"
  docker compose logs --no-color --tail 60 engine 2>&1 | sed -E 's/(key|secret|token|password)[^ ]*=[^ ]+/\1=<redacted>/Ig'
  echo "--- api log (last 20 lines)"
  docker compose logs --no-color --tail 20 api 2>&1 | sed -E 's/(key|secret|token|password)[^ ]*=[^ ]+/\1=<redacted>/Ig'
  echo "--- research log (last 30 lines)"
  docker compose logs --no-color --tail 30 research 2>&1 | sed -E 's/(key|secret|token|password)[^ ]*=[^ ]+/\1=<redacted>/Ig'
} > "$OUT" 2>&1
gcloud storage cp "$OUT" "$BUCKET/status/health.txt" >/dev/null || echo "qt-health: upload to $BUCKET failed" >&2
cat "$OUT"   # also to stdout: journal, and Cloud Logging when run from the boot script
rm -f "$OUT"

# self-update: a new release pointer -> re-run the boot script (idempotent; the engine reconciles on restart)
NEW=$(gcloud storage cat "$BUCKET/release.txt" 2>/dev/null || true)
# a settings-only change (new .env in Secret Manager, same code) must be applied too
PROJECT=$(curl -s -m 5 -H "Metadata-Flavor: Google" http://metadata.google.internal/computeMetadata/v1/project/project-id)
NEWENV=$(gcloud secrets versions access latest --secret=qt-env --project="$PROJECT" 2>/dev/null \
  | sed "s/^DASHBOARD_DOMAIN=auto\$/DASHBOARD_DOMAIN=$DOMAIN/" || true)
ENV_CHANGED=0
if [ -n "$NEWENV" ] && [ "$NEWENV" != "$(cat "$APP/.env")" ]; then ENV_CHANGED=1; fi
if { [ -n "$NEW" ] && [ "$NEW" != "$(cat "$APP/release.txt" 2>/dev/null)" ]; } || [ "$ENV_CHANGED" = 1 ]; then
  google_metadata_script_runner startup >/var/log/qt-update.log 2>&1 || true
fi
