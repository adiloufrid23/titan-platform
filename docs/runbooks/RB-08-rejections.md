# Taux de rejet anormal

**Déclencheur :** FraudSpike

**Impact :** Soit une fraude en cours, soit une règle ou une donnée incorrecte.

## Diagnostic

1. Motifs : `SELECT reject_reason, count(*) FROM titan.payments WHERE created_at > now() - INTERVAL '1 hour' GROUP BY 1;`
2. Concentration : regrouper par `debtor_iban`.

## Actions

- **VELOCITY_FRAUD sur un compte** : prévenir l'équipe fraude. Ne pas relever le seuil de sa propre initiative.
- **INSUFFICIENT_FUNDS généralisé** : vérifier l'alimentation des comptes.
- **Motif apparu après livraison** : retour arrière du processeur.

## Fin d'incident

Taux sous 5 % ou cause confirmée par le métier.
