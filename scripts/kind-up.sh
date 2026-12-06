#!/usr/bin/env bash
# Creates a local kind cluster with Calico (enforces NetworkPolicy), ingress-nginx, metrics-server
# and a local registry at localhost:5001. Share this exact script with Person A.
set -euo pipefail

REG_NAME=kind-registry
REG_PORT=5001

if [ "$(docker inspect -f '{{.State.Running}}' "$REG_NAME" 2>/dev/null || true)" != "true" ]; then
  docker run -d --restart=always -p "127.0.0.1:${REG_PORT}:5000" --network bridge --name "$REG_NAME" registry:2
fi

kind get clusters | grep -q '^idea$' || kind create cluster --name idea --config k8s/kind-config.yaml

docker network connect kind "$REG_NAME" 2>/dev/null || true

echo ">> installing Calico"
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.28.2/manifests/calico.yaml
kubectl -n kube-system rollout status ds/calico-node --timeout=300s

echo ">> installing ingress-nginx"
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.11.3/deploy/static/provider/kind/deploy.yaml
kubectl -n ingress-nginx wait --for=condition=ready pod -l app.kubernetes.io/component=controller --timeout=300s

echo ">> installing metrics-server (needed by the autoscaler and kubectl top)"
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml
kubectl -n kube-system patch deploy metrics-server --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

echo "done. Add '127.0.0.1 idea.local' to your hosts file, then run ./scripts/deploy.sh"
