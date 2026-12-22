# Latence p95 supérieure à 500 ms

**Déclencheur :** ApiLatencyHigh

**Impact :** Expérience dégradée, risque de dépassement de délai côté clients.

## Diagnostic

1. Comparer p50 et p95 : si seul le p95 monte, quelques requêtes attendent un verrou.
2. Verrous et requêtes lentes : `diagnostics.sql`, puis logs PostgreSQL (seuil 500 ms).
3. CPU des pods : `kubectl -n titan top pods`.

## Actions

- **Verrous** : identifier le bloqueur, prévenir son propriétaire, puis `SELECT pg_terminate_backend(pid)`.
- **CPU saturé** : vérifier que le HPA n'est pas à son maximum.
- **Plan d'exécution dégradé** : `ANALYZE titan.payments`.

## Fin d'incident

p95 sous 300 ms pendant 10 minutes.
