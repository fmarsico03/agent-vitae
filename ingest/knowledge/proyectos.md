# Proyectos

**Fuentes:** README de cada repositorio.

## Vitae, este agente (proyecto personal)

Agente que responde preguntas sobre el perfil, la experiencia y la formación de Franco. Es un proyecto personal de portfolio.

- Construido con Google ADK y expuesto por el protocolo A2A; pensado para correr en Cloud Run.
- RAG sobre una base de conocimiento curada en markdown: una ingesta propia la fragmenta por sección, la embebe con Gemini y la carga en Pinecone Serverless. La recuperación es por similitud de coseno, sin reranker.
- Guardrails de entrada y de salida con un modelo chico, cada uno con modelo de respaldo, timeout y fail-open.
- Modelo de respaldo ante errores 429 y 503 y, si todo falla, un mensaje de "no disponible" con link al CV.
- Mock de la base vectorial para correr tests sin credenciales ni cuota.

## RAG híbrido con Pinecone (proyecto del curso AI Engineering)

Módulo de recuperación que combina búsqueda léxica y semántica sobre documentación técnica de Google ADK.

- Indexa los documentos en Pinecone Serverless con metadatos (fuente, página, categoría y etiquetas) e IDs determinísticos.
- Recuperador híbrido: BM25 en memoria más búsqueda semántica en Pinecone, fusionados con Reciprocal Rank Fusion (EnsembleRetriever de LangChain). Permite filtrar por categoría en las dos búsquedas.
- Mide la recuperación con Precision@k, Recall@k y MRR sobre un golden set, comparando BM25, semántica e híbrida.
- Cadena RAG con LCEL y Gemini que responde solo con lo recuperado y, si no encuentra la respuesta, dice "No lo sé". La salida es un modelo Pydantic con la respuesta y sus referencias.
- Tests unitarios con pytest, sin llamadas a APIs.

## Orquestador multi-agente con LangGraph (proyecto del curso AI Engineering)

Orquestador jerárquico de análisis e investigación con LangGraph y Gemini.

- Un Supervisor enruta cada consulta entre especialistas: un Investigador con búsqueda web (Tavily) y un Analista con herramientas de cómputo (calculadora con evaluación segura, estadísticas y análisis de sentimiento).
- El Supervisor valida los resultados con una rúbrica y un nodo final sintetiza la respuesta.
- Los especialistas son agentes ReAct; el estado es compartido entre nodos.
- Usa el patrón factory para crear el cliente de Gemini, con fallback entre modelos ante errores 503 y 429.
- Incluye búsqueda simulada sobre un corpus local para trabajar sin conexión.
