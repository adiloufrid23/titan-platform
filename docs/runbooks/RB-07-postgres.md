# PostgreSQL saturé ou indisponible

**Déclencheur :** PostgresConnectionsHigh

**Impact :** Toute la chaîne dépend de cette base.

## Diagnostic

1. `make diag` : verrous, transactions longues, cache, tables à nettoyer.
2. Espace disque du volume de données.
3. `SELECT state, count(*) FROM pg_stat_activity GROUP BY 1;`

## Actions

- **Transactions oubliées** (`idle in transaction`) : coupées seules après 60 s ; sinon `pg_terminate_backend`.
- **Disque plein** : agrandir le volume. **Ne jamais supprimer de fichiers dans pg_wal.**
- **Base corrompue ou perdue** : bascule Cloud SQL, sinon restauration selon docs/reprise-activite.md.

## Fin d'incident

Connexions sous 60 %, `make health` entièrement vert.
