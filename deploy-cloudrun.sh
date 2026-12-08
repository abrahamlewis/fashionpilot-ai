#!/usr/bin/env bash
set -euo pipefail

# 在 Google Cloud Shell 或本地终端一键构建并部署到 Google Cloud Run
# 用法:
#   export GCP_PROJECT_ID="your-gcp-project-id"
#   export DATABASE_URL="postgresql://..."
#   export AUTH_SECRET="$(openssl rand -hex 32)"
#   export GEMINI_API_KEY="AIza..."
#   ./deploy-cloudrun.sh

PROJECT_ID="${GCP_PROJECT_ID:?请先设置 GCP_PROJECT_ID}"
REGION="${GCP_REGION:-asia-southeast1}"
SERVICE_NAME="${SERVICE_NAME:-fashionpilot-ai}"

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

# Only update variables that are explicitly set in the current shell so
# existing Cloud Run Console variables / Secret Manager bindings are preserved.
ENV_PAIRS=(
  "ENVIRONMENT=production"
  "COOKIE_SECURE=true"
)
[ -n "${AUTH_SECRET:-}" ] && ENV_PAIRS+=("AUTH_SECRET=${AUTH_SECRET}")
[ -n "${DATABASE_URL:-}" ] && ENV_PAIRS+=("DATABASE_URL=${DATABASE_URL}")
[ -n "${SUPABASE_URL:-}" ] && ENV_PAIRS+=("SUPABASE_URL=${SUPABASE_URL}")
[ -n "${SUPABASE_ANON_KEY:-}" ] && ENV_PAIRS+=("SUPABASE_ANON_KEY=${SUPABASE_ANON_KEY}")
[ -n "${GEMINI_API_KEY:-}" ] && ENV_PAIRS+=("GEMINI_API_KEY=${GEMINI_API_KEY}")
[ -n "${GEMINI_MODEL:-}" ] && ENV_PAIRS+=("GEMINI_MODEL=${GEMINI_MODEL}")

JOINED_ENV="$(IFS='|'; echo "${ENV_PAIRS[*]}")"
EXTRA_FLAGS=()
if [ -n "${CLOUD_SQL_CONNECTION_NAME:-}" ]; then
  EXTRA_FLAGS+=(--add-cloudsql-instances "$CLOUD_SQL_CONNECTION_NAME")
  ENV_PAIRS+=("CLOUD_SQL_CONNECTION_NAME=${CLOUD_SQL_CONNECTION_NAME}")
  JOINED_ENV="$(IFS='|'; echo "${ENV_PAIRS[*]}")"
fi

gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --region "$REGION" \
  --platform managed \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --update-env-vars "^|^${JOINED_ENV}" \
  "${EXTRA_FLAGS[@]}"
