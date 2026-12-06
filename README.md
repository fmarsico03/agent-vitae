# agent-vitae

**Vitae** es un agente que funciona como punto de entrada a mi CV: responde sobre mi perfil, experiencia y formación a partir de una base de conocimiento curada. Está construido con Google ADK, se expone por el protocolo A2A y corre en Cloud Run. Es un proyecto personal de portfolio.

**Estado: esqueleto.** La estructura y la responsabilidad de cada carpeta están fijadas. Lo único con código es el agente mínimo (`agent/`, `prompts/system.md`): un solo agente sin recuperación, hooks ni A2A. El resto se construye a medida que avanza el spike. Cómo correrlo: ver [`agent/README.md`](agent/README.md).

## Arquitectura en una línea

Front estático (repo aparte) → **Vitae** (agente ADK expuesto por A2A en Cloud Run) → Gemini (cadena de modelos) + Pinecone (base de conocimiento). Las trazas salen por OpenTelemetry hacia un Collector (sidecar) con destino a Cloud Trace, Arize y LangSmith.

## Estructura

| Carpeta | Responsabilidad |
|---|---|
| [`agent/`](agent/README.md) | Pegamento con ADK: define el agente, conecta los hooks y lo expone por A2A. |
| [`core/`](core/README.md) | Lógica propia, sin depender de ADK: cadena de modelos, recuperación (consulta y umbral), guardrails y trazas. |
| [`prompts/`](prompts/README.md) | Instrucciones del agente (un solo archivo de prompt principal). |
| [`ingest/`](ingest/README.md) | Proceso offline que fragmenta la base de conocimiento y la carga en la base vectorial. |
| [`vectorstore/`](vectorstore/README.md) | Adaptador único de la base vectorial (Pinecone y embeddings). |
| [`evals/`](evals/README.md) | Sets de preguntas, fixtures de errores y runner de evaluación. |
| [`deploy/`](deploy/README.md) | Empaquetado y despliegue en Cloud Run. |

## Reglas de dependencia

```
agent ──► core
agent ──► vectorstore
core  ──► vectorstore   (solo a través de su interfaz)
ingest ─► vectorstore
evals ──► agent, core, vectorstore   (con mock o con servicios reales)
deploy    empaqueta; no tiene lógica
```

- `core` y `vectorstore` **no importan ADK**: así se prueban sin levantar el agente.
- Todo proveedor externo (modelo, base vectorial) tiene una implementación **mock** para correr local y en CI sin credenciales ni cuota.
- Las claves (Gemini, Pinecone) nunca van en el repo.

## Fuera de este repo

- **Front:** repo aparte; el único contrato con el agente es A2A.
- **Especificación, spike, guardrails y base de conocimiento:** viven por ahora en el proyecto "Cursos" de Claude.

## Decisiones ya tomadas

- Recuperación solo por similitud de coseno, sin LLM ni reranker.
- Un solo agente con LLM y una sola llamada al modelo por pregunta; la recuperación es un paso previo fijo.
- Un solo servicio en Cloud Run, en un proyecto de GCP distinto del proyecto de la API key de Gemini (sin facturación).
- Estado (caché, limitador) en memoria para el MVP.
- Collector de trazas como sidecar; el envío de la traza se fuerza antes de responder (a confirmar en el spike).
- Por ahora no se incluyen caché, límites por visitante ni detección de idioma. Los límites por visitante son criterio de aceptación antes de publicar la URL.

## Pendiente del spike

Cada carpeta lista en su README las decisiones que dependen del spike (modelo de embeddings, umbral, fragmentación, cómo se enchufa la cadena de modelos a ADK, hooks como callbacks o plugins, detalles de A2A y de las trazas).
