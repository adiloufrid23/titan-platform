# Messages en Dead Letter Queue

**Déclencheur :** DeadLetterReceived

**Impact :** Un message illisible a été écarté ; les suivants sont traités normalement.

## Diagnostic

1. Lister sans rien modifier : `docker compose exec payment-processor python -m processor.replay_dlq`
2. L'en-tête `error` donne la cause, `origin` la position d'origine.
3. Un producteur a-t-il été livré récemment ?

## Actions

- **Corriger la cause d'abord** : rejouer sans correction renvoie le message en DLQ.
- Rejouer : même commande avec `--apply`. Sans danger, le règlement est idempotent.
- **Message définitivement invalide** : le consigner dans l'incident, il expire avec la rétention du topic.

## Fin d'incident

`increase(titan_dlq_messages_total[10m]) == 0`.
