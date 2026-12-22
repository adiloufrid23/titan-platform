-- Boîte à outils d'astreinte PostgreSQL : psql -f diagnostics.sql
\echo '== Sessions bloquées et leurs bloqueurs =='
SELECT w.pid AS bloque, b.pid AS bloqueur, now() - w.query_start AS attente,
       left(w.query, 60) AS requete_bloquee, left(b.query, 60) AS requete_bloquante
FROM pg_stat_activity w
CROSS JOIN LATERAL unnest(pg_blocking_pids(w.pid)) AS x(pid)
JOIN pg_stat_activity b ON b.pid = x.pid;

\echo '== Transactions ouvertes depuis plus de 60 s =='
SELECT pid, usename, state, now() - xact_start AS duree, left(query, 80) AS requete
FROM pg_stat_activity
WHERE xact_start < now() - INTERVAL '60 seconds' ORDER BY xact_start;

\echo '== Taux de succès du cache (cible > 0.99) =='
SELECT datname, round(blks_hit::numeric / nullif(blks_hit + blks_read, 0), 4) AS cache_hit
FROM pg_stat_database WHERE datname = current_database();

\echo '== Tables à nettoyer (lignes mortes) =='
SELECT relname, n_live_tup, n_dead_tup, last_autovacuum
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 10;

\echo '== Index jamais utilisés =='
SELECT relname, indexrelname, pg_size_pretty(pg_relation_size(indexrelid)) AS taille
FROM pg_stat_user_indexes WHERE idx_scan = 0 ORDER BY pg_relation_size(indexrelid) DESC LIMIT 10;

\echo '== Santé métier =='
SELECT * FROM titan.v_payment_health;
\echo '== Déséquilibre comptable (doit être vide) =='
SELECT * FROM titan.v_ledger_imbalance;
