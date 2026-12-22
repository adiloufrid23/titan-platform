# Un composant ne répond plus

**Déclencheur :** TargetDown

**Impact :** Dépend du composant : API = dépôt impossible ; processeur = paiements acceptés mais non réglés ; Kafka = idem, l'outbox retient tout.

## Diagnostic

1. **Avant tout redémarrage** : `make bundle` pour conserver les preuves.
2. `docker compose ps -a` ou `kubectl -n titan get pods` puis `describe` et `logs --previous`.
3. Code 137 = mémoire insuffisante. Code 1 = erreur de démarrage, lire la première ligne d'erreur.

## Actions

- **OOMKilled** : augmenter la limite mémoire, ouvrir un ticket Jira pour la cause.
- **Configuration** : comparer avec la dernière version livrée, retour arrière.
- **Noeud perdu** : `kubectl get nodes`, laisser le cluster replanifier.

## Fin d'incident

`up == 1` pour toutes les cibles et RB-04 vérifié.
