#!/usr/bin/env bash
# Construit le paquet .dar (zip) importé par XL Deploy. Usage : package.sh VERSION
. "$(dirname "$0")/../../scripts/lib.sh"
need kubectl python3
version="${1:?version}"
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "version invalide : $version"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
mkdir -p "$work/manifests" "$ROOT/reports"
sed "s/@VERSION@/$version/" "$ROOT/ci/xldeploy/deployit-manifest.xml" >"$work/deployit-manifest.xml"
kubectl kustomize "$ROOT/deploy/k8s/overlays/openshift" | sed "s/0\.0\.0-placeholder/$version/" >"$work/manifests/titan.yaml"
grep -q placeholder "$work/manifests/titan.yaml" && die "version non injectée"
(cd "$work" && python3 -m zipfile -c "$ROOT/reports/titan-$version.dar" deployit-manifest.xml manifests)
log INFO "paquet reports/titan-$version.dar"
