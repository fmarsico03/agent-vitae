# vectorstore

Adaptador único de la base vectorial y de los embeddings. Es el único lugar del repo que conoce a Pinecone.

**Estado:** mock y Pinecone probados, con embeddings `gemini-embedding-001` de dimensión 768.

## Interfaz

`get_store()` devuelve la implementación que indica `VITAE_VECTORSTORE`:

| Operación | Qué hace |
|---|---|
| `upsert(fragments)` | Embebe los fragmentos como documentos y los carga o reemplaza, con su texto y metadatos. |
| `query(text, top_k)` | Embebe `text` como consulta y devuelve los fragmentos más parecidos con su similitud de coseno. El umbral no se aplica acá: lo aplica el paso de recuperación en `agent/`. |
| `list_ids()` | IDs cargados (la ingesta los usa para borrar lo que ya no existe). |
| `delete(ids)` | Borra esos fragmentos. |

## Archivos

| Archivo | Qué es |
|---|---|
| `base.py` | `Fragment`, `Match` y los protocolos `Embedder` y `VectorStore`. |
| `embeddings.py` | `GeminiEmbedder` (google-genai, `RETRIEVAL_DOCUMENT` al cargar y `RETRIEVAL_QUERY` al consultar) y `HashEmbedder` (mock). |
| `memory.py` | `MemoryStore`: en memoria, para tests, evals y CI. |
| `pinecone_store.py` | `PineconeStore`: índice serverless, métrica coseno, un namespace. Crea el índice si no existe y falla si existe con otra dimensión. |

El mock usa embeddings de bolsa de palabras hasheada: alcanza para probar el flujo, no para medir la calidad de la recuperación.

## Configuración

Todo en `agent/.env` (ver [`.env.example`](../agent/.env.example)):

| Variable | Default |
|---|---|
| `VITAE_VECTORSTORE` | `mock` |
| `VITAE_EMBEDDING_MODEL` | — (obligatoria con Pinecone) |
| `VITAE_EMBEDDING_DIM` | `768` |
| `PINECONE_API_KEY` | — (obligatoria con Pinecone) |
| `PINECONE_INDEX` / `PINECONE_NAMESPACE` | `vitae` / `cv` |
| `PINECONE_CLOUD` / `PINECONE_REGION` | `aws` / `us-east-1` |

## Reglas

- No importa ADK ni `agent`.
- La implementación se elige por configuración, no por código.
- Las claves (Pinecone y embeddings) van por variable de entorno; nunca en el repo.

## Pendiente del spike

- Confirmar el modelo de embeddings y la dimensión con el set de recuperación de `evals`.

## Depende de

Nada del repo. La usan `agent`, `ingest` y `evals`.
