-- Schéma coeur : comptes, paiements, grand livre en partie double, outbox.
-- Montants en centimes (BIGINT) : jamais de flottant pour de l'argent.
CREATE SCHEMA IF NOT EXISTS titan;

CREATE TABLE titan.accounts (
    iban          TEXT PRIMARY KEY CHECK (iban ~ '^[A-Z]{2}[0-9]{2}[A-Z0-9]{10,30}$'),
    holder        TEXT        NOT NULL,
    currency      CHAR(3)     NOT NULL DEFAULT 'EUR',
    balance_cents BIGINT      NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),
    status        TEXT        NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'BLOCKED', 'CLOSED')),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE titan.payments (
    id              UUID PRIMARY KEY,
    idempotency_key TEXT        NOT NULL UNIQUE,
    request_hash    TEXT        NOT NULL,
    debtor_iban     TEXT        NOT NULL REFERENCES titan.accounts (iban),
    creditor_iban   TEXT        NOT NULL REFERENCES titan.accounts (iban),
    amount_cents    BIGINT      NOT NULL CHECK (amount_cents > 0),
    currency        CHAR(3)     NOT NULL,
    channel         TEXT        NOT NULL DEFAULT 'API',
    status          TEXT        NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'SETTLED', 'REJECTED')),
    reject_reason   TEXT,
    correlation_id  TEXT        NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    settled_at      TIMESTAMPTZ,
    CHECK (debtor_iban <> creditor_iban)
);

-- Index partiel : seuls les paiements en attente sont surveillés en continu.
CREATE INDEX idx_payments_pending ON titan.payments (created_at) WHERE status = 'PENDING';
CREATE INDEX idx_payments_debtor_created ON titan.payments (debtor_iban, created_at DESC);
CREATE INDEX idx_payments_created ON titan.payments (created_at);

CREATE TABLE titan.ledger_entries (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payment_id   UUID        NOT NULL REFERENCES titan.payments (id),
    iban         TEXT        NOT NULL REFERENCES titan.accounts (iban),
    direction    CHAR(1)     NOT NULL CHECK (direction IN ('D', 'C')),
    amount_cents BIGINT      NOT NULL CHECK (amount_cents > 0),
    booked_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Dernier rempart contre le double traitement d'un message Kafka rejoué.
    UNIQUE (payment_id, direction)
);

CREATE TABLE titan.outbox (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic        TEXT        NOT NULL,
    msg_key      TEXT        NOT NULL,
    payload      JSONB       NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at TIMESTAMPTZ
);
CREATE INDEX idx_outbox_unpublished ON titan.outbox (id) WHERE published_at IS NULL;
