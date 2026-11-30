#!/usr/bin/env bash
# Crée (ou met à jour) la ConfigMap et le Secret lus par k8s/pipeline-job.yaml.
# À relancer avant chaque exécution du Job : les identifiants S3 d'Onyxia sont temporaires.
# Usage (depuis le service VSCode d'Onyxia) : S3_BUCKET=<bucket> bash k8s/create-config.sh
set -euo pipefail

: "${S3_BUCKET:?définir S3_BUCKET (nom du bucket S3)}"

kubectl create configmap anime-pipeline-config \
  --from-literal=S3_BUCKET="$S3_BUCKET" \
  --from-literal=AWS_S3_ENDPOINT="${AWS_S3_ENDPOINT:-s3.seaweedfs.adm.adaltas.cloud}" \
  --from-literal=AWS_DEFAULT_REGION="$(aws configure get region --profile default || echo us-east-1)" \
  --from-literal=GIT_REF="${GIT_REF:-main}" \
  --dry-run=client -o yaml | kubectl apply -f -

# Identifiants du profil « default » exportés dans un fichier temporaire, jamais affichés
creds="$(mktemp)"
trap 'rm -f "$creds"' EXIT
aws configure export-credentials --profile default --format env-no-export \
  | grep -E '^AWS_(ACCESS_KEY_ID|SECRET_ACCESS_KEY|SESSION_TOKEN)=' > "$creds"
kubectl create secret generic anime-pipeline-s3 --from-env-file="$creds" \
  --dry-run=client -o yaml | kubectl apply -f -
