#!/usr/bin/env bash
# Crée ou met à jour les comptes de connexion. Rejouable : sert aussi à la rotation des mots de passe.
set -Eeuo pipefail
: "${APP_DB_PASSWORD:?}" "${READONLY_DB_PASSWORD:?}"
# psql -v + :'var' : échappement par psql, aucune concaténation dans le SQL.
psql -X -q -v ON_ERROR_STOP=1 -v app="$APP_DB_PASSWORD" -v ro="$READONLY_DB_PASSWORD" <<'SQL'
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
SELECT 'CREATE ROLE titan_svc LOGIN IN ROLE titan_app'
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'titan_svc') \gexec
SELECT 'CREATE ROLE titan_ro LOGIN IN ROLE titan_readonly, pg_monitor'
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'titan_ro') \gexec
ALTER ROLE titan_svc PASSWORD :'app';
ALTER ROLE titan_ro PASSWORD :'ro';
ALTER ROLE titan_ro SET default_transaction_read_only = on;
ALTER ROLE titan_ro SET statement_timeout = '10s';
SQL
echo "comptes titan_svc et titan_ro à jour"
