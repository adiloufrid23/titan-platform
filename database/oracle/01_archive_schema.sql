-- Archive réglementaire Oracle 19c : partitions mensuelles automatiques, compression.
CREATE TABLE payments_archive (
    id             VARCHAR2(36)  NOT NULL,
    debtor_iban    VARCHAR2(34)  NOT NULL,
    creditor_iban  VARCHAR2(34)  NOT NULL,
    amount_cents   NUMBER(18)    NOT NULL,
    currency       CHAR(3)       NOT NULL,
    status         VARCHAR2(10)  NOT NULL,
    created_at     DATE          NOT NULL,
    settled_at     DATE,
    batch_id       VARCHAR2(40)  NOT NULL,
    CONSTRAINT pk_payments_archive PRIMARY KEY (id, created_at) USING INDEX LOCAL
)
PARTITION BY RANGE (created_at) INTERVAL (NUMTOYMINTERVAL(1, 'MONTH'))
(PARTITION p_init VALUES LESS THAN (DATE '2025-01-01'))
ROW STORE COMPRESS ADVANCED;

CREATE INDEX idx_arch_debtor ON payments_archive (debtor_iban, created_at) LOCAL;

CREATE TABLE payments_staging AS SELECT * FROM payments_archive WHERE 1 = 0;

CREATE TABLE archive_batches (
    batch_id     VARCHAR2(40) PRIMARY KEY,
    business_day DATE         NOT NULL,
    row_count    NUMBER       NOT NULL,
    total_cents  NUMBER(20)   NOT NULL,
    status       VARCHAR2(10) NOT NULL CHECK (status IN ('LOADED', 'FAILED')),
    message      VARCHAR2(500),
    finished_at  TIMESTAMP    DEFAULT SYSTIMESTAMP
);
