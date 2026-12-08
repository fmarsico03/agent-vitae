#!/usr/bin/env bash
# Construye la imagen con Cloud Build (Dockerfile de la raíz) y despliega Vitae en Cloud Run.
# Correr desde cualquier carpeta del repo, en una máquina que tenga agent/static/cv.pdf
# (no está en git y va dentro de la imagen).
#
#   deploy/deploy.sh
#
# Variables opcionales: PROJECT, REGION, SERVICE.
set -euo pipefail

PROJECT="${PROJECT:-porfolio-516623}"
REGION="${REGION:-us-east1}"
SERVICE="${SERVICE:-vitae}"
SERVICE_ACCOUNT="agent-vitae@${PROJECT}.iam.gserviceaccount.com"

cd "$(dirname "$0")/.."

if [[ ! -f agent/static/cv.pdf ]]; then
  echo "Falta agent/static/cv.pdf: la imagen lo sirve en /cv.pdf." >&2
  exit 1
fi

# URL pública fija de Cloud Run: <servicio>-<número de proyecto>.<región>.run.app
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"
HOST="${SERVICE}-${PROJECT_NUMBER}.${REGION}.run.app"

ENV_VARS=(
  "GOOGLE_GENAI_USE_VERTEXAI=FALSE"
  "Model=gemini-4-hydrogen"
  "Model_Fallback=gemini-3.5-flash-lite"
  "Model_Guardrail=groq/openai/gpt-oss-20b"
  "Model_Guardrail_Fallback=gemini-3.5-flash-lite"
  "VITAE_GUARDRAIL_TIMEOUT_S=4"
  "VITAE_A2A_HOST=${HOST}"
  "VITAE_A2A_PROTOCOL=https"
  "VITAE_VECTORSTORE=pinecone"
  "VITAE_RETRIEVAL_TOP_K=5"
  "VITAE_RETRIEVAL_TIMEOUT_S=8"
  "VITAE_EMBEDDING_MODEL=gemini-embedding-001"
  "VITAE_EMBEDDING_DIM=768"
  "PINECONE_INDEX=vitae"
  "PINECONE_NAMESPACE=cv"
  "PINECONE_CLOUD=aws"
  "PINECONE_REGION=us-east-1"
)

SECRETS=(
  "GOOGLE_API_KEY=GOOGLE_API_KEY:latest"
  "GROQ_API_KEY=GROQ_API_KEY:latest"
  "PINECONE_API_KEY=PINECONE_API_KEY:latest"
)

join() { local IFS=","; echo "$*"; }

gcloud run deploy "$SERVICE" \
  --project "$PROJECT" \
  --region "$REGION" \
  --source . \
  --service-account "$SERVICE_ACCOUNT" \
  --allow-unauthenticated \
  --min-instances 0 \
  --max-instances 2 \
  --cpu 1 \
  --memory 1Gi \
  --cpu-boost \
  --timeout 120 \
  --set-env-vars "$(join "${ENV_VARS[@]}")" \
  --set-secrets "$(join "${SECRETS[@]}")" \
  --quiet

echo
echo "Agent card: https://${HOST}/.well-known/agent-card.json"
echo "CV:         https://${HOST}/cv.pdf"
