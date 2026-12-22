# Paiements bloqués en PENDING

**Déclencheur :** PaymentsStuck, OutboxBacklog

**Impact :** Argent non réglé : priorité maximale. Rien n'est perdu, tout est en base.

## Diagnostic

1. `SELECT * FROM titan.v_payment_health;`
2. `outbox_backlog` élevé : l'événement n'atteint pas Kafka (relais ou broker).
3. `outbox_backlog` nul : l'événement est dans Kafka, voir `make lag`.
4. Logs du processeur : `base indisponible` ou `relais outbox interrompu`.

## Actions

- **Processeur arrêté** : le redémarrer, il reprend où il s'était arrêté.
- **Kafka arrêté** : RB-03. Le relais republie seul au retour du broker.
- **Lag stable et non nul** : RB-05.
- **Tout est à zéro mais des paiements restent PENDING** : chercher leur `payment_id` en DLQ, RB-06.

## Fin d'incident

`stuck = 0` et `SELECT * FROM titan.v_ledger_imbalance` vide.
