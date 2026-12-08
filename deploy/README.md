# deploy

Despliegue de Vitae en Cloud Run. Sin lógica: arma la imagen y la publica.

## Archivos

| Archivo | Qué es |
|---|---|
| `../Dockerfile` | Imagen con Python 3.13 y `requirements.txt`; arranca `uvicorn agent.a2a_app:app` en `$PORT`. Está en la raíz porque `gcloud run deploy --source .` lo busca ahí. |
| `../.gcloudignore` | Qué no se sube a Cloud Build: secretos, entornos, `evals/`, `tests/`, `ingest/`. Deja entrar `agent/static/cv.pdf`, que `.gitignore` excluye. |
| `../.dockerignore` | Lo mismo, para `docker build` local. |
| `deploy.sh` | Construye con Cloud Build y despliega el servicio con sus variables y secretos. |

Pendiente: `collector.yaml` y el sidecar de OpenTelemetry (Cloud Trace, Arize, LangSmith).

## Desplegar

```bash
deploy/deploy.sh
```

Desde una máquina con `agent/static/cv.pdf` (no está en git) y `gcloud` autenticado. Despliega en el proyecto
`porfolio-516623`, región `us-east1`, servicio `vitae`; se cambian con `PROJECT`, `REGION` y `SERVICE`.
Al terminar muestra la URL de la agent card y del CV.

## Configuración en Cloud Run

- **Cuenta de servicio:** `agent-vitae@porfolio-516623.iam.gserviceaccount.com`, con `roles/secretmanager.secretAccessor`.
- **Secretos** (Secret Manager): `GOOGLE_API_KEY`, `PINECONE_API_KEY` y `GROQ_API_KEY` (el guardrail usa Groq).
- **Variables:** los modelos y la configuración de Pinecone, en `deploy.sh`. `VITAE_A2A_HOST` es la URL fija de
  Cloud Run (`<servicio>-<número de proyecto>.<región>.run.app`) y `VITAE_A2A_PROTOCOL=https`; la agent card
  anuncia el puerto 443.
- **Público** (`--allow-unauthenticated`), con `--max-instances 2` para acotar costo y cuota.
- **Sesiones en memoria:** si la instancia se apaga o hay más de una, se pierde el contexto de la conversación.
- El proyecto de GCP es distinto del de la API key de Gemini.

## Reglas

- Nada de claves en la imagen ni en el repo: el Dockerfile falla si encuentra `agent/.env`.
- El CI corre los tests antes de mergear.

## Depende de

Empaqueta todo; no lo importa nadie.
