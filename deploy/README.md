# deploy

Empaquetado y despliegue de Vitae en Cloud Run. Sin lógica: solo arma la imagen y la publica.

**Estado:** vacía.

## Contenido previsto

| Archivo | Qué es |
|---|---|
| `Dockerfile` | Imagen con Python 3.13 y `requirements.txt`. Arranca con `uvicorn agent.a2a_app:app --host 0.0.0.0 --port $PORT`. |
| `.dockerignore` | Excluye `venv/`, `.env`, cachés y `evals/`. |
| `collector.yaml` | Configuración del Collector de OpenTelemetry (sidecar) hacia Cloud Trace, Arize y LangSmith. |
| `service.yaml` o script de deploy | Servicio de Cloud Run con el agente y el sidecar. |

## Configuración en Cloud Run

- **Secretos** (Secret Manager): `GOOGLE_API_KEY`, la clave de Pinecone y `GROQ_API_KEY` si algún modelo es `groq/...` (por defecto, el guardrail).
- **Variables:** los modelos, `VITAE_A2A_HOST` con el host público y `VITAE_A2A_PROTOCOL=https`.
- **CV:** `agent/static/cv.pdf` no está en git. Hay que incluirlo al construir la imagen (bajarlo de un bucket o construirla localmente) o definir `VITAE_CV_URL` con un link externo.
- El proyecto de GCP es distinto del de la API key de Gemini.

## Reglas

- El CI corre tests y evals con mock antes de construir la imagen.
- Nada de claves en la imagen ni en el repo.

## Depende de

Empaqueta todo; no lo importa nadie.
