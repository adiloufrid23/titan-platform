#!/usr/bin/env bash
# État de la plateforme en une page. Code retour 0 = sain, 1 = au moins un contrôle en échec.
. "$(dirname "$0")/lib.sh"
need docker curl
load_env
failed=0
check() {
  local label=$1; shift
  if "$@" >/dev/null 2>&1; then printf '  \e[32mOK\e[0m    %s\n' "$label"
  else printf '  \e[31mECHEC\e[0m %s\n' "$label"; failed=1; fi
}
http() { curl --noproxy '*' -fsS -m 5 "$@"; }
sql() { compose exec -T postgres psql -U titan_owner -d titan -qAtc "$1"; }
is_zero() { [[ "$(sql "$1")" == 0 ]]; }

echo "TITAN - $(date '+%F %T')"
check "API via Apache (TLS)" http --cacert "$ROOT/deploy/apache/certs/server.crt" https://localhost:8443/health/live
check "Passerelle TCP" timeout 3 bash -c '</dev/tcp/127.0.0.1/7000'
check "PostgreSQL" sql "SELECT 1"
check "Kafka" compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list
check "Prometheus" http http://127.0.0.1:9090/-/ready
check "Alertmanager" http http://127.0.0.1:9093/-/ready
check "Grafana" http http://127.0.0.1:3000/api/health
check "Aucun paiement bloqué" is_zero "SELECT stuck FROM titan.v_payment_health"
check "Grand livre équilibré" is_zero "SELECT count(*) FROM titan.v_ledger_imbalance"
exit "$failed"
