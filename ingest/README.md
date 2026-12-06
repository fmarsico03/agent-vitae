# ingest

Proceso **offline** que toma la base de conocimiento curada, la separa en fragmentos y la carga en la base vectorial. No corre dentro del agente: se ejecuta a mano cuando cambia la base.

**Estado:** vacía.

## Flujo previsto

```
base de conocimiento (markdown) ─► fragmentar ─► embeddings ─► vectorstore.upsert
```

1. Lee los documentos curados (perfil, experiencia, formación, proyectos, habilidades).
2. Los separa en fragmentos, con metadatos (sección, puesto, fechas, tipo de evidencia: trabajo actual, trabajo anterior, facultad o curso).
3. Calcula los embeddings y los carga con `vectorstore`, reemplazando la versión anterior.

## Reglas

- Idempotente: correrlo dos veces deja la misma base.
- Tiene modo mock para probarlo sin Pinecone ni cuota.
- La base de conocimiento no lleva teléfono, domicilio ni otros datos personales.

## Pendiente del spike

- Dónde vive la base de conocimiento (hoy en el proyecto "Cursos" de Claude).
- Estrategia de fragmentación y tamaño, elegidos con el set de recuperación de `evals`.

## Depende de

`vectorstore`.
