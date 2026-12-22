#!/usr/bin/env bash
# Génère .env (secrets aléatoires) et le certificat TLS local. N'écrase jamais l'existant.
. "$(dirname "$0")/lib.sh"
need openssl
if [[ ! -f "$ROOT/.env" ]]; then
  umask 077
  while IFS= read -r line; do
    [[ $line == *__GENERATE__ ]] && line="${line/__GENERATE__/$(openssl rand -hex 24)}"
    printf '%s\n' "$line"
  done <"$ROOT/.env.example" >"$ROOT/.env"
  log INFO ".env créé"
fi
certs="$ROOT/deploy/apache/certs"
if [[ ! -f "$certs/server.crt" ]]; then
  mkdir -p "$certs"
  openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj /CN=localhost \
    -addext subjectAltName=DNS:localhost,IP:127.0.0.1 \
    -keyout "$certs/server.key" -out "$certs/server.crt" 2>/dev/null
  log INFO "certificat auto-signé créé"
fi
