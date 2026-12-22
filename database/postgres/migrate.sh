#!/usr/bin/env bash
# Applique les migrations SQL dans l'ordre, une seule fois, avec contrôle d'intégrité.
# Connexion via les variables libpq standard (PGHOST, PGUSER, PGPASSWORD...).
set -Eeuo pipefail
dir="${1:-$(cd "$(dirname "$0")" && pwd)/migrations}"
sql() { psql -X -v ON_ERROR_STOP=1 -qAt "$@"; }

sql -c "CREATE TABLE IF NOT EXISTS public.schema_history(
  version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"

for file in "$dir"/V*.sql; do
  version="$(basename "$file" .sql)"
  checksum="$(sha256sum "$file" | cut -d' ' -f1)"
  known="$(sql -c "SELECT checksum FROM public.schema_history WHERE version = '$version'")"
  if [[ -z "$known" ]]; then
    # Migration et historique dans la même transaction : tout ou rien.
    { cat "$file"; echo "INSERT INTO public.schema_history(version, checksum) VALUES ('$version', '$checksum');"; } |
      sql --single-transaction -f - >/dev/null
    echo "appliquée   $version"
  elif [[ "$known" != "$checksum" ]]; then
    echo "ERREUR: $version a été modifiée après application" >&2
    exit 1
  else
    echo "déjà en place $version"
  fi
done
