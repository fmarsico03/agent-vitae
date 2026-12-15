# deploy

Despliegue de Vitae en Cloud Run. Sin lógica: arma la imagen y la publica.

## Archivos

| Archivo | Qué es |
|---|---|
| `../Dockerfile` | Imagen con Python 3.13 y `requirements.txt`; arranca `uvicorn agent.a2a_app:app` en `$PORT`. Está en la raíz porque `gcloud run deploy --source .` lo busca ahí. |
| `../.gcloudignore` | Qué no se sube a Cloud Build: secretos, entornos, `evals/`, `tests/`, `ingest/`. Deja entrar `agent/static/cv.pdf`, que `.gitignore` excluye. |
| `../.dockerignore` | Lo mismo, para `docker build` local. |
| `deploy.sh` | Construye con Cloud Build y despliega el servicio con sus variables y secretos. |

## Desplegar

```bash
deploy/deploy.sh
```

Con `gcloud` autenticado. Despliega en el proyecto `porfolio-516623`, región `us-east1`, servicio `vitae`;
se cambian con `PROJECT`, `REGION` y `SERVICE`. Al terminar le da `run.invoker` al front y muestra la URL.

## Configuración en Cloud Run

- **Cuenta de servicio:** `agent-vitae@porfolio-516623.iam.gserviceaccount.com`, con `roles/secretmanager.secretAccessor`,
  `roles/aiplatform.user` (habla con Gemini vía Vertex AI por ADC, sin API key) y `roles/cloudtrace.agent`
  (exporta trazas a Cloud Trace, también por ADC).
- **Secretos** (Secret Manager): `PINECONE_API_KEY`, `GROQ_API_KEY` (guardrail de respaldo; el primario es Gemini
  vía Vertex), y `ARIZE_API_KEY`/`ARIZE_SPACE_ID` (opcionales: sin ellos no se manda nada a Arize, Cloud Trace
  sigue andando igual). Ya no hace falta `GOOGLE_API_KEY` en prod.
- **Variables:** los modelos y la configuración de Pinecone, en `deploy.sh`. `GOOGLE_GENAI_USE_VERTEXAI=TRUE` +
  `GOOGLE_CLOUD_PROJECT`/`GOOGLE_CLOUD_LOCATION` apuntan a Vertex AI en el mismo proyecto que Cloud Run.
  `VITAE_A2A_HOST` es la URL fija de Cloud Run (`<servicio>-<número de proyecto>.<región>.run.app`) y
  `VITAE_A2A_PROTOCOL=https`; la agent card anuncia el puerto 443.
- **Privado** (`--no-allow-unauthenticated`): solo lo invoca el front (`frontend-agent-vitae`), con la cuenta de
  servicio `vitae-front@porfolio-516623.iam.gserviceaccount.com` y `roles/run.invoker` sobre el servicio. El front
  manda un ID token de Google con audiencia igual a la URL del agente. `--max-instances 2` acota costo y cuota.
- **CV:** como el agente es privado, `VITAE_CV_URL` apunta al `/cv.pdf` del front
  (`<FRONT_SERVICE>-<número de proyecto>.<región>.run.app`, `FRONT_SERVICE=vitae-front` por defecto).
- **Sesiones en memoria:** si la instancia se apaga o hay más de una, se pierde el contexto de la conversación.
- El CI usa una `GOOGLE_API_KEY` de AI Studio de un proyecto de Google distinto al de prod (no se tocó).

## Reglas

- Nada de claves en la imagen ni en el repo: el Dockerfile falla si encuentra `agent/.env`.
- El CI corre los tests antes de mergear.

## Depende de

Empaqueta todo; no lo importa nadie.
