#!/usr/bin/env bash
# Plugin Nagios : disponibilité et temps de réponse HTTP. Usage : check_titan_api.sh URL WARN_MS CRIT_MS [CA]
url="${1:-}" warn="${2:-300}" crit="${3:-1000}" ca="${4:-}"
[[ -n $url && $warn =~ ^[0-9]+$ && $crit =~ ^[0-9]+$ ]] || { echo "UNKNOWN - usage : $0 URL WARN_MS CRIT_MS [CA]"; exit 3; }
if ! out="$(curl --noproxy '*' -sS -m 10 ${ca:+--cacert "$ca"} -o /dev/null -w '%{http_code} %{time_total}' "$url" 2>&1)"; then
  echo "CRITICAL - ${out%%$'\n'*}"; exit 2
fi
read -r code seconds <<<"$out"
ms="$(LC_ALL=C awk -v s="$seconds" 'BEGIN { printf "%d", s * 1000 }')"
perf="time=${ms}ms;$warn;$crit;0"
[[ $code == 200 ]] || { echo "CRITICAL - HTTP $code | $perf"; exit 2; }
((ms >= crit)) && { echo "CRITICAL - ${ms} ms | $perf"; exit 2; }
((ms >= warn)) && { echo "WARNING - ${ms} ms | $perf"; exit 1; }
echo "OK - HTTP 200 en ${ms} ms | $perf"
