-- Le grand livre est immuable : une erreur se corrige par une écriture inverse.
CREATE FUNCTION titan.forbid_ledger_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ledger_entries est en ajout seul (% interdit)', TG_OP;
END $$;

CREATE TRIGGER ledger_append_only
    BEFORE UPDATE OR DELETE ON titan.ledger_entries
    FOR EACH ROW EXECUTE FUNCTION titan.forbid_ledger_change();

-- Contrôle comptable : débit = crédit pour chaque paiement. Doit toujours être vide.
CREATE VIEW titan.v_ledger_imbalance AS
SELECT payment_id,
       SUM(CASE direction WHEN 'D' THEN amount_cents ELSE -amount_cents END) AS delta_cents
FROM titan.ledger_entries
GROUP BY payment_id
HAVING SUM(CASE direction WHEN 'D' THEN amount_cents ELSE -amount_cents END) <> 0;

CREATE VIEW titan.v_payment_health AS
SELECT count(*) FILTER (WHERE status = 'PENDING')                                                AS pending,
       count(*) FILTER (WHERE status = 'PENDING' AND created_at < now() - INTERVAL '5 minutes')  AS stuck,
       count(*) FILTER (WHERE status = 'SETTLED'  AND created_at > now() - INTERVAL '1 hour')    AS settled_1h,
       count(*) FILTER (WHERE status = 'REJECTED' AND created_at > now() - INTERVAL '1 hour')    AS rejected_1h,
       (SELECT count(*) FROM titan.outbox WHERE published_at IS NULL)                            AS outbox_backlog
FROM titan.payments;
