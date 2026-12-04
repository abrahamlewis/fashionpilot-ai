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

gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --region "$REGION" \
  --platform managed \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --set-env-vars "ENVIRONMENT=production,COOKIE_SECURE=true,AUTH_SECRET=${AUTH_SECRET:-change-me-in-production},DATABASE_URL=${DATABASE_URL:-},SUPABASE_URL=${SUPABASE_URL:-},SUPABASE_ANON_KEY=${SUPABASE_ANON_KEY:-},GEMINI_API_KEY=${GEMINI_API_KEY:-}"
