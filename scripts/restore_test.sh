#!/usr/bin/env bash
# Prouve qu'une sauvegarde est exploitable : restauration dans une base jetable, puis contrôles métier.
# Ne touche jamais à la base de production. Usage : restore_test.sh FICHIER.dump
. "$(dirname "$0")/lib.sh"
file="${1:?usage : restore_test.sh FICHIER.dump}"
[[ -f "$file.sha256" ]] || die "empreinte absente"
(cd "$(dirname "$file")" && sha256sum --quiet -c "$(basename "$file").sha256") || die "sauvegarde corrompue"

db="restore_test_$$"
pg() { compose exec -T postgres "$@"; }
trap 'pg dropdb -U titan_owner --if-exists "$db" || true' EXIT
start=$SECONDS
pg createdb -U titan_owner "$db"
pg pg_restore -U titan_owner -d "$db" --exit-on-error --no-owner <"$file"
query() { pg psql -U titan_owner -d "$db" -qAtc "$1"; }

[[ "$(query 'SELECT count(*) > 0 FROM titan.accounts')" == t ]] || die "aucun compte restauré"
[[ "$(query 'SELECT count(*) FROM titan.v_ledger_imbalance')" == 0 ]] || die "grand livre déséquilibré"
log INFO "restauration valide : $(query 'SELECT count(*) FROM titan.payments') paiements en $((SECONDS - start)) s"
