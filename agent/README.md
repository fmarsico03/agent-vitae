# agent

El agente: define el modelo y el prompt, conecta los hooks (guardrails, recuperación y modelo de respaldo) y lo expone por A2A. La única dependencia externa que va aparte es la base vectorial ([`vectorstore/`](../vectorstore/README.md)).

## Contenido

| Archivo | Qué hace |
|---|---|
| `agent.py` | Define `root_agent`: modelo, prompt (`prompts/system.md`) y callbacks. |
| `llm.py` | Lee los modelos del `.env` y da el veredicto ALLOW/BLOCK de los guardrails, con modelo de respaldo, timeout y fail-open. |
| `prehooks/guardrail_input.py` | `before_model_callback`: si el mensaje del visitante no pasa el guardrail, responde con un texto fijo sin llamar al modelo. |
| `prehooks/retrieve.py` | `before_model_callback`: busca en la base vectorial con el último mensaje y agrega los fragmentos a la instrucción de esa llamada. Si la base falla o tarda, responde "no disponible". |
| `posthooks/guardrail_output.py` | `after_model_callback`: si la respuesta no pasa el guardrail, la reemplaza por un texto fijo. |
| `posthooks/route_model.py` | `on_model_error_callback`: ante 429 o 503, repite la llamada con `Model_Fallback`. |
| `posthooks/unavailable.py` | `on_model_error_callback` final: pide perdón y deriva al CV en vez de propagar el error. |
| `cv.py` | Sirve el CV en `/cv.pdf` y arma su URL pública. |
| `static/cv.pdf` | El CV. **No está en git** (tiene datos personales); hay que copiarlo a mano y al deployar. |
| `a2a_app.py` | Expone el agente por A2A (app Starlette) y agrega la ruta del CV. |

## Orden de los hooks en una pregunta

```
guardrail_input ──BLOCK──► mensaje fijo
      │ALLOW
      ▼
  retrieve ──falla o timeout──► unavailable (link al CV)
      │fragmentos en la instrucción
      ▼
   modelo ──error 429/503──► route_model (Model_Fallback) ──falla──► unavailable (link al CV)
      │ok
      ▼
guardrail_output ──BLOCK──► mensaje fijo
```

Los guardrails son **fail-open**: si sus dos modelos fallan o tardan más de `VITAE_GUARDRAIL_TIMEOUT_S`, dejan pasar. La recuperación no: sin la base, el agente diría que el dato no figura, así que responde "no disponible".

La recuperación busca dos veces: con el último mensaje solo y con la última respuesta del agente más ese mensaje. La segunda resuelve repreguntas como "si" o "¿y en qué año?". Los dos rankings se intercalan, así que una pregunta nueva siempre trae primero su propio mejor resultado. El modelo, en cambio, recibe todo el historial de la sesión.

## Cómo correrlo

Desde la raíz del repo, con Python 3.13:

```bash
python -m venv venv
venv/Scripts/activate          # Windows (Git Bash: source venv/Scripts/activate)
pip install -r requirements.txt
cp agent/.env.example agent/.env   # completar GOOGLE_API_KEY y los modelos
```

- **Interfaz de prueba de ADK:** `adk web` (elegir `agent`).
- **Servidor A2A:** `uvicorn agent.a2a_app:app --port 8000`. La agent card queda en `/.well-known/agent-card.json` y el CV en `/cv.pdf`.

## Variables de entorno

Todas en [`.env.example`](.env.example). Lo más importante:

- `Model` y `Model_Fallback`: modelo principal y de respaldo.
- `Model_Guardrail` y `Model_Guardrail_Fallback`: modelos de los guardrails. Vacíos = guardrails desactivados.
- `VITAE_CV_URL`: link al CV en el mensaje de "no disponible". Vacío = el `/cv.pdf` de esta app.
- `VITAE_A2A_HOST` y `VITAE_A2A_PROTOCOL`: lo que anuncia la agent card (en Cloud Run, el host público y `https`).
- `VITAE_VECTORSTORE`: `pinecone` o `mock` (por defecto; carga la base en memoria al primer mensaje).
- `VITAE_RETRIEVAL_TOP_K`, `VITAE_RETRIEVAL_MIN_SCORE` y `VITAE_RETRIEVAL_TIMEOUT_S`: fragmentos por pregunta (5), similitud mínima (0.5 con Pinecone, 0 con mock) y segundos máximos de búsqueda (8).

## Depende de

`prompts` y `vectorstore`; con mock, también `ingest.chunker`.
