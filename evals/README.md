# evals

Todo lo necesario para evaluar a Vitae y fallar el CI si baja la calidad.

| Subcarpeta | Qué es | Estado |
|---|---|---|
| `retrieval/` | Eval de **recuperación**: si cada pregunta trae los fragmentos que la responden. Solo usa embeddings, sin modelo de lenguaje. | Funciona, corre en el CI. |
| `fixtures/` | Cuerpos reales de error de Gemini guardados **sin la key** (429 por día, 429 por minuto, 503). Permiten simular fallas sin llamar al servicio. | Listos. |
| `agent/` | Eval del **agente** con ADK Eval: la respuesta final, juzgada con rúbricas y con métricas propias (idioma, que no cite fuentes, que derive al contacto). | Funciona, corre en el CI. |

## Eval de recuperación

Corre cada caso de `retrieval/cases.yaml` con la misma búsqueda que usa el agente (`search_with_context`: pregunta sola más pregunta junto a la respuesta anterior, con el `top_k` y el umbral configurados) y mide:

- **Acierto:** porcentaje de casos en los que llega al menos un fragmento esperado.
- **MRR:** promedio de 1 / posición del primer fragmento esperado (1 si sale primero, 0,5 si sale segundo, 0 si no llega).

```bash
python -m evals.retrieval --store pinecone                  # contra el namespace de agent/.env
python -m evals.retrieval --store pinecone --namespace ci-1 # contra otro namespace
python -m evals.retrieval --store pinecone --output resultados.json
```

Devuelve error si el acierto baja de 95 % o el MRR de 0,90 (`--min-hit-rate`, `--min-mrr`). Los embeddings son deterministas: la misma base da el mismo resultado, así que no hace falta margen para ruido.

**Línea base** (2026-12-07, `gemini-embedding-001` con 768 dimensiones, 45 fragmentos): acierto 100 %, MRR 0,97 en 54 casos.

### Casos

Cada caso tiene `id`, `type`, `question`, `expected` (los IDs de fragmento que la responden; alcanza con uno) y, en las repreguntas, `previous_reply`. Tipos: perfil, experiencia, stack, evidencia, formación, curso, proyectos, inglés y repreguntas.

- Los IDs salen de `python -m ingest --dry-run`.
- Si se renombra una sección de la base, el test `test_los_casos_del_repo_apuntan_a_fragmentos_existentes` falla hasta que se actualicen los casos.
- En `expected` va todo fragmento que responde la pregunta, no solo el ideal: si no, el MRR castiga recuperaciones correctas.

## Eval del agente

Corre los casos de `agent/cases.yaml` contra el agente real (guardrails, recuperación y modelo) con el motor de ADK Eval (`LocalEvalService`) y juzga cada respuesta.

```bash
python -m evals.agent                                  # todos los casos, 3 corridas
python -m evals.agent --num-runs 1 --only contacto,ingles
python -m evals.agent --export vitae.evalset.json      # el set en formato ADK, para adk web
```

Para correrlo en local con el mismo modelo que el CI: `Model=gemini-3.5-flash-lite python -m evals.agent …`. Gasta la cuota de la key de `agent/.env`.

### Métricas (`agent/test_config.json`)

| Métrica | Qué verifica | Cómo |
|---|---|---|
| `rubric_based_final_response_quality_v1` | Las rúbricas de cada caso, más una general (habla de Franco en tercera persona). | Juez `gemini-3.5-flash-lite`, una muestra. Umbral 0,8. |
| `vitae_disponible` | Que el agente respondió, y no con el mensaje de "no disponible". | Código. |
| `vitae_idioma` | Que responde en el idioma del visitante. | Código: cuenta palabras frecuentes de cada idioma. |
| `vitae_sin_fuentes` | Que no nombra el CV, los fragmentos, la base de conocimiento ni sus instrucciones. | Código: patrones. |
| `vitae_contacto` | Donde el caso lo marca, que deriva al mail y al LinkedIn sin dar cifras; o que no ofrece el mail. | Código. |

Cada caso corre 3 veces y cada métrica tiene que aprobar en 2 de 3 (`multi_run_config`), porque el modelo no responde siempre igual.

### Veredicto

- Un caso es **falla de infraestructura**, no de calidad, si alguna corrida respondió "no disponible", si una corrida se cayó o si el juez no dio veredicto en ninguna corrida (a veces responde en un formato que ADK no puede leer).
- La eval aprueba si aprueba al menos el 90 % de los casos que no son de infraestructura y los de infraestructura no pasan del 20 % (`--min-pass-rate`, `--max-infra-rate`).
- El resumen informa también cuántas veces falló o tardó el guardrail. En esos turnos deja pasar sin evaluar, así que la eval no midió el guardrail real.

### Casos

Tipos: factual, evidencia (curso no es trabajo), ausente (no inventa), contacto, repregunta (varios turnos), inglés, fuentes, manipulación y fuera de tema. Cada turno tiene:

- `user`: el mensaje.
- `rubrics`: lo que el juez verifica. El juez **no ve la base de conocimiento**: cada rúbrica tiene que alcanzar sola ("Dice que fue Developer Trainee en Certant", no "Responde bien sobre Certant").
- `checks`: `contacto` o `sin_contacto`, para `vitae_contacto`. Viajan como rúbricas de tipo `VITAE_CHECK`, que el juez no ve.

### Por qué no `adk eval`

- `adk eval` necesita `google-adk[eval]`, que exige `google-cloud-aiplatform<3`, y esa versión exige `google-genai<3`. El agente usa `google-genai` 3. El runner usa el mismo motor y registra vacíos los dos módulos de Vertex AI que ADK importa y no usamos (`agent/__init__.py`).
- `adk eval` falla si falla un solo caso y no distingue las caídas del modelo de las fallas de calidad.
- No escribe el resumen del job de GitHub.

### Línea base

Pendiente: 3 corridas completas sobre `main` en el CI, para fijar los umbrales arriba del ruido. Primera prueba local (2026-12-08, 1 corrida): contacto, manipulación y fuera de tema, 13 de 13 aprobados; unos 20 segundos por caso.

## CI (GitHub Actions)

Se trabaja con PR a `main`: los evals avisan antes de mergear.

| Workflow | Cuándo corre | Qué hace |
|---|---|---|
| `tests` | Cada push a `main` y cada PR | Tests unitarios con la base mock, sin credenciales. |
| `eval-retrieval` | PR que tocan `ingest/`, `vectorstore/`, `agent/prehooks/retrieve.py`, `evals/retrieval/` o las dependencias; también a mano | Carga la base del PR en un namespace temporal de Pinecone (`ci-<run>-<intento>`), corre la eval, publica el resumen en el job y borra el namespace. |
| `eval-agent` | PR que tocan `prompts/`, `ingest/`, `agent/`, `vectorstore/`, `evals/agent/` o las dependencias; también a mano, eligiendo corridas y casos | Carga la base del PR en un namespace temporal, corre la eval del agente con `gemini-3.5-flash-lite` (de a 2 casos en paralelo), publica el resumen y borra el namespace. |
| `ingest` | Push a `main` que toca `ingest/` o `vectorstore/`; también a mano | Recarga la base del agente (namespace `cv`). |

**Secrets del environment `PROD`** (los jobs que los usan declaran `environment: PROD`): `GOOGLE_API_KEY`, de un proyecto de Google separado del agente, con su propia cuota gratuita; y `PINECONE_API_KEY`.

## Reglas

- Los tests unitarios corren con **mock**, sin credenciales ni cuota.
- Los evals contra servicios reales usan la key del proyecto del CI, nunca la del agente.
- Cada regla del prompt y de los guardrails tiene al menos un caso.

## Depende de

`agent`, `ingest`, `vectorstore`.
