# Écarts de rapprochement de fin de journée

**Déclencheur :** Incident ouvert par le DAG titan_eod

**Impact :** L'archivage Oracle est bloqué volontairement tant que l'écart n'est pas expliqué.

## Diagnostic

1. Lire `out/anomalies` dans le dossier du jour.
2. MISSING_CLEARING : absent du fichier externe, souvent réglé après la coupure de 23h59.
3. MISSING_LEDGER, LEDGER_AMOUNT, LEDGER_ON_REJECTED : **anomalie interne grave, escalade immédiate**.
4. DUPLICATE_CLEARING, UNKNOWN_CLEARING : erreur de la chambre de compensation.

## Actions

- **Fichier externe incomplet** : demander un renvoi, remplacer `clearing.csv`, relancer depuis `spark_reconciliation`.
- **Anomalie interne** : ne jamais modifier `ledger_entries` (interdit par trigger). Correction par écriture inverse, validée par la comptabilité.
- **Écart accepté par le métier** : le tracer dans l'incident, puis marquer `check` en succès et lancer `archive_oracle`.

## Fin d'incident

Zéro anomalie, ou écart accepté par écrit dans l'incident.
