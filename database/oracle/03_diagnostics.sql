-- Boîte à outils d'astreinte Oracle (compte avec SELECT_CATALOG_ROLE).
SET LINESIZE 200 PAGESIZE 100
PROMPT == Tablespaces au-dessus de 80 % ==
SELECT tablespace_name, ROUND(used_percent, 1) AS pct
FROM dba_tablespace_usage_metrics WHERE used_percent > 80 ORDER BY 2 DESC;

PROMPT == Sessions bloquées ==
SELECT s.sid, s.serial#, s.username, s.blocking_session, s.seconds_in_wait, s.event
FROM v$session s WHERE s.blocking_session IS NOT NULL;

PROMPT == Top 10 SQL par temps écoulé ==
SELECT sql_id, executions, ROUND(elapsed_time / 1e6, 1) AS elapsed_s,
       ROUND(elapsed_time / NULLIF(executions, 0) / 1e3, 1) AS ms_par_exec, SUBSTR(sql_text, 1, 80) AS sql
FROM v$sqlarea ORDER BY elapsed_time DESC FETCH FIRST 10 ROWS ONLY;

PROMPT == Sauvegardes RMAN des 7 derniers jours ==
SELECT start_time, input_type, status, output_bytes_display
FROM v$rman_backup_job_details WHERE start_time > SYSDATE - 7 ORDER BY start_time DESC;

PROMPT == Retard Data Guard ==
SELECT name, value, time_computed FROM v$dataguard_stats WHERE name IN ('apply lag', 'transport lag');
