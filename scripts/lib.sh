#!/usr/bin/env bash
# Fonctions communes à tous les scripts d'exploitation.
set -Eeuo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export ROOT

log() { printf '%s [%-5s] %s\n' "$(date -u +%FT%TZ)" "$1" "${*:2}" >&2; }
die() { log ERROR "$*"; exit 1; }
need() { local c; for c in "$@"; do command -v "$c" >/dev/null || die "commande requise absente : $c"; done; }

# retry <essais> <pause_s> <commande...>
retry() {
  local tries=$1 pause=$2 i; shift 2
  for ((i = 1; i <= tries; i++)); do
    "$@" && return 0
    ((i < tries)) && sleep "$pause"
  done
  return 1
}

# Une seule exécution à la fois, même si cron se chevauche. Le verrou meurt avec le processus.
single_instance() {
  exec 9>"${TMPDIR:-/tmp}/titan-$1.lock"
  flock -n 9 || die "$1 est déjà en cours"
}

load_env() { [[ -f "$ROOT/.env" ]] || die ".env absent : lancez make env"; set -a; . "$ROOT/.env"; set +a; }
compose() { docker compose --project-directory "$ROOT" "$@"; }
