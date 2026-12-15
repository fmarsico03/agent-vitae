#!/usr/bin/env bash
# Construye la imagen con Cloud Build (Dockerfile de la raíz) y despliega Vitae en Cloud Run.
# El servicio es privado: solo lo invoca el front (su cuenta de servicio tiene run.invoker).
#
#   deploy/deploy.sh
#
# Variables opcionales: PROJECT, REGION, SERVICE, FRONT_SERVICE, CV_URL.
#
# Antes de desplegar: el service account necesita roles/aiplatform.user en $PROJECT
# (habla con Gemini vía Vertex AI, sin API key) y roles/cloudtrace.agent (exporta
# trazas a Cloud Trace, también sin API key) — se otorgan una sola vez:
#   gcloud projects add-iam-policy-binding "$PROJECT" \
#     --member "serviceAccount:agent-vitae@${PROJECT}.iam.gserviceaccount.com" \
#     --role roles/aiplatform.user
#   gcloud projects add-iam-policy-binding "$PROJECT" \
#     --member "serviceAccount:agent-vitae@${PROJECT}.iam.gserviceaccount.com" \
#     --role roles/cloudtrace.agent
# También hace falta la API de Resource Manager habilitada (si no, Cloud Trace
# rechaza el export de spans con 400 al no poder resolver el proyecto):
#   gcloud services enable cloudresourcemanager.googleapis.com --project "$PROJECT"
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
  # Vertex AI con el service account del servicio (ADC): sin API key de por medio.
  "GOOGLE_GENAI_USE_VERTEXAI=TRUE"
  "GOOGLE_CLOUD_PROJECT=${PROJECT}"
  # "global", no la región de Cloud Run: ahí es donde Vertex publica los modelos
  # Gemini usados (verificado con publishers/google/models/<id>:generateContent).
  "GOOGLE_CLOUD_LOCATION=global"
  "Model=gemini-4-hydrogen"
  "Model_Fallback=gemini-3.5-flash-lite"
  "VITAE_MODEL_TIMEOUT_S=15"
  # Gemini (Vertex) primario del guardrail; Groq gratis queda de respaldo por redundancia de proveedor.
  "Model_Guardrail=gemini-3.5-flash-lite"
  "Model_Guardrail_Fallback=groq/openai/gpt-oss-20b"
  "VITAE_GUARDRAIL_TIMEOUT_S=4"
  "VITAE_A2A_HOST=${HOST}"
  "VITAE_A2A_PROTOCOL=https"
  "VITAE_CV_URL=${CV_URL}"
  "VITAE_VECTORSTORE=pinecone"
  "VITAE_RETRIEVAL_TOP_K=5"
  "VITAE_RETRIEVAL_TIMEOUT_S=8"
  "VITAE_EMBEDDING_MODEL=gemini-embedding-001"
  "VITAE_EMBEDDING_DIM=768"
  # Los embeddings de Vertex son por región (a diferencia del chat, que va a "global").
  "VITAE_EMBEDDING_LOCATION=${REGION}"
  "PINECONE_INDEX=vitae"
  "PINECONE_NAMESPACE=cv"
  "PINECONE_CLOUD=aws"
  "PINECONE_REGION=us-east-1"
)

SECRETS=(
  "GROQ_API_KEY=GROQ_API_KEY:latest"
  "PINECONE_API_KEY=PINECONE_API_KEY:latest"
  # Opcionales: sin ellos, el agente no manda trazas a Arize (sí a Cloud Trace, que no los necesita).
  "ARIZE_API_KEY=ARIZE_API_KEY:latest"
  "ARIZE_SPACE_ID=ARIZE_SPACE_ID:latest"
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
