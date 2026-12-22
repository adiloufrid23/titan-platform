SHELL := /bin/bash
.DEFAULT_GOAL := help
DC := docker compose
PSQL := $(DC) exec -T postgres psql -U titan_owner -d titan

help: ## Affiche cette aide
	@grep -hE '^[a-z0-9-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

env: ## Génère .env (secrets aléatoires) et le certificat TLS local
	@scripts/init_env.sh
up: env ## Démarre le coeur : API, Kafka, PostgreSQL, supervision, ITSM
	$(DC) up -d --build --wait --wait-timeout 240 payment-api payment-processor tcp-gateway itsm-mock itsm-bridge
	$(DC) up -d
up-all: up ## Démarre aussi OpenSearch et Logstash (8 Go de RAM conseillés)
	$(DC) --profile logs up -d --wait --wait-timeout 240 logstash
down: ## Arrête tout, garde les données
	$(DC) --profile logs down
destroy: ## Arrête tout et EFFACE les données locales
	$(DC) --profile logs down --volumes

health: ## Contrôle de santé en une page
	@scripts/health.sh
lag: ## Retard du consommateur Kafka
	@scripts/kafka_lag.sh
diag: ## Diagnostic PostgreSQL : verrous, requêtes, cache
	@$(PSQL) < database/postgres/ops/diagnostics.sql
bundle: ## Collecte les preuves pendant un incident
	@scripts/incident_bundle.sh
backup: ## Sauvegarde PostgreSQL et teste sa restauration
	@f=$$(scripts/backup_postgres.sh) && scripts/restore_test.sh "$$f"
load: ## Test de charge de 20 secondes
	@scripts/load.py 20 16

lint: ## Analyse statique de tout le dépôt
	ruff check .
	shellcheck -x -S warning scripts/*.sh database/postgres/*.sh batch/*.sh ci/xldeploy/*.sh observability/nagios/plugins/*.sh observability/opensearch/*.sh
	yamllint -s .
	checkov -d . --config-file .checkov.yaml --framework terraform dockerfile
	cd infra/ansible && ansible-lint --offline -q
test: ## Tests unitaires (Python, Spark, Bash)
	pytest tests/unit
	bats tests/bats
test-rules: ## Tests des alertes Prometheus
	docker run --rm --entrypoint promtool -v "$(CURDIR)/observability/prometheus:/p:ro" $${DOCKER_MIRROR:-docker.io}/prom/prometheus:v2.55.0 test rules /p/tests/rules_test.yml
e2e: ## Tests de bout en bout (après make up-all)
	WITH_LOGS=1 pytest tests/e2e
resilience: ## Tests de panne : arrête Kafka, PostgreSQL et le processeur
	pytest tests/resilience

kind: ## Déploie sur un cluster Kubernetes local (kind)
	kind get clusters | grep -qx titan || kind create cluster --name titan
	for s in payment-api payment-processor tcp-gateway; do docker build -t titan/$$s:dev services/$$s && kind load docker-image titan/$$s:dev --name titan || exit 1; done
	scripts/k8s_deploy.sh kind

.PHONY: help env up up-all down destroy health lag diag bundle backup load lint test test-rules e2e resilience kind
