#!/usr/bin/env bash
# Exporte une journée comptable en CSV pour Spark. Usage : export_day.sh AAAA-MM-JJ DOSSIER
# Connexion par les variables libpq. PSQL permet de passer par docker/kubectl exec.
set -Eeuo pipefail
day="${1:?jour AAAA-MM-JJ}" out="${2:?dossier}"
[[ $day =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || { echo "date invalide : $day" >&2; exit 1; }
read -ra psql_cmd <<<"${PSQL:-psql}"
mkdir -p "$out"
range="p.created_at >= DATE '$day' AND p.created_at < DATE '$day' + 1"

snapshot_copy() {
  # Écriture puis renommage : Spark ne lit jamais un fichier partiel.
  "${psql_cmd[@]}" -X -q -v ON_ERROR_STOP=1 -c "COPY ($2) TO STDOUT WITH (FORMAT csv, HEADER)" >"$out/$1.csv.part"
  mv "$out/$1.csv.part" "$out/$1.csv"
}
cutoff="$("${psql_cmd[@]}" -X -qAt -c "SELECT now()")"
range="$range AND p.created_at < '$cutoff'"
# Le grand livre est extrait en second : tout paiement réglé du premier extrait y figure forcément.
snapshot_copy payments "SELECT p.id, p.debtor_iban, p.creditor_iban, p.amount_cents, p.status FROM titan.payments p WHERE $range"
snapshot_copy ledger "SELECT l.payment_id, l.direction, l.amount_cents FROM titan.ledger_entries l JOIN titan.payments p ON p.id = l.payment_id WHERE $range"
wc -l "$out"/payments.csv "$out"/ledger.csv
