# vectorstore

Adaptador único de la base vectorial y de los embeddings. Es el único lugar del repo que conoce a Pinecone.

**Estado:** vacía.

## Interfaz prevista

| Operación | Qué hace |
|---|---|
| `embed(texts)` | Embeddings de los textos (para ingestar y para consultar, con el mismo modelo). |
| `upsert(fragments)` | Carga o reemplaza fragmentos con su texto y metadatos. |
| `query(text, top_k)` | Devuelve los fragmentos más parecidos con su similitud de coseno. El umbral no se aplica acá: lo aplica el paso de recuperación en `agent/`. |

Dos implementaciones: **Pinecone** (real) y **mock** (en memoria, para tests, evals y CI sin credenciales).

## Reglas

- No importa ADK ni `agent`.
- La implementación se elige por configuración, no por código.
- Las claves (Pinecone y embeddings) van por variable de entorno; nunca en el repo.

## Pendiente del spike

- Modelo de embeddings y dimensión.
- Nombre del índice y del namespace en Pinecone.

## Depende de

Nada del repo. La usan `agent`, `ingest` y `evals`.
