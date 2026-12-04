#!/usr/bin/env bash
# Usage: scripts/push_images.sh <tag> [service ...]   (default: gateway ui agentops)
# Builds each services/<name> and pushes it to the local registry, tagged by commit SHA.
set -euo pipefail
TAG="${1:?tag required}"; shift || true
REGISTRY="${REGISTRY:-localhost:5001}"
SERVICES=("${@:-gateway ui}")
[ $# -eq 0 ] && SERVICES=(gateway ui agentops)
for s in "${SERVICES[@]}"; do
  [ -f "services/$s/Dockerfile" ] || { echo "skip $s (no Dockerfile)"; continue; }
  docker build -t "$REGISTRY/$s:$TAG" "services/$s"
  docker push "$REGISTRY/$s:$TAG"
done
