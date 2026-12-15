# agent-vitae

**Vitae** es un agente que funciona como punto de entrada a mi CV: responde sobre mi perfil, experiencia y formación a partir de una base de conocimiento curada. Está construido con Google ADK, se expone por el protocolo A2A y corre en Cloud Run. Es un proyecto personal de portfolio.

**Estado: desplegado.** El agente responde sobre el CV: un solo agente con guardrails de entrada y salida, recuperación de fragmentos desde Pinecone, modelo de respaldo, mensaje de "no disponible" con link al CV y exposición por A2A. La base de conocimiento y su ingesta están en `ingest/`. Tiene eval de recuperación en el CI y trazas por OpenTelemetry; falta el eval del agente. Cómo correrlo: ver [`agent/README.md`](agent/README.md).

## Arquitectura en una línea

Front estático (repo aparte) → **Vitae** (agente ADK expuesto por A2A en Cloud Run) → Gemini vía Vertex AI (cadena de modelos) + Pinecone (base de conocimiento). Las trazas salen por OpenTelemetry directo (sin sidecar) a Cloud Trace y Arize.

## Estructura

| Carpeta | Responsabilidad |
|---|---|
| [`agent/`](agent/README.md) | El agente: modelo, prompt, hooks (guardrails, modelo de respaldo, recuperación) y exposición por A2A. |
| [`prompts/`](prompts/README.md) | Instrucciones del agente (un solo archivo de prompt principal). |
| [`ingest/`](ingest/README.md) | Proceso offline que fragmenta la base de conocimiento y la carga en la base vectorial. |
| [`vectorstore/`](vectorstore/README.md) | Adaptador único de la base vectorial (Pinecone y embeddings). |
| [`evals/`](evals/README.md) | Sets de preguntas, fixtures de errores y runner de evaluación. |
| [`deploy/`](deploy/README.md) | Empaquetado y despliegue en Cloud Run. |
| `tests/` | Tests unitarios (sin red): `pip install -r requirements-dev.txt` y `pytest`. |

## Reglas de dependencia

```
agent ──► vectorstore   (solo a través de su interfaz; con mock, usa ingest.chunker para cargar la base en memoria)
ingest ─► vectorstore
evals ──► agent, vectorstore   (con mock o con servicios reales)
deploy    empaqueta; no tiene lógica
```

- `vectorstore` **no importa ADK**: así se prueba sin levantar el agente.
- Todo proveedor externo (modelo, base vectorial) tiene una implementación **mock** para correr local y en CI sin credenciales ni cuota.
- Las claves (Gemini, Pinecone) nunca van en el repo.

## Fuera de este repo

- **Front:** repo aparte; el único contrato con el agente es A2A.
- **Especificación y spike:** viven por ahora en el proyecto "Cursos" de Claude. La base de conocimiento ya está en [`ingest/knowledge/`](ingest/knowledge/).

## Decisiones ya tomadas

- Recuperación solo por similitud de coseno, sin LLM ni reranker.
- Un solo agente con LLM y una sola llamada al modelo principal por pregunta; la recuperación es un paso previo fijo. Los guardrails suman una llamada a un modelo chico antes y otra después.
- Hooks como callbacks de ADK: guardrail de entrada (`before_model`), guardrail de salida (`after_model`) y cadena de modelos con mensaje de "no disponible" (`on_model_error`).
- Un solo servicio en Cloud Run; Gemini vía Vertex AI en el mismo proyecto de GCP (pago por uso, por ADC del service account, sin API key).
- Estado (caché, limitador) en memoria para el MVP.
- Trazas por OTel directo a Cloud Trace y Arize, sin Collector ni sidecar; el envío se fuerza después de responder, todavía dentro de la request (Cloud Run congela la CPU fuera de eso).
- Por ahora no se incluyen caché, límites por visitante ni detección de idioma. Los límites por visitante son criterio de aceptación antes de publicar la URL.

## Pendiente del spike

Cada carpeta lista en su README las decisiones que dependen del spike (modelo de embeddings, umbral y fragmentación). Las trazas ya están resueltas: Cloud Trace y Arize, confirmado en producción.
