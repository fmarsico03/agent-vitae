# evals

Todo lo necesario para evaluar a Vitae y fallar el CI si baja la calidad.

## Contenido previsto

| Subcarpeta | Qué es |
|---|---|
| `sets/` | Los sets de preguntas: **recuperación** (39 preguntas, mide solo la búsqueda y sirve para elegir modelo de embeddings, fragmentación y umbral) y **agente** (dato ausente y manipulación; se amplía en la fase de evals con las respuestas esperadas). Hoy están en el proyecto "Cursos" de Claude. |
| `fixtures/` | Cuerpos reales de error de Gemini guardados **sin la key**: 429 por día, 429 por minuto, 503 y timeout. Permiten simular fallas sin llamar al servicio. |
| `runner/` | Script que corre las preguntas contra el agente (con mock o con servicios reales), calcula el puntaje y devuelve error si cae por debajo del umbral. |

## Reglas

- La suite completa corre con **mock**, sin credenciales ni cuota.
- Los evals contra el modelo real son pocos y espaciados, y usan los Flash-Lite para no gastar la cuota de los modelos completos.
- Cada regla de los guardrails del agente tiene al menos un caso.

## Depende de

`agent`, `core`, `vectorstore`.
