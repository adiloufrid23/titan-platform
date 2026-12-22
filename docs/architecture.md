# Architecture et choix

## Vie d'un paiement

1. L'API valide la requête (clé IBAN modulo 97, montant entier en centimes) et exige une clé d'idempotence.
2. Dans **une seule transaction**, elle écrit le paiement `PENDING` et un événement dans `outbox`. Elle répond 202.
3. Le relais lit l'outbox, publie dans Kafka, et ne marque la ligne qu'après l'accusé de réception.
4. Le processeur relit le paiement **en base**, verrouille les deux comptes, décide, écrit débit, crédit et soldes.
5. L'offset Kafka est validé après la transaction. Un message relu est reconnu et ignoré.

## Décisions

| Choix | Alternative écartée | Raison |
|---|---|---|
| Outbox transactionnelle | Écrire en base puis publier dans Kafka | Entre les deux écritures, une panne perd l'événement ou en crée un sans paiement |
| Au moins une fois + idempotence | « Exactement une fois » de Kafka | Cette garantie ne couvre pas une base externe ; l'idempotence, si |
| Clé Kafka = IBAN débiteur | Répartition aléatoire | Ordre garanti par compte. Contrepartie : un compte très actif n'est pas parallélisable |
| Montants en centimes `BIGINT` | `float` | 0,1 + 0,2 ≠ 0,3 : inacceptable en comptabilité |
| Grand livre en ajout seul (trigger) | Discipline des développeurs | Une règle comptable se garantit dans la base |
| `FOR NO KEY UPDATE`, comptes triés | `FOR UPDATE` | Voir le [post-mortem 001](post-mortem-001.md) |
| Sonde de vivacité sans la base | Tester PostgreSQL | Une panne de base ferait redémarrer tous les pods en boucle |
| Alertes sur vitesse de consommation du budget d'erreur | Seuil fixe | Réveille pour un impact réel, pas pour trois erreurs isolées |
| Alerte sur les paiements bloqués | Seulement CPU et mémoire | Tout peut être vert techniquement pendant que l'argent ne circule plus |
| Kustomize | Helm | Un seul produit et quatre environnements : pas besoin d'un langage de gabarit |

## Objectifs de service

| Indicateur | Objectif | Mesure |
|---|---|---|
| Disponibilité de l'API | 99,9 % sur 30 jours (43 min d'erreur) | `1 - titan:http_error_ratio` |
| Latence p95 | moins de 500 ms | `titan:http_latency_p95:rate5m` |
| Règlement | aucun paiement en attente plus de 5 min | `titan_payments_stuck` |

## Sécurité

- Réseau : PostgreSQL et Kafka sur un réseau interne sans sortie ; NetworkPolicies fermées par défaut.
- Conteneurs : utilisateur non root, système de fichiers en lecture seule, aucune capability, profil `restricted`.
- Base : l'application n'est pas propriétaire du schéma ; supervision et IA utilisent un compte en lecture seule.
- Secrets : générés localement, Secret Manager et External Secrets en production, OIDC pour la CI (aucune clé stockée).
- Données : IBAN masqués dans Logstash, dans les dossiers d'incident et avant tout envoi à un modèle de langage.

## Limites connues

- Compose n'a qu'un broker Kafka et une base : la haute disponibilité relève des environnements Kubernetes et GCP.
- La règle de vélocité compte aussi les paiements rejetés, volontairement : une rafale reste suspecte.
- Kafka est en clair sur le réseau interne local. En production, ajouter TLS et SASL dans la configuration client.
- Une seule clé API partagée. Un vrai service utiliserait OAuth2 ou mTLS par client.
