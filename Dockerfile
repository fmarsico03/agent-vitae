# Imagen de Vitae para Cloud Run. Se construye con `deploy/deploy.sh`
# (gcloud run deploy --source .), que respeta .gcloudignore.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY agent/ agent/
COPY vectorstore/ vectorstore/
COPY prompts/ prompts/

# Nada de claves en la imagen: si se coló un .env, el build falla.
RUN test ! -e agent/.env || (echo "agent/.env no puede ir en la imagen" && exit 1)

RUN useradd --create-home --uid 10001 vitae
USER vitae

# Cloud Run define PORT (8080).
CMD exec uvicorn agent.a2a_app:app --host 0.0.0.0 --port ${PORT:-8080}
