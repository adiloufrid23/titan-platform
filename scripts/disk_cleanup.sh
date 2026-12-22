#!/usr/bin/env bash
# Compresse puis supprime les vieux logs d'un dossier. Simulation par défaut ; --apply pour agir.
# Usage : disk_cleanup.sh DOSSIER [--apply]   COMPRESS_DAYS=2  DELETE_DAYS=30
. "$(dirname "$0")/lib.sh"
dir="$(realpath -e "${1:?dossier}")" || die "dossier introuvable"
case "$dir" in
  / | /etc | /usr | /usr/* | /bin | /boot | /boot/* | /lib* | /home | /root | /var | /var/lib | /var/lib/*) die "dossier protégé : $dir" ;;
esac
apply=false; [[ "${2:-}" == --apply ]] && apply=true
compress="${COMPRESS_DAYS:-2}" delete="${DELETE_DAYS:-30}"

while IFS= read -r -d '' file; do
  # Un fichier encore ouvert ne libérerait aucun espace et casserait l'écrivain.
  if command -v fuser >/dev/null && fuser -s "$file" 2>/dev/null; then log WARN "ouvert, ignoré : $file"; continue; fi
  log INFO "compression $file"; $apply && gzip -9 -- "$file"
done < <(find "$dir" -xdev -type f -name '*.log*' ! -name '*.gz' -mtime "+$compress" -print0)

while IFS= read -r -d '' file; do
  log INFO "suppression $file"; $apply && rm -f -- "$file"
done < <(find "$dir" -xdev -type f -name '*.log*.gz' -mtime "+$delete" -print0)
$apply || log INFO "simulation terminée, rien n'a été modifié (--apply pour agir)"
