# fixtures

Cuerpos **reales** de error de la API de Gemini (AI Studio, free tier), capturados el 2026-12-03 desde la cuenta propia. No contienen la API key.

| Archivo | Qué es | Observado en |
|---|---|---|
| `gemini_503_unavailable.json` | 503 `UNAVAILABLE`: alta demanda. Sin `details` ni tiempo de espera. | Modelo no registrado |
| `gemini_429_per_day.json` | 429 `RESOURCE_EXHAUSTED` por **cuota diaria** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`). `retryDelay` de `"26938s"`, aproximadamente hasta el reinicio diario (medianoche, hora del Pacífico). | `gemini-3.8-flash` (límite 20) |
| `gemini_429_per_minute.json` | 429 `RESOURCE_EXHAUSTED` por **cuota por minuto** (`GenerateRequestsPerMinutePerProjectPerModel-FreeTier`). `retryDelay` de `"52s"`. | `gemini-3.1-flash-lite` (límite 15) |

## Cómo se distinguen

- Por `error.details`, no por el texto del mensaje.
- En el 429, el `quotaId` está en `QuotaFailure.violations[]`. El `quotaMetric` es **el mismo** en día y minuto, así que no sirve para distinguirlos.
- El tiempo de espera está en `RetryInfo.retryDelay`, como texto con segundos enteros (`"52s"`). El `message` trae una versión con decimales que no se usa.
- El 503 no trae `details`.

## Lo que falta

- **Timeout:** no es un cuerpo de la API; se simula en las pruebas (sin fixture).
- **429 por tokens (TPM):** no se observó. Se trata como cuota desconocida.
- **400 y 404:** sin capturas; se agregan si aparecen.

## Reglas

- Se usan tal cual, sin editar, en las pruebas del clasificador de errores y de la cadena de modelos.
- Nunca se agregan claves ni datos de la cuenta.
