# Taux d'erreurs 5xx élevé sur l'API

**Déclencheur :** ApiErrorBudgetBurn

**Impact :** Les clients ne peuvent plus déposer de paiements. Ils réessaient avec la même clé d'idempotence : aucun doublon à craindre.

## Diagnostic

1. `make health` : la base répond-elle ?
2. Répartition : `sum by (route, status) (rate(titan_http_requests_total[5m]))`
3. Logs : service `payment-api`, niveau `ERROR`, 15 dernières minutes. Un 503 indique la base ; un 500 indique un bug.

## Actions

- **503 et PostgreSQL arrêté** : suivre RB-07.
- **500 apparus après une livraison** : retour arrière avec `kubectl -n titan rollout undo deploy/payment-api`.
- **503 avec base saine** : pool de connexions épuisé, chercher les verrous (`database/postgres/ops/diagnostics.sql`).

## Fin d'incident

`titan:http_error_ratio:rate5m` repasse sous 0,1 %.
