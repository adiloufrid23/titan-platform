# TITAN - plateforme de paiements et son ingénierie de production

[![ci](https://github.com/adiloufrid23/titan-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/adiloufrid23/titan-platform/actions/workflows/ci.yml)

Une chaîne de paiement bancaire fictive, et surtout tout ce qu'il faut pour **l'exploiter** : déploiement,
supervision, astreinte, sauvegardes, batchs de nuit, sécurité, tests de panne et assistance par IA.

[![Voir la vidéo de présentation de TITAN, 2 min 43](docs/images/video.png)](docs/video/titan.mp4)

```mermaid
flowchart LR
  C[Client REST] -->|HTTPS| AP[Apache TLS] --> API[payment-api]
  L[Client historique] -->|TCP| GW[tcp-gateway] --> API
  API -->|"paiement + outbox, même transaction"| PG[(PostgreSQL)]
  PG -->|relais outbox| K{{Kafka}} --> P[payment-processor] -->|règlement idempotent| PG
  P -.->|message illisible| DLQ{{DLQ}}
  PG --> AF[Airflow] --> SP[Spark : rapprochement] --> OR[(Archive Oracle)]
  API & P -.->|métriques| PR[Prometheus] --> GR[Grafana]
  PR --> AM[Alertmanager] --> BR[itsm-bridge] --> SN[ServiceNow]
  API & P & AP -.->|logs JSON| LS[Logstash] --> OS[(OpenSearch)]
  AI[Agent IA] <-->|outils bornés| MCP[tools / MCP] --> PR & OS & PG
```

## Démarrer

Prérequis : Docker avec Compose, Python 3.12+, Make. 4 Go de RAM libres, 8 Go avec les logs.

```bash
make up-all
```
```bash
make health
```

| Interface | Adresse | Accès |
|---|---|---|
| API et documentation OpenAPI | https://localhost:8443/docs | clé `API_KEY` du fichier `.env` |
| Grafana | http://localhost:3000 | `admin` / `GRAFANA_PASSWORD` du fichier `.env` |
| Prometheus | http://localhost:9090 | |
| Alertmanager | http://localhost:9093 | |
| OpenSearch | http://localhost:9200 | |

Un paiement à la main :

```bash
source .env && curl --cacert deploy/apache/certs/server.crt https://localhost:8443/v1/payments \
  -H "x-api-key: $API_KEY" -H "idempotency-key: demo-0001" -H "content-type: application/json" \
  -d '{"debtor_iban":"FR7630001007941234567890185","creditor_iban":"DE89370400440532013000","amount_cents":1500}'
```

`make` sans argument liste toutes les commandes.

![Tableau de bord Grafana pendant les tests](docs/images/grafana.png)

## La démonstration de 5 minutes

1. `make load` : 16 clients simultanés, regarder Grafana bouger.
2. `docker compose stop kafka`, puis déposer un paiement : il est **accepté** (202), l'outbox le retient.
3. `docker compose start kafka` : le paiement se règle seul. Rien n'est perdu.
4. `docker compose stop payment-processor` et attendre une minute et demie : un incident s'ouvre dans le simulateur ServiceNow.
   `curl -s -u titan:titan-demo localhost:8090/api/now/table/incident`
5. `docker compose start payment-processor` : l'incident se résout seul.

## Où se trouve chaque technologie

| Domaine | Technologies | Emplacement |
|---|---|---|
| Applications | Python, REST, HTTP, TCP | `services/` |
| Données | PostgreSQL, SQL, Oracle PL/SQL | `database/` |
| Événements | Kafka, outbox, DLQ | `services/payment-processor/` |
| Batch | Airflow, Spark | `batch/` |
| Frontal | Apache, TLS | `deploy/apache/` |
| Conteneurs | Docker, Compose, Podman (Quadlet) | `docker-compose.yml`, `infra/ansible/roles/podman_app/` |
| Orchestration | Kubernetes, Kustomize, OpenShift | `deploy/k8s/` |
| Infrastructure as code | Terraform, Google Cloud (GKE, Cloud SQL, IAM) | `infra/terraform/` |
| Configuration | Ansible, Linux, systemd | `infra/ansible/` |
| CI/CD | GitLab CI, Jenkins, GitHub Actions, Artifactory, XL Deploy, XL Release | `.gitlab-ci.yml`, `ci/`, `.github/` |
| Supervision | Prometheus, Grafana, Nagios, Dynatrace | `observability/` |
| Logs | Logstash, OpenSearch | `observability/logstash/`, `observability/opensearch/` |
| ITSM | ServiceNow, Jira | `aiops/titan_aiops/itsm.py`, `services/itsm-mock/` |
| Exploitation | Shell, Bash | `scripts/` |
| DevSecOps | Gitleaks, Trivy, Checkov, Kyverno, NetworkPolicies | `.gitlab-ci.yml`, `security/`, `deploy/k8s/base/` |
| IA | LLM, agent, MCP | `aiops/` |

## L'assistant d'astreinte

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Les variables à fournir, l'usage de l'agent, du serveur MCP et du mode sans IA sont dans [docs/aiops.md](docs/aiops.md).

## Documentation

- [Architecture et choix](docs/architecture.md)
- [État de validation : ce qui a été exécuté, ce qui ne l'a pas été](docs/validation.md)
- [Runbooks d'astreinte](docs/runbooks/)
- [Sauvegarde et reprise d'activité](docs/reprise-activite.md)
- [Post-mortem 001 : interblocage sous charge](docs/post-mortem-001.md)
- [Parcours : maîtriser le projet et savoir le défendre](docs/parcours.md)

Toutes les données (IBAN, titulaires) sont fictives.
