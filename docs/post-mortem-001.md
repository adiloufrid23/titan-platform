# Post-mortem 001 - Interblocage entre dépôt et règlement

Incident réel de ce projet, trouvé par le premier test de charge, pas en production.

## Résumé

Avec 16 clients simultanés, 70 requêtes sur 1 050 échouaient (503 et 502) et le p95 atteignait 1 030 ms.
Tous les tests fonctionnels étaient pourtant verts.

## Chronologie de l'enquête

1. Les logs Apache montrent 65 réponses 503 et 5 réponses 502. Le problème est donc derrière le proxy.
2. Les logs de l'API donnent `psycopg.errors.DeadlockDetected`, sur une requête absente du code :
   `SELECT 1 FROM ONLY titan.accounts ... FOR KEY SHARE`.
3. C'est la vérification de **clé étrangère**, exécutée par PostgreSQL à chaque `INSERT` dans `payments`.
4. La latence groupée autour de 1 000 ms correspond à `deadlock_timeout`, 1 seconde par défaut.

## Cause

| Transaction | Verrou 1 | Verrou 2 |
|---|---|---|
| API, `INSERT` A vers B | `KEY SHARE` sur A | attend B |
| Processeur, règlement | `FOR UPDATE` sur B | attend A |

Le processeur triait bien ses verrous, mais l'API verrouillait dans l'ordre des clés étrangères.
`FOR UPDATE` annonce une possible suppression de ligne ou modification de clé : il bloque donc `KEY SHARE`.

## Correction

`FOR NO KEY UPDATE` : le processeur ne modifie que le solde, jamais l'IBAN. Ce verrou est compatible avec `KEY SHARE`.

| Mesure (15 s, 16 clients) | Avant | Après |
|---|---|---|
| Débit | 70 req/s | 249 req/s |
| Erreurs | 70 | 0 |
| p95 | 1 030 ms | 97 ms |

## Leçons

- Des tests verts sans concurrence ne disent rien des verrous.
- Le tri des verrous ne suffit pas si un autre programme verrouille implicitement les mêmes lignes.
- Action faite : `test_no_error_under_load` exécute une charge de 8 s à chaque passage des tests de bout en bout.
