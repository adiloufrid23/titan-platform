-- Moindre privilège : l'application n'est jamais propriétaire du schéma.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'titan_app') THEN
        CREATE ROLE titan_app NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'titan_readonly') THEN
        CREATE ROLE titan_readonly NOLOGIN;
    END IF;
END $$;
GRANT USAGE ON SCHEMA titan TO titan_app, titan_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA titan TO titan_app, titan_readonly;
GRANT INSERT, UPDATE ON titan.payments, titan.outbox TO titan_app;
GRANT DELETE ON titan.outbox TO titan_app;
GRANT UPDATE ON titan.accounts TO titan_app;
GRANT INSERT ON titan.ledger_entries TO titan_app;

-- Données fictives de démonstration.
INSERT INTO titan.accounts (iban, holder, balance_cents, status) VALUES
    ('FR7630001007941234567890185', 'Alpha Industries (fictif)', 500000000, 'ACTIVE'),
    ('FR7630004000031234567890143', 'Beta Services (fictif)',    250000000, 'ACTIVE'),
    ('FR7630006000011234567890189', 'Gamma Retail (fictif)',      10000000, 'ACTIVE'),
    ('DE89370400440532013000',      'Delta GmbH (fictif)',        75000000, 'ACTIVE'),
    ('ES9121000418450200051332',    'Epsilon SA (fictif)',            5000, 'ACTIVE'),
    ('IT60X0542811101000000123456', 'Zeta SRL (fictif)',           9900000, 'BLOCKED');
