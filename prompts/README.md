# prompts

Instrucciones del agente. Hay un solo prompt principal.

| Archivo | Qué es |
|---|---|
| `system.md` | Prompt de sistema de Vitae: fuente de la información (solo los fragmentos recuperados), qué no comparte, honestidad sobre el nivel de evidencia, idioma y manipulación. Lo carga `agent/agent.py`. |

Las instrucciones de los guardrails no están acá: son cortas, fijas y van junto a su código (en `agent/prehooks` y `agent/posthooks`).

## Reglas

- Cada regla del prompt tiene al menos un caso en `evals`.
- El prompt asume que los fragmentos de la base de conocimiento llegan al final de la instrucción, en la sección «Fragmentos de la base de conocimiento». Los agrega `agent/prehooks/retrieve.py`.
- Sin datos personales: lo que Vitae sabe sale de la base de conocimiento, no del prompt. Única excepción: el contacto profesional (mail y LinkedIn), que va en el prompt porque se usa siempre, aunque no se recupere ningún fragmento.

## Depende de

Nada. Lo usa `agent`.
