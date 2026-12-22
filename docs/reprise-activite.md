# Sauvegarde et reprise d'activité

| Scénario | Perte maximale (RPO) | Durée visée (RTO) | Moyen |
|---|---|---|---|
| Pod ou noeud perdu | 0 | moins de 2 min | Kubernetes replanifie, Kafka et l'outbox retiennent |
| Zone GCP perdue | 0 | moins de 5 min | Cloud SQL régional, cluster GKE régional |
| Erreur humaine (`DELETE`) | quelques secondes | 1 h | Restauration à un instant précis (PITR, 7 jours) |
| Région perdue | 24 h | 4 h | Sauvegarde logique dans le bucket, Terraform dans une autre région |

Les durées sont des objectifs de conception. Elles doivent être mesurées lors d'un exercice avant d'être annoncées.

## Sauvegarder et prouver

```bash
make backup
```

La commande enchaîne sauvegarde, empreinte SHA-256, **restauration dans une base jetable** et contrôles métier.
Une sauvegarde jamais restaurée n'est qu'un espoir.

## Restaurer pour de vrai

1. Arrêter les écritures : `docker compose stop payment-api payment-processor tcp-gateway`.
2. Conserver l'état actuel, même abîmé : `scripts/backup_postgres.sh /chemin/avant-restauration`.
3. Vérifier la sauvegarde choisie : `scripts/restore_test.sh fichier.dump`.
4. La restaurer dans une **nouvelle** base, puis basculer `DATABASE_URL`. L'ancienne reste disponible.
5. Relancer le processeur. Kafka peut contenir des paiements plus récents que la sauvegarde : ils partiront en DLQ
   (`paiement inconnu`). Les traiter avec le métier avant de rouvrir l'API.
6. Contrôler `titan.v_ledger_imbalance`, puis rouvrir l'API.
