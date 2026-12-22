#!/usr/bin/env bash
# Déploie un overlay et revient en arrière si un service ne devient pas prêt.
# Usage : k8s_deploy.sh <recette|production|openshift>
. "$(dirname "$0")/lib.sh"
need kubectl
overlay="$ROOT/deploy/k8s/overlays/${1:?environnement}"
[[ -d "$overlay" ]] || die "environnement inconnu : $1"
ns="${NAMESPACE:-titan}" apps=(payment-api payment-processor tcp-gateway)

# Le modèle d'un Job est immuable : l'ancien doit disparaître. Les migrations sont rejouables.
kubectl -n "$ns" delete job titan-db-migrate --ignore-not-found
# Validation par l'API server avant la moindre modification.
kubectl get namespace "$ns" >/dev/null 2>&1 && kubectl apply -k "$overlay" --dry-run=server >/dev/null
declare -A before
for app in "${apps[@]}"; do
  before[$app]="$(kubectl -n "$ns" get deploy "$app" -o jsonpath='{.metadata.annotations.deployment\.kubernetes\.io/revision}' 2>/dev/null || true)"
done
kubectl apply -k "$overlay"

for app in "${apps[@]}"; do
  kubectl -n "$ns" rollout status "deploy/$app" --timeout="${TIMEOUT:-180s}" && continue
  log ERROR "$app n'est pas prêt, retour arrière"
  kubectl -n "$ns" get pods -l "app.kubernetes.io/name=$app" -o wide >&2 || true
  for a in "${apps[@]}"; do
    now="$(kubectl -n "$ns" get deploy "$a" -o jsonpath='{.metadata.annotations.deployment\.kubernetes\.io/revision}')"
    [[ -n "${before[$a]}" && "$now" != "${before[$a]}" ]] && kubectl -n "$ns" rollout undo "deploy/$a" --to-revision="${before[$a]}"
  done
  exit 1
done
log INFO "déploiement $1 terminé"
