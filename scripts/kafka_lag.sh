#!/usr/bin/env bash
# Retard du groupe de règlement. Code retour 2 si le total dépasse le seuil. Usage : kafka_lag.sh [seuil]
. "$(dirname "$0")/lib.sh"
threshold="${1:-1000}"
report="$(compose exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server localhost:9092 \
  --describe --group titan-settlement 2>/dev/null)"
awk -v max="$threshold" '
  $1 == "titan-settlement" && $6 ~ /^[0-9]+$/ { printf "%-22s partition %-3s retard %s\n", $2, $3, $6; total += $6; n++ }
  END { if (!n) { print "aucune partition assignée"; exit 2 } print "TOTAL " total; exit (total > max ? 2 : 0) }' <<<"$report"
