#!/usr/bin/env bash
# Plugin Nagios : âge de la dernière sauvegarde. Usage : check_backup_age.sh DOSSIER WARN_H CRIT_H
dir="${1:-}" warn="${2:-26}" crit="${3:-50}"
[[ -d $dir && $warn =~ ^[0-9]+$ && $crit =~ ^[0-9]+$ ]] || { echo "UNKNOWN - dossier ou seuil invalide"; exit 3; }
latest="$(find "$dir" -maxdepth 1 -name 'titan-*.dump' -size +0 -printf '%T@\n' | sort -n | tail -1)"
[[ -n $latest ]] || { echo "CRITICAL - aucune sauvegarde dans $dir"; exit 2; }
hours=$((($(date +%s) - ${latest%.*}) / 3600)) perf="age=${hours}h;$warn;$crit"
((hours >= crit)) && { echo "CRITICAL - sauvegarde vieille de $hours h | $perf"; exit 2; }
((hours >= warn)) && { echo "WARNING - sauvegarde vieille de $hours h | $perf"; exit 1; }
echo "OK - dernière sauvegarde il y a $hours h | $perf"
