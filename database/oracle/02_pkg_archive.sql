CREATE OR REPLACE PACKAGE pkg_archive AS
    -- Charge le lot depuis le staging. Rejouable : un second appel ne duplique rien.
    PROCEDURE load_batch(p_batch_id     IN VARCHAR2,
                         p_business_day IN DATE,
                         p_expected     IN NUMBER);
    -- Supprime les partitions plus vieilles que la rétention légale.
    PROCEDURE purge(p_retention_months IN PLS_INTEGER DEFAULT 120);
END pkg_archive;
/
CREATE OR REPLACE PACKAGE BODY pkg_archive AS

    PROCEDURE log_failure(p_batch_id VARCHAR2, p_day DATE, p_message VARCHAR2) IS
        PRAGMA AUTONOMOUS_TRANSACTION; -- la trace survit au ROLLBACK de l'appelant
    BEGIN
        MERGE INTO archive_batches b
        USING (SELECT p_batch_id AS batch_id FROM dual) s ON (b.batch_id = s.batch_id)
        WHEN MATCHED THEN UPDATE SET b.status = 'FAILED', b.message = p_message, b.finished_at = SYSTIMESTAMP
        WHEN NOT MATCHED THEN INSERT (batch_id, business_day, row_count, total_cents, status, message)
             VALUES (p_batch_id, p_day, 0, 0, 'FAILED', p_message);
        COMMIT;
    END log_failure;

    PROCEDURE load_batch(p_batch_id IN VARCHAR2, p_business_day IN DATE, p_expected IN NUMBER) IS
        v_count NUMBER;
        v_total NUMBER;
    BEGIN
        SELECT COUNT(*), NVL(SUM(amount_cents), 0) INTO v_count, v_total
        FROM payments_staging WHERE batch_id = p_batch_id;

        IF v_count <> p_expected THEN
            RAISE_APPLICATION_ERROR(-20001,
                'Lot ' || p_batch_id || ' : ' || v_count || ' lignes au lieu de ' || p_expected);
        END IF;

        MERGE INTO payments_archive a
        USING (SELECT * FROM payments_staging WHERE batch_id = p_batch_id) s
        ON (a.id = s.id AND a.created_at = s.created_at)
        WHEN NOT MATCHED THEN INSERT
            (id, debtor_iban, creditor_iban, amount_cents, currency, status, created_at, settled_at, batch_id)
            VALUES (s.id, s.debtor_iban, s.creditor_iban, s.amount_cents, s.currency, s.status,
                    s.created_at, s.settled_at, s.batch_id);

        MERGE INTO archive_batches b
        USING (SELECT p_batch_id AS batch_id FROM dual) s ON (b.batch_id = s.batch_id)
        WHEN MATCHED THEN UPDATE SET b.status = 'LOADED', b.row_count = v_count,
             b.total_cents = v_total, b.message = NULL, b.finished_at = SYSTIMESTAMP
        WHEN NOT MATCHED THEN INSERT (batch_id, business_day, row_count, total_cents, status)
             VALUES (p_batch_id, p_business_day, v_count, v_total, 'LOADED');

        DELETE FROM payments_staging WHERE batch_id = p_batch_id;
        COMMIT;
    EXCEPTION
        WHEN OTHERS THEN
            ROLLBACK;
            log_failure(p_batch_id, p_business_day, SUBSTR(SQLERRM, 1, 500));
            RAISE;
    END load_batch;

    PROCEDURE purge(p_retention_months IN PLS_INTEGER DEFAULT 120) IS
        v_limit DATE := ADD_MONTHS(TRUNC(SYSDATE, 'MM'), -p_retention_months);
        v_high  DATE;
    BEGIN
        IF p_retention_months < 60 THEN
            RAISE_APPLICATION_ERROR(-20002, 'Rétention inférieure au minimum légal de 60 mois');
        END IF;
        FOR p IN (SELECT partition_name, high_value FROM user_tab_partitions
                  WHERE table_name = 'PAYMENTS_ARCHIVE' AND partition_name <> 'P_INIT') LOOP
            EXECUTE IMMEDIATE 'SELECT ' || p.high_value || ' FROM dual' INTO v_high;
            IF v_high <= v_limit THEN
                EXECUTE IMMEDIATE 'ALTER TABLE payments_archive DROP PARTITION '
                    || DBMS_ASSERT.ENQUOTE_NAME(p.partition_name) || ' UPDATE INDEXES';
            END IF;
        END LOOP;
    END purge;
END pkg_archive;
/
