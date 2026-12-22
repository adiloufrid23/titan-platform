#!/usr/bin/env bash
# Installe le modèle d'index et la politique de rétention. Rejouable.
set -Eeuo pipefail
url="${1:?usage: init.sh URL}"
dir="$(cd "$(dirname "$0")" && pwd)"
put() { curl -fsS -X PUT "$url/$1" -H 'content-type: application/json' --data-binary "@$dir/$2"; echo; }
put _index_template/titan-logs index-template.json
if curl -fs -o /dev/null "$url/_plugins/_ism/policies/titan-logs"; then
  echo "politique de rétention déjà en place"
else
  put _plugins/_ism/policies/titan-logs ism-policy.json
fi
