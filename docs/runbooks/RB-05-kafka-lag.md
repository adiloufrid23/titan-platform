# Retard du consommateur Kafka

**Déclencheur :** KafkaConsumerLag

**Impact :** Règlement retardé.

## Diagnostic

1. `make lag` : retard réparti ou sur une seule partition ?
2. Débit traité : `rate(titan_payments_processed_total[1m])`.
3. Durée d'un règlement : `titan_settlement_duration_seconds`.

## Actions

- **Pic de charge** : ajouter des réplicas, jusqu'à 6 (nombre de partitions).
- **Une seule partition** : un compte débiteur très actif, l'ordre par compte empêche de paralléliser. Attendre.
- **Règlements lents** : le problème est en base, RB-07.

## Fin d'incident

Lag inférieur à 100 et décroissant.
