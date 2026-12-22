"""Batch de fin de journée : export -> rapprochement Spark -> archivage Oracle -> purge.

Un écart de rapprochement ouvre un incident et bloque l'archivage : on n'archive jamais
une journée dont les comptes ne sont pas justes."""

from __future__ import annotations

import json
import os
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.decorators import dag, task
from airflow.operators.bash import BashOperator
from airflow.sensors.filesystem import FileSensor
from airflow.utils.trigger_rule import TriggerRule

HOME = os.getenv("TITAN_HOME", "/opt/titan")
WORK = os.getenv("TITAN_BATCH_DIR", "/var/titan/batch") + "/{{ ds }}"


def notify_failure(context) -> None:
    """Un échec définitif de tâche devient un incident ServiceNow."""
    from titan_aiops.itsm import ItsmClient

    ti = context["task_instance"]
    ItsmClient().open_incident(f"Batch EOD en échec : {ti.task_id}", f"Journée {context['ds']}\nLogs : {ti.log_url}",
                               "critical", f"eod:{context['ds']}:{ti.task_id}")


@dag(
    dag_id="titan_eod",
    schedule="30 1 * * *",
    start_date=pendulum.datetime(2026, 1, 1, tz="Europe/Paris"),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=3),
    default_args={"owner": "prod-engineering", "retries": 3, "retry_delay": timedelta(minutes=2),
                  "retry_exponential_backoff": True, "on_failure_callback": notify_failure},
    tags=["titan", "eod", "critique"],
    doc_md=__doc__,
)
def titan_eod():
    wait_clearing = FileSensor(
        task_id="wait_clearing_file", filepath=f"{WORK}/clearing.csv", poke_interval=60,
        timeout=int(timedelta(hours=2).total_seconds()), mode="reschedule")

    export = BashOperator(task_id="export_postgres", bash_command=f"{HOME}/batch/export_day.sh {{{{ ds }}}} {WORK} ")

    spark = BashOperator(
        task_id="spark_reconciliation",
        # Code 3 = écarts : le calcul a réussi, c'est la tâche suivante qui décide.
        bash_command=(f"spark-submit --master ${{SPARK_MASTER:-local[2]}} {HOME}/batch/spark/reconciliation.py "
                      f"--day {{{{ ds }}}} --input {WORK} --output {WORK}/out || [ $? -eq 3 ]"))

    @task.branch
    def check(ds: str) -> str:
        folder = Path(os.getenv("TITAN_BATCH_DIR", "/var/titan/batch"), ds, "out/summary")
        summary = json.loads(next(folder.glob("part-*")).read_text())
        return "open_incident" if summary["anomalies"] else "archive_oracle"

    @task(retries=5)
    def open_incident(ds: str) -> None:
        from titan_aiops.itsm import ItsmClient

        folder = Path(os.getenv("TITAN_BATCH_DIR", "/var/titan/batch"), ds, "out/summary")
        summary = next(folder.glob("part-*")).read_text()
        ItsmClient().open_incident(f"Rapprochement {ds} : écarts détectés",
                                   f"{summary}\nRunbook : RB-09-reconciliation", "critical", f"recon:{ds}")

    @task
    def archive_oracle(ds: str) -> int:
        """Chargement par lots puis validation dans pkg_archive. Rejouable."""
        import csv

        import oracledb

        path = Path(os.getenv("TITAN_BATCH_DIR", "/var/titan/batch"), ds, "payments.csv")
        with path.open(encoding="utf-8") as file:
            rows = [(r["id"], r["debtor_iban"], r["creditor_iban"], int(r["amount_cents"]), r["status"])
                    for r in csv.DictReader(file) if r["status"] != "PENDING"]
        batch = f"EOD-{ds}"
        with oracledb.connect(user=os.environ["ORACLE_USER"], password=os.environ["ORACLE_PASSWORD"],
                              dsn=os.environ["ORACLE_DSN"]) as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM payments_staging WHERE batch_id = :1", [batch])
            for start in range(0, len(rows), 10_000):
                cur.executemany(
                    """INSERT INTO payments_staging
                       (id, debtor_iban, creditor_iban, amount_cents, currency, status, created_at, batch_id)
                       VALUES (:1, :2, :3, :4, 'EUR', :5, TO_DATE(:6, 'YYYY-MM-DD'), :7)""",
                    [(*row, ds, batch) for row in rows[start:start + 10_000]])
            cur.callproc("pkg_archive.load_batch", [batch, pendulum.parse(ds).naive(), len(rows)])
        return len(rows)

    purge = BashOperator(
        task_id="purge_outbox", trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
        bash_command=("psql -X -v ON_ERROR_STOP=1 -c "
                      "\"DELETE FROM titan.outbox WHERE published_at < now() - INTERVAL '7 days'\""))

    decision = check()
    wait_clearing >> export >> spark >> decision
    decision >> open_incident()
    decision >> archive_oracle() >> purge


titan_eod()
