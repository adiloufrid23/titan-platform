# Parcours : maîtriser le projet et savoir le défendre

Un dépôt n'impressionne que si son auteur sait l'expliquer. Pour chaque étape : lire, **casser**, réparer, raconter.

| Étape | À lire | À casser | Question à laquelle répondre sans notes |
|---|---|---|---|
| 1. Le flux | `docs/architecture.md`, `repository.py` | Déposer deux fois avec la même clé | Pourquoi une outbox plutôt que publier directement ? |
| 2. Kafka | `processor/main.py` | `docker compose stop kafka` pendant `make load` | Que se passe-t-il si le processeur meurt entre la base et le commit de l'offset ? |
| 3. PostgreSQL | `settlement.py`, post-mortem 001 | Remettre `FOR UPDATE`, lancer `make load` | Comment lit-on un interblocage dans les logs ? |
| 4. Supervision | `rules.yml` et ses tests | Arrêter un service, suivre l'alerte jusqu'à l'incident | Pourquoi deux fenêtres de temps dans l'alerte SLO ? |
| 5. Linux et Bash | `scripts/` | Corrompre un `.dump`, lancer `restore_test.sh` | Que font `set -Eeuo pipefail`, `trap` et `flock` ? |
| 6. Kubernetes | `deploy/k8s/base/` | `make kind`, puis une image inexistante | Différence entre vivacité et disponibilité ? Pourquoi `maxUnavailable: 0` ? |
| 7. Batch | `reconciliation.py`, `titan_eod.py` | Retirer une ligne de `clearing.csv` | Pourquoi un écart bloque-t-il l'archivage ? |
| 8. Terraform et Ansible | `infra/` | `terraform plan` sur un projet GCP d'essai | Pourquoi un état distant ? Qu'est-ce que l'idempotence ? |
| 9. CI/CD | `.gitlab-ci.yml` | Ajouter un faux secret dans une branche | Pourquoi promouvoir une image au lieu de la reconstruire ? |
| 10. IA | `docs/aiops.md`, `agent.py` | Écrire un ordre dans un log et observer l'agent | Pourquoi une consigne ne suffit-elle pas à sécuriser un agent ? |

## Comment le présenter

Dire ce qui est vrai : un projet personnel, construit avec l'aide d'une IA, que l'on a fait tourner, cassé et compris.
Ne pas le présenter comme une expérience en entreprise ni comme des années de travail : les questions de suivi
le révéleraient vite, alors qu'une panne racontée avec précision (le post-mortem 001) convainc.
Ajouter ses propres commits : une amélioration par étape du parcours suffit.
