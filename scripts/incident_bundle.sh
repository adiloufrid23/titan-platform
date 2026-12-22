#!/usr/bin/env bash
# Photographie de la plateforme pendant un incident, avant tout redémarrage. Secrets et IBAN masqués.
. "$(dirname "$0")/lib.sh"
need docker tar curl
name="incident-$(date -u +%Y%m%dT%H%M%SZ)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
mkdir -p "$work/$name" "$ROOT/reports"
mask() { sed -E 's/\b([A-Z]{2}[0-9]{2})[A-Z0-9]{6,26}([A-Z0-9]{4})\b/\1****\2/g; s#(://[^:/ ]+:)[^@ ]+@#\1***@#g'; }
# Une collecte qui échoue est notée dans son fichier, elle n'arrête pas les autres.
collect() { local out=$1; shift; { timeout 30 "$@" 2>&1 || echo "[collecte en échec : code $?]"; } | mask >"$work/$name/$out"; }

# `timeout` n'exécute que des programmes, pas des fonctions du shell.
dc=(docker compose --project-directory "$ROOT")
collect containers.txt "${dc[@]}" ps -a
collect stats.txt docker stats --no-stream
collect logs.txt "${dc[@]}" logs --since 30m --timestamps
collect kafka.txt "$ROOT/scripts/kafka_lag.sh"
collect alerts.json curl --noproxy '*' -fsS http://127.0.0.1:9090/api/v1/alerts
collect postgres.txt bash -c "docker compose --project-directory '$ROOT' exec -T postgres psql -U titan_owner -d titan <'$ROOT/database/postgres/ops/diagnostics.sql'"
collect system.txt bash -c 'uptime; free -m; df -h; ss -s'
tar -C "$work" -czf "$ROOT/reports/$name.tar.gz" "$name"
log INFO "dossier d'incident : reports/$name.tar.gz"
