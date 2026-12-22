# État de validation

Ce qui a été réellement exécuté, et ce qui ne l'a pas été. À tenir à jour à chaque évolution.

## Exécuté avec succès

| Élément | Vérification |
|---|---|
| Plateforme Compose complète | Démarrée par `make up-all`, `make health` entièrement vert |
| Python, Spark | 49 tests unitaires |
| Bash et plugins Nagios | 8 tests Bats, ShellCheck |
| Bout en bout | 13 tests : HTTPS, TCP, idempotence, rejets, concurrence, charge, logs corrélés, MCP |
| Pannes | 4 tests : arrêt de Kafka, arrêt de PostgreSQL, `SIGKILL` du processeur, message empoisonné |
| Supervision | Règles Prometheus testées par promtool ; service arrêté, incident ouvert puis résolu automatiquement dans le simulateur |
| Sauvegarde | Sauvegarde puis restauration réelle dans une base jetable |
| Rapprochement Spark | Sur un export réel : les 2 écarts injectés ont été trouvés |
| Kubernetes | Manifestes acceptés par un API server 1.31 (validation serveur), pods conformes au profil `restricted` |
| Terraform | `validate` sur les deux environnements, Checkov avec exceptions justifiées |
| Ansible | ansible-lint profil production ; rôles `hardening`, `ops_tools` et `nagios` appliqués dans un conteneur Ubuntu 24.04, second passage sans changement |
| GitHub Actions | Pipeline complet : analyse, tests unitaires, Terraform, bout en bout et pannes sur une machine vierge |
| Nagios | Configuration validée par Nagios 4.4.6 |

## Vérifié partiellement

| Élément | Ce qui manque |
|---|---|
| Kubernetes | Aucun pod démarré : `make kind` reste à lancer sur une machine qui le permet |
| OpenShift | Schéma de la `Route` non vérifié, aucun cluster OpenShift |
| Ressources External Secrets, ServiceMonitor, Kyverno | Schémas vérifiés, comportement non testé |
| Airflow | DAG chargé sans erreur par Airflow 2.10.3, jamais exécuté en entier |
| Agent IA | Boucle, accord humain et audit testés avec un modèle simulé ; aucun appel réel à l'API |
| Streaming anti-fraude | Logique testée en batch, pas branchée sur Kafka |
| Ansible | Services systemd non redémarrés (conteneur sans systemd), rôle `podman_app` seulement analysé |
| Paquet XL Deploy | Construit, jamais importé |

## Jamais exécuté, faute d'accès ou de licence

Oracle (SQL et PL/SQL), déploiement GCP réel (`terraform plan` et `apply`), pipelines GitLab CI et Jenkins,
XL Deploy, XL Release, Artifactory, Dynatrace, et les vrais ServiceNow et Jira (remplacés par un simulateur).
Ces fichiers sont écrits d'après la documentation des produits : s'attendre à des ajustements au premier branchement.
