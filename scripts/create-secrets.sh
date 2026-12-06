#!/usr/bin/env bash
# Builds the platform-secrets Secret from .env. Secrets never go into git.
set -euo pipefail
[ -f .env ] || { echo "copy .env.example to .env and fill it in first"; exit 1; }
set -a; . ./.env; set +a
kubectl create namespace idea-validator --dry-run=client -o yaml | kubectl apply -f -
kubectl -n idea-validator create secret generic platform-secrets \
  --from-literal=POSTGRES_USER="$POSTGRES_USER" \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=POSTGRES_DB="$POSTGRES_DB" \
  --from-literal=JWT_SECRET="$JWT_SECRET" \
  --from-literal=INTERNAL_TOKEN="$INTERNAL_TOKEN" \
  --dry-run=client -o yaml | kubectl apply -f -
