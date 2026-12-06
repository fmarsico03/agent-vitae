# agent

El agente: define el modelo y el prompt, conecta los hooks (guardrails, modelo de respaldo y, más adelante, recuperación) y lo expone por A2A. La única dependencia externa que va aparte es la base vectorial ([`vectorstore/`](../vectorstore/README.md)).

## Contenido

| Archivo | Qué hace |
|---|---|
| `agent.py` | Define `root_agent`: modelo, prompt (`prompts/system.md`) y callbacks. |
| `llm.py` | Lee los modelos del `.env` y da el veredicto ALLOW/BLOCK de los guardrails, con modelo de respaldo, timeout y fail-open. |
| `prehooks/guardrail_input.py` | `before_model_callback`: si el mensaje del visitante no pasa el guardrail, responde con un texto fijo sin llamar al modelo. |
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
   modelo ──error 429/503──► route_model (Model_Fallback) ──falla──► unavailable (link al CV)
      │ok
      ▼
guardrail_output ──BLOCK──► mensaje fijo
```

Los guardrails son **fail-open**: si sus dos modelos fallan o tardan más de `VITAE_GUARDRAIL_TIMEOUT_S`, dejan pasar.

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

## Depende de

`prompts` y `vectorstore` (cuando exista).
