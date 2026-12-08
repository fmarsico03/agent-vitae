# evals

Todo lo necesario para evaluar a Vitae y fallar el CI si baja la calidad.

| Subcarpeta | Qué es | Estado |
|---|---|---|
| `retrieval/` | Eval de **recuperación**: si cada pregunta trae los fragmentos que la responden. Solo usa embeddings, sin modelo de lenguaje. | Funciona, corre en el CI. |
| `fixtures/` | Cuerpos reales de error de Gemini guardados **sin la key** (429 por día, 429 por minuto, 503). Permiten simular fallas sin llamar al servicio. | Listos. |
| `sets/`, `metrics/` | Eval del **agente** con ADK Eval: la respuesta final, juzgada con rúbricas y con métricas propias (idioma, que no cite fuentes, que derive al contacto). | Fase 2, pendiente. |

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

## CI (GitHub Actions)

Se trabaja con PR a `main`: los evals avisan antes de mergear.

| Workflow | Cuándo corre | Qué hace |
|---|---|---|
| `tests` | Cada push a `main` y cada PR | Tests unitarios con la base mock, sin credenciales. |
| `eval-retrieval` | PR que tocan `ingest/`, `vectorstore/`, `agent/prehooks/retrieve.py`, `evals/retrieval/` o las dependencias; también a mano | Carga la base del PR en un namespace temporal de Pinecone (`ci-<run>-<intento>`), corre la eval, publica el resumen en el job y borra el namespace. |
| `ingest` | Push a `main` que toca `ingest/` o `vectorstore/`; también a mano | Recarga la base del agente (namespace `cv`). |

**Secrets del environment `PROD`** (los jobs que los usan declaran `environment: PROD`): `GOOGLE_API_KEY`, de un proyecto de Google separado del agente, con su propia cuota gratuita; y `PINECONE_API_KEY`.

## Reglas

- Los tests unitarios corren con **mock**, sin credenciales ni cuota.
- Los evals contra servicios reales usan la key del proyecto del CI, nunca la del agente.
- Cada regla de los guardrails del agente tiene al menos un caso (Fase 2).

## Depende de

`agent`, `ingest`, `vectorstore`.
