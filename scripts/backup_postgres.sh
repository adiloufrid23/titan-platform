#!/usr/bin/env bash
# Sauvegarde logique PostgreSQL : écriture atomique, empreinte, rétention.
# Usage : backup_postgres.sh [dossier]   RETENTION_DAYS=14 par défaut
. "$(dirname "$0")/lib.sh"
need docker sha256sum
single_instance backup
dest="${1:-$ROOT/backups}" keep="${RETENTION_DAYS:-14}"
[[ $keep =~ ^[1-9][0-9]*$ ]] || die "RETENTION_DAYS invalide : $keep"
mkdir -p "$dest"
file="$dest/titan-$(date -u +%Y%m%dT%H%M%SZ).dump"
trap 'rm -f "$file.part"' EXIT

compose exec -T postgres pg_dump -U titan_owner -d titan --format=custom --compress=6 >"$file.part"
# Une archive tronquée échoue ici, avant de prendre la place d'une bonne sauvegarde.
compose exec -T postgres pg_restore --list <"$file.part" >/dev/null || die "archive illisible"
mv "$file.part" "$file"
(cd "$dest" && sha256sum "$(basename "$file")" >"$(basename "$file").sha256")

# La purge ne s'exécute qu'après une sauvegarde réussie.
find "$dest" -maxdepth 1 -name 'titan-*.dump*' -mtime "+$keep" -delete
log INFO "sauvegarde $file ($(du -h "$file" | cut -f1))"
printf '%s\n' "$file"
