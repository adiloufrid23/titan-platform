# AIOps : agent, MCP et mode sans IA

Trois façons d'utiliser les mêmes outils (`aiops/titan_aiops/tools.py`) :

| Mode | IA | Usage |
|---|---|---|
| `triage` | non | Désigne l'alerte la plus en amont et son runbook |
| `mcp_server` | client au choix | Branche un assistant compatible MCP sur la plateforme |
| `agent` | Claude | Enquête complète avec conclusion argumentée |

## Configuration

PostgreSQL n'est pas publié sur l'hôte. En local sous Linux, on le joint par l'adresse du conteneur :

```bash
pip install -r aiops/requirements.txt
```
```bash
source .env
export PYTHONPATH=aiops PROMETHEUS_URL=http://127.0.0.1:9090 OPENSEARCH_URL=http://127.0.0.1:9200
export ITSM_URL=http://127.0.0.1:8090 ITSM_USER=titan ITSM_PASSWORD=titan-demo
export READONLY_DATABASE_URL="postgresql://titan_ro:$READONLY_DB_PASSWORD@$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' titan-postgres-1)/titan"
```
```bash
python -m titan_aiops.triage
```
```bash
python -m titan_aiops.agent "Des paiements restent en attente, pourquoi ?"
```

Client MCP : commande `python -m titan_aiops.mcp_server`, transport stdio, mêmes variables.

## Garde-fous

- Aucun shell, aucun SQL libre : des requêtes figées, un compte en lecture seule, un délai maximal de 10 s.
- IBAN masqués avant tout envoi au modèle.
- Deux outils modifient quelque chose : `create_incident` et `restart_service`. L'agent demande un accord humain
  à chaque appel et refuse sans terminal. Le serveur MCP ne les publie qu'avec `MCP_ENABLE_WRITE=1`.
- `restart_service` n'accepte que trois déploiements, jamais la base ni Kafka.
- Chaque appel est journalisé dans `reports/agent-audit.jsonl`.
- Les logs peuvent contenir du texte écrit par un attaquant. La consigne de l'agent le dit, mais la vraie protection
  est l'accord humain : une consigne seule ne suffit pas.

## Avant un usage réel

Les métriques, les logs et les données métier masquées partent vers l'API d'Anthropic : obtenir l'accord de la sécurité
et du DPO. Le modèle par défaut impose une conservation de 30 jours côté fournisseur ; `TITAN_AGENT_MODEL` permet d'en changer.
