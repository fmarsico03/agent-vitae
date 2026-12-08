#!/usr/bin/env bash
# Construye la imagen con Cloud Build (Dockerfile de la raíz) y despliega Vitae en Cloud Run.
# El servicio es privado: solo lo invoca el front (su cuenta de servicio tiene run.invoker).
#
#   deploy/deploy.sh
#
# Variables opcionales: PROJECT, REGION, SERVICE, FRONT_SERVICE, CV_URL.
set -euo pipefail

PROJECT="${PROJECT:-porfolio-516623}"
REGION="${REGION:-us-east1}"
SERVICE="${SERVICE:-vitae}"
FRONT_SERVICE="${FRONT_SERVICE:-vitae-front}"
SERVICE_ACCOUNT="agent-vitae@${PROJECT}.iam.gserviceaccount.com"
FRONT_SERVICE_ACCOUNT="vitae-front@${PROJECT}.iam.gserviceaccount.com"

cd "$(dirname "$0")/.."

# URLs fijas de Cloud Run: <servicio>-<número de proyecto>.<región>.run.app
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')"
HOST="${SERVICE}-${PROJECT_NUMBER}.${REGION}.run.app"
# El agente es privado: el link al CV del mensaje de "no disponible" apunta al front.
CV_URL="${CV_URL:-https://${FRONT_SERVICE}-${PROJECT_NUMBER}.${REGION}.run.app/cv.pdf}"

ENV_VARS=(
  "GOOGLE_GENAI_USE_VERTEXAI=FALSE"
  "Model=gemini-4-hydrogen"
  "Model_Fallback=gemini-3.5-flash-lite"
  "VITAE_MODEL_TIMEOUT_S=15"
  "Model_Guardrail=groq/openai/gpt-oss-20b"
  "Model_Guardrail_Fallback=gemini-3.5-flash-lite"
  "VITAE_GUARDRAIL_TIMEOUT_S=4"
  "VITAE_A2A_HOST=${HOST}"
  "VITAE_A2A_PROTOCOL=https"
  "VITAE_CV_URL=${CV_URL}"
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
  --no-allow-unauthenticated \
  --min-instances 0 \
  --max-instances 2 \
  --cpu 1 \
  --memory 1Gi \
  --cpu-boost \
  --timeout 120 \
  --set-env-vars "$(join "${ENV_VARS[@]}")" \
  --set-secrets "$(join "${SECRETS[@]}")" \
  --quiet

# Solo el front puede invocar al agente.
gcloud run services add-iam-policy-binding "$SERVICE" \
  --project "$PROJECT" \
  --region "$REGION" \
  --member "serviceAccount:${FRONT_SERVICE_ACCOUNT}" \
  --role roles/run.invoker \
  --quiet >/dev/null

echo
echo "Agente (privado): https://${HOST}"
echo "Invoca:           ${FRONT_SERVICE_ACCOUNT}"
echo "CV en el front:   ${CV_URL}"
echo
echo "Prueba con tu usuario (necesita run.invoker o ser owner):"
echo "  curl -H \"Authorization: Bearer \$(gcloud auth print-identity-token)\" https://${HOST}/.well-known/agent-card.json"
