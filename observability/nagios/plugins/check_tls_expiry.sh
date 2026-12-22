#!/usr/bin/env bash
# Plugin Nagios : jours restants avant expiration TLS. Usage : check_tls_expiry.sh HOTE PORT WARN_J CRIT_J
host="${1:-}" port="${2:-443}" warn="${3:-30}" crit="${4:-7}"
[[ -n $host ]] || { echo "UNKNOWN - usage : $0 HOTE PORT WARN_J CRIT_J"; exit 3; }
end="$(timeout 10 openssl s_client -connect "$host:$port" -servername "$host" </dev/null 2>/dev/null | openssl x509 -noout -enddate 2>/dev/null)"
[[ -n $end ]] || { echo "CRITICAL - aucun certificat lu sur $host:$port"; exit 2; }
days=$((($(date -d "${end#notAfter=}" +%s) - $(date +%s)) / 86400)) perf="days=$days;$warn;$crit"
((days <= crit)) && { echo "CRITICAL - expire dans $days j | $perf"; exit 2; }
((days <= warn)) && { echo "WARNING - expire dans $days j | $perf"; exit 1; }
echo "OK - expire dans $days j | $perf"
