# ingest

Proceso **offline** que toma la base de conocimiento curada, la separa en fragmentos y la carga en la base vectorial. No corre dentro del agente: al mergear a `main` un cambio en `ingest/` o `vectorstore/`, el workflow `ingest` recarga la base del agente. También se puede correr a mano.

**Estado:** funciona con mock y con Pinecone (45 fragmentos cargados en el índice `vitae`, namespace `cv`).

## Cómo correrlo

Desde la raíz del repo. Lee las variables de `agent/.env`.

```bash
python -m ingest --dry-run           # muestra los fragmentos, sin llamar a nada
python -m ingest --store mock        # corre todo el flujo en memoria
python -m ingest --store pinecone    # carga en Pinecone (crea el índice si no existe)
python -m ingest --namespace ci-1    # carga en otro namespace (pisa PINECONE_NAMESPACE)
python -m ingest --namespace ci-1 --delete-all   # borra ese namespace entero
```

Sin `--store`, usa `VITAE_VECTORSTORE` (mock por defecto). `--delete-all` exige `--namespace` explícito, para no borrar por error el del agente.

## Base de conocimiento

Vive en `knowledge/`, un markdown por tema:

| Archivo | Contenido |
|---|---|
| `perfil.md` | Quién es, resumen profesional, rol actual, idiomas. |
| `experiencia.md` | Puestos, con fechas y tareas al nivel del CV. |
| `formacion.md` | Carrera, certificaciones, docencia. |
| `curso-ai-engineering.md` | Contenidos del curso AI Engineering de Coderhouse. |
| `habilidades.md` | Cada habilidad y dónde la usó (trabajo, proyecto, curso o facultad). |
| `proyectos.md` | Vitae y los proyectos del curso (RAG híbrido con Pinecone, orquestador multi-agente con LangGraph). |
| `preguntas-frecuentes.md` | Respuestas a preguntas habituales de visitantes. |

Las reglas sobre cómo presentar la evidencia (curso no es producción, facultad no es experiencia profesional) están en `prompts/system.md`, no acá: tienen que aplicarse siempre, no solo cuando se recuperan.

## Fragmentación (`chunker.py`)

- Un fragmento por sección `##`. En `preguntas-frecuentes.md`, uno por par pregunta-respuesta.
- Cada fragmento empieza con su ruta (`Experiencia profesional > DevOps Trainee — GoCloud (…)`), para que se recupere aunque la sección sola no diga de qué habla.
- Metadatos: `doc`, `title`, `section`, `source` (la línea **Fuentes**) y, en las preguntas frecuentes, `question`.
- ID: `archivo#slug-de-la-sección` (o de la pregunta). Es el mismo en cada corrida.
- Falla si hay texto fuera de una sección o dos secciones con el mismo título en un archivo.

## Formato de los markdown

```
# Título del documento

**Fuentes:** de dónde sale.

## Sección

Contenido.
```

## Reglas

- Idempotente: reemplaza los fragmentos existentes y borra los que ya no están en el markdown. Correrlo dos veces deja la misma base.
- Cambiar el título de una sección cambia su ID: la versión vieja se borra en la misma corrida.
- La base de conocimiento no lleva teléfono, domicilio ni otros datos personales.

## Pendiente del spike

- Probar si `habilidades` rinde mejor con un fragmento por fila, medido con la eval de recuperación (`evals/retrieval/`).

## Depende de

`vectorstore`.
