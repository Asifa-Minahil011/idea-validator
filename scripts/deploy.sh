#!/usr/bin/env bash
# First-time / full deploy. Usage: scripts/deploy.sh [tag]   (default: dev)
set -euo pipefail
TAG="${1:-dev}"
REGISTRY="${REGISTRY:-localhost:5001}"
./scripts/create-secrets.sh
kubectl apply -f k8s/00-namespace.yaml -f k8s/10-config.yaml -f k8s/20-data.yaml
./scripts/push_images.sh "$TAG" gateway ui agentops
kubectl apply -f k8s/30-gateway.yaml -f k8s/31-ui.yaml -f k8s/32-agentops.yaml -f k8s/40-ingress.yaml -f k8s/50-networkpolicy.yaml
kubectl -n idea-validator set image deploy/gateway gateway="$REGISTRY/gateway:$TAG"
kubectl -n idea-validator set image deploy/ui ui="$REGISTRY/ui:$TAG"
kubectl -n idea-validator set image statefulset/agentops agentops="$REGISTRY/agentops:$TAG"
kubectl -n idea-validator rollout status deploy/gateway --timeout=180s
kubectl -n idea-validator rollout status deploy/ui --timeout=120s
kubectl -n idea-validator rollout status statefulset/agentops --timeout=180s
kubectl -n idea-validator get pods
